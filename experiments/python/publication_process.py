"""PUB-02. Local process isolation on a temporary synthetic DATA-01 archive."""
from contextlib import closing, contextmanager
from dataclasses import replace
import json
from math import ceil
from multiprocessing import get_context
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep

from publication_lab import Publication
from revision_cases import A, ORDER, FIX


def check(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def receive(channel):
    if not channel.poll(45):
        raise TimeoutError("No response from publication worker")
    return channel.recv()


def calculate_in_child(path, channel, mode, now):
    """Crash or pause only this disposable worker. Lease time is simulated."""
    class Worker(Publication):
        reading = False

        def valid(self, account, generation, attempt):
            valid = super().valid(account, generation, attempt)
            # First successful check is inside the input read transaction.
            # Do not wait for the parent or alter the lock duration intentionally.
            if valid and mode == "hold" and not self.reading:
                self.reading = True
                channel.send(("read", perf_counter()))
            return valid

        @staticmethod
        def calculate(inputs):
            if mode != "hold":
                return Publication.calculate(inputs)
            start = perf_counter()
            channel.send(("start", start))
            result = Publication.calculate(inputs)
            channel.send(("done", perf_counter()))
            check(receive(channel) == "release", "Expected release")
            return result

    with channel, closing(Worker(path, lambda: now)) as db:
        job = db.claim("lab", 60)
        check(job is not None, "No work")
        channel.send((job.generation, job.attempt))
        if mode == "crash":
            os._exit(23)  # Only the spawned test process, immediately after durable claim.
        channel.send(db.publish(job))


@contextmanager
def worker(path, mode, now=0):
    ctx = get_context("spawn")
    client, child = ctx.Pipe()
    process = ctx.Process(target=calculate_in_child, args=(path, child, mode, now))
    process.start()
    child.close()
    try:
        with client:
            yield client
        process.join(45)
        check(process.exitcode == (23 if mode == "crash" else 0), "Unexpected process exit")
    finally:
        if process.is_alive():
            process.terminate()
            process.join()
        process.close()


def event(ticket):
    return replace(A, ticket=str(ticket), seq=ticket, uid=f"deal-{ticket}", session="series",
                   cents=(ticket % 17)-8)


def seed(db, count):
    # One synthetic order and many synthetic monetary entries. No lot reconciliation.
    check(db.ingest("first", [ORDER, A]) == "ack", "Initial import")
    check(db.publish(db.claim("lab", 60)), "Initial result")
    for start in range(2, count+1, 500):
        rows = [event(i) for i in range(start, min(start+500, count+1))]
        check(db.ingest(f"batch-{start}", rows) == "ack", "Batch import")


def arrivals(db, count, packets, spacing):
    """Fixed scheduled arrivals. Measure effective backlog even if the writer blocks."""
    start = perf_counter()
    replies = []
    received = []
    for i in range(packets):
        due = start + i*spacing
        delay = due-perf_counter()
        if delay > 0:
            sleep(delay)
        row = FIX if i == 0 else event(count+i)
        received.append(perf_counter())
        check(db.ingest(f"update-{i}", [row], confirmed=i == 0) == "ack", "Packet rejected")
        replies.append(perf_counter())
    latency = sorted((ack-start-i*spacing)*1000 for i, ack in enumerate(replies))
    # Queue excludes the packet in service, includes all other arrivals due by its ACK.
    waiting = max(min(packets, 1+int((ack-start)/spacing))-i-1 for i, ack in enumerate(replies))
    return dict(p95_ms=round(latency[ceil(.95*packets)-1], 3), peak_waiting=waiting,
                first_ack_ms=round((replies[0]-start)*1000, 3),
                drain_ms=round((replies[-1]-start-(packets-1)*spacing)*1000, 3)), received, replies


def verify(db, count, packets):
    result = db.read("lab")
    expected = [["deal", "1", 1, FIX.cents]] + [
        ["deal", str(i), 0, i % 17 - 8] for i in range(2, count+packets)]
    check(result["status"] == "current" and result["lines"] == sorted(expected), "Wrong revision set")
    pages = [result["lines"][i:i+25] for i in range(0, len(expected), 25)]
    check(result["cents"] == sum(sum(line[3] for line in page) for page in pages), "Total mismatch")
    check(db.read("lab", 2)["lines"] == [["deal", "1", 0, A.cents]], "Old snapshot changed")
    check(db.db.execute("SELECT count(*) FROM results").fetchone() == (2,), "Extra publication")
    check(db.db.execute("SELECT count(*) FROM packets").fetchone()[0] == 1+ceil((count-1)/500)+packets,
          "Packet loss or duplicate")
    return len(pages)


def run(count=28332, packets=80, spacing=.005, *, journal="delete"):
    if journal not in ("delete", "wal"):
        raise ValueError("Unknown test journal")
    if count < 2 or packets < 2 or spacing <= 0:
        raise ValueError("Need history, correction and positive arrival interval")
    stats = dict(journal=journal, initial=count, packets=packets, spacing_ms=spacing*1000)
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"synthetic.sqlite"
        with closing(Publication(path, lambda: 0)) as db:
            check(db.db.execute(f"PRAGMA journal_mode={journal}").fetchone() == (journal,), "Journal unavailable")
            seed(db, count)
            with closing(Publication(Path(tmp)/"baseline.sqlite", lambda: 0)) as baseline:
                check(baseline.db.execute(f"PRAGMA journal_mode={journal}").fetchone() == (journal,), "Baseline journal")
                db.db.backup(baseline.db)
                check(baseline.db.execute("PRAGMA journal_mode").fetchone() == (journal,), "Different journal")
                stats["baseline"], _, _ = arrivals(baseline, count, packets, spacing)
                check(baseline.publish(baseline.claim("lab", 60)), "Baseline publication")
                verify(baseline, count, packets)

            with worker(path, "hold") as old:
                tag, reading = receive(old)
                check(tag == "read", "Read transaction not started")
                stats["concurrent"], received, replies = arrivals(db, count, packets, spacing)
                generation, attempt = receive(old)
                tag, start = receive(old)
                check(tag == "start", "Calculation not started")
                stats["input_read_ms"] = round((start-reading)*1000, 3)
                stats["overlap_with_read"] = received[0] < start
                stats["ack_during_read"] = sum(reading <= ack < start for ack in replies)
                tag, end = receive(old)
                check(tag == "done" and end >= start, "Calculation not finished")
                stats["calculation_ms"] = round((end-start)*1000, 3)
                stats["ack_during_calculation"] = sum(start <= ack <= end for ack in replies)
                check(db.read("lab")["status"] == "stale", "Stale result not marked")
                check(db.ingest("update-0", [FIX], confirmed=True) == "ack", "Retry rejected")
                with worker(path, "crash") as lost:
                    next_gen, lost_attempt = receive(lost)
                    check(next_gen == generation+packets and lost_attempt > attempt, "Unexpected generation")
                check(db.claim("lab", 60) is None, "Lease stolen")
                with worker(path, "retry", now=60) as fresh:
                    check(receive(fresh) == (next_gen, lost_attempt+1), "Lease not reclaimed")
                    check(receive(fresh) is True, "Replacement failed")
                old.send("release")
                check(receive(old) is False, "Obsolete worker published")
            stats["pages"] = verify(db, count, packets)
            stats["published_lines"] = count+packets-1
    return stats


if __name__ == "__main__":
    print(json.dumps([run(journal=journal) for journal in ("delete", "wal")], indent=2))
