"""Private bilingual C/D comparison using only verified relative event times."""
import argparse
import json
from pathlib import Path
from queue_report import analyze


def render(result):
    template=Path(__file__).resolve().parents[1]/"web"/"queue.html"
    raw=json.dumps(result,separators=(",",":"),allow_nan=False).replace("<","\\u003c")
    return template.read_text(encoding="utf-8").replace("/*DATA*/",raw)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("control",type=Path)
    cli.add_argument("runs",nargs="+",type=Path)
    args=cli.parse_args()
    output=Path(__file__).resolve().parents[2]/"private"/"TradeScope-Queue.html"
    output.write_bytes(render(analyze(args.control,args.runs)).encode("utf-8"))
    print(output.name)
