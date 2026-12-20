"""WARM-17. Stream a WARM-15 trace, fork only its committed database at each boundary."""
import argparse
from collections import Counter
from contextlib import ExitStack
import csv
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from fence_restart import NAMES
from grant_journal import Catalog, PRIORITIES, create, dispatch, read_state, reading
from integrity_report import serialize
from recover_report import event, seal
from stage_report import check, references
from verdict_recovery import digest


def fork_prefix(folder, catalog, state):
    """No run folder or post-crash input is passed to the reserve.

    Snapshot only between state transactions. The leader file holds a read-only
    witness in a reserved transaction. The fork models all processes having exited.
    """
    with TemporaryDirectory() as tmp:
        clone = Path(tmp)
        for name in (*NAMES,"state"):
            filename = name+".sqlite"
            copyfile(folder/filename,clone/filename)
        check(read_state(clone,catalog)==state, "Wrong persisted prefix")
        with dispatch(clone,catalog,state.epoch) as reserve:
            cold = read_state(clone,catalog)
            check(cold.epoch==state.epoch+1 and not cold.ready and cold.owners==state.owners
                  and cold.receipts==state.receipts, "Incorrect takeover")
            for ticket in cold.owners.values():
                reserve.release(ticket)
            final = read_state(clone,catalog)
            check(not final.owners and not final.ready and final.receipts==state.receipts,
                  "Stale grant or duplicate receipt after takeover")


def stream(folder, catalog, events, result, *, audit=fork_prefix):
    counts = Counter()
    active = {}
    epoch = 0
    def saved(kind):
        state = read_state(folder,catalog)
        check(state.seq == sum(counts.values())+1, "Boundary was skipped")
        audit(folder,catalog,state)
        counts[kind] += 1

    with ExitStack() as authority:
        for op, _, gen, slot, role, value in events:
            if op == "round":
                check(gen==epoch+1, "Unexpected generation")
                authority.close()
                coordinator = authority.enter_context(dispatch(folder,catalog,epoch))
                epoch = gen
                saved("open")
                for ticket in active.values():
                    coordinator.release(ticket)
                    saved("retire")
                active.clear()
            elif op == "grant":
                check(epoch==gen and slot not in active and 0<=role<10 and value==PRIORITIES[role],
                      "Unexpected grant")
                ticket = coordinator.grant(slot)
                check(ticket.role == role, "Wrong priority")
                active[slot] = ticket
                saved("grant")
                # Simulate entrance after commit. This does not reproduce worker wall time.
                with reading(folder,catalog,ticket):
                    pass
                saved("enter")
            elif op in ("discard","verify","accept"):
                check(gen==epoch and slot in active and active[slot].role==role, "Wrong source role")
                ticket = active[slot]
                if op=="discard":
                    check(gen==1 and role==0 and value==5, "Unexpected discard")
                elif op=="verify":
                    check(coordinator.decide(ticket,result(ticket)), "Unexpected duplicate")
                    saved("verdict")
                else:
                    check(value==catalog.counts[role], "Wrong accepted count")
                    coordinator.release(ticket)
                    del active[slot]
                    saved("release")
            elif op in ("before","payload","wait","after","summary","complete","stop"):
                continue
            else:
                raise ValueError("Unexpected dispatcher event")
    return dict(counts)


def report(reference, path):
    context = (path/"ready_0.txt").read_text().split(":")[0]
    check((path/"ready_0.txt").read_text().strip()==seal(context+":ready_0:1"), "Wrong context")
    catalog = Catalog(context,tuple(reference),tuple(map(len,reference.values())),
                      tuple(digest(serialize(rows)) for rows in reference.values()))

    def result(ticket):
        tag = f"{ticket.epoch}_{ticket.slot}_{ticket.role}"
        files = {f"{kind}_{tag}":(path/f"{kind}_{tag}.txt").read_bytes()
                 for kind in ("entered","candidate","offer")}
        for kind in ("verified","rejected"):
            marker = path/f"{kind}_{tag}.txt"
            if marker.exists():
                files[marker.stem] = marker.read_bytes()
        files["data_"+tag] = (path/f"data_{tag}.tsv").read_bytes()
        return files

    with TemporaryDirectory() as tmp, (path/"worker_10.tsv").open(encoding="utf-8-sig",newline="") as src:
        folder = Path(tmp)
        create(folder,catalog)
        rows = csv.reader(src,delimiter="\t")
        first = next(rows)
        check(first[:3]==["start","10","3"] and first[-1]==catalog.symbols[0], "Not WARM-15")
        counts = stream(folder,catalog,map(event,rows),result)
        state = read_state(folder,catalog)
        check(counts == dict(open=2,grant=11,enter=11,retire=1,verdict=10,release=10)
              and state.epoch==2 and not state.owners and state.ready==set(range(10))
              and len(state.receipts)==10, "Incomplete replay")
        uses = Counter(ticket.slot for ticket in state.receipts)
        check(set(uses)=={0,1}, "Expected both slots")
        return dict(prefixes=state.seq,events=counts,confirmed=len(state.receipts),
                    slot_0=uses[0],slot_1=uses[1],ready=len(state.ready))


if __name__=="__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("reference",type=Path)
    cli.add_argument("run",type=Path)
    args = cli.parse_args()
    print(json.dumps(report(references(args.reference),args.run),indent=2))
