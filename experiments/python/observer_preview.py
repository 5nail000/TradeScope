"""Generate a private offline view from sanitized paired aggregates only."""
import argparse
import json
from pathlib import Path
from event_lag import inspect,paired
from observer_replay import replay


ROOT=Path(__file__).resolve().parents[1]


def render(paths):
    if len(set(p.resolve() for p in paths))!=len(paths):
        raise ValueError("Repeated trial")
    trials=[inspect(p) for p in paths]
    if len({r["build"] for r in trials})!=1:
        raise ValueError("Mixed builds")
    data=paired(trials)
    if len(data)!=9:
        raise ValueError("Missing paired controls")
    simulations=[replay(),replay(split=True,buffer=1024),replay(split=True)]
    payload=dict(build=trials[0]["build"],stages=data,model=simulations)
    raw=json.dumps(payload,separators=(",",":"),allow_nan=False)
    return (ROOT/"web"/"observer.html").read_text(encoding="utf-8").replace("/*DATA*/",raw)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("trials",nargs="+",type=Path)
    target=ROOT.parent/"private"/"TradeScope-Observer.html"
    target.write_bytes(render(cli.parse_args().trials).encode())
    print(target.name,target.stat().st_size)
