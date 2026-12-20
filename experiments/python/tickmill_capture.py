"""Private, read-only snapshot of a dedicated Tickmill demo H. No production terminals."""
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from getpass import getpass
import json
from pathlib import Path
import re
import sys
import time

from demo import confirm
from historical_money import reconcile
from order_timing import ORDER_FIELDS, PROFILE

SERVER = "Tickmill-Demo"
PRIVATE = Path(__file__).resolve().parents[2]/"private"/"tickmill"
DEAL = "ticket order time_msc type entry magic position_id reason volume price commission swap profit fee symbol".split()
OPEN = "ticket identifier time_msc type magic reason volume price_open price_current swap profit symbol".split()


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
    raise SystemExit("Unstable, incomplete or unreconciled history")


def main():
    if len(sys.argv) != 2 or not sys.stdin.isatty():
        raise SystemExit("Expected dedicated H folder and a secure terminal")
    root = Path(sys.argv[1]).resolve(strict=True)
    if root.name != "H" or not root.parent.name.startswith("TradeScopeLab_") or not (root/"terminal64.exe").is_file():
        raise SystemExit("Dedicated portable H only")
    cfg = (root/"config/common.ini").read_text(encoding="utf-16")
    experts = cfg.split("[Experts]\n")[-1].split("\n[")[0].splitlines()
    if not {"Enabled=0", "AllowLiveTrading=0", "AllowDllImport=0"}.issubset(experts):
        raise SystemExit("Unsafe expert configuration")
    if "Server="+SERVER not in cfg.splitlines():
        raise SystemExit("Unexpected server")
    for chart in (root/"MQL5/Profiles/Charts").rglob("*.chr"):
        if "<expert>" in chart.read_text(encoding="utf-16").lower():
            raise SystemExit("Expert attached in H")
    login = int(re.search(r"(?m)^Login=(\d+)$", cfg)[1])
    if not (root/"bases"/SERVER/"trades"/str(login)).is_dir():
        raise SystemExit("Wrong cache")
    import MetaTrader5 as mt
    password = getpass("Investor password for demo H (hidden): ")
    if not password:
        raise SystemExit("Missing investor credential")
    try:
        if not mt.initialize(str(root/"terminal64.exe"), server=SERVER, login=login, password=password,
                             portable=True, timeout=45000):
            raise SystemExit(f"Initialization failed: {mt.last_error()[0]}")
        del password
        data = capture(mt, root, login)
    finally:
        mt.shutdown()
    PRIVATE.mkdir(exist_ok=True, parents=True)
    from tickmill_dashboard import project
    project(data)  # Fail before replacing a good snapshot.
    target = PRIVATE/"history-v2.json"
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",",":")), encoding="utf-8")
    tmp.replace(target)
    print("Reconciled", len(data["deals"]), "deals,", data["orders"], "orders,", len(data["positions"]), "open")


if __name__ == "__main__":
    main()
