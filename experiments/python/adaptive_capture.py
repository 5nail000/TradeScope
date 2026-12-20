"""ADAPT-01. Read only the quotes of the already running isolated B via run-adaptive.ps1."""
from datetime import datetime, timezone
from pathlib import Path
import re
import sys
import time

import MetaTrader5 as mt
import numpy as np
from demo import confirm


def main():
    root = Path(sys.argv[1]).resolve(strict=True)
    if root.name != "B" or not root.parent.name.startswith("TradeScopeLab_load_"):
        raise SystemExit("Dedicated B only")
    cfg = (root/"config/common.ini").read_text(encoding="utf-16")
    login = int(re.search(r"(?m)^Login=(\d+)$", cfg)[1])
    out = Path(__file__).resolve().parents[2]/"private"/"adaptive"
    out.mkdir(exist_ok=True)
    start = datetime(2026, 12, 14, tzinfo=timezone.utc)
    end = datetime(2026, 12, 18, 23, 59, 59, tzinfo=timezone.utc)

    def verify():
        terminal, account = confirm(mt, root, "MetaQuotes-Demo", login)
        if terminal.trade_allowed or account.trade_allowed:
            raise SystemExit("Require investor access and disabled automated trading")
        return tuple(s.name for s in mt.symbols_get() if s.select)

    try:
        if not mt.initialize(str(root/"terminal64.exe"), portable=True, timeout=30000):
            raise SystemExit("B connection failed")
        for _ in range(20):
            info = mt.terminal_info()
            if info and info.connected and mt.account_info():
                break
            time.sleep(0.5)
        watch = verify()
        print("Investor B, trading off, build", mt.terminal_info().build, flush=True)
        for symbol in ("EURUSD", "GBPUSD", "USDJPY"):
            if symbol not in watch:
                continue
            info = mt.symbol_info(symbol)
            if info.chart_mode != mt.SYMBOL_CHART_MODE_BID:
                continue
            frames = [(1, mt.TIMEFRAME_M1), (5, mt.TIMEFRAME_M5),
                      (15, mt.TIMEFRAME_M15), (60, mt.TIMEFRAME_H1)]
            data = {}
            for attempt in range(3):
                ticks = mt.copy_ticks_range(symbol, start, end, mt.COPY_TICKS_ALL)
                rates = {f"m{n}": mt.copy_rates_range(symbol, tf, start, end) for n, tf in frames}
                if ticks is not None and len(ticks) and all(a is not None and len(a) for a in rates.values()):
                    if data and all(np.array_equal(a, data[k]) for k, a in dict(ticks=ticks, **rates).items()):
                        break
                    data = dict(ticks=ticks, **rates)
                time.sleep(0.5)
            else:
                print(symbol, "unstable or unavailable")
                continue
            if verify() != watch:
                raise SystemExit("Market Watch changed")
            with (out/(symbol+".npz")).open("xb") as file:
                np.savez(file, point=info.point, build=mt.terminal_info().build, **data)
            print(symbol, len(ticks), len(rates["m1"]), "two matching reads", flush=True)
    finally:
        mt.shutdown()


if __name__ == "__main__":
    main()
