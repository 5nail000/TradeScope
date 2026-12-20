"""Private WARM-05 comparison. Derived values only, no tick rows or account details."""
import argparse
import json
from pathlib import Path
from stage_report import analyze


def render(result):
    template=Path(__file__).resolve().parents[1]/"web"/"stages.html"
    raw=json.dumps(result,separators=(",",":"),allow_nan=False).replace("<","\\u003c")
    return template.read_text(encoding="utf-8").replace("/*DATA*/",raw)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("control",type=Path)
    cli.add_argument("runs",nargs="+",type=Path)
    args=cli.parse_args()
    output=Path(__file__).resolve().parents[2]/"private"/"TradeScope-Warmup.html"
    output.write_bytes(render(analyze(args.control,args.runs)).encode("utf-8"))
    print(output.name)
