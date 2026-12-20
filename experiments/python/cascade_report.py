"""WARM-11. Cross-check two actual EA failures against the durable generation history."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from recover_report import PAIR, check, event, evidence, references, verify_schedule

FAULT = ("fault_gap","fault_epoch","fault_commit","fault_candidate","fault_damage",
         "fault_gap_marker","fault_queue_marker")


def verify_history(db, mode, context):
    check(db.execute("PRAGMA integrity_check").fetchall()==[("ok",)], "Database corruption")
    epochs = db.execute("SELECT g,owner,ctx FROM epochs ORDER BY g").fetchall()
    gaps = db.execute("SELECT g,prior,slot0,slot1 FROM gaps ORDER BY g").fetchall()
    owners = [10,12] if mode<2 else [10,11] if mode==4 else [10,11,12]
    check(epochs == [(i,owner,context) for i,owner in enumerate(owners,1)], "Epoch, writer or context mismatch")
    expected = [(2,1,3,8)]
    if len(owners)==3:
        expected.append((3,2,0 if mode==3 else -1,-1))
    check(gaps == expected, "Partial or missing committed transition")


def verify(mode, primary, first, final, attempts):
    check(mode in range(len(FAULT)), "Unknown mode")
    gen = 2 if mode<2 else 3
    for log in (primary,first,final):
        check(all(a[1]<=b[1] for a,b in zip(log,log[1:])), "Nonmonotone clock")
    check([x[0] for x in primary]==["grant","grant","fault_primary"] and
          primary[-1][2:]==(1,-1,-1,0), "Primary did not fail as planned")
    expected = ["denied","position","acquired"]
    if mode>=2:
        expected.append("commit")
    if mode in (3,4):
        expected.append("rotate")
    if mode==3:
        expected.extend(("free","grant"))
    check([x[0] for x in first]==expected+[FAULT[mode]], "First reserve failed at wrong boundary")
    check(first[0][2:]==final[0][2:]==first[2][2:]==(1,-1,-1,0) and
          first[1][2:]==(1,-1,0,0) and first[-1][2:]==(2,-1,-1,0), "Bad prior or assignment")
    check(final[0][0]=="denied" and final[1][0]=="acquired" and
          final[1][2:]==(gen-1,-1,-1,0), "Uncommitted epoch visible or committed epoch lost")
    check(max(first[1][1],final[0][1])+650<=primary[-1][1]<=first[2][1] and
          first[-1][1]<=final[1][1], "Concurrent dispatchers")
    check(all(a["enter"]<=a["read"]<=a["decision"]<=a["leave"] and a["ticks"]>0
              for a in attempts.values()), "Read chronology")
    for s,r in enumerate(PAIR):
        a=attempts[1,r]
        check(primary[s][2:]==(1,s,r,0) and a["slot"]==s and a["status"]=="stale"
              and primary[s][1]<=a["enter"]<=min(first[0][1],final[0][1])
              and a["read"]-a["enter"]>=(4000,7000)[s]-20 and a["read"]>=first[2][1],
              "Original reader missing or accepted")
        if s!=0 or mode!=3:
            check(a["decision"]>=final[2][1], "Expected old owner at second takeover")
    if mode>=2:
        check(first[3][2:]==(2,-1,-1,0), "Missing first commit")
    if mode in (3,4):
        check(first[4][2:]==(2,-1,-1,3), "Early loss of a busy slot")
    result=dict(mode=mode, prior=final[1][2], second_takeover_ms=final[1][1]-first[-1][1],
                first_takeover_ms=first[2][1]-primary[-1][1],
                stale_ticks=sum(attempts[1,r]["ticks"] for r in PAIR), discarded_candidate=0)
    if mode==4:
        check([e[0] for e in final[2:]]==["blocked","halt"] and final[2][2:]==(2,-1,-1,0)
              and final[-1][2:]==(0,-1,-1,0) and set(attempts)=={(1,r) for r in PAIR} and
              max(v["leave"] for v in attempts.values())<=final[-1][1], "Damaged state was admitted")
        return dict(**result, accepted=0,ticks=0,blocked=True)
    pos=2
    if mode in (5,6):
        check(final[pos][0]=="prefix" and final[pos][2:]==(2,-1,-1,mode-4),
              "Unexpected marker prefix")
        pos+=1
    if mode==3:
        a=attempts[2,0]
        check(first[5][2:]==(2,0,3,0) and first[6][2:]==(2,0,0,0) and
              attempts[1,3]["leave"]<=first[5][1] and first[6][1]<=a["enter"] and
              a["slot"]==0 and a["status"]=="candidate" and a["leave"]<=first[-1][1] and
              final[pos][0]=="discard" and final[pos][2:]==(2,0,0,a["ticks"]), "Stale candidate accepted")
        result["discarded_candidate"]=a["ticks"]
        pos+=1
    commit,rotate=final[pos:pos+2]
    check(commit[0]=="commit" and commit[2:]==(gen,-1,-1,0) and rotate[0]=="rotate" and
          rotate[2:]==(gen,-1,-1,2 if mode==3 else 3), "Incomplete second takeover")
    return verify_schedule(final[pos+2:],attempts,gen,first[1][1],primary[0][1],result,discarded=mode==3)


def inspect(path, ref):
    mode,build,context,marker,logs,attempts=evidence(path,ref,cascade=True)
    for role in (11,12):
        marker(f"witness{role}","1:3:8:urgent0")
        marker(f"seen{role}",1)
    marker("intent","1:2:11")
    gen=2 if mode in (0,1,4) else 3
    marker("epoch",gen)
    marker("gap",f"1:{gen}")
    if mode==4:
        marker("blocked",1)
        marker("finish","blocked")
        check((path/"queue.txt").read_text().strip()==context[:12],"Bad damage control")
    else:
        check(not (path/"blocked.txt").exists(),"Unexpected halt")
        marker("queue",f"{gen}:-1:-1")
        marker("finish","verified")
    with closing(sqlite3.connect((path/"handoff.sqlite").resolve().as_uri()+"?mode=ro",uri=True)) as db:
        verify_history(db,mode,context)
    controllers=[list(map(event,log[1:])) for log in logs[10:]]
    return dict(build=build, **verify(mode,*controllers,attempts))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("reference",type=Path)
    cli.add_argument("runs",nargs="+",type=Path)
    args=cli.parse_args()
    base=references(args.reference)
    print(json.dumps([inspect(path,base) for path in args.runs],indent=2))
