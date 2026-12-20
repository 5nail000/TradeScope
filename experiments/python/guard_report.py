"""WARM-07. Post-stall sample timing and exclusive grant recovery, on D only."""
import argparse
import json
from pathlib import Path
from queue_report import ALL, ORDER, TIERS, audit, check, counters, read, references, samples, timing, validate_worker

CASES=((1,4,3),(1,5,8),(0,3,8),(1,3,8),(2,3,8),(2,3,3),(1,3,3),(0,3,3),(0,0,3),(1,0,3))
MODES=("inline","fixed","deferred")


def read_events(logs,meta):
    events=[]
    stopped={}
    fatal=meta.get("fatal",False)
    check(len(logs)==10 and (not fatal or (meta["fault"],meta["blocked"])==(4,3)),"Invalid probe")
    for i,rows in enumerate(logs):
        check(len(rows)>=3 and rows[0][:3]==["ready",str(i),meta["symbols"][i]] and
              int(rows[0][3])<meta["warm"] and
              list(map(int,rows[0][5:]))==[3,ORDER.index(i),TIERS[i]],"Worker mismatch")
        check(rows[1]==["settings",str(meta["mode"]),str(meta["fault"]),str(meta["blocked"])],
              "Settings mismatch")
        for r in rows:
            if r[0] in ("grant","release","reclaim"):
                seq,role,t,value=map(int,r[1:])
                check((r[0]!="release" or i==role) and (r[0]!="reclaim" or i==value),
                      "Wrong writer")
                events.append((seq,r[0],role,t,value))
            elif r[0]=="abandon":
                if fatal:
                    check(len(rows[-1])==2 and rows[-1][0]=="fatal_probe","Missing fault marker")
                    stopped[i]=int(rows[-1][1])
                else:
                    check(rows[-1][:2]==["stop","false"] and rows[-1][3:]==["1","0"],"Invalid departure")
                    stopped[i]=int(rows[-1][2])
                check([v[0] for v in rows if v[0] not in ("grant","reclaim")]==
                      ["ready","settings","attempt","abandon","fatal_probe" if fatal else "stop"],
                      "Unexpected departed output")
                check(rows[-3]==["attempt","1",r[1]] and int(r[1])<=stopped[i],"Departure order")
    expected={4:{meta["blocked"]},5:set(ORDER[:2])}.get(meta["fault"],set())
    check(set(stopped)==expected,"Unexpected loss")
    history,ready=audit(events,meta,departed=stopped)
    check(ready==ALL-expected,"Unexpected survivors")
    for i,t in stopped.items():
        check(len(history[i])==1 and history[i][0]["granted"]<=int(logs[i][-2][1])<=t,
              "Lost owner did not hold a grant")
    return history,ready,stopped


def trial(path,refs):
    m=timing(path)
    check(1<=m["block"]<=len(CASES) and CASES[m["block"]-1]==(m["mode"],m["fault"],m["blocked"])
          and m["symbols"]==list(refs),"Unexpected trial")
    m["strategy"]=3
    logs=[read(path/f"worker_{i}.tsv") for i in range(10)]
    history,ready,stopped=read_events(logs,m)
    lanes=[]
    for i in sorted(ready):
        rows=logs[i]
        clean=[r for r in rows if r[0] not in ("settings","reclaim","rearm")]
        lane=validate_worker(clean,i,m,history[i],True,refs[m["symbols"][i]])
        arm=[int(r[1])-m["warm"] for r in rows if r[0]=="rearm"]
        check((len(arm)==1 and lane["ready"]<=arm[0]<=lane["ready"]+lane["first_gap"])
              if m["mode"]==2 else not arm,"Unexpected rearm")
        lane["rearm_delay"]=arm[0]-lane["ready"] if arm else None
        lane["data_delay"]=lane["first_tick"]-lane["ready"]
        lanes.append(lane)
    check(len({r[0][4] for r in logs})==1,"Build mismatch")
    reclaimed={m["symbols"][i]:history[i][0]["reclaimed"]-t for i,t in stopped.items()}
    target=next((x for x in lanes if x["name"]==m["symbols"][m["blocked"]]),None)
    return dict(block=m["block"],fault=m["fault"],fatal=m.get("fatal",False),
                mode=MODES[m["mode"]],build=int(logs[0][0][4]),
                target=m["symbols"][m["blocked"]],reclaimed=reclaimed,lanes=lanes,
                ready=len(ready),ticks=sum(x["ticks"] for x in lanes),first_gap=target and target["first_gap"],
                first_data=target and target["first_tick"],target_ready=target and target["ready"],
                target_delay=target and target["data_delay"],rearm=target and target["rearm_delay"],
                max_gap=max(x["max_gap"] for x in lanes),later=max(x["later_max"] for x in lanes),
                all_ready=max(x["ready"] for x in lanes),all_data=max(x["first_tick"] for x in lanes),
                **counters(samples(path),m["warm"]))


def analyze(control,paths,probe=None):
    refs=references(control)
    trials=sorted((trial(p,refs) for p in paths),key=lambda t:t["block"])
    check([t["block"] for t in trials]==list(range(1,len(CASES)+1)) and
          not any(t["fatal"] for t in trials),"Incomplete series")
    if probe:
        fault=trial(probe,refs)
        check(fault["fatal"],"Expected fatal probe")
        trials.append(fault)
    check(len({(t["cores"],t["build"]) for t in trials})==1,"Hardware or build mismatch")
    return dict(trials=trials,streams=sum(t["ready"] for t in trials),ticks=sum(t["ticks"] for t in trials))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("control",type=Path)
    cli.add_argument("runs",nargs="+",type=Path)
    cli.add_argument("--full",action="store_true")
    cli.add_argument("--probe",type=Path)
    args=cli.parse_args()
    result=analyze(args.control,args.runs,args.probe)
    if not args.full:
        for t in result["trials"]:
            del t["lanes"]
    print(json.dumps(result,indent=2))
