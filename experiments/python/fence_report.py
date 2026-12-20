"""WARM-08. Reconcile physical ownership, generation changes and per-symbol archives."""
import argparse
import json
from pathlib import Path
import struct

from queue_report import TIERS,check,read,references


def verify(records, attempts, scenario):
    """Replay supervisor order. A rotation fences writes, but cannot make a physical slot free."""
    check(scenario in (0,1,2) and records and all(records) and records[0][0]=="session","Invalid run")
    generation,start=map(int,records[0][1:])
    check(generation==1,"Unexpected first generation")
    tiers=list(TIERS)
    slots={}
    seen=set()
    accepted=set()
    markers={}
    last=start
    release=[]
    target=None
    for index,row in enumerate(records[1:],1):
        op=row[0]
        if op in ("position","alarm","both","torn"):
            t=int(row[1])
            check(scenario!=0 and op not in markers and set(slots)=={0,1},"Unexpected alert")
            check([slots[i][1] for i in range(2)]==[3,8],"Busy pair mismatch")
            if op=="both":
                check(len(row)==2 and t==max(attempts[slots[i]]["enter"] for i in range(2)),"Missing holder")
            elif op=="position":
                check(row[2:]==["0"] and "both" in markers and t>=markers["both"]+500,"Position timing")
                tiers[0]=0
            elif op=="alarm":
                check(row[2:]==["0"] and "position" in markers and t>=markers["both"]+1000,"Alarm timing")
            else:
                check(scenario==2 and len(row)==2 and "alarm" in markers and t>=markers["both"]+1500,"Fault timing")
            markers[op]=t
        else:
            g,t,*values=map(int,row[1:])
            if op=="rotate":
                check(scenario==2 and "torn" in markers and "rotate" not in markers and g==generation+1 and values==[3,8]
                      and not accepted and len(slots)==2,"Invalid rotation")
                generation=g
                markers["rotate"]=t
            else:
                check(g==generation,"Stale generation")
                if op=="complete":
                    check(index==len(records)-1 and not slots and values==[10] and accepted==set(range(10)),
                          "False completion")
                    markers["complete"]=t
                else:
                    s,r,*extra=values
                    check(s in (0,1) and 0<=r<10,"Bad identity")
                    if op=="grant":
                        check(s not in slots and (g,r) not in seen,"Occupied slot or repeated grant")
                        waiting=set(range(10))-accepted-{v[1] for v in slots.values()}
                        check(r in waiting and r==min(waiting,key=lambda k:(tiers[k],k)) and extra==[tiers[r]],
                              "Priority violation")
                        key=(g,r)
                        check(key in attempts and attempts[key]["slot"]==s and t<=attempts[key]["enter"],
                              "Missing or premature worker")
                        item=attempts[key]
                        check(item["enter"]<=item["read"]<=item["decision"]<=item["leave"] and item["ticks"]>0,
                              "Incomplete or inconsistent read")
                        if scenario and len(seen)==2:
                            check(r==0 and "alarm" in markers,"Urgent symbol bypassed")
                            target=t
                        slots[s]=key
                        seen.add(key)
                    else:
                        check(op in ("accept","free") and s in slots and slots[s][1]==r,"Release mismatch")
                        key=slots.pop(s)
                        item=attempts[key]
                        check(item["leave"]<=t,"Live holder evicted")
                        if op=="free":
                            check(not extra and key[0]<g and item["status"]=="stale" and
                                  item["decision"]>=markers["rotate"],"Retired result leaked")
                            release.append(t)
                        else:
                            check(key[0]==g and item["status"]=="publish" and extra==[item["ticks"]]
                                  and r not in accepted,"Bad acceptance")
                            accepted.add(r)
                            if r==0:
                                markers["urgent_ready"]=t
        check(t>=last,"Clock regression")
        last=t
    check(seen==set(attempts) and "complete" in markers and generation==(2 if scenario==2 else 1),
          "Incomplete evidence")
    check(len(release)==(2 if scenario==2 else 0),"Orphan owners")
    result=dict(scenario=scenario,completed_ms=last-start,accepted=len(accepted),discarded=len(release),
                ticks=sum(item["ticks"] for item in attempts.values() if item["status"]=="publish"),
                discarded_ticks=sum(item["ticks"] for item in attempts.values() if item["status"]=="stale"))
    if scenario:
        check(target is not None and "alarm" in markers,"No alarm")
        for r,delay in ((3,4000),(8,7000)):
            a=attempts[1,r]
            check(a["read"]-a["enter"]>=delay-20,"Stall too short")
        result.update(alarm_ms=markers["alarm"]-markers["both"],
                      urgent_wait_ms=target-markers["position"],
                      urgent_ready_ms=markers["urgent_ready"]-markers["position"])
    if scenario==2:
        result.update(rotation_ms=markers["rotate"]-markers["torn"],
                      free_after_rotation_ms=[t-markers["rotate"] for t in release])
    return result


def inspect(path,ref):
    logs=[read(path/f"worker_{r}.tsv") for r in range(11)]
    check(len(ref)==10 and all(ref.values()) and all(len(log)>=2 and all(log) for log in logs),
          "Incomplete log or reference")
    mode,build=map(int,logs[-1][0][2:4])
    attempts={}
    files=set()
    for r,log in enumerate(logs):
        symbol=list(ref)[r%10]
        check(log[0]==["start",str(r),str(mode),str(build),symbol] and log[-1]==["stop","0"],
              "Invalid worker")
        if r==10:
            break
        pos=1
        while pos<len(log)-1:
            check(pos+4+len(ref[symbol])<=len(log)-1,"Truncated attempt")
            enter,readout=log[pos:pos+2]
            g,t,s,role=map(int,enter[1:])
            check(enter[0]=="enter" and role==r and (g,r) not in attempts,"Bad start")
            payload=ref[symbol]
            n=len(payload)
            batch=log[pos+2:pos+2+n]
            check(len(readout)==8 and readout[0:2]==["read",str(g)] and readout[3:7]==list(map(str,(s,r,n,0))) and
                  batch==[["tick",str(g),*tick] for tick in payload],"Archive mismatch")
            action,leave=log[pos+2+n:pos+4+n]
            check(action[0] in ("stale","publish") and leave[0]=="leave" and len(leave)==5 and
                  (action[0]!="stale" or len(action)==5) and
                  all(x[1]==str(g) and x[3:5]==enter[3:] for x in (action,leave)),"Decision mismatch")
            check(t<=int(readout[2])<=int(action[2])<=int(leave[2]),"Read chronology")
            if action[0]=="publish":
                mark=f"done_{g}_{s}_{r}.txt"
                check(action[5:]==[str(n)] and (path/mark).is_file() and
                      (path/mark).read_text().strip()==str(n),"Missing publication")
                files.add(mark)
            attempts[g,r]=dict(slot=s,enter=t,read=int(readout[2]),decision=int(action[2]),
                               leave=int(leave[2]),status=action[0],ticks=n)
            pos+=4+n
    check(files=={p.name for p in path.glob("done_*.txt")},"Unexpected publication")
    final=2 if mode==2 else 1
    check((path/"finish.txt").read_text().strip()==str(final) and
          (path/"queue.bin").read_bytes()==struct.pack("<6i",final,-1,-1,~final,0,0),"Bad final fence")
    return dict(build=build,**verify(logs[-1][1:-1],attempts,mode))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("reference",type=Path)
    cli.add_argument("runs",nargs="+",type=Path)
    args=cli.parse_args()
    base=references(args.reference)
    print(json.dumps([inspect(path,base) for path in args.runs],indent=2))
