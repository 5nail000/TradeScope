"""QUEUE-01. Paired custom-event delivery, not a reconstruction of MT5 trade queues."""
import argparse
from collections import Counter
from decimal import Decimal
import json
from math import ceil
from pathlib import Path

from compare import rows, series, visibility, KINDS

COUNTS=(100,1100,2048,1100,100,1100,2048,1100,2048)
CASES=("normal","normal","normal","history","http","http","http","wait_history","burst_history")


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def percentile(values,p):
    return sorted(values)[ceil(len(values)*p/100)-1] if values else None


def result(sent,received):
    # Source writes one attempt per ID. Receiver row number cannot expose pre-entry losses.
    attempted={seq:(a,b,err) for seq,_,a,b,_,err in sent}
    check(len(attempted)==len(sent),"Duplicate source ID")
    rejected={key for key,(_,_,err) in attempted.items() if err}
    accepted=set(attempted)-rejected
    observed=set()
    wait,copy=[],[]
    for key,_,start,finish,cost,err in received:
        check(key in accepted and key not in observed and not err,"Unknown, duplicate or rejected delivery")
        check(attempted[key][0]==start and start<=finish and cost>=0,"Mismatched timestamp")
        observed.add(key)
        wait.append(finish-start)
        copy.append(cost)
    missing=accepted-observed
    last=max((b for _,_,_,b,_,_ in received),default=None)
    return dict(attempts=len(sent),rejected=len(rejected),accepted=len(accepted),received=len(observed),
                unobserved=len(missing),complete=not missing and not rejected,
                first_missing=min(missing) if missing else None,
                errors=dict(Counter(err-1 for _,_,err in attempted.values() if err)),
                entry_p50_ms=percentile(wait,50),entry_p95_ms=percentile(wait,95),
                entry_max_ms=max(wait,default=None),at_least_1000=sum(w>=1000 for w in wait),
                copy_p99_us=percentile(copy,99),copy_max_us=max(copy,default=None),
                send_max_us=max((r[4] for r in sent),default=None),
                drain_ms=max(0,last-max(r[3] for r in sent)) if last is not None and not missing else None)


def inspect(path):
    logs=[rows(path/f"worker_{i}.tsv") for i in range(10)]
    combined=int(logs[0][0][2])
    check(combined in (1,2),"Role mismatch")
    build=logs[0][0][3]
    settings=logs[0][0][4:]
    check(settings in ([],["true"],["false"]),"Unknown heartbeat mode")
    source=logs[0]
    epoch=int(source[1][1])
    events=[]
    for i,log in enumerate(logs):
        check(log[0]==["start",str(i),str(combined),build,*settings] and log[1][0]=="epoch"
              and int(log[1][1])==epoch and int(log[1][2])<epoch,"Unexpected trial")
        records=[tuple(map(int,r[1:])) for r in log if r[0]=="event"]
        check(log[-1][0]=="stop" and int(log[-1][1])==len(records),"Incomplete log")
        check(all((r[1] in (1,2) if i==0 else r[1]==i and i in (1,2))
                  and r[2]<=r[3] and r[4]>=0 for r in records),"Invalid receiver")
        check(all(r[0]//10000 in range(len(COUNTS)) for r in records),"Invalid phase")
        events.append(records)
    check(int(source[-1][2])==0 and len(events[0])==2*sum(COUNTS),"Source overflow")
    heartbeat=[]
    open_alarms={}
    for r in source[2:]:
        if r[0]=="alarm":
            k,t,seen=map(int,r[1:])
            check(k not in open_alarms and k in (1,2) and t-seen>=250,"Invalid alarm")
            alert=dict(role=k,at_ms=t-epoch,silence_ms=t-seen,back_ms=None)
            open_alarms[k]=alert
            heartbeat.append(alert)
        elif r[0]=="back":
            k,t=map(int,r[1:])
            check(k in open_alarms and open_alarms[k]["at_ms"]<=t-epoch,"Unexpected recovery")
            open_alarms.pop(k)["back_ms"]=t-epoch
    stages=[]
    for phase,n in enumerate(COUNTS):
        left=epoch+phase*4000
        stage=dict(phase=phase,case=CASES[phase],n=n)
        stages.append(stage)
        for role in (combined,3-combined):
            lane="combined" if role==combined else "split"
            worker=role if lane=="combined" else 3
            attempts=[r for r in events[0] if r[0]//10000==phase and r[1]==role]
            check([r[0] for r in attempts]==list(range(phase*10000+1,phase*10000+n+1)),"Source sequence")
            check(all(left+300<=r[2]<left+4000 for r in attempts),"Source clock mismatch")
            delivered=[r for r in events[role] if r[0]//10000==phase]
            stats=result(attempts,delivered)
            stage[lane]=stats
            io=[r for r in logs[worker] if r[:2]==["work",str(phase)]]
            check(len(io)<=1,"Duplicate I/O")
            if not io:
                stats["mode"]="missed_phase"
                continue
            start,end,duration,status,err,ack,ticks,copy=map(int,io[0][2:])
            check(left<=start<=end and duration>=copy>=0,"I/O clock mismatch")
            mode=CASES[phase]
            if mode=="http" and (status,err,ack)!=(200,0,1):
                mode="http_unconfirmed"
            if mode in ("history","wait_history","burst_history") and (err or not ticks):
                mode="history_unconfirmed"
            alarms=[h for h in heartbeat if h["role"]==role and start<=epoch+h["at_ms"]<=end]
            stats.update(mode=mode,io_start_ms=start-left,io_us=duration,http=status,error=err,
                         copy_ticks_us=copy,ticks=ticks,inside=sum(start<=r[2]<end for r in attempts),
                         alarm_ms=epoch+alarms[0]["at_ms"]-start if alarms else None,
                         heartbeat_back_ms=(epoch+alarms[0]["back_ms"]-end
                             if alarms and alarms[0]["back_ms"] is not None else None))
    return dict(combined=combined,build=int(build),pulse="independent" if settings==["true"] else "chart",
                pulse_max_us=[next((int(r[1]) for r in log if r[0]=="pulse_us"),None) for log in logs[1:3]],
                worker_errors=[int(log[-1][2]) for log in logs],alarms=heartbeat,stages=stages)


def paired(trials):
    """Include only matched loads on the independent heartbeat channel."""
    out=[]
    for phase,n in enumerate(COUNTS):
        slow=phase>=4
        eligible=[]
        for trial in trials:
            s=trial["stages"][phase]
            if trial["pulse"]!="independent" or any(trial["worker_errors"]):
                continue
            if any(s[k]["mode"]!=CASES[phase] or s[k]["io_start_ms"]>=300
                   or (slow and s[k]["inside"]!=n) for k in ("combined","split")):
                continue
            eligible.append(s)
        if not eligible:
            continue
        row=dict(phase=phase,mode=CASES[phase],n=n,trials=len(eligible))
        for lane in ("combined","split"):
            subset=[s[lane] for s in eligible]
            sums={k:sum(r[k] for r in subset) for k in
                  ("attempts","rejected","accepted","received","unobserved","at_least_1000")}
            for key in ("entry_p95_ms","entry_max_ms","copy_p99_us","io_us","alarm_ms",
                        "heartbeat_back_ms","drain_ms","send_max_us","copy_ticks_us"):
                values=[r[key] for r in subset if r[key] is not None]
                sums[key]=[min(values),max(values)] if values else None
            sums["alarms"]=sum(r["alarm_ms"] is not None for r in subset)
            row[lane]=sums
        out.append(row)
    return out


def history_check(source,a,b,history):
    control=list(series(source))
    h=rows(history)
    check(h[-1][:2]==["stop","2"] and [r[2:] for r in h if r[0]=="check"]==
          [["true","0","36","24"]]*2,"Two complete history reads required for MQ-01")
    snapshots=[Counter(tuple(r[2:]) for r in h if r[1]==str(i) and r[0] in ("deal","order")) for i in (1,2)]
    check(snapshots[0]==snapshots[1],"History changed")
    expected=Counter()
    for c,r,_ in control:
        kind=KINDS[int(c[1])%6]
        if kind in ("open","close","place"):
            suffix={"open":"BUY","close":"SELL","place":"BUY_LIMIT"}[kind]
            state="CANCELED" if kind=="place" else "FILLED"
            expected[r[5],c[2],"ORDER_TYPE_"+suffix,"ORDER_STATE_"+state]+=1
            if kind!="place":
                expected[r[6],r[5],c[2],"DEAL_TYPE_"+suffix]+=1
    check(snapshots[0]==expected,"Identity or final state mismatch")
    # A recorded the requested price. Two UPDATE records can describe that price.
    requested=[(e[7],e[11],Decimal(e[13])) for e in rows(a)
               if e[0]=="event" and e[3]=="10" and e[4]=="7"]
    check(len(requested)==12 and len(set(requested))==12 and all(v>0 for _,_,v in requested),
          "Unexpected modify requests")
    out={}
    for label,path in (("A",a),("B",b)):
        counts=visibility(control,path)
        check(counts["same_fill_set"] and counts["matched_fills"]==24,"Missing fill")
        requests=Counter((e[5],e[4],e[6],e[7],e[8],e[10],e[11])
                         for e in rows(path) if e[0]=="event" and e[3]=="10")
        by_kind=Counter()
        for c,r,_ in control:
            if requests[c[8],c[3],r[4],r[5],r[6],"5870052026",c[2]]==1:
                by_kind[KINDS[int(c[1])%6]]+=1
        check(sum(by_kind.values())==counts["matched_requests"],"Request discrepancy")
        events=[e for e in rows(path) if e[0]=="event"]
        positions=Counter((e[9],e[11]) for e in events if e[3]=="9")
        changes=Counter((e[7],e[11],Decimal(e[13])) for e in events if e[3]=="1")
        stops=[(c[14],c[2]) for c,r,_ in control if c[3]=="6"]
        modify=[(c[13],c[2]) for c,r,_ in control if c[3]=="7"]
        check(Counter(modify)==Counter((k,s) for k,s,_ in requested),"Unlinked order")
        out[label]=dict(fills=24,requests={kind:by_kind[kind] for kind in KINDS},
                        position_notifications=sum(positions[p]==1 for p in stops),
                        price_update_multiplicity=dict(Counter(changes[p] for p in requested)))
    return dict(attempts=72,rejections=0,observers=out,history=dict(orders=36,fills=24,cancelled=12,
                intermediate_stops=None,requests=None))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("trials",nargs="+",type=Path)
    cli.add_argument("--mq",type=Path,nargs=4,metavar=("SOURCE","A","B","H"))
    args=cli.parse_args()
    check(len(set(p.resolve() for p in args.trials))==len(args.trials),"Repeated trial")
    report=dict(trials=[inspect(path) for path in args.trials])
    report["paired"]=paired(report["trials"])
    if args.mq:
        report["mq"]=history_check(*args.mq)
    print(json.dumps(report,indent=2))
