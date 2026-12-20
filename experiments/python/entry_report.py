"""WARM-20. Match reader admission clocks to journal events, including one stale notice."""
import argparse
import json
from pathlib import Path
from statistics import median

from recover_report import seal
from stage_report import check, read, references
from tail_report import inspect as verify_run

PROBE = (8,1,0)


def summary(samples):
    return dict(n=len(samples),sum_us=sum(samples),median_us=median(samples),max_us=max(samples))


def reader_sql(path):
    return {role:read(path/f"sql_{role}.tsv") for role in range(10)}


def match_entries(entries, sql):
    """The two independent traces use one monotonic microsecond clock per role."""
    check(set(entries)==set(sql)==set(range(10)), "Missing role")
    samples, tags, refused, seen = [], set(), [], set()
    for role, stream in entries.items():
        prev = 0
        expected = iter(sql[role])
        for row in stream:
            check(len(row)==12, "Invalid entry shape")
            r,g,s,seq,start,opened,configured,locked,begin,end,unlock,done = map(int,row)
            check(r==role and g in (1,2) and s in (0,1) and (g,r) not in seen,
                  "Role or generation mismatch")
            seen.add((g,r))
            tag = f"{g}_{s}_{r}"
            tags.add(tag)
            check(0<=prev<=start<=opened<=configured<=locked<=unlock<=done, "Nonmonotone entry")
            prev = done
            if (r,g,s)==PROBE:
                check(seq==begin==end==0 and not refused, "Stale connection reached SQL")
                refused.append(dict(open_us=opened-start,wait_us=locked-configured,hold_us=unlock-locked))
                continue
            check(0<seq<=49 and locked<=begin<=end<=unlock, "Invalid lock interval")
            actual = next(expected,None)
            check(actual and actual[:8]==list(map(str,(seq,r,"enter",g,s,r,0,1))),
                  "Missing or misbound journal admission")
            opening,setup,*parts,total = map(int,actual[8:])
            check(len(parts)==5 and min(opening,setup,*parts)>=0 and
                  (opening,setup,sum(parts),total)==(opened-start,configured-opened,
                  end-begin,configured-start+end-begin), "SQL and entry clocks differ")
            samples.append(dict(open=opening,prepare=configured-start,wait=locked-configured,
                                admission=begin-locked,inside_sql=end-begin,after_sql=unlock-end,
                                hold=unlock-locked,close_gate=done-unlock,elapsed=done-start))
        check(next(expected,None) is None, "Unmeasured admission")
    check(seen=={(1,0),(1,3),(1,8)}|{(2,i) for i in range(10)} and len(refused)==1
          and len(samples)==12, "Incomplete stale probe or missing samples")
    return {k:summary([s[k] for s in samples]) for k in samples[0]},tags,refused[0]


def check_notices(path, tags):
    context = (path/"ready_0.txt").read_text().split(":")[0]
    def marker(key,value):
        body = seal(f"{context}:{key}:{value}")
        check((path/(key+".txt")).read_bytes()==(body+"\r\n").encode("ascii"),
              "Missing or invalid witness: "+key)
    check({f"notice_{tag}.txt" for tag in tags}=={p.name for p in path.glob("notice_*.txt")},
          "Extra or missing notice")
    for tag in tags:
        marker("notice_"+tag,"probe" if tag=="1_0_8" else "1")
    marker("pending_8","1_0_8")
    marker("refused_8","1_0_8:2")
    check(not any((path/(prefix+"_1_0_8"+extension)).exists() for prefix,extension in
              (("data",".tsv"),("entered",".txt"),("candidate",".txt"),("offer",".txt"),
               ("verified",".txt"),("rejected",".txt"))), "False hint published a result")


def inspect(path,ref):
    stats = verify_run(path,ref)
    check({p.name for p in path.glob("entry_*.tsv")}=={f"entry_{i}.tsv" for i in range(10)},
          "Unexpected reader files")
    entries = {i:read(path/f"entry_{i}.tsv") for i in range(10)}
    measurements,tags,probe = match_entries(entries,reader_sql(path))
    check_notices(path,tags)
    check(measurements["open"]["sum_us"]==stats["reader_open_total_us"], "Opening sum mismatch")
    stats["entry"] = measurements
    stats["probe"] = probe
    return stats


def compare(ref,baseline,run):
    check(not list(baseline.glob("entry_*.tsv")), "Not the WARM-19 baseline")
    old, new = verify_run(baseline,ref), inspect(run,ref)
    check(old["build"]==new["build"] and old["ticks"]==new["ticks"], "Different conditions")
    # The control did not time the gate itself. Only compare matching SQL work under it.
    inside = summary([int(row[-1]) for stream in reader_sql(baseline).values() for row in stream])
    check(inside["n"]==12 and inside["sum_us"]>0, "Invalid baseline")
    fields = ("hold_median_us","hold_max_us","locked_us","complete_ms","acquire_ms","round_ms")
    return dict(previous_reader_sql_inside=inside,measured=new,
                previous_dispatcher={k:old[k] for k in fields},
                reader_sql_change_pct=round(100*(new["entry"]["inside_sql"]["sum_us"]/inside["sum_us"]-1),2))


if __name__=="__main__":
    cli = argparse.ArgumentParser()
    for arg in ("reference","previous","run"):
        cli.add_argument(arg, type=Path)
    args = cli.parse_args()
    print(json.dumps(compare(references(args.reference),args.previous,args.run),indent=2))
