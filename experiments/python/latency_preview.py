"""LAT-02. Exact synthetic clocks only. No private captures in the HTML."""
import json
from pathlib import Path

from latency_lab import hidden_cases
from ping_lab import Reading, Stream, summarize

ROOT=Path(__file__).resolve().parents[1]


def examples():
    # Keep only displayed numbers and threshold decisions. No bridge between the clocks.
    data=[]
    for row in hidden_cases(range(0,1501,5)):
        shown=row["control"]["response"]
        data.append([row["passive"]["history"]["ms"],row["passive"]["response"]["ms"],
                     shown["ms"],shown["at_least_500"],shown["at_least_1000"]])
    stream=Stream("LAB","A","S1")
    readings=[Reading(stream,i+1,i*250000,i*250000+5,True,3200) for i in range(100)]
    def snap(source,now):
        return summarize(readings,source,now,cadence_us=250000,max_read_age_us=500000)
    end=readings[-1].end_us
    return dict(cases=data,reads=[snap(stream,end),snap(stream,end+2500000),
                                 snap(Stream("LAB","A","S2"),end+2500000)])


def render():
    raw=json.dumps(examples(),separators=(",",":"),allow_nan=False)
    return (ROOT/"web"/"latency.html").read_text(encoding="utf-8").replace("/*DATA*/",raw)


if __name__=="__main__":
    path=ROOT/"preview"/"TradeScope-Latency.html"
    path.write_bytes(render().encode())
    print(path.name,path.stat().st_size)
