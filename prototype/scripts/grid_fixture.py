"""Generate the standalone benchmark from the existing GRID-01 Decimal oracle."""
from dataclasses import replace
from decimal import Decimal
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"experiments"/"python"))
from basket_cases import frames, run
from restart_cases import revised


def cents(x):
    if x is None:
        return None
    if int(x*100) != x*100:
        raise ValueError("Lossy rounding")
    return int(x*100)


def benchmark(mode):
    source = frames()
    if mode=="gap":
        source[3] = replace(source[3],gaps=("Y",))
    if mode=="fee":
        source = revised(source)
    result = run(source)
    grid = {c["side"]:c for c in result["cycles"] if c["owner"]=="Grid"}
    def leg(key,ms):
        row = [x for x in grid[key]["path"] if x["ms"]<=ms][-1]
        return dict(total=cents(row["total"]),lots=cents(row["lots"]),depth=row["depth"],
                    realized=cents(row["booked"]),floating=cents(row["floating"]))
    timeline = []
    for frame,row in zip(source,result["timeline"],strict=True):
        assert frame.ms==row["ms"]
        timeline.append(dict(ms=frame.ms,buy=leg("BUY",frame.ms),sell=leg("SELL",frame.ms),
            gross=cents(row["gross"].get("X",Decimal(0))),net=cents(row["net"].get("X",Decimal(0))),
            grid=cents(row["owners"]["Grid"]["total"]),trend=cents(row["owners"]["Trend"]["total"]),
            total=cents(row["total"]),steps=[cents(step["total"]) for step in row.get("steps",())],
            fills=[dict(id=f.ticket,position=f.position,actor=f.actor,
               magic=f.magic,side=f.side,entry=f.entry,price=cents(f.price),lots=cents(f.lots),
               cash=cents(f.profit+f.charges)) for f in frame.fills]))
    p = result["portfolio"]
    return dict(rows=timeline,peak=p["peak_ms"],trough=p["trough_ms"],dd=cents(p["drawdown"]),
        contributions={k:cents(v) for k,v in (p["contributions"] or {}).items()},
        separate={k:cents(v["equity_dd"]) for k,v in p["experts"].items()},
        exitSpan=grid["BUY"]["exit_span_ms"],gridLoss=cents(grid["BUY"]["metrics"]["loss_usd"]))


if __name__=="__main__":
    data = {mode:benchmark(mode) for mode in ("base","gap","fee")}
    body = json.dumps(data,ensure_ascii=True,separators=(",",":"),sort_keys=True)+"\n"
    target = ROOT/"prototype"/"src"/"generator"/"grid.json"
    if "--check" in sys.argv:
        if target.read_text(encoding="utf-8")!=body:
            raise SystemExit("Stale grid fixture")
    else:
        target.write_bytes(body.encode("utf-8"))
    print({k:v["dd"] for k,v in data.items()})
