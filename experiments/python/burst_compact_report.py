"""BURST-07. Independent control, repeated cleanup, and a cold restart with a lost ACK."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from burst_buffer import RESERVE, confirm, pin, receive, setup
from burst_compact import CompactProducer, bounds, compact, initialize
from burst_dedup import prepare
from burst_index_report import footprint, source
from burst_parallel import Scope, send_one
from burst_store import BATCH, audit, database
from delivery import SMALL, TRADE
from protocol_lab import Reject
from stage_report import check


def run(clean, overflow=False):
    events = source(4)
    scope = Scope("compact", len(events), len(events))
    retired = 0
    sent = []
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        setup(folder, scope, SMALL)
        queue, receiver = folder/"active.sqlite", folder/"inbox.sqlite"
        with database(queue) as db:
            prepare(db)
            initialize(db, scope)
            if overflow:
                # Model a single local refusal, followed by a real source repeat.
                with db:
                    db.execute("UPDATE budget SET capacity=?", (RESERVE+1,))
                writer = CompactProducer(db, scope, 512)
                for event in events[:BATCH]:
                    writer.push(event)
                check(db.execute("SELECT state FROM frames").fetchall() == [("overflow",)],
                      "Missing refusal")
                with db:
                    db.execute("UPDATE budget SET capacity=?", (SMALL,))
        for start in range(0, len(events), 16*BATCH):
            block = events[start:start+16*BATCH]
            with database(queue) as db, database(receiver) as inbox:
                writer = CompactProducer(db, scope, 512)
                for i, event in enumerate(block, 1):
                    writer.push(event)
                    if i % BATCH == 0 and i <= 13*BATCH:
                        head = send_one(db, inbox, scope, TRADE)
                        sent.append((head.number, head.raw))
                lost = pin(db, scope, TRADE)
                reply = receive(inbox, scope, lost)
                if clean:
                    retired += compact(db, scope)
            with database(queue) as db, database(receiver) as inbox:
                writer = CompactProducer(db, scope, 512)
                for event in block[-8*BATCH:]:
                    writer.push(event)
                check(writer.suppressed == 512, "Lost protected index")
                check(send_one(db, inbox, scope, TRADE) == lost, "Changed retry")
                sent.append((lost.number, lost.raw))
                next_frame = pin(db, scope, TRADE)
                try:
                    confirm(db, scope, lost, reply)
                except Reject:
                    pass
                else:
                    raise AssertionError("Late ACK accepted")
                check(pin(db, scope, TRADE) == next_frame, "Late ACK freed the next packet")
                for _ in range(2):
                    head = send_one(db, inbox, scope, TRADE)
                    sent.append((head.number, head.raw))
                check(pin(db, scope, TRADE) is None, "Unsent tail")
                if clean:
                    check(compact(db, scope) == 0, "Protected frame deleted")
        with database(queue) as db:
            writer = CompactProducer(db, scope, 512)
            issued = len(sent)+int(overflow)
            check(bounds(db, scope) == (retired, issued), "Incorrect checkpoint")
            retained = db.execute("SELECT COUNT(*) FROM frames WHERE lane=?", (TRADE,)).fetchone()[0]
            check(retained == (8 if clean and not overflow else issued) and
                  writer.number == issued and len(sent) == 128,
                  "Incorrect retention")
            check([n for n, _ in sent] == list(range(1+int(overflow), issued+1)), "Reused number")
        with database(receiver) as inbox:
            check(audit(inbox, scope, sent) == events, "Wrong events")
        return dict(clean=clean, overflow=overflow, retired=retired, retained=retained, unique=len(events),
                    packets=len(sent), queue=footprint(queue), receiver=footprint(receiver))


if __name__ == "__main__":
    print(json.dumps([run(False), run(True), run(True, overflow=True)], indent=2))
