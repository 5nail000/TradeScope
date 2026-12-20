"""BURST-03. Isolated processes, shared bounded queue, deterministic ACK barrier."""
from collections import Counter
from dataclasses import dataclass
import json
from multiprocessing import get_context, parent_process
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns, sleep

from burst import Ledger, distort, fixture
from burst_buffer import RESERVE, Frame, append, confirm, pin, receive, setup, usage
from burst_store import audit, batches, database
from delivery import CAP, DETAIL, HEARTBEAT, SMALL, TRADE, frame
from protocol_lab import encode
from stage_report import check


@dataclass(frozen=True)
class Scope:
    session: str
    last: int
    count: int


def auxiliary(lane, n):
    return Frame(lane, n, frame(n, lane, 128 if lane == HEARTBEAT else 65536))


def sender(folder, scope, lane, pipe):
    check(parent_process() is not None, "Only a temporary child may stop")
    with database(folder/"active.sqlite") as db, database(folder/"inbox.sqlite") as inbox:
        head = pin(db, scope, lane)
        reply = receive(inbox, scope, head)
        check(not db.in_transaction and not inbox.in_transaction, "Open transaction during wait")
        started = perf_counter_ns()
        pipe.send((head.digest, started, len(reply)))
        check(pipe.poll(30), "Producer timed out")
        lose_ack = pipe.recv()
        sleep(max(0, .2-(perf_counter_ns()-started)/1e9))
        pipe.send((perf_counter_ns()-started)/1e6)
        if lose_ack:
            os._exit(78)
        confirm(db, scope, head, reply)


def send_one(db, inbox, scope, lane, attempts=None):
    head = pin(db, scope, lane)
    if head is not None:
        reply = receive(inbox, scope, head)
        if attempts is not None:
            attempts.append((head, len(reply)))
        confirm(db, scope, head, reply)
    return head


def oracle(trades, limit, held, details):
    """Independent byte accounting for equal-sized detail frames."""
    detail_size = len(details[0].raw)
    available = limit-RESERVE
    kept, lost = [p.number for p in details], set()
    for packet in trades:
        room = available-len(kept)*detail_size
        if len(packet.raw) > room:
            protected = int(held == DETAIL)
            if len(packet.raw) > available-protected*detail_size:
                lost.add(packet.number)
                continue
            while len(packet.raw) > available-len(kept)*detail_size:
                kept.pop()
        available -= len(packet.raw)
    return lost, kept


def check_stream(control, arrivals, received, rejected, trace=None):
    expected = {e.seq:e for e in arrivals}
    actual = {e.seq:e for e in received}
    drop = set(range(1, len(control)+1))-expected.keys()
    overflow = expected.keys()-actual.keys()
    check(len(actual) == len(received) and set(actual) <= set(expected)
          and all(actual[k] == expected[k] for k in actual), "Changed observations")
    check(overflow == rejected-set(actual), "Incorrect overflow record")
    ledger = Ledger("synthetic")
    for event in received:
        ledger.observe("synthetic", "A", event)
    ordered = ledger.ordered("A", len(control))
    missing = drop | overflow
    check(ordered == [None if e.seq in missing else e.fact for e in control], "Incorrect gap IDs")
    history = [e.fact for e in reversed(control) if e.fact.kind != "sl"]
    added = ledger.reconcile("synthetic", history)
    linked, pnl = ledger.balance()
    kinds = Counter(control[n-1].fact.kind for n in missing)
    stops = kinds.pop("sl", 0)
    if trace is not None:
        trace["overflow"] = sorted(overflow)
        trace["lost_sl"] = sorted(n for n in missing if control[n-1].fact.kind == "sl")
        trace["overflow_sl"] = sorted(overflow.intersection(trace["lost_sl"]))
    check(added == kinds and linked == len(control)//4
          and pnl == {n+1:(1190,-710,390,-210)[n%4] for n in range(len(control)//8)}
          and not ledger.reconcile("synthetic", history) and ledger.balance() == (linked, pnl)
          and ledger.ordered("A", len(control)) == ordered, "Incorrect recovery")
    return dict(unique=len(actual), source_gaps=len(drop), overflow_gaps=len(overflow),
                missing_sl=stops, restored=sum(added.values()), net_cents=sum(pnl.values()))


def verify(folder, scope, limit, held, trades, signals, control, arrivals, details, trace):
    lost, kept = oracle(trades, limit, held, details)
    expected = [*trades, *signals]
    statuses = {}
    rejected = set()
    for p in expected:
        status = "confirmed"
        if p.lane == DETAIL and p.number <= len(details) and p.number not in kept:
            status = "evicted"
        if p.lane == TRADE and p.number in lost:
            status = "overflow"
            rejected.update(p.ids(scope))
        reply = p.receipt(scope) if status == "confirmed" else None
        statuses[p.lane, p.number] = (status, None, p.digest, encode(p.ids(scope)), reply)
    with database(folder/"active.sqlite") as db, database(folder/"inbox.sqlite") as inbox:
        check(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "Broken queue")
        check(usage(db) == (0, 0), "Pending bodies remain")
        records = {(lane,n):tuple(row) for lane,n,*row in db.execute("SELECT * FROM frames")}
        check(records == statuses, "Wrong loss evidence, digest or receipt")
        signals_ok = {(p.lane, p.number, p.digest) for p in signals
                      if statuses[p.lane, p.number][0] == "confirmed"}
        check(set(inbox.execute("SELECT * FROM signals")) == signals_ok, "Missing control frame")
        received = audit(inbox, scope, [(p.number, p.raw) for p in trades if p.number not in lost])
    if trace is not None:
        # Exclude the separate capacity-reuse test after the queue is empty.
        trace["sent"] = [p for p in expected if statuses[p.lane, p.number][0] == "confirmed"
                         and not (p.lane == DETAIL and p.number > len(details))]
    return dict(evicted=len(details)-len(kept), overflow_packets=len(lost),
                **check_stream(control, arrivals, received, rejected, trace))


def run(limit, mode, held, lose_ack, *, size=2048, details=None, trace=None):
    check(limit in (SMALL, CAP) and held in (TRADE, DETAIL) and mode in ("clean", "mixed"),
          "Unexpected trial")
    control = fixture(size)
    arrivals = list(distort(control, mode))
    trades = [Frame(TRADE, i, body) for i, body in enumerate(batches("burst-live", arrivals), 1)]
    scope = Scope("burst-live", len(control), len(trades))
    if details is None:
        details = [auxiliary(DETAIL, 1), auxiliary(DETAIL, 2)]
    check(details and all(p.lane == DETAIL and p.number == n and len(p.raw) == len(details[0].raw)
                          for n, p in enumerate(details, 1)), "Invalid detail sequence")
    signals = list(details)
    attempts = [] if trace is not None else None
    pulses = [auxiliary(HEARTBEAT, n) for n in range(1, 4)]
    signals.extend(pulses)
    first = signals[0] if held == DETAIL else trades[0]
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        setup(folder, scope, limit)
        with database(folder/"active.sqlite") as db:
            check(append(db, scope, first), "First packet rejected")
        context = get_context("spawn")
        pipe, child = context.Pipe()
        proc = context.Process(target=sender, args=(folder, scope, held, child))
        proc.start()
        child.close()
        peak = 0
        try:
            check(pipe.poll(20), "Sender did not reach ACK barrier")
            digest, started, reply_size = pipe.recv()
            check(digest == first.digest, "Wrong in-flight packet")
            if trace is not None:
                attempts.append((first, reply_size))
                trace["attempts"] = attempts
            with database(folder/"active.sqlite") as db, database(folder/"inbox.sqlite") as inbox:
                for p in details:
                    if p != first:
                        check(append(db, scope, p), "Detail rejected before load")
                for i, p in enumerate(trades):
                    if p != first:
                        append(db, scope, p)
                    peak = max(peak, sum(usage(db)))
                    if i in (0, len(trades)//2, len(trades)-1):
                        pulse = pulses.pop(0)
                        check(append(db, scope, pulse), "Heartbeat failed to enter")
                        peak = max(peak, sum(usage(db)))
                        check(send_one(db, inbox, scope, HEARTBEAT, attempts) == pulse, "Heartbeat stalled")
                pinned = db.execute("SELECT lane,n,raw,digest FROM frames WHERE state='pinned'").fetchall()
                check(not pulses and proc.is_alive() and pinned ==
                      [(first.lane, first.number, first.raw, first.digest)],
                      "Head moved while sender was blocked")
                check(inbox.execute("SELECT COUNT(*) FROM signals WHERE lane=?", (HEARTBEAT,))
                      .fetchone()[0] == 3, "Heartbeats not committed during wait")
            blocked = (perf_counter_ns()-started)/1e6
            pipe.send(lose_ack)
            check(pipe.poll(20), "Sender did not finish waiting")
            waited = pipe.recv()
            check(waited >= blocked, "Delivery resumed before the producer finished")
            proc.join(20)
            check(proc.exitcode == (78 if lose_ack else 0), "Wrong exit")
        finally:
            pipe.close()
            if proc.is_alive():
                proc.terminate()
                proc.join(5)
            proc.close()
        with database(folder/"active.sqlite") as db, database(folder/"inbox.sqlite") as inbox:
            if lose_ack:
                check(send_one(db, inbox, scope, held, attempts) == first, "Changed retry")
            else:
                check(db.execute("SELECT state FROM frames WHERE lane=? AND n=1", (held,))
                      .fetchone() == ("confirmed",), "Missing ACK")
            for lane in (TRADE, DETAIL):
                while send_one(db, inbox, scope, lane, attempts) is not None:
                    pass
            # Reuse the reclaimed budget after the drain.
            last = auxiliary(DETAIL, len(details)+1)
            signals.append(last)
            check(append(db, scope, last) and send_one(db, inbox, scope, DETAIL) == last,
                  "Released capacity not reusable")
        result = verify(folder, scope, limit, held, trades, signals, control, arrivals, details, trace)
        return dict(limit=limit, mode=mode, held=held.decode(), peak=peak,
                    producer_ms=round(blocked, 3), wait_ms=round(waited, 3), lost_ack=lose_ack, **result)


def matrix():
    results = []
    for limit in (CAP, SMALL):
        for mode in ("clean", "mixed"):
            for held in (TRADE, DETAIL):
                normal, restarted = [run(limit, mode, held, loss) for loss in (False, True)]
                check(all(normal[k] == restarted[k] for k in normal
                          if k not in ("producer_ms", "wait_ms", "lost_ack")),
                      "Restart changed outcomes")
                results.extend((normal, restarted))
    return results


if __name__ == "__main__":
    print(json.dumps(matrix(), indent=2))
