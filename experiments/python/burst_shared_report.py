"""BURST-10. Paired measurement of ordinary and shared refusal journals."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from burst_gaps import GapProducer
from burst_growth import Trial, measure
from burst_index_report import source
from burst_shared import SharedProducer
from burst_store import BATCH, database, item, packet
from protocol_lab import encode
from stage_report import check


class PoolTrial(Trial):
    def __init__(self, path, events, pool, producer):
        self.pool = pool
        super().__init__(path, events, pool == 1, producer=producer)

    def block_index(self):
        return self.refused % self.pool

    def unique(self):
        return min(self.refused, self.pool)*BATCH

    def stored_entries(self):
        return self.unique() if self.producer is SharedProducer else super().stored_entries()

    def inspect(self):
        row = super().inspect()
        shared = self.producer is SharedProducer
        # Independently reconstruct every original body and its ordered event list.
        with database(self.queue) as db:
            column = "block" if shared else "n"
            rows = db.execute(f"SELECT n,digest,{column} FROM refusals ORDER BY n")
            for expected, (number, digest, block) in enumerate(rows, 1):
                start = ((expected-1) % self.pool)*BATCH
                items = [item(e) for e in self.events[start:start+BATCH]]
                body = encode(packet(self.scope.session, expected, items))
                check(number == expected and digest == sha256(body).digest(), "Different rejection")
                saved = db.execute("SELECT seq,digest FROM refused_events WHERE n=? ORDER BY ordinal",
                                   (block,)).fetchall()
                check(saved == [(int(e["seq"]), sha256(encode(e)).digest()) for e in items],
                      "Wrong original membership")
        return dict(shared=shared, pool=self.pool, **row)


def compare(count, pool, repeats=21):
    check(all(type(x) is int for x in (count, pool, repeats)) and
          1 <= pool <= count <= 512 and repeats > 0, "Invalid comparison")
    events = source((count*BATCH+2047)//2048)
    with TemporaryDirectory() as tmp:
        trials = [PoolTrial(Path(tmp)/p.__name__, events, pool, p)
                  for p in (GapProducer, SharedProducer)]
        for trial in trials:
            trial.grow(count)
        before = measure(trials, repeats)
        for trial in trials:
            trial.recover(trial.unique())
        after = measure(trials, repeats)
        for i in (0, 1):
            check(before[i]["journal"] == after[i]["journal"], "History unexpectedly changed")
        for pair in (before, after):
            for key in ("refusals", "recovered", "missing", "retained", "receiver"):
                check(pair[0][key] == pair[1][key], "Mismatched paired workload")
        return before + after


if __name__ == "__main__":
    print(json.dumps([row for count, pool in ((128, 128), (128, 64), (128, 8), (128, 1), (512, 1))
                      for row in compare(count, pool)]))
