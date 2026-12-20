"""BURST-06. Compare closed SQLite files for one reproducible long synthetic stream."""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from burst import Ledger, fixture
from burst_buffer import Frame, append, pin, receive, setup
from burst_dedup import Producer, prepare
from burst_index import BoundedProducer
from burst_parallel import Scope, send_one
from burst_store import BATCH, audit, database, item, packet
from delivery import SMALL, TRADE
from protocol_lab import encode
from stage_report import check


def source(cycles):
    result = []
    for cycle in range(cycles):
        for event in fixture(2048):
            f = event.fact
            shifted = replace(f, position=f.position+cycle*256,
                              order=f.order+cycle*10000 if f.order else 0,
                              deal=f.deal+cycle*10000 if f.deal else 0)
            result.append(replace(event, seq=len(result)+1, fact=shifted))
    return result


def footprint(path):
    # Measure after closing the writer. Count only the main file in rollback mode.
    size = path.stat().st_size
    with database(path) as db:
        check(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "Broken file")
        page = db.execute("PRAGMA page_size").fetchone()[0]
        free = db.execute("PRAGMA freelist_count").fetchone()[0]
        check(db.execute("PRAGMA page_count").fetchone()[0]*page == size, "File size mismatch")
        check(db.execute("PRAGMA journal_mode").fetchone()[0] == "delete", "Different storage mode")
    return dict(bytes=size, free_bytes=free*page, page_bytes=page)


def run(limit, cycles=4):
    control = source(cycles)
    scope = Scope("long-run", len(control), len(control))
    blocks = [control[i:i+BATCH] for i in range(0, len(control), BATCH)]
    sent = []
    offered = peak = evicted = bypassed = hits = 0

    def writer(db):
        if limit is None:
            return Producer(db, scope)
        if limit:
            return BoundedProducer(db, scope, limit)
        return None

    def submit(events):
        nonlocal offered, peak
        offered += len(events)
        if producer is None:
            n = len(sent)+1
            body = encode(packet(scope.session, n, list(map(item, events))))
            check(append(db, scope, Frame(TRADE, n, body)), "Unexpected overflow")
        else:
            for e in events:
                producer.push(e)
            producer.flush()
            peak = max(peak, db.execute("SELECT COUNT(*) FROM seen").fetchone()[0])
            check(not limit or peak <= limit, "Budget exceeded")
        rows = db.execute("SELECT n,raw,state FROM frames WHERE lane=? AND n>? ORDER BY n",
                          (TRADE, len(sent))).fetchall()
        for number, body, status in rows:
            check(number == len(sent)+1 and status == "waiting", "Wrong packet disposition")
            sent.append((number, body))

    def drain():
        while send_one(db, inbox, scope, TRADE) is not None:
            pass

    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        setup(folder, scope, SMALL)
        queue, receiver = folder/"active.sqlite", folder/"inbox.sqlite"
        with database(queue) as db, database(receiver) as inbox:
            if limit != 0:
                prepare(db)
            producer = writer(db)
            submit(blocks[0])
            first = pin(db, scope, TRADE)
            receive(inbox, scope, first)
            submit(blocks[1])
            submit(blocks[2])
            if limit:
                bypassed = producer.bypassed
                check(producer.evicted == 0, "Active row evicted")
        with database(queue) as db, database(receiver) as inbox:
            producer = writer(db)
            # Duplicate head plus a block outside the 128-row index. Neither may vanish.
            submit(blocks[0])
            submit(blocks[2])
            if limit != 0:
                check(len(sent) == 3, "Duplicate active packet requeued")
            check(send_one(db, inbox, scope, TRADE) == first, "Changed retry")
            drain()
            for index, block in enumerate(blocks[3:], 3):
                submit(block)
                drain()
                if index%4 == 3:
                    submit(block)
                    drain()
                    submit(blocks[index-3])
                    drain()
            prior = len(sent)
            submit(blocks[0])
            drain()
            old_forwarded = len(sent) > prior
            check(old_forwarded == (limit is not None), "Unexpected old replay decision")
            if limit:
                bypassed += producer.bypassed
                hits = producer.lookup_hits
                evicted = producer.evicted
            check(not db.execute("SELECT COUNT(*) FROM frames WHERE state!='confirmed'").fetchone()[0],
                  "Undelivered packet")
            check(db.execute("SELECT COUNT(*) FROM frames").fetchone()[0] == len(sent), "Missing packet")
        with database(receiver) as inbox:
            received = audit(inbox, scope, sent)
            check(received == control, "Different unique events")
        ledger = Ledger("synthetic")
        for e in received:
            ledger.observe("synthetic", scope.session, e)
        linked, pnl = ledger.balance()
        check(linked == cycles*512 and pnl == {n+1:(1190,-710,390,-210)[n%4] for n in range(cycles*256)},
              "Duplicate money or missing position")
        return dict(limit=limit, offered=offered, unique=len(received), packets=len(sent),
                    attempts=len(sent)+1, old_forwarded=old_forwarded, committed_peak=peak,
                    bypassed=bypassed, fallback_hits=hits, evicted=evicted, net_cents=sum(pnl.values()),
                    queue=footprint(queue), receiver=footprint(receiver))


if __name__ == "__main__":
    print(json.dumps([run(n) for n in (0, None, 128, 512)], indent=2))
