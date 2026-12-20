"""WARM-19. Reconcile each writer's timing with the independent WARM-18 verifier."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from statistics import median

from journal_report import inspect as verify_run
from recover_report import seal
from stage_report import check, read, references

STAGES = ("opening","setup","begin","verify","write","commit","closing")


def audit_marker(raw, context, tip):
    prefix = f"{context}:audited:{tip}:"
    value = raw.split("|",1)[0].split(":")[-1]
    check(re.fullmatch(r"[0-9]+",value) and raw == seal(prefix+value), "Wrong final audit")
    return int(value)


def reconcile(rows, traces, windows):
    check(len(rows)==49 and set(traces)==set(range(12)), "Incomplete trace set")
    samples, last, pairs, reader_opens = {}, {}, {}, []
    for actor, stream in traces.items():
        for row in stream:
            check(len(row)==16, "Malformed SQL sample")
            seq, owner, op, g, s, r, anchor, fresh, *numbers = row
            seq = int(seq)
            check(1<=seq<=49 and seq not in samples and seq>last.get(actor,0), "Wrong sequence")
            entry, body = rows[seq-1]
            fields = body.split("|",1)[0].split(":")
            check(entry==seq and owner==str(actor) and fields[3:8]==[op,g,s,r,owner],
                  "Timing not bound to journal")
            opened = actor<10 or op=="open"
            prior = 0 if opened else last.get(actor)
            check(fresh==str(int(opened)) and prior is not None and anchor==str(prior),
                  "Missing full check or stale anchor")
            values = list(map(int,numbers))
            check(min(values)>=0 and sum(values[:-1])==values[-1], "Unbalanced operation time")
            stages = dict(zip(STAGES,values[:-1]))
            if actor<10:
                reader_opens.append(stages["opening"])
            samples[seq] = (opened,prior,stages)
            last[actor] = seq
            if actor==11 and op in ("verdict","release"):
                key = f"{g}_{s}_{r}"
                pair = pairs.setdefault(key,[])
                check(op==("verdict" if not pair else "release") and len(pair)<2,
                      "Combined or reordered decisions")
                pair.append((seq,values[-1],stages))
    check(len(samples)==49 and len(pairs)==10 and set(pairs)==set(windows), "Missing SQL timings")
    for tag, pair in pairs.items():
        check(len(pair)==2 and pair[1][0]==pair[0][0]+1 and
              sum(x[1] for x in pair)<=windows[tag], "Pair outside verdict window")
    fresh = [x["opening"] for opened,_,x in samples.values() if opened]
    check(len(fresh)==14 and len(reader_opens)==12, "Unexpected number of connections")
    times = {key:[sum(x[2][key] for x in pair) for pair in pairs.values()] for key in STAGES}
    return dict(transactions=len(samples),opens=len(fresh),reused=len(samples)-len(fresh),
                reader_open_total_us=sum(reader_opens),reader_open_median_us=median(reader_opens),
                reader_open_max_us=max(reader_opens),total_us=sum(sum(x.values()) for _,_,x in samples.values()),
                opening_median_us=median(fresh),takeover_verify_us=samples[7][2]["verify"],
                replayed_rows=sum(i-1-prior for i,(_,prior,_) in samples.items()),
                stage_sums_us={key:sum(x[key] for _,_,x in samples.values()) for key in STAGES},
                pair_medians_us={key:median(nums) for key,nums in times.items()},
                pair_sums_us={key:sum(nums) for key,nums in times.items()})


def inspect(path,ref):
    stats = verify_run(path,ref)
    with closing(sqlite3.connect((path/"grants.sqlite").resolve().as_uri()+"?mode=ro",uri=True)) as db:
        rows = db.execute("SELECT seq,body FROM events ORDER BY seq").fetchall()
        tip, = db.execute("SELECT tip FROM head WHERE id=1").fetchone()
        triggers = set(db.execute("SELECT name,tbl_name FROM sqlite_master WHERE type='trigger'"))
        check(triggers=={(k,"events") for k in ("keep_row","keep_event","next_row")},
              "Missing append-only guards")
    context = (path/"ready_0.txt").read_text().split(":")[0]
    stats["final_verify_us"] = audit_marker((path/"audited.txt").read_text().strip(),context,tip)
    check({f"sql_{r}.tsv" for r in range(12)}=={p.name for p in path.glob("sql_*.tsv")},
          "Extra or missing writer")
    traces = {r:read(path/f"sql_{r}.tsv") for r in range(12)}
    windows = {}
    for file in path.glob("cost_*.tsv"):
        lines = read(file)
        i = next(i for i,row in enumerate(lines) if row[2]=="log_verify")
        windows[file.stem[5:]] = int(lines[i][3])-int(lines[i-1][3])-int(lines[i-1][4])
    check(sum(windows.values())==stats["commit_windows_us"], "Window sum differs")
    stats.update(reconcile(rows,traces,windows))
    return stats


def compare(ref,baseline,run):
    old, new = verify_run(baseline,ref), inspect(run,ref)
    check(old["build"]==new["build"] and not (baseline/"audited.txt").exists()
          and not list(baseline.glob("sql_*.tsv")), "Wrong baseline")
    fields = ("hold_median_us","hold_max_us","locked_median_us","locked_us",
              "commit_window_median_us","commit_windows_us","complete_ms")
    return dict(measured=new,baseline={k:old[k] for k in fields},
                change_pct={k:round((new[k]/old[k]-1)*100,2) if old[k] else None for k in fields})


if __name__=="__main__":
    cli = argparse.ArgumentParser()
    for arg in ("reference","previous","run"):
        cli.add_argument(arg, type=Path)
    args = cli.parse_args()
    print(json.dumps(compare(references(args.reference),args.previous,args.run),indent=2))
