"""Private, offline LOAD-03 preview. Exports only relative process metrics and counts."""
import argparse
import json
from pathlib import Path
from statistics import mean

from scale_report import MIB, cpu, report, samples, timing


def chart_data(active):
    meta=timing(active)
    rows=samples(active)
    origin=meta["warm"]-15000
    stop=meta["bare"]+60000
    series=[]
    # End at the first process sample after each full second, not a calendar timestamp.
    selected=[r for r in rows if origin<=r[0]<=stop]
    group=[selected[0]]
    for r in selected[1:]:
        group.append(r)
        if r[0]>=origin+1000*(len(series)+1):
            series.append([round(cpu(group[0],r),4),round(mean(x[3] for x in group)/MIB,2),
                           round(mean(x[4] for x in group)/MIB,2)])
            group=[r]
    return dict(series=series, warm_at=15, replay=round((meta["epoch"]-origin)/1000,2),
                removed=round((meta["removed"]-origin)/1000,2))


def render(before,active):
    data=report(before,active)
    data.update(chart_data(active))
    template=Path(__file__).resolve().parents[1]/"web"/"scale.html"
    raw=json.dumps(data,allow_nan=False,separators=(",",":")).replace("<","\\u003c")
    return template.read_text(encoding="utf-8").replace("/*DATA*/",raw)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("before",type=Path)
    cli.add_argument("active",type=Path)
    args=cli.parse_args()
    output=Path(__file__).resolve().parents[2]/"private"/"TradeScope-Load.html"
    output.write_bytes(render(args.before,args.active).encode("utf-8"))
    print(output.name)
