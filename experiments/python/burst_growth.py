"""BURST-09. Refusal journal size and warm-file reopen time, synthetic SQLite only."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from burst_buffer import RESERVE, setup
from burst_compact import bounds, compact, initialize
from burst_dedup import prepare
from burst_gaps import GapProducer, reconcile
from burst_index_report import footprint, source
from burst_parallel import Scope, send_one
from burst_store import BATCH, audit, database
from delivery import SMALL, TRADE
from evidence import distribution
from stage_report import check


def journal_bytes(db):
    """Count B-tree pages released only in a private in-memory snapshot, indexes included."""
    check(not db.in_transaction, "Finish the writer before sampling journal size")
    with closing(sqlite3.connect(":memory:")) as clone:
        db.backup(clone)
        check(clone.execute("PRAGMA auto_vacuum").fetchone() == (0,), "Unexpected vacuum mode")
        page = clone.execute("PRAGMA page_size").fetchone()[0]
        before = clone.execute("PRAGMA freelist_count").fetchone()[0]
        for table in ("refusal_head", "refused_events", "refusals"):
            clone.execute(f"DROP TABLE {table}")
        after = clone.execute("PRAGMA freelist_count").fetchone()[0]
        check(after > before, "Missing journal pages")
        return (after-before)*page


def ready(queue, scope, issued, producer=GapProducer):
    started = perf_counter_ns()
    with database(queue) as db:
        writer = producer(db, scope, 512)
        elapsed = perf_counter_ns()-started
        check(writer.number == issued, "Wrong next ordinal")
    return elapsed/1_000_000


def timings(samples):
    summary = distribution(samples)
    return {key: round(summary[key], 3) for key in ("n", "p50", "p95", "p100")}


class Trial:
    def __init__(self, path, events, repeated, *, producer=GapProducer):
        self.producer = producer
        self.events = events
        self.repeated = repeated
        self.scope = Scope("growth", len(events), len(events))
        self.issued = self.refused = self.recovered = 0
        self.sent = []
        self.queue = path/"active.sqlite"
        self.receiver = path/"inbox.sqlite"
        path.mkdir()
        setup(path, self.scope, RESERVE+1)
        with database(self.queue) as db:
            prepare(db)
            initialize(db, self.scope)
            self.producer.prepare(db, self.scope)

    def reclaim(self, db):
        return compact(db, self.scope, archive=self.producer.archive)

    def block_index(self):
        return 0 if self.repeated else self.refused

    def stored_entries(self):
        return self.refused*BATCH

    def unique(self):
        return BATCH*(min(1, self.refused) if self.repeated else self.refused)

    def grow(self, target):
        check(self.refused <= target <= len(self.events)//BATCH and not self.recovered,
              "Invalid refusal count")
        with database(self.queue) as db:
            writer = self.producer(db, self.scope, 512)
            while self.refused < target:
                start = BATCH*self.block_index()
                for event in self.events[start:start+BATCH]:
                    writer.push(event)
                self.refused += 1
                self.issued += 1
                if self.issued % 16 == 0:
                    self.reclaim(db)
            self.reclaim(db)
            check(bounds(db, self.scope) == (max(0, target-1), target), "Unreclaimed refusal")

    def recover(self, target):
        check(self.recovered < target <= self.unique(), "Invalid recovery target")
        with database(self.queue) as db, database(self.receiver) as inbox:
            with db:
                db.execute("UPDATE budget SET capacity=?", (SMALL,))
            writer = self.producer(db, self.scope, 512)
            while self.recovered < target:
                stop = min(target, self.recovered+BATCH)
                for event in self.events[self.recovered:stop]:
                    writer.push(event)
                writer.flush()
                frame = send_one(db, inbox, self.scope, TRADE)
                self.issued += 1
                check(frame and frame.number == self.issued, "Lost restored packet")
                self.sent.append((frame.number, frame.raw))
                self.recovered = stop
                if self.issued % 16 == 0:
                    self.reclaim(db)
            self.reclaim(db)

    def inspect(self):
        with database(self.queue) as db, database(self.receiver) as inbox:
            count = db.execute("SELECT COUNT(*) FROM refusals").fetchone()[0]
            check(count == self.refused and db.execute("SELECT COUNT(*) FROM refused_events")
                  .fetchone()[0] == self.stored_entries(), "Changed refusal history")
            check(audit(inbox, self.scope, self.sent) == self.events[:self.recovered], "Wrong stream")
            status = reconcile(db, inbox, self.scope, reader=self.producer.archive)
            check(status == {"matched": set(range(1, self.recovered+1)),
                             "missing": set(range(self.recovered+1, self.unique()+1)),
                             "conflict": set()}, "Wrong unresolved set")
            retained = db.execute("SELECT COUNT(*) FROM frames").fetchone()[0]
            check(retained == self.issued-bounds(db, self.scope)[0], "Queue gap")
            size = journal_bytes(db)
        return dict(repeated=self.repeated, refusals=count, recovered=self.recovered,
                    missing=len(status["missing"]), retained=retained, journal=size,
                    sender=footprint(self.queue)["bytes"], receiver=footprint(self.receiver)["bytes"])


def measure(trials, repeats):
    rows = [trial.inspect() for trial in trials]
    samples = [[] for _ in trials]
    for cycle in range(repeats+1):
        for i in (range(len(trials)) if cycle%2 == 0 else reversed(range(len(trials)))):
            trial = trials[i]
            value = ready(trial.queue, trial.scope, trial.issued, trial.producer)
            if cycle:
                samples[i].append(value)
    for row, values in zip(rows, samples):
        row["open_ms"] = timings(values)
    return rows


def run(levels=(0, 1, 16, 128, 512), repeats=21):
    check(levels and all(type(n) is int and n >= 0 for n in levels) and
          list(levels) == sorted(set(levels)) and 0 < levels[-1] <= 512 and
          type(repeats) is int and repeats > 0, "Invalid profile")
    events = source((levels[-1]*BATCH+2047)//2048)
    with TemporaryDirectory() as tmp:
        trials = [Trial(Path(tmp)/str(i), events, bool(i)) for i in (0, 1)]
        rows = []
        for n in levels:
            for trial in trials:
                trial.grow(n)
            rows.extend(measure(trials, repeats))
        for fraction in (2, 1):
            for trial in trials:
                trial.recover(trial.unique()//fraction)
            rows.extend(measure(trials, repeats))
        return rows


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
