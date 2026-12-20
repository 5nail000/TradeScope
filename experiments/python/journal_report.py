"""WARM-18. Independent read-only SQLite replay and comparison with all twelve chart logs."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from statistics import median

from cost_report import isolation
from grant_journal import Catalog, PRIORITIES, State
from integrity_report import FIRST, LAST, digest, serialize
from prefetch_report import operations
from recover_report import event, evidence, seal
from stage_report import check, read, references


def ledger(rows, head, catalog):
    """Check MQL checksums, then feed the WARM-17 transition checker independently."""
    state = State(catalog.scope,catalog.scope.assignment)
    tip = catalog.context
    dispatch = {10:[],11:[]}
    for seq, body in rows:
        check(seq == state.seq+1 and type(body) is str, "Noncontiguous log")
        line = body.split("|",1)[0]
        parts = line.split(":")
        check(body == seal(line) and len(parts)==10 and parts[:3]==[catalog.context,str(seq),tip],
              "Broken link or context")
        tip = digest(body.encode("ascii"))
        kind = parts[3]
        g,s,r,actor,token = map(int,parts[4:9])
        check(list(map(str,(g,s,r,actor,token)))==parts[4:9] and g in (1,2), "Bad fields")
        proof = parts[9]
        check(kind=="verdict" or proof=="-", "Unexpected payload")
        if kind=="open":
            check((s,r,token,actor)==(-1,-1,0,9+g) and seq==(1 if g==1 else 7), "Wrong opener")
            if g==2:
                check(set(state.owners)=={0,1} and len(state.receipts)==1 and
                      state.owners[0] in state.receipts and state.owners[1] in state.entered and
                      not state.ready, "Wrong crash boundary")
            state.apply(["open",g])
            continue
        check(s in (0,1) and r in range(10), "Wrong slot or role")
        check(actor==(r if kind=="enter" else 9+state.epoch), "Wrong writer")
        if kind=="grant":
            check(token==seq and g==state.epoch, "Wrong grant token")
            state.apply(["grant",s,r])
            dispatch[actor].append((kind,g,s,r))
            continue
        t = state.owners.get(s)
        check(t and (t.role,t.epoch,t.ordinal)==(r,g,token), "Stale grant")
        if kind=="verdict":
            check(proof==catalog.hashes[r], "Unverified bytes")
            state.apply([kind,s,token,0,proof])
            dispatch[actor].append((kind,g,s,r))
        else:
            check(kind in ("enter","release","retire"), "Unknown event")
            if kind=="retire":
                check((seq,s,r) in ((8,0,0),(9,1,3)), "Wrong retirement")
            state.apply([kind,s,token])
    check(head==[(1,49,tip)] and state.seq==49 and not state.owners and
          state.ready==set(range(10)) and len(state.receipts)==11 and len(state.entered)==12,
          "Incomplete journal or bad head")
    return dispatch


def inspect(path,ref):
    prior = isolation(path,journal=True)
    mode,build,context,marker,logs,attempts = evidence(path,ref,integrity=True,journal=True)
    check(mode==0 and set(attempts)=={(1,0),(1,3)}|{(2,i) for i in range(10)}, "Wrong readers")
    catalog = Catalog(context,tuple(ref),tuple(map(len,ref.values())),
                      tuple(digest(serialize(v)) for v in ref.values()))
    uri = (path/"grants.sqlite").resolve().as_uri()+"?mode=ro"
    with closing(sqlite3.connect(uri,uri=True)) as db:
        check(db.execute("PRAGMA integrity_check").fetchall()==[("ok",)], "Broken SQLite")
        dispatch = ledger(db.execute("SELECT seq,body FROM events ORDER BY seq"),
                          db.execute("SELECT * FROM head").fetchall(),catalog)
    for name,value in (("epoch",2),("gap","1:2"),("queue","2:-1:-1"),
                       ("recovered","1:0:3:6:2"),("finish","verified")):
        marker(name,value)
    check(not (path/"blocked.txt").exists(), "Unexpected block")
    files = set()
    for (g,r),a in attempts.items():
        s = a["slot"]
        tag = f"{g}_{s}_{r}"
        symbol = catalog.symbols[r]
        check(a["status"]=="candidate" and a["enter"]<=a["read"]<=a["decision"]<=a["leave"],
              "Invalid candidate")
        check((path/f"data_{tag}.tsv").read_bytes()==serialize(ref[symbol]), "Modified payload")
        proof = f"{tag}:{symbol}:{FIRST}:{LAST}:{catalog.counts[r]}:{catalog.hashes[r]}"
        marker("offer_"+tag,proof)
        files.update((f"data_{tag}.tsv",f"offer_{tag}.txt"))
        if g==2 or r==0:
            marker("verified_"+tag,"0:"+proof)
            files.add("verified_"+tag+".txt")
    primary, reserve = ([event(row) for row in logs[actor][1:]] for actor in (10,11))
    for log in (primary,reserve):
        check(all(a[1]<=b[1] for a,b in zip(log,log[1:])), "Nonmonotone clock")
    check([x[0] for x in primary]==["round","grant","grant","fault_verdict"] and
          primary[0][2:]==(1,-1,-1,0) and primary[-1][2:]==(1,0,0,catalog.counts[0]),
          "Wrong primary exit")
    check(dispatch[10]==[("grant",1,0,0),("grant",1,1,3),("verdict",1,0,0)], "Wrong old verdict")
    fault = primary[-1][1]
    for s,r in enumerate((0,3)):
        a = attempts[1,r]
        check(primary[1+s][2:]==(1,s,r,PRIORITIES[r]) and a["slot"]==s and
              primary[1+s][1]<=a["enter"]<=a["leave"]<=fault, "Old reader chronology")
    check(reserve[0][0]=="acquired" and reserve[0][2:]==(1,-1,-1,0) and reserve[0][1]>=fault
          and reserve[1][0]=="round" and reserve[1][2:]==(2,-1,-1,0), "Bad takeover")
    pos = 2
    holds, totals, verdicts, commit_windows = [], [], [], []
    active = {}
    for kind,g,s,r in dispatch[11]:
        op,time,gen,slot,role,value = reserve[pos]
        check((g,s,r)==(gen,slot,role), "Trace diverges from SQLite")
        a = attempts[g,r]
        check(a["slot"]==s, "Different physical slot")
        if kind=="grant":
            check(op=="grant" and value==PRIORITIES[r] and time<=a["enter"], "Invalid grant")
            active[s] = r
            pos += 1
            continue
        check(op=="verify" and a["leave"]<=time and value>=0, "Invalid verdict")
        accepted = reserve[pos+1]
        check(accepted[0]=="accept" and accepted[2:]==(g,s,r,catalog.counts[r]), "Wrong acceptance")
        times = reserve[pos+2:pos+6]
        check([x[0] for x in times]==["before","payload","wait","after"] and
              all(x[2:5]==(g,s,r) and x[5]>=0 for x in times), "Bad intervals")
        before,outside,_,after = (x[5] for x in times)
        tag = f"{g}_{s}_{r}"
        name = f"cost_{tag}.tsv"
        files.add(name)
        trace = read(path/name)
        operations(trace,tag,other=active.get(0),
                   bounds=dict(before=before,outside=outside,after=after),verify_us=value)
        # Includes closing the payload handle, the two DB writes and surrounding code.
        index = next(j for j,row in enumerate(trace) if row[2]=="log_verify")
        previous = trace[index-1]
        check(previous[2]=="write_verified_"+tag, "Unbound commit window")
        commit_windows.append(int(trace[index][3])-int(previous[3])-int(previous[4]))
        holds.append(max(before,after))
        totals.append(before+after)
        verdicts.append(value)
        del active[s]
        pos += 6
    check(pos+2==len(reserve) and [x[0] for x in reserve[pos:]]==["summary","complete"]
          and all(x[2:]==(2,-1,-1,10) for x in reserve[pos:]), "False completion")
    check(files=={p.name for p in path.iterdir() if p.name.startswith(
        ("data_","offer_","verified_","rejected_","cost_"))}, "Unexpected evidence")
    return dict(build=build,prior=prior,entries=49,archived_verdicts=1,fresh=len(holds),
                ticks=sum(catalog.counts),all_rows=sum(a["ticks"] for a in attempts.values()),
                acquire_ms=reserve[0][1]-fault,round_ms=reserve[1][1]-fault,
                complete_ms=reserve[-1][1]-fault,hold_median_us=median(holds),
                hold_max_us=max(holds),locked_median_us=median(totals),locked_us=sum(totals),
                through_verdict_median_us=median(verdicts),
                commit_window_median_us=median(commit_windows),commit_windows_us=sum(commit_windows))


if __name__=="__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("reference",type=Path)
    cli.add_argument("run",type=Path)
    args = cli.parse_args()
    print(json.dumps(inspect(args.run,references(args.reference)),indent=2))
