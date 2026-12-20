"""BURST-05. Offline ACK loss, durable filter, byte-for-byte retry after reopening."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from burst import distort, fixture
from burst_buffer import append, pin, receive, setup, usage
from burst_chunks import SIZES, chunks
from burst_dedup import Producer, prepare
from burst_parallel import Scope, auxiliary, send_one, verify
from burst_store import database
from delivery import DETAIL, TRADE, SMALL, HEARTBEAT
from stage_report import check


def run(kib, held):
    control = fixture(2048)
    arrivals = list(distort(control, "mixed"))
    scope = Scope("burst-live", len(control), len(arrivals))
    details = chunks(kib)
    pulses = [auxiliary(HEARTBEAT, n) for n in range(1, 4)]
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        setup(folder, scope, SMALL)
        with database(folder/"active.sqlite") as db, database(folder/"inbox.sqlite") as inbox:
            prepare(db)
            producer = Producer(db, scope)
            for detail in details:
                check(append(db, scope, detail), "Detail overflow before load")
            initial = None
            if held == DETAIL:
                initial = pin(db, scope, held)
                receive(inbox, scope, initial)
            peak = sum(usage(db))
            for i, event in enumerate(arrivals):
                producer.push(event)
                if i == len(arrivals)-1:
                    producer.flush()
                if held == TRADE and initial is None and producer.history:
                    initial = pin(db, scope, held)
                    receive(inbox, scope, initial)
                if i in (0, len(arrivals)//2, len(arrivals)-1):
                    pulse = pulses[(0, len(arrivals)//2, len(arrivals)-1).index(i)]
                    check(append(db, scope, pulse), "Missing pulse")
                    peak = max(peak, sum(usage(db)))
                    check(send_one(db, inbox, scope, HEARTBEAT) == pulse, "Pulse blocked")
                peak = max(peak, sum(usage(db)))
            trades = producer.history
            offered = sum(len(p.ids(scope)) for p in trades)
            check(producer.suppressed+offered == len(arrivals), "Unaccounted arrival")
            check(not db.execute("SELECT COUNT(*) FROM conflicts").fetchone()[0], "Conflict")
        # No receipt was applied to the pinned head. Reopen without the producer's memory.
        with database(folder/"active.sqlite") as db, database(folder/"inbox.sqlite") as inbox:
            check(send_one(db, inbox, scope, held) == initial, "Incorrect retry")
            for lane in (TRADE, DETAIL):
                while send_one(db, inbox, scope, lane) is not None:
                    pass
            registered = dict(db.execute("SELECT CAST(seq AS INTEGER),accepted_n FROM seen"))
            check(set(registered) == {e.seq for e in arrivals}, "Wrong index membership")
            expected = {}
            for p in trades:
                if db.execute("SELECT state FROM frames WHERE lane=? AND n=?",
                              (TRADE, p.number)).fetchone() == ("confirmed",):
                    for n in p.ids(scope):
                        check(n not in expected, "Duplicate admitted twice")
                        expected[n] = p.number
            check(registered == {n:expected.get(n) for n in registered}, "Wrong accepted packet")
            index_bytes = db.execute("SELECT SUM(length(digest)) FROM seen").fetchone()[0]
        trace = {}
        result = verify(folder, scope, SMALL, held, trades, details+pulses, control, arrivals,
                        details, trace)
        check(result["unique"] == len(expected) and peak <= SMALL, "Unexpected coverage")
        return dict(chunk_kib=kib, held=held.decode(), suppressed=producer.suppressed,
                    packets=len(trades), trade_bytes=sum(len(p.raw) for p in trades),
                    digest_bytes=index_bytes, retry_bytes=len(initial.raw), peak=peak,
                    overflow_sl=len(trace["overflow_sl"]), **result)


if __name__ == "__main__":
    print(json.dumps([run(kib, lane) for lane in (DETAIL, TRADE) for kib in SIZES], indent=2))
