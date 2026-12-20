"""Read only a dedicated H investor terminal. Outputs aggregates, no identifiers."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from getpass import getpass
import json
from pathlib import Path
import sys
import time

from demo import confirm
from historical_money import reconcile


def collect(mt, root, login):
    def checked():
        terminal, account = confirm(mt, root, "Tickmill-Demo", login)
        if account.trade_allowed:
            raise SystemExit("Investor access required")
        if terminal.trade_allowed:
            raise SystemExit("Automated trading enabled in H")
        if account.currency != "USD" or account.currency_digits != 2:
            raise SystemExit("Expected USD with two decimal places")
        return terminal, account

    start = datetime(2023, 1, 1, tzinfo=timezone.utc)
    end = datetime.now(timezone.utc) + timedelta(days=1)
    previous = None
    last_status = None
    attempts = 45
    for attempt in range(attempts):
        terminal, before = checked()
        deals = mt.history_deals_get(start, end)
        error = mt.last_error()[0] if deals is None else None
        orders = mt.history_orders_get(start, end)
        _, after = checked()
        status = (len(deals or ()), len(orders or ()), error, before.balance == after.balance)
        if status != last_status:
            print("Deals, orders, error, stable balance:", status, flush=True)
            last_status = status
        if deals and orders and before.balance == after.balance:
            known_orders = {o.ticket for o in orders}
            if any(d.order not in known_orders for d in deals if d.type in (mt.DEAL_TYPE_BUY, mt.DEAL_TYPE_SELL)):
                previous = None
                time.sleep(2)
                continue
            result = reconcile(deals, D(str(after.balance)),
                               trade_types=(mt.DEAL_TYPE_BUY, mt.DEAL_TYPE_SELL),
                               credit_type=mt.DEAL_TYPE_CREDIT)
            if result == previous and result["nonzero_and_types"].get("trades"):
                if result["difference"] == 0:
                    return dict(build=terminal.build, currency=after.currency, **result)
                if attempt == attempts - 1:
                    raise SystemExit("Stable history differs from account balance at USD cent precision")
            previous = result
        else:
            previous = None
        time.sleep(2)
    raise SystemExit("History did not stabilize")


def main():
    if len(sys.argv) != 2 or not sys.stdin.isatty():
        raise SystemExit("Expected portable H directory and interactive input")
    root = Path(sys.argv[1]).resolve(strict=True)
    exe = root / "terminal64.exe"
    if root.name != "H" or not exe.is_file():
        raise SystemExit("Expected portable H")
    import MetaTrader5 as mt

    login = int(getpass("Investor demo login (hidden): "))
    password = getpass("Investor demo password (hidden): ")
    try:
        if not mt.initialize(str(exe), server="Tickmill-Demo", login=login, password=password,
                             portable=True, timeout=30000):
            raise SystemExit(f"Initialization failed: {mt.last_error()[0]}")
        del password
        report = collect(mt, root, login)
        target = Path(__file__).resolve().parents[2] / "private" / "demo-money.json"
        target.parent.mkdir(exist_ok=True)
        target.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        print(json.dumps({k: report[k] for k in ("build", "records", "nonzero_and_types", "difference")},
                         default=str))
    finally:
        mt.shutdown()


if __name__ == "__main__":
    main()
