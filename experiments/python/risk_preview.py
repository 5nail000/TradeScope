"""Build the standalone, synthetic basket replay for Dialog 010."""
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from basket_cases import frames, run
from cold_inventory import calculate, inventory, POLICY
from grid_flow import AMENDED, LEDGER, scenario
from outage_cases import demo as outage_demo, missing_quotes, OUTAGE
from restart_cases import revised, verify
from risk_window import window
from warm_restart import scenario as warm_scenario
from itertools import combinations
from dataclasses import replace

ROOT = Path(__file__).resolve().parents[1]


def numeric(value):
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError("Unsupported data")


def payload():
    out = {}
    flow = scenario()
    outage = outage_demo()
    for key in ("base","missing","independent","amended","outage","backfill"):
        rows = frames()
        if key == "missing":
            rows[3] = replace(rows[3],gaps=("Y",))
        if key == "independent":
            rows = [replace(f, fills=tuple(x for x in f.fills if x.actor!="Trend")) for f in rows]
        if key == "amended":
            rows = revised(rows)
        if key == "outage":
            rows = missing_quotes(rows)
        data = run(rows)
        if key=="base":
            data["startup"] = warm_scenario()
        with TemporaryDirectory() as folder:
            data["restarts"] = verify(rows, Path(folder))
        if key in ("base","amended"):
            proof = flow["resumed" if key=="base" else "amended"]
            if (proof["total"] != data["timeline"][-1]["total"]
                    or proof["drawdown"] != data["portfolio"]["drawdown"]):
                raise ValueError("History and basket replay disagree")
            data["proof"] = {k: proof[k] for k in ("observations","deals","restored","applied","total")}
        if key in ("outage","backfill"):
            proof = outage["recovered" if key=="outage" else "prices"]
            if (proof["total"]!=data["timeline"][-1]["total"]
                    or proof["drawdown"]!=data["portfolio"]["drawdown"]):
                raise ValueError("Outage and basket replay disagree")
            data["outage"] = dict(start=OUTAGE[0],stop=OUTAGE[1],live=proof["observations"],
                                  deals=proof["deals"],history=proof["history_only"])
        data["periods"] = {}
        for a,b in combinations(data["timeline"],2):
            span = window(data["timeline"],a["ms"],b["ms"])
            end, risk = span["changes"][-1], span["portfolio"]
            data["periods"][f'{a["ms"]}-{b["ms"]}'] = dict(
                booked=end["booked"], floating=end["floating_change"], total=end["total"],
                dd=risk["drawdown"], peak=risk["peak_ms"], trough=risk["trough_ms"],
                parts=risk["contributions"])
            if key!="independent":
                first = next(f for f in rows if f.ms==a["ms"])
                opening = {k:v for k,v in first.quotes.items() if k not in first.gaps}
                tail = [f for f in rows if a["ms"]<f.ms<=b["ms"]]
                cold = calculate(POLICY,inventory(a["ms"]),opening,tail,inventory(b["ms"]),
                                 complete=True,ledger=AMENDED if key=="amended" else LEDGER)
                if (any(cold[k]!=end[k] for k in ("booked","floating_change","total"))
                        or any(cold[k]!=risk[k] for k in ("drawdown","peak_ms","trough_ms","contributions"))):
                    raise ValueError("Inventory and full history disagree")
                data["periods"][f'{a["ms"]}-{b["ms"]}']["inventory"] = cold["positions"]
        data["events"] = [[dict(id=f.ticket,position=f.position,actor=f.actor,side=f.side,
                                lots=f.lots,price=f.price,entry=f.entry,profit=f.profit,charges=f.charges)
                           for f in r.fills]
                          for r in rows]
        out[key] = data
    return out


def render():
    raw = json.dumps(payload(),default=numeric,separators=(",",":"),allow_nan=False).replace("<","\\u003c")
    return (ROOT/"web"/"risk.html").read_text(encoding="utf-8").replace("/*DATA*/",raw)


if __name__=="__main__":
    target = ROOT/"preview"/"TradeScope-Risk.html"
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(render().encode())
    print(target.name,target.stat().st_size)
