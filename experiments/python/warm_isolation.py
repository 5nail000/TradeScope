"""WARM-04. Compare observed sample starts on one monotonic system clock."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from warm_compare import FIRST, LAST, check, fixture, load


def examine(rows, ref):
    check(rows and rows[0][0]=="isolation" and rows[-1][0]=="stop","Incomplete logs")
    role=int(rows[0][1])
    check(role in (0,1,2) and list(map(int,rows[0][4:]))==[FIRST,LAST],"Invalid role or interval")
    stop=rows[-1]
    check(stop[-1]=="true" and int(stop[3])==0,"Incomplete run or overflow")
    required=(0,1) if role==0 else (role-1,)
    pauses=[]
    starts=defaultdict(list)
    streams=defaultdict(list)
    prepared=set()
    for r in rows[1:-1]:
        event=r[0]
        if event=="pause":
            a,b=map(int,r[1:])
            check(3900<=b-a<=6000,"Invalid pause")
            pauses.append((a,b))
        elif event=="prepare":
            check(int(r[2])>0 and int(r[3])==0,"Warm failure")
            prepared.add(int(r[1]))
        elif event in ("tick","sample","window"):
            i=int(r[1])
            check(i in required and i in prepared,"Unexpected or premature capture")
            if event=="tick":
                streams[i,int(r[2])].append(tuple(r[3:]))
            elif event=="window":
                check(int(r[5])>=0 and int(r[6])==0,"Read failure")
            else:
                starts[i].append(int(r[2]))
    check(len(pauses)==(1 if 1 in required else 0),"Wrong pause count")
    for i in required:
        check(len(starts[i])>=2 and all(b>a for a,b in zip(starts[i],starts[i][1:])),"Invalid sample times")
        check(all(streams[i,m]==ref[i] for m in (250,1000,0)),"Tick discrepancy")
    return role,dict(pause=pauses[0] if pauses else None,starts=starts,build=rows[0][3],
                     timer_us=int(stop[5]),events=int(stop[2]))


def report(logs, ref):
    roles=dict(examine(rows,ref) for rows in logs)
    check(len(logs)==3 and set(roles)=={0,1,2},"Missing or duplicate role")
    check(len({r["build"] for r in roles.values()})==1,"Build mismatch")
    result={}
    for label,reader,blocker in (("shared",0,0),("separate",1,2)):
        a,b=roles[blocker]["pause"]
        samples=roles[reader]["starts"][0]
        check(samples[0]<a<b<samples[-1],"No overlap with EURUSD")
        result[label]=dict(pause_ms=b-a, during=sum(a<t<b for t in samples),
                           max_gap_ms=max(y-x for x,y in zip(samples,samples[1:])),
                           timer_us=roles[reader]["timer_us"], samples=len(samples))
    return dict(build=roles[0]["build"],events_by_role=[roles[i]["events"] for i in range(3)],
                **result,observed=result["shared"]["during"]==0 and result["separate"]["during"]>0)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("control",type=Path)
    cli.add_argument("folder",type=Path)
    args=cli.parse_args()
    result=report([load(f) for f in args.folder.glob("iso_*.tsv")],fixture(load(args.control)))
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result["observed"] else 1)
