"""WARM-03. Compare the scheduling models or verify an actual independent replay file."""
import argparse
from bisect import bisect_left, bisect_right
from collections import defaultdict
import csv
import json
from pathlib import Path

FIRST = 1797624670077
LAST = FIRST + 299999
MODES = (250,1000)


def load(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as src:
        return [r for r in csv.reader(src,delimiter="\t") if r]


def check(condition,message):
    if not condition:
        raise ValueError(message)


def header(rows):
    check(rows and rows[0][0]=="start" and rows[-1][0]=="stop","Incomplete file")
    check(sum(r[0]=="start" for r in rows)==sum(r[0]=="stop" for r in rows)==1,"Multiple sessions")
    h=rows[0]
    check(h[5:7]==["EURUSD","GBPUSD"] and list(map(int,h[7:9]))==[FIRST,LAST],"Wrong fixture")
    check(all(v in ("0","false") for v in h[2:5]),"Unexpected terminal mode")
    return rows[-1]


def fixture(rows):
    stop=header(rows)
    check(stop[-1]=="true" and int(stop[3])==0,"Incomplete control")
    streams=defaultdict(list)
    for r in rows:
        if r[0]=="tick":
            streams[int(r[1]),int(r[2])].append(tuple(r[3:]))
    for i in range(2):
        ref=streams[i,0]
        check(ref and all(FIRST<=int(row[0])<=LAST for row in ref),"Missing reference")
        check(all(int(a[0])<=int(b[0]) for a,b in zip(ref,ref[1:])),"Unordered reference")
        check(all(streams[i,m]==ref for m in MODES),"Control replay mismatch")
    return [streams[i,0] for i in range(2)]


def simulate(ref, independent, hold=1, seconds=15, timeout=100):
    """Logical time in milliseconds. One warm call per turn, no I/O latency."""
    times=[[int(t[0]) for t in s] for s in ref]
    attempts=[0,0]
    due=[0,0]
    ready=[None,None]
    began=[None,None]
    ends=[None,None]
    slow=[0,0]
    cursor={(i,m):FIRST-1 for i in range(2) for m in MODES}
    streams=defaultdict(list)
    turn=0
    for now in range(0,timeout*1000,250):
        shared=max(ready) if None not in ready else None
        for i in range(2):
            origin=ready[i] if independent else shared
            if origin is None or ends[i] is not None:
                continue
            if began[i] is None:
                began[i]=now
            end=min(LAST,FIRST+5*(now-origin))
            for m in MODES:
                if m==1000:
                    if now<slow[i] and end<LAST:
                        continue
                    slow[i]=now+1000
                prev=cursor[i,m]
                a=bisect_left(times[i],max(FIRST,prev))
                b=bisect_right(times[i],end)
                streams[i,m].extend(t for t in ref[i][a:b] if int(t[0])>prev)
                cursor[i,m]=end
            if end==LAST:
                ends[i]=now
        for offset in range(2):
            i=(turn+offset)%2
            if ready[i] is not None or now<due[i]:
                continue
            turn=1-i
            attempts[i]+=1
            if i==hold and now<seconds*1000:
                due[i]=now+1000*min(30,2**min(5,attempts[i]-1))
            else:
                ready[i]=now
            break
        if None not in ends:
            break
    return dict(ready_ms=ready,start_ms=began,end_ms=ends,attempts=attempts,
                exact=[all(streams[i,m]==ref[i] for m in MODES) if ends[i] is not None else None
                       for i in range(2)])


def compare(ref):
    cases={}
    for name,i,duration in (("normal",-1,0),("delay_second",1,15),
                             ("delay_first",0,15),("missing_second",1,100)):
        cases[name]={label:simulate(ref,mode,i,duration)
                     for label,mode in (("shared",False),("independent",True))}
    return dict(source="offline_model",ticks=list(map(len,ref)),cases=cases)


def verify(rows,ref):
    """Read WARM-03 TSV only. A timeout is partial evidence, never a successful pair."""
    stop=header(rows)
    check(rows[1][:2]==["independent","1"],"Not WARM-03")
    hold,seconds=map(int,rows[1][2:4])
    check(hold in (-1,0,1) and seconds>=0,"Invalid fault configuration")
    held=False
    last_hold=None
    streams=defaultdict(list)
    warmed=[None,None]
    began=[None,None]
    ended=[None,None]
    due=[0,0]
    attempts=[0,0]
    expected_ready=[None,None]
    warm_us=[0,0]
    max_window_us=[0,0]
    max_step_us=[None,None]
    cursor=defaultdict(lambda:FIRST-1)
    failed=[0,0]
    current=None
    for r in rows[2:-1]:
        event=r[0]
        if event in ("health","event","reference"):
            current=None
            continue
        check(event in ("warm","symbol_ready","capture_start","capture_end","window","tick"),"Unknown event")
        i=int(r[1])
        check(i in (0,1),"Unknown symbol")
        if event=="tick":
            mode=int(r[2])
            check(current and current[:2]==(i,mode) and current[2]<int(r[3])<=current[3],"Tick outside window")
            streams[i,mode].append(tuple(r[3:]))
            continue
        current=None
        if event=="warm":
            attempts[i]+=1
            check(warmed[i] is None and int(r[2])==attempts[i] and [int(r[3]),int(r[4])]==[FIRST,LAST],
                  "Invalid warm attempt")
            end=int(r[10])
            warm_us[i]+=int(r[7])
            check(end-int(r[7])>=due[i],"Retry before deadline")
            if r[9]=="held":
                check(i==hold and end-int(r[7])<seconds*1000000,"Unexpected delay")
                held=True
                last_hold=end
            ok=int(r[5])>0 and int(r[6])==0 and r[9]=="history"
            check(ok==(r[8]=="true"),"Inconsistent readiness")
            expected_ready[i]=end if ok else None
            if not ok:
                due[i]=end+1000000*min(30,2**min(5,attempts[i]-1))
        elif event=="symbol_ready":
            check(warmed[i] is None and int(r[2])==expected_ready[i],"Premature ready")
            warmed[i]=int(r[2])
        elif event=="capture_start":
            check(began[i] is None and warmed[i] is not None and int(r[2])>=warmed[i],"Premature capture")
            began[i]=int(r[2])
        elif event=="window":
            mode,left,right,n,err=map(int,r[2:7])
            if mode:
                max_window_us[i]=max(max_window_us[i],int(r[7]))
            check(began[i] is not None and ended[i] is None and mode in (0,*MODES),"Premature window")
            prev=cursor[i,mode]
            check(left==max(FIRST,prev) and prev<right<=LAST,"Cursor discontinuity")
            if mode==0:
                check(right==LAST and all(cursor[i,m]==LAST for m in MODES),"Premature reference")
            if n<0 or err:
                failed[i]+=1
                continue
            # The replay clock advances by one historical ms per 200 us.
            # Exclude the initial read and the clipped right edge.
            if mode==250 and FIRST<=prev and right<LAST:
                max_step_us[i]=max(max_step_us[i] or 0,(right-prev)*200)
            current=(i,mode,prev,right)
            cursor[i,mode]=right
        elif event=="capture_end":
            check(began[i] is not None and ended[i] is None and int(r[2])>=began[i]
                  and cursor[i,0]==LAST,"Invalid capture end")
            ended[i]=int(r[2])
    complete=None not in ended
    check((stop[-1]=="true")==complete,"Invalid stop status")
    exact=[all(streams[i,m]==ref[i] for m in (0,*MODES)) if ended[i] is not None else None
           for i in range(2)]
    independent=None
    if hold>=0 and seconds:
        started=began[1-hold]
        independent=(held and started is not None and started<seconds*1000000
                     and (warmed[hold] is None or started<warmed[hold]))
    isolated=(hold>=0 and held and warmed[hold] is None and ended[1-hold] is not None
              and last_hold>ended[1-hold] and exact[1-hold] is True and failed[1-hold]==0
              and int(stop[3])==0)
    return dict(source="terminal_log",complete=complete,exact=exact,ready_us=warmed,start_us=began,
                end_us=ended,attempts=attempts,read_errors=failed,overflow=int(stop[3]),
                warm_us=warm_us,max_window_us=max_window_us,max_timer_us=int(stop[5]),
                max_step_250_us=max_step_us,
                ticks=[len(streams[i,0]) for i in range(2)],notifications=int(stop[2]),
                completed_while_peer_unavailable=isolated,
                started_during_delay=independent,
                passed=complete and all(exact) and int(stop[3])==0 and not any(failed)
                and independent is not False)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("control",type=Path)
    cli.add_argument("--probe",type=Path)
    args=cli.parse_args()
    reference=fixture(load(args.control))
    result=verify(load(args.probe),reference) if args.probe else compare(reference)
    print(json.dumps(result,indent=2))
    if args.probe and not result["passed"]:
        raise SystemExit(1)
