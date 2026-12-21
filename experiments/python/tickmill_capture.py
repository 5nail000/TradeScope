"""Read-only snapshots of a dedicated Tickmill demo H. No production terminals."""
import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import errno
from getpass import getpass
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from tempfile import NamedTemporaryFile
import time

from demo import confirm, InvestorOffline
from historical_money import reconcile
from order_timing import ORDER_FIELDS, PROFILE

SERVER = "Tickmill-Demo"
PRIVATE = Path(__file__).resolve().parents[2]/"private"/"tickmill"
DEAL = "ticket order time_msc type entry magic position_id reason volume price commission swap profit fee symbol".split()
OPEN = "ticket identifier time_msc type magic reason volume price_open price_current swap profit symbol".split()


class UnstableCapture(SystemExit):
    """Retryable read inconsistency, distinct from a failed demo/investor check."""


@contextmanager
def collector_lock(folder):
    """One local export writer. Closing the handle releases even after a crash."""
    folder.mkdir(parents=True, exist_ok=True)
    # Keep the file in place. Removing it can split contenders across two files.
    with (folder/"history-v2.lock").open("a+b") as stream:
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            raise SystemExit("Export directory is locked. Check the existing collector.") from None
        yield


def source_ref(folder, login):
    """Local pseudonym for the server and account verified by confirm()."""
    path = folder/"source.key"
    try:
        with path.open("xb") as stream:
            stream.write(secrets.token_bytes(32))
    except FileExistsError:
        pass
    key = path.read_bytes()
    if len(key) != 32:
        raise ValueError("Invalid local source key")
    return hmac.digest(key, f"{SERVER}/{login}".encode("ascii"), "sha256").hex()


def select(row, fields):
    result = {k: getattr(row, k) for k in fields}
    for key in ("ticket", "order", "magic", "position_id", "position_by_id", "identifier"):
        if key in result:
            result[key] = str(result[key])
    return result


def checked(mt, root, login):
    terminal, account = confirm(mt, root, SERVER, login)
    if terminal.trade_allowed or account.trade_allowed or account.currency != "USD" or account.currency_digits != 2:
        raise SystemExit("Required investor-only USD demo with automated trading off")
    return terminal, account


def capture(mt, root, login):
    first = datetime(2023, 1, 1, tzinfo=timezone.utc)
    last = datetime.now(timezone.utc)+timedelta(days=2)
    previous = None
    for attempt in range(26):
        if attempt:
            time.sleep(2)
        terminal, before = checked(mt, root, login)
        deals = mt.history_deals_get(first, last)
        orders = mt.history_orders_get(first, last)
        positions = mt.positions_get()
        _, after = checked(mt, root, login)
        if not deals or not orders or positions is None or before.balance != after.balance:
            previous = None
            continue
        order_ids = {row.ticket for row in orders}
        if any(d.order not in order_ids for d in deals if d.type in (mt.DEAL_TYPE_BUY, mt.DEAL_TYPE_SELL)):
            previous = None
            continue
        signature = (deals, orders, after.balance, sorted((p.identifier,p.volume,p.type) for p in positions))
        if previous != signature:
            previous = signature
            continue
        result = reconcile(deals, Decimal(str(after.balance)),
                           trade_types=(mt.DEAL_TYPE_BUY, mt.DEAL_TYPE_SELL), credit_type=mt.DEAL_TYPE_CREDIT)
        if result["difference"] != 0:
            previous = None
            continue
        _, end = checked(mt, root, login)
        if end.balance != after.balance:
            previous = None
            continue
        return dict(profile=PROFILE, server=SERVER, currency="USD", build=terminal.build,
                    captured=datetime.now(timezone.utc).isoformat(timespec="seconds"), balance=str(after.balance),
                    equity=str(after.equity), credit=str(after.credit), orders=len(orders),
                    order_rows=[select(o, ORDER_FIELDS) for o in orders],
                    deals=[select(d, DEAL) for d in deals], positions=[select(p, OPEN) for p in positions])
    raise UnstableCapture("Unstable, incomplete or unreconciled history")


def write_json(path, data):
    temp = NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False)
    temporary = Path(temp.name)
    try:
        with temp:
            json.dump(data, temp, ensure_ascii=False, allow_nan=False, separators=(",",":"))
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def archive_export(target, model):
    """Use the same idempotent publication as the viewer, without rendering HTML."""
    import tickmill_store as store
    with closing(store.connect(target.with_suffix(".sqlite"))) as db:
        store.publish(db, PROFILE, model)


def save_snapshot(data, folder, tag, *, periodic):
    from tickmill_dashboard import imported_snapshot
    from tickmill_store import identity
    data = dict(data, source_ref=tag)
    try:
        model = imported_snapshot(data, orders=True)
    except ValueError as exc:
        raise UnstableCapture("Snapshot failed reconciliation") from exc
    target = folder/"history-v2.json"
    if target.exists():
        previous = json.loads(target.read_text(encoding="utf-8-sig"))
        if previous.get("source_ref") != tag:
            raise SystemExit("Different or unbound export in this directory")
        prior = datetime.fromisoformat(previous["captured"])
        current = datetime.fromisoformat(data["captured"])
        if current < prior:
            raise SystemExit("Capture clock moved backwards")
        if periodic and dict(data, captured=previous["captured"]) == previous:
            return identity(dict(model, captured=previous["captured"])), False
        if current == prior and previous != data:
            raise SystemExit("Conflicting capture time")
    write_json(target, data)
    # Treat the replaced file as the retry record. Any storage error must stop
    # the loop before the next observation can overwrite this version.
    archive_export(target, model)
    return identity(model), True


def observe(mt, root, login, folder, interval=None, *, cycles=None, resume=False):
    """One investor session. Wait after each read, never overlap or reconnect."""
    if interval is not None and (type(interval) is not int or interval <= 0):
        raise ValueError("Expected a positive interval")
    if cycles is not None and (interval is None or type(cycles) is not int or cycles < 1):
        raise ValueError("Bounded observation requires an interval and a positive count")
    if resume and interval is None:
        raise ValueError("Recovery requires periodic observation")
    folder.mkdir(parents=True, exist_ok=True)
    tag = source_ref(folder, login)
    last = None
    status = folder/"history-v2.status.json"
    target = folder/"history-v2.json"
    if target.exists():
        from tickmill_dashboard import imported_snapshot
        from tickmill_store import identity
        prior = json.loads(target.read_text(encoding="utf-8-sig"))
        if prior.get("source_ref") != tag:
            raise SystemExit("Different or unbound export in this directory")
        model = imported_snapshot(prior, orders=True)
        archive_export(target, model)
        last = identity(model)
        del prior, model

    def report(state):
        write_json(status, dict(state=state, snapshot=last, interval=interval,
                                checked=datetime.now(timezone.utc).isoformat(timespec="seconds")))
    verified_session = False
    interrupted = False
    try:
        while True:
            try:
                data = capture(mt, root, login)
                last, written = save_snapshot(data, folder, tag, periodic=interval is not None)
                print("Verified export." if written else "No changes.", flush=True)
                if interval is None:
                    status.unlink(missing_ok=True)
                    return last
                verified_session = True
                report("resumed" if interrupted else "updated" if written else "unchanged")
                interrupted = False
            except InvestorOffline:
                if not resume or not verified_session or cycles == 1:
                    raise
                if not interrupted:
                    print("Demo disconnected. Waiting for the same terminal.", flush=True)
                interrupted = True
                report("disconnected")
            except UnstableCapture:
                if interval is None:
                    raise
                print("Inconsistent reading. Previous file retained.", flush=True)
                report("unstable")
                if cycles == 1:
                    raise
            if cycles is not None:
                cycles -= 1
                if not cycles:
                    return last
            time.sleep(interval)
    finally:
        if interval is not None and last:
            report("stopped")


def capture_pair(mt, root, login, folder):
    """Two distinct observations in one bounded session, even on a quiet market."""
    from tickmill_store import connect, display, read
    first = observe(mt, root, login, folder)
    time.sleep(10)
    second = observe(mt, root, login, folder)
    with closing(connect(folder/"history-v2.sqlite")) as db:
        before, after = read(db, first), read(db, second)
        _, changes = display(db, after)
        if (first == second or not changes or changes["pending"]
                or changes["previous"] != before["captured"]
                or before.get("sourceRef") != after.get("sourceRef")):
            raise SystemExit("No comparable pair. Review saved snapshots.")
        delta = after["equity"] - before["equity"]
        if changes["account"]["equity"] != delta:
            raise SystemExit("Equity comparison failed")
    print("Verified pair. Equity changed." if delta else "Verified pair. Equity unchanged.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Dedicated investor demo H only")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--interval", type=int, help="Repeat after this many seconds, until Ctrl+C")
    mode.add_argument("--pair", action="store_true", help="Read twice, 10 seconds apart, then verify the dashboard")
    mode.add_argument("--save-investor", action="store_true", help="Save the demo H investor password locally in plaintext and exit")
    parser.add_argument("--saved-investor", action="store_true", help="Use the credential saved for this exact demo H")
    parser.add_argument("--cycles", type=int, help="Stop after N periodic attempts, then verify the dashboard")
    parser.add_argument("--resume", action="store_true", help="Wait for the same verified investor session after a broker disconnect")
    parser.add_argument("--viewer", action="store_true", help="Open a separate local v2 viewer after confirming the investor session")
    args = parser.parse_args()
    if args.interval is not None and args.interval <= 0:
        parser.error("Expected a positive number of seconds")
    if args.cycles is not None and (not args.interval or args.cycles < 1):
        parser.error("--cycles requires --interval and a positive count")
    if (args.resume or args.viewer) and not args.interval:
        parser.error("--resume and --viewer require --interval")
    if args.viewer and args.cycles is not None:
        parser.error("--viewer requires continuous observation without --cycles")
    if args.viewer and os.name != "nt":
        parser.error("Interactive viewer launch requires Windows")
    if args.saved_investor and args.save_investor:
        parser.error("Choose save or use, not both")
    if not args.saved_investor and not sys.stdin.isatty():
        raise SystemExit("Expected dedicated H folder and a secure terminal")
    root = args.folder.resolve(strict=True)
    if root.name != "H" or not root.parent.name.startswith("TradeScopeLab_") or not (root/"terminal64.exe").is_file():
        raise SystemExit("Dedicated portable H only")
    cfg = (root/"config/common.ini").read_text(encoding="utf-16")
    experts = cfg.split("[Experts]\n")[-1].split("\n[")[0].splitlines()
    if not {"Enabled=0", "AllowLiveTrading=0", "AllowDllImport=0"}.issubset(experts):
        raise SystemExit("Unsafe expert configuration")
    if re.findall(r"(?m)^Server=(.*)$", cfg) != [SERVER]:
        raise SystemExit("Unexpected server")
    for chart in (root/"MQL5/Profiles/Charts").rglob("*.chr"):
        if "<expert>" in chart.read_text(encoding="utf-16").lower():
            raise SystemExit("Expert attached in H")
    logins = re.findall(r"(?m)^Login=(.*)$", cfg)
    if len(logins) != 1 or not re.fullmatch(r"[1-9][0-9]*", logins[0]):
        raise SystemExit("Ambiguous demo H login")
    login = int(logins[0])
    if not (root/"bases"/SERVER/"trades"/str(login)).is_dir():
        raise SystemExit("Wrong cache")
    with collector_lock(PRIVATE):
        if args.saved_investor or args.save_investor:
            if re.findall(r"(?m)^KeepPrivate=(.*)$", cfg) != ["0"]:
                raise SystemExit("Disable terminal password retention in demo H")
        if args.save_investor:
            from tickmill_secret import save_investor
            save_investor(PRIVATE, root, login, SERVER, getpass("Save demo H investor password in local plaintext (input hidden): "))
            print("Local investor credential saved. No terminal started.")
            return
        run_investor(root, login, args.interval, saved=args.saved_investor, cycles=args.cycles,
                     pair=args.pair, resume=args.resume, viewer=args.viewer)
        if args.pair or args.cycles is not None:
            from tickmill_dashboard import build, check, check_coverage
            check_coverage(orders=True)
            _, _, pending = build(orders=True)
            check(orders=True)
            if pending:
                raise SystemExit("Review required. Previous dashboard retained.")


def open_viewer():
    """Independent local viewer. It can outlive the collector and show its final status."""
    script = Path(__file__).resolve().with_name("tickmill_session.py")
    subprocess.Popen([sys.executable, str(script), "--orders"], creationflags=subprocess.CREATE_NEW_CONSOLE)


def run_investor(root, login, interval, *, pair=False, saved=False, cycles=None, resume=False, viewer=False):
    import MetaTrader5 as mt
    if saved:
        from tickmill_secret import load_investor
        password = load_investor(PRIVATE, root, login, SERVER)
    else:
        password = getpass("Investor password for demo H (hidden): ")
    if not password:
        raise SystemExit("Missing investor credential")
    try:
        if not mt.initialize(str(root/"terminal64.exe"), server=SERVER, login=login, password=password,
                             portable=True, timeout=45000):
            raise SystemExit(f"Initialization failed: {mt.last_error()[0]}")
        del password
        if viewer:
            checked(mt, root, login)
            open_viewer()
        if pair:
            capture_pair(mt, root, login, PRIVATE)
        else:
            observe(mt, root, login, PRIVATE, interval, cycles=cycles, resume=resume)
    except KeyboardInterrupt:
        if not viewer:
            raise SystemExit("Capture stopped.") from None
        print("Collection stopped.")
    finally:
        mt.shutdown()


if __name__ == "__main__":
    main()
