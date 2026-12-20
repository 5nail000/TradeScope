"""WARM-12. Verify actual candidate bytes and each pre-admission decision against LOAD-03."""
import argparse
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from recover_report import TIERS, check, event, evidence, references
from scale_report import FIRST, LAST


def serialize(rows):
    return "".join("\t".join(row)+"\r\n" for row in rows).encode("ascii")


def digest(body):
    return sha256(body).hexdigest().upper()


def mutation(mode, gen, r, rows, received):
    """Compare exact bytes, including ordinal within one ms, then verify the injected delta."""
    actual = received.decode("ascii").splitlines()
    actual = [line.split("\t") for line in actual]
    check(serialize(actual)==received and len(actual)==len(rows)
          and all(len(row)==7 for row in actual), "Malformed candidate")
    fault = mode==1 and gen==1 and r<8
    if not fault:
        check(actual==rows, "Unexpected change")
        return
    expected=[row.copy() for row in rows]
    if r==0:
        diff=Decimal(rows[1][1])-Decimal(actual[1][1])
        check(abs(diff-Decimal("0.00001"))<Decimal("1e-14"), "Wrong price change")
        expected[1][1]=actual[1][1]
    elif r==1:
        check(rows[111][0]==rows[112][0], "Not a same-ms swap")
        expected[111],expected[112]=expected[112],expected[111]
    elif r==2:
        expected[1][4]=str(int(rows[1][4])^2)
    elif r==3:
        expected[1]=rows[0]
    elif r==4:
        expected[1],expected[2]=expected[2],expected[1]
    elif r==5:
        expected[1][5]=str(int(rows[1][5])+1)
    elif r==6:
        expected[1][0]=str(int(rows[1][0])+1)
    elif r==7:
        check(rows[278][0]==rows[279][0],"Not a same-ms duplicate")
        expected[279]=rows[278]
    check(actual==expected and actual!=rows, "Incorrect injected fault")


def check_candidate(path, ref, marker, mode, g, s, r):
    key=f"{g}_{s}_{r}"
    symbol=list(ref)[r]
    rows=ref[symbol]
    payload=(path/f"data_{key}.tsv").read_bytes()
    mutation(mode,g,r,rows,payload)
    actual=digest(payload)
    binding=f"{key}:{symbol}:{FIRST}:{LAST}:{len(rows)}:"
    proof=binding+actual
    reason=0 if actual==digest(serialize(rows)) else 4
    if mode==2 and r==0:
        if g==1:
            proof=binding+actual[1:]+actual[0]
            reason=3
        else:
            proof=f"1_{s}_{r}:"+binding.split(":",1)[1]+actual
            reason=2
    marker("offer_"+key,proof)
    verdict="rejected" if reason else "verified"
    marker(verdict+"_"+key,f"{reason}:{binding}{actual}")
    return reason,verdict


def inspect(path,ref,*,split=False):
    mode,build,_,marker,logs,attempts=evidence(path,ref,integrity=True)
    check(mode in range(5 if split else 3), "Unknown mode")
    n=2 if mode in (1,2,3) else 1
    marker("epoch",n)
    marker("queue",f"{n}:-1:-1")
    if n==2:
        marker("gap","1:2")
    else:
        check(not (path/"gap.txt").exists(),"Unexpected gap")
    check(not (path/"blocked.txt").exists(),"Blocked run")
    marker("finish","incomplete" if mode==2 else "verified")
    history=[event(row) for row in logs[10][1:]]
    check(all(a[1]<=b[1] for a,b in zip(history,history[1:])),"Clock regression")
    timing={}
    if split:
        from split_timing import extract
        history,timing=extract(path,ref,mode,marker,history,attempts)
    keys=set()
    files=set()
    counts=[]
    durations=[]
    failures=[]
    tiers=(0,*TIERS[1:])
    pos=0
    if mode==3:
        keys.add((1,0))
        files.update(("data_1_0_0.tsv","offer_1_0_0.txt"))
    for gen in range(2 if mode==3 else 1,n+1):
        check(history[pos][0]=="round" and history[pos][2:]==(gen,-1,-1,0),"Wrong generation")
        pos+=1
        slots={}
        granted=set()
        accepted=set()
        for _ in range(20):
            op,t,g,s,r,value=history[pos]
            pos+=1
            check(g==gen and s in (0,1) and r in range(10), "Wrong identity")
            a=attempts[g,r]
            check(a["slot"]==s and a["status"]=="candidate" and
                  a["enter"]<=a["read"]<=a["decision"]<=a["leave"], "Wrong worker")
            if op=="grant":
                remaining=set(range(10))-granted
                check(s not in slots and r in remaining and a["enter"]>=t and value==tiers[r]
                      and r==min(remaining,key=lambda k:(tiers[k],k)), "Bad grant")
                granted.add(r)
                slots[s]=r
                keys.add((g,r))
                continue
            check(op=="verify" and slots.pop(s,None)==r and a["leave"]<=t and value>=0,
                  "Missing pre-admission check or active owner")
            durations.append(value)
            reason,verdict=check_candidate(path,ref,marker,mode,g,s,r)
            tag=f"{g}_{s}_{r}"
            files.update((f"data_{tag}.tsv",f"offer_{tag}.txt",f"{verdict}_{tag}.txt"))
            action=history[pos]
            pos+=1
            check(action[0]==("reject" if reason else "accept") and
                  action[2:]==(g,s,r,reason or a["ticks"]), "Incorrect decision")
            if reason:
                failures.append([gen,r,reason])
            else:
                accepted.add(r)
        check(not slots and len(granted)==10 and history[pos][0]=="summary" and
              history[pos][2:]==(gen,-1,-1,len(accepted)), "Incomplete round")
        counts.append(len(accepted))
        pos+=1
    check(counts==([10],[2,10],[9,9],[10],[10])[mode] and keys==set(attempts), "Unexpected readiness")
    check(pos==len(history)-1 and history[pos][0]==("incomplete" if mode==2 else "complete") and
          history[pos][2:]==(n,-1,-1,counts[-1]), "False completion")
    check(files=={p.name for p in path.iterdir() if p.name.startswith(
          ("data_","offer_","verified_","rejected_"))}, "Unexpected result files")
    return dict(mode=mode,build=build,accepted=counts,rejected=failures,checks=len(durations),
                median_us=median(durations),max_us=max(durations),
                rows=sum(a["ticks"] for a in attempts.values()),**timing)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--split",action="store_true",help="WARM-13 lock timings and rotation")
    cli.add_argument("reference",type=Path)
    cli.add_argument("runs",nargs="+",type=Path)
    args=cli.parse_args()
    base=references(args.reference)
    print(json.dumps([inspect(path,base,split=args.split) for path in args.runs]))
