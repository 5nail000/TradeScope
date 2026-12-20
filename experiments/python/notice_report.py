"""WARM-21. Validate a saved WARM-20 archive, then inject notice failures offline."""
import argparse
from contextlib import closing, ExitStack
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from entry_report import inspect
from grant_journal import Catalog, create, dispatch, read_state
from integrity_report import serialize
from journal_report import ledger
from notice_recovery import Notice, receive, repair
from stage_report import check, references
from verdict_recovery import digest

MODES = ("control", "lost", "duplicate", "delayed")


def commands(rows, head, catalog):
    # Validate the exact immutable input before projecting it into model operations.
    ledger(rows, head, catalog)
    for _, body in rows:
        parts = body.split("|", 1)[0].split(":")
        yield parts[3], *map(int, parts[4:7]), int(parts[8])


def simulate(catalog, events, evidence, mode):
    check(mode in MODES, "Unknown delivery mode")
    visible, delayed = set(), []
    active = {}
    epoch = repaired = refused = 0

    def reject(notice):
        with receive(leader, queue, notice.role, notice) as result:
            check(result is None, "Duplicate or stale notice admitted a reader")

    with TemporaryDirectory() as tmp, ExitStack() as authority:
        folder = Path(tmp)
        create(folder, catalog)
        for seq, (kind, gen, slot, role, token) in enumerate(events, 1):
            if kind == "open":
                authority.close()
                leader = authority.enter_context(dispatch(folder, catalog, epoch))
                epoch = gen
                check(epoch == leader.epoch, "Wrong epoch")
            elif kind == "grant":
                ticket = leader.grant(slot)
                check((ticket.epoch, ticket.role, ticket.ordinal) == (gen, role, token),
                      "Replayed grant diverged")
                active[slot] = ticket
                if mode in ("control", "duplicate"):
                    visible.add(Notice.for_owner(ticket))
                # Independent dispatcher turn immediately after publishing the queue.
                # Scan both slots without consulting any future entrance records.
                queue = (epoch, *(active[s].role if s in active else -1 for s in (0, 1)))
                before = read_state(folder, catalog)
                for s in (0, 1):
                    if repair(leader, queue, s, visible):
                        repaired += 1
                        check(not repair(leader, queue, s, visible), "Repeated repair")
                check(read_state(folder, catalog) == before, "Repair changed the journal")
            else:
                ticket = active[slot]
                check((ticket.epoch, ticket.role, ticket.ordinal) == (gen, role, token),
                      "Event targets a different owner")
                if kind == "enter":
                    queue = (epoch, *(active[s].role if s in active else -1 for s in (0, 1)))
                    notice = Notice.for_owner(ticket)
                    if mode == "delayed" and epoch == 2 and delayed:
                        for old in delayed:
                            reject(old)
                            refused += 1
                        delayed.clear()
                    check(notice in visible, "Reader not notified")
                    with receive(leader, queue, role, notice) as result:
                        check(result == ticket, "Reader missed its assignment")
                    if mode == "duplicate" or (mode == "delayed" and epoch == 2):
                        reject(notice)
                        refused += 1
                    elif mode == "delayed":
                        delayed.append(notice)
                elif kind == "verdict":
                    check(leader.decide(ticket, evidence(ticket)), "Repeated verdict")
                else:
                    check(kind in ("release", "retire"), "Unknown event")
                    leader.release(ticket)
                    del active[slot]
            state = read_state(folder, catalog)
            check(state.seq == seq and state.owners == active and state.epoch == epoch,
                  "Replay changed durable order or slot ownership")
        check(not delayed and state.seq == 49 and not active and len(state.entered) == 12
              and len(state.receipts) == 11 and state.ready == set(range(10)), "Incomplete replay")
        check(repaired == (12 if mode in ("lost", "delayed") else 0)
              and refused == (12 if mode in ("duplicate", "delayed") else 0), "Injection missed")
        return dict(entries=state.seq, entrances=len(state.entered), repaired=repaired,
                    refused=refused, ready=len(state.ready)), state.head


def compare(catalog, rows, head, evidence):
    events = tuple(commands(rows, head, catalog))
    results = {}
    tips = set()
    for mode in MODES:
        results[mode], tip = simulate(catalog, events, evidence, mode)
        tips.add(tip)
    check(len(tips) == 1, "Delivery changed the model journal")
    return dict(same_model_head=True, scenarios=results)


def report(ref, path):
    inspect(path, ref)
    context = (path/"ready_0.txt").read_text().split(":")[0]
    catalog = Catalog(context, tuple(ref), tuple(map(len, ref.values())),
                      tuple(digest(serialize(v)) for v in ref.values()))
    uri = (path/"grants.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        rows = db.execute("SELECT seq,body FROM events ORDER BY seq").fetchall()
        head = db.execute("SELECT * FROM head").fetchall()

    def evidence(ticket):
        tag = f"{ticket.epoch}_{ticket.slot}_{ticket.role}"
        files = {f"{kind}_{tag}": (path/f"{kind}_{tag}.txt").read_bytes()
                 for kind in ("entered", "candidate", "offer", "verified")}
        files["data_"+tag] = (path/f"data_{tag}.tsv").read_bytes()
        return files

    return compare(catalog, rows, head, evidence)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("reference", type=Path)
    cli.add_argument("run", type=Path)
    args = cli.parse_args()
    print(json.dumps(report(references(args.reference), args.run), indent=2))
