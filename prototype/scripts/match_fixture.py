"""MATCH-01 excerpt. Generate only synthetic, scoped comparison data."""
from decimal import Decimal as D
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"experiments"/"python"))
from deployment_lab import Trade
from match_window import freeze_matches


def trade(uid,ms,cash):
    return Trade(uid,"X","BUY",ms,ms+1,D(1),D(100),D(101),D(0),D(0),D(cash))


def example(end):
    left=[trade("R1",10,8),trade("R2",19,12)]
    right=[trade("T1",0,10),trade("T2",18,11)]
    left=[r for r in left if r.entered<end]
    result=freeze_matches(left,right,10,actual=((-20,end),(-20,end)),
                           requested=(-20,50),segments=((-20,50,"V1"),))
    def rows(items):
        return [dict(id=d.uid,entry=d.entered,cents=int(d.net*100)) for d in items]
    return dict(end=end,real=rows(left),tester=rows(right),cut=result["cut"],
                edges=result["components"][0]["issues"],pairs=[
                    dict(a=r["real"],b=r["test"],ms=r["difference"]["entered"],
                         cash=int(r["difference"]["net"]*100)) for r in result["pairs"]])


if __name__=="__main__":
    data=[example(19),example(50)]
    text=json.dumps(data,sort_keys=True,separators=(",",":"))+"\n"
    target=ROOT/"prototype"/"src"/"generator"/"match.json"
    if "--check" in sys.argv:
        if target.read_text(encoding="utf-8")!=text:
            raise SystemExit("Stale pairs")
    else:
        target.write_bytes(text.encode("utf-8"))
