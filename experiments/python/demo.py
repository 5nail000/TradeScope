"""Attach to a dedicated local portable demo terminal. Credentials only via TTY."""
import argparse
from datetime import datetime, timezone, timedelta
from getpass import getpass
import json
from pathlib import Path
import sys
import time

from evidence import latency_report, journal_counts


class InvestorOffline(SystemExit):
    """The same read-only demo is still identifiable but the broker link is down."""


def confirm(mt, root, server, login):
    t, a = mt.terminal_info(), mt.account_info()
    if not (t and a and Path(t.data_path).samefile(root)
            and Path(t.path).samefile(root) and a.login == login and a.server == server
            and a.trade_mode == mt.ACCOUNT_TRADE_MODE_DEMO
            and a.margin_mode == mt.ACCOUNT_MARGIN_MODE_RETAIL_HEDGING):
        raise SystemExit("Stopped: wrong instance, server, account, mode or connectivity")
    if not t.connected:
        if (not t.trade_allowed and not a.trade_allowed and server == "Tickmill-Demo"
                and a.currency == "USD" and a.currency_digits == 2):
            raise InvestorOffline("Stopped: demo connectivity lost")
        raise SystemExit("Stopped: unexpected permissions or connectivity")
    return t, a


def history(mt, logs):
    a = mt.account_info()
    start = datetime(2023, 1, 1, tzinfo=timezone.utc)
    end = datetime.now(timezone.utc) + timedelta(days=1)
    deals = mt.history_deals_get(start, end)
    orders = mt.history_orders_get(start, end)
    if deals is None or orders is None:
        raise SystemExit("History unavailable")
    summary = latency_report(orders, deals, mt)
    if deals:
        summary["raw_date_range"] = [datetime.fromtimestamp(z, timezone.utc).date().isoformat()
                                     for z in (min(x.time for x in deals), max(x.time for x in deals))]
    if logs:
        summary["journal"] = journal_counts(logs, a.server, a.login, deals, orders)
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("role", choices=["H", "A", "B"])
    parser.add_argument("--logs", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    if root.name != args.role or not (root / "terminal64.exe").is_file() or not sys.stdin.isatty():
        raise SystemExit("Need dedicated portable folder named H/A/B and a secure terminal")
    import MetaTrader5 as mt

    server = "Tickmill-Demo" if args.role == "H" else "MetaQuotes-Demo"
    try:
        login = int(getpass("Demo login (hidden): "))
    except ValueError:
        raise SystemExit("Invalid input") from None
    password = getpass("Demo password (hidden): ")
    try:
        ok = mt.initialize(str(root / "terminal64.exe"), login=login, server=server,
                           password=password, timeout=45000, portable=True)
        del password
        if not ok:
            raise SystemExit(f"Initialization failed: {mt.last_error()[0]}")
        t, a = confirm(mt, root, server, login)
        if bool(a.trade_allowed) != (args.role == "A"):
            raise SystemExit("Unexpected trade permissions")
        result = dict(role=args.role, build=t.build, connected=t.connected,
                      demo=True, hedging=True, investor=not a.trade_allowed, algo=t.trade_allowed)
        print(json.dumps(result), flush=True)
        if args.role == "H":
            # Wait for the complete history snapshot after first sign-in.
            previous = None
            for _ in range(30):
                confirm(mt, root, server, login)
                current = history(mt, args.logs)
                if (current == previous and current["deal_records"] and current["orders"]
                        and not current["unmatched_order_ids"]):
                    break
                previous = current
                time.sleep(2)
            else:
                raise SystemExit("Incomplete or unstable history")
            result["history"] = current
        confirm(mt, root, server, login)
        report = json.dumps(result, indent=2)
        print(report)
        if args.output:
            args.output.write_text(report + "\n", encoding="utf-8")
    finally:
        mt.shutdown()


if __name__ == "__main__":
    main()
