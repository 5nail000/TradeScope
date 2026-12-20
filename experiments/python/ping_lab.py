"""LAT-02. Local ping reads are not independently timestamped network probes."""
import argparse
from dataclasses import dataclass
import json
from math import ceil
from pathlib import Path
from statistics import median

from compare import rows, series, timings, visibility
from latency_lab import Boundary, execution


@dataclass(frozen=True)
class Stream:
    account: str
    agent: str
    session: str


@dataclass(frozen=True)
class Reading:
    stream: Stream
    seq: int
    read_us: int
    end_us: int
    connected: bool
    value_us: int
    error: int = 0


def summarize(readings, stream, now_us, *, cadence_us, max_read_age_us):
    """As of a local monotonic instant. Filter scope before ordering the readings."""
    if type(now_us) is not int or now_us<0 or cadence_us<=0 or max_read_age_us<0:
        raise ValueError("Invalid clock or sampling settings")
    by_seq={}
    repeats=0
    for row in readings:
        if row.stream!=stream or row.end_us>now_us:
            continue
        if (not all(type(v) is int for v in (row.seq,row.read_us,row.end_us,row.value_us,row.error))
                or type(row.connected) is not bool or not 0<=row.read_us<=row.end_us or row.seq<1):
            raise ValueError("Invalid reading")
        if row.seq in by_seq:
            if row!=by_seq[row.seq]:
                raise ValueError("Conflicting reading")
            repeats+=1
        by_seq[row.seq]=row
    ordered=[by_seq[n] for n in sorted(by_seq)]
    gaps=[]
    for a,b in zip(ordered,ordered[1:]):
        if b.read_us<a.end_us:
            raise ValueError("Local time regression")
        distance=b.read_us-a.read_us
        if b.seq!=a.seq+1 or distance>2*cadence_us:
            gaps.append(dict(after=a.seq,before=b.seq,interval_us=distance,missing=b.seq-a.seq-1))
    valid=[r for r in ordered if r.connected and not r.error and r.value_us>=0]
    values=sorted(r.value_us for r in valid)
    last=ordered[-1] if ordered else None
    age=now_us-last.end_us if last else None
    state=("no_read" if not last else "disconnected" if not last.connected else
           "read_error" if last.error or last.value_us<0 else
           "stale_read" if age>max_read_age_us else "recent_read")
    return dict(reads=len(ordered),valid=len(values),replays=repeats,excluded=len(ordered)-len(values),
                distinct_values=len(set(values)),gaps=gaps,state=state,read_age_us=age,
                last_raw_us=last.value_us if last else None,
                last_read_ms=last.value_us/1000 if state=="recent_read" else None,
                p50_read_ms=median(values)/1000 if values else None,
                p95_read_ms=values[ceil(.95*len(values))-1]/1000 if values else None,
                probe_count=None,probe_time_us=None,probe_age_us=None,probe_p95_ms=None)


def capture(path):
    data=rows(path)
    if (len(data)!=103 or len(data[0])!=5 or data[0][0]!="start" or data[0][1]!=path.stem
            or data[0][3:]!=["250","100"] or data[-1][:2]!=["stop","100"]
            or data[51][0]!="pause"):
        raise ValueError("Incomplete LAT-02 trial")
    stream=Stream("demo","B",path.stem)
    reads=[]
    for i,r in enumerate(data[1:51]+data[52:-1],1):
        if len(r)!=7 or r[:2]!=["read",str(i)] or r[4] not in ("true","false"):
            raise ValueError("Unexpected sequence")
        reads.append(Reading(stream,i,int(r[2]),int(r[3]),r[4]=="true",int(r[5]),int(r[6])))
    a,b=map(int,data[51][1:])
    if a!=reads[49].end_us or b-a!=2_500_000 or reads[50].read_us<b:
        raise ValueError("Missing controlled pause")
    stats=summarize(reads,stream,reads[-1].end_us,cadence_us=250000,max_read_age_us=500000)
    return dict(stats,build=int(data[0][2]),duration_us=reads[-1].read_us-reads[0].read_us,
                pause_interval_us=reads[50].read_us-reads[49].read_us,
                max_read_cost_us=max(r.end_us-r.read_us for r in reads))


def original_series(source,observer_a,observer_b):
    """Revalidate MQ-01 before comparing aggregates. Never attach a ping to an order."""
    control=list(series(source))
    observers={}
    for name,path,expected in (("A",observer_a,72),("B",observer_b,0)):
        v=visibility(control,path)
        if v["matched_requests"]!=expected or v["matched_fills"]!=24 or not v["same_fill_set"]:
            raise ValueError("Observer mismatch")
        health=[r for r in rows(path) if r[0]=="health"]
        values=[int(r[5]) for r in health if r[4]=="1"]
        observers[name]=dict(health=len(health),connected=len(values),raw_us=sorted(set(values)),
                             requests=expected,fills=24)
    summary=timings(control,{})
    # Only the market opens/closes in MQ-01 provide the order/fill links used here.
    # The source records integer microseconds. Summarize the observed differences
    # without claiming any particular clock accuracy or a broker-side timestamp.
    market={}
    for mode in ("sync","async"):
        samples=[]
        for c,r,_ in control:
            if c[3]!="1" or (c[4]=="true")!=(mode=="async"):
                continue
            def stamp(raw):
                return Boundary("demo",r[5],"A","MQ-01",int(raw),c[8])
            samples.append(execution(None,None,order_key=("demo",r[5]),sender="A",mode=mode,
                                     request=r[2],before=stamp(c[5]),returned=stamp(c[6]),reply=stamp(r[3])))
        if len(samples)!=12 or any(s["history"]["ms"] is not None for s in samples):
            raise ValueError("Unexpected market subset")
        market[mode]=dict(n=len(samples),max_call_ms=max(s["call"]["observed_ms"] for s in samples),
                          max_reply_ms=max(s["response"]["observed_ms"] for s in samples))
    return dict(observers=observers,timing={mode:summary[mode] for mode in ("sync","async")},market=market)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("trials",nargs=2,type=Path)
    cli.add_argument("--mq",nargs=3,type=Path,metavar=("SOURCE","A","B"))
    args=cli.parse_args()
    if args.trials[0].stem==args.trials[1].stem:
        cli.error("Two different sessions required")
    report=dict(trials=[capture(p) for p in args.trials])
    if args.mq:
        report["original"]=original_series(*args.mq)
    print(json.dumps(report,indent=2))
