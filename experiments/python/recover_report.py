"""WARM-10. Verify the sealed assignment, coordinator events and every reader trace."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from queue_report import TIERS, check, read, references

PAIR = (3, 8)


def seal(body):
    return body + "|" + sha256(body.encode()).hexdigest().upper()


def event(row):
    check(len(row) == 6, "Malformed event")
    return (row[0], *map(int, row[1:]))


def verify(mode, primary, backup, attempts):
    check(mode in range(4), "Unknown scenario")
    check([e[0] for e in primary] == ["grant", "grant", "fault" if mode else "retire"], "Exit mismatch")
    check([e[0] for e in backup[:4]] == ["denied", "position", "acquired",
          "blocked" if mode == 2 else "rotate"], "Missing takeover proof")
    for log in (primary, backup):
        check(all(a[1] <= b[1] for a,b in zip(log,log[1:])), "Nonmonotone clock")
    denied, position, acquired, rotation = backup[:4]
    loss = primary[-1][1]
    check(primary[-1][2:] == (1,-1,-1,0) and denied[2:] == acquired[2:] == (1,-1,-1,0)
          and position[2:] == (1,-1,0,0) and position[1]+1100 <= loss <= acquired[1], "Dual ownership")
    check(all(a["enter"] <= a["read"] <= a["decision"] <= a["leave"]
              and a["ticks"] > 0 for a in attempts.values()), "Bad read chronology")
    for s,r in enumerate(PAIR):
        a = attempts[1,r]
        check(primary[s][2:] == (1,s,r,0) and a["slot"] == s and
              primary[s][1] <= a["enter"] <= denied[1] and loss <= a["read"] and
              a["read"]-a["enter"] >= (4000,7000)[s]-20, "Both owners must outlive the primary")
        check(a["status"] == "stale", "Old result escaped")
        if mode == 3 and s == 0:
            check(a["leave"] < acquired[1], "Did not test a worker returning in the gap")
        else:
            check(a["decision"] >= rotation[1], "Owner left before rotation")
    result = dict(mode=mode, takeover_ms=acquired[1]-loss,
                  discarded_ticks=sum(attempts[1,r]["ticks"] for r in PAIR))
    seen = {(1,r) for r in PAIR}
    if mode == 2:
        check(rotation[2:] == (1,-1,-1,0) and len(backup)==5 and backup[-1][0]=="halt"
              and backup[-1][2:] == (1,-1,-1,0) and set(attempts)==seen
              and max(a["leave"] for a in attempts.values())<=backup[-1][1], "Unsafe fallback")
        return dict(**result, accepted=0, ticks=0, blocked=True)
    check(rotation[2:] == (2,-1,-1,2 if mode==3 else 3), "Unexpected busy slots")
    return verify_schedule(backup[4:], attempts, 2, position[1], primary[0][1], result)


def verify_schedule(events, attempts, generation, position, start, result, *, discarded=False):
    """Reconstruct occupancy from the first grant through the final release."""
    check(events[-1][0]=="complete" and events[-1][2:] == (generation,-1,-1,10), "No completion")
    slots = {i:(1,r) for i,r in enumerate(PAIR)}
    seen = set(slots.values())
    if discarded:
        del slots[0]
        seen.add((2,0))
    ready = set()
    tiers = (0, *TIERS[1:])
    for op,t,g,s,r,value in events[:-1]:
        check(g==generation and s in range(2) and r in range(10), "Wrong generation, slot or symbol")
        key = (g,r)
        if op == "grant":
            check(s not in slots and key not in seen and key in attempts, "Regrant or occupied slot")
            waiting = set(range(10))-ready-{owner for _,owner in slots.values()}
            check(r in waiting and r == min(waiting,key=lambda k:(tiers[k],k)) and value==tiers[r],
                  "Wrong priority or old reader still live")
            if "wait_ms" not in result:
                check(r==0, "Urgent symbol bypassed")
                result["wait_ms"] = t-position
            check(attempts[key]["slot"]==s and t<=attempts[key]["enter"], "Invalid grant")
            slots[s] = key
            seen.add(key)
        else:
            check(op in ("free","accept") and s in slots and slots[s][1]==r, "Missing owner")
            old = slots.pop(s)
            a = attempts[old]
            check(a["leave"]<=t, "Live owner evicted")
            if op=="free":
                check(old[0]==1 and value==0, "Wrong owner released")
            else:
                check(old==key and a["status"]=="candidate" and value==a["ticks"] and r not in ready,
                      "Invalid acceptance")
                ready.add(r)
                if r==0:
                    result["urgent_ms"] = t-position
    check(not slots and ready==set(range(10)) and seen==set(attempts), "Incomplete recovery")
    return dict(**result, accepted=len(ready), ticks=sum(attempts[generation,r]["ticks"] for r in ready),
                blocked=False, total_ms=events[-1][1]-start)


def evidence(path, ref, *, cascade=False, integrity=False, journal=False):
    check(not (cascade and integrity), "Incompatible verifier modes")
    check(not journal or integrity, "Journal requires integrity")
    logs = [read(path/f"worker_{r}.tsv") for r in range(11 if integrity and not journal else 13 if cascade else 12)]
    mode,build = map(int,logs[10][0][2:4])
    check(len(ref)==10 and all(ref.values()), "Incomplete reference")
    context = (path/"ready_0.txt").read_text().split(":")[0]
    check(len(context)==64 and all(c in "0123456789ABCDEF" for c in context), "Invalid context")
    def marker(key,value):
        body = f"{context}:{key}:{value}"
        check((path/(key+".txt")).read_text().strip()==seal(body), "Wrong marker: "+key)
    attempts, candidates, entries = {}, set(), set()
    for r,log in enumerate(logs):
        symbol = list(ref)[r if r<10 else 0]
        check(log[0]==["start",str(r),str(mode),str(build),symbol], "Wrong role")
        marker("ready_"+str(r),1)
        if (cascade and r in (10,11)) or (r==10 and (journal or (mode!=0 and not integrity))):
            check(log[-1][0].startswith("fault") and not (path/f"end_{r}.txt").exists(),
                  "Normal cleanup after fault")
        else:
            marker("end_"+str(r),1)
            stop = event(log.pop())
            check(stop[0]=="stop" and stop[2:]==(0,-1,r,0), "Unexpected stop")
        if r>=10:
            continue
        pos=1
        while pos<len(log):
            op,start,g,s,owner,empty=event(log[pos])
            check(op=="enter" and owner==r and empty==0 and (g,r) not in attempts, "Invalid owner")
            n=len(ref[symbol])
            check(pos+n+4<=len(log), "Truncated attempt")
            reading=event(log[pos+1])
            check(reading[0]=="read" and reading[2:]==(g,s,r,n), "Wrong read")
            check(log[pos+2:pos+2+n]==[["tick",str(g),*row] for row in ref[symbol]], "Archive mismatch")
            decision,leave=map(event,log[pos+2+n:pos+4+n])
            check(decision[2:]==(g,s,r,n if g>1 or integrity else 0) and leave[0]=="leave" and
                  leave[2:]==(g,s,r,0), "Wrong decision")
            tag=f"{g}_{s}_{r}"
            marker("entered_"+tag,1)
            entries.add("entered_"+tag+".txt")
            if g>1 or integrity:
                marker("candidate_"+tag,n)
                candidates.add("candidate_"+tag+".txt")
            attempts[g,r]=dict(slot=s,enter=start,read=reading[1],decision=decision[1],
                               leave=leave[1],status=decision[0],ticks=n)
            pos+=4+n
    for prefix,expected in [("candidate",candidates),("entered",entries)]:
        check({p.name for p in path.glob(prefix+"_*.txt")}==expected, "Extra or missing publication")
    return mode, build, context, marker, logs, attempts


def inspect(path, ref):
    mode, build, _, marker, logs, attempts = evidence(path, ref)
    marker("witnessed",1)
    if mode==2:
        check(len((path/"witness.txt").read_text().strip())==12 and not (path/"gap.txt").exists(),
              "Invalid damaged witness control")
        marker("blocked",1)
        marker("epoch",1)
        marker("queue","1:3:8")
        marker("finish","blocked")
    else:
        check(not (path/"blocked.txt").exists(), "Unexpected halt")
        marker("witness","1:3:8:urgent0")
        marker("epoch",2)
        marker("queue","2:-1:-1")
        marker("gap","1:2")
        marker("finish","verified")
    return dict(build=build, **verify(mode, list(map(event,logs[10][1:])),
                                      list(map(event,logs[11][1:])), attempts))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("reference",type=Path)
    cli.add_argument("runs",nargs="+",type=Path)
    args=cli.parse_args()
    base=references(args.reference)
    print(json.dumps([inspect(path,base) for path in args.runs],indent=2))
