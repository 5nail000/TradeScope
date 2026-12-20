"""BURST-08. Compare late, partial and absent source repeats after recorded overflow."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from burst_buffer import RESERVE, setup
from burst_compact import bounds, initialize
from burst_dedup import prepare
from burst_gaps import GapProducer, prepare_archive, reclaim, reconcile
from burst_index_report import footprint, source
from burst_parallel import Scope, send_one
from burst_store import BATCH, audit, database
from delivery import SMALL, TRADE
from stage_report import check


def run(repeated, frequency=None):
    control = source(4)
    scope = Scope("gap-run", len(control), len(control))
    rejected, sent, delivered, retries = set(), [], [], []
    issued = retired = 0
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        queue, receiver = folder/"active.sqlite", folder/"inbox.sqlite"
        setup(folder, scope, SMALL)
        with database(queue) as db:
            prepare(db)
            initialize(db, scope)
            prepare_archive(db, scope)
        for start in range(0, len(control), 16*BATCH):
            with database(queue) as db, database(receiver) as inbox:
                writer = GapProducer(db, scope, 512)
                for offset in range(start, start+16*BATCH, BATCH):
                    block = control[offset:offset+BATCH]
                    refuse = offset == 0 or (frequency and (offset//BATCH) % frequency == 0)
                    if refuse:
                        with db:
                            db.execute("UPDATE budget SET capacity=?", (RESERVE+1,))
                    for event in block:
                        writer.push(event)
                    issued += 1
                    frame = send_one(db, inbox, scope, TRADE)
                    if refuse:
                        check(frame is None, "Refusal not forced")
                        rejected.update(e.seq for e in block)
                        retries.extend(block[:repeated])
                        with db:
                            db.execute("UPDATE budget SET capacity=?", (SMALL,))
                    else:
                        check(frame.number == issued, "Wrong packet ordinal")
                        sent.append((frame.number, frame.raw))
                        delivered.extend(block)
                retired += reclaim(db, scope)
        with database(queue) as db, database(receiver) as inbox:
            writer = GapProducer(db, scope, 512)
            indexed = {int(row[0]) for row in db.execute("SELECT seq FROM seen WHERE accepted_n IS NULL")}
            check(bounds(db, scope)[0] >= 1 and indexed <= rejected and
                  indexed.isdisjoint(range(1, BATCH+1)),
                  "Original rejection not reclaimed")
            check(reconcile(db, inbox, scope)["missing"] == rejected, "Silent gap before replay")
            for start in range(0, len(retries), BATCH):
                block = retries[start:start+BATCH]
                for event in block:
                    writer.push(event)
                writer.flush()
                frame = send_one(db, inbox, scope, TRADE)
                issued += 1
                check(frame.number == issued, "Retry reused a number")
                sent.append((frame.number, frame.raw))
                delivered.extend(block)
            retired += reclaim(db, scope)
        with database(queue) as db, database(receiver) as inbox:
            GapProducer(db, scope, 512)
            check(bounds(db, scope) == (retired, issued), "Checkpoint mismatch")
            received = audit(inbox, scope, sent)
            check(received == delivered, "Different received events")
            status = reconcile(db, inbox, scope)
            expected = {e.seq for e in retries}
            check(status == {"matched": expected, "missing": rejected-expected, "conflict": set()},
                  "Wrong gap report")
            check({e.seq for e in received} | status["missing"] == set(range(1, len(control)+1)),
                  "Unexplained loss")
            retained = db.execute("SELECT COUNT(*) FROM frames WHERE lane=?", (TRADE,)).fetchone()[0]
            count = db.execute("SELECT COUNT(*) FROM refusals").fetchone()[0]
            check(count*BATCH == len(rejected) and retained == issued-retired, "Wrong evidence")
        return dict(refusals=count, still_indexed=len(indexed), matched=len(expected), missing=len(status["missing"]),
                    received=len(received), retired=retired, retained=retained,
                    queue=footprint(queue), receiver=footprint(receiver))


if __name__ == "__main__":
    print(json.dumps([run(64), run(32), run(0), run(32, 8)], indent=2))
