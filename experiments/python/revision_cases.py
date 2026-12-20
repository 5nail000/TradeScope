"""POC-011 replay. Real observer exports are optional, only counts leave memory."""
import argparse
from contextlib import closing
import csv
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from revision_store import Store, Event

A = Event("alpha", "boot", 1, "a1", "lab", "deal", "1", "1", 2000, "0.4")
B = replace(A, agent="beta", uid="b1")
ORDER = Event("alpha", "boot", 2, "a2", "lab", "order", "1")
FIX = replace(A, agent="history", uid="h1", cents=1800, revision=1)


def synthetic(path, order_first=False):
    stages = {}
    with closing(Store(path)) as db:
        if order_first:
            db.ingest("order", [ORDER])
        for failure in ("before", "after"):
            try:
                db.ingest("delivery", [A, B], fail=failure)
            except InterruptedError:
                stages[failure] = db.snapshot("lab")
    with closing(Store(path)) as db:
        db.ingest("delivery", [A, B])
        db.ingest("repacked", [A])
        if not order_first:
            db.ingest("order", [ORDER])
        stages["linked"] = db.snapshot("lab")
        db.ingest("restart", [replace(A, session="restart", uid="a3")])
        db.ingest("other", [replace(B, account="other", session="other", uid="other", cents=900)])
        stages["other"] = db.snapshot("other")
        stages["restart"] = db.snapshot("lab")
        stages["collision"] = db.ingest("altered", [replace(A, cents=1800)])
        stages["disputed"] = db.snapshot("lab")
        db.ingest("history", [FIX], confirmed=True)
        db.ingest("overlap", [A, FIX], confirmed=True)
        stages["corrected"] = db.snapshot("lab")
        stages["schema"] = db.ingest("next", [ORDER], schema=2)
        stages["recovered"] = db.ingest("next", [ORDER])
        return stages


def read_stream(path, agent):
    stream = []
    with Path(path).open(encoding="utf-8-sig", newline="") as src:
        for row in csv.reader(src, delimiter="\t"):
            if row[0:1] != ["event"] or row[3] not in ("3", "6"):
                continue
            deal = row[3] == "6"
            seq = int(row[1])
            stream.append(Event(agent, "MQ-01", seq, agent+str(seq), "MQ-01",
                                "deal" if deal else "order", row[8] if deal else row[7],
                                row[7] if deal else "", lots=row[12] if deal else "",
                                detail=json.dumps([row[9], row[11], row[13]]) if deal else row[11]))
    return stream


def compare(first, second):
    a, b = read_stream(first, "a"), read_stream(second, "b")
    def keys(stream, kind):
        return {(e.ticket, e.payload()) for e in stream if e.kind == kind}
    with closing(Store(":memory:")) as db:
        status = [db.ingest("one", a), db.ingest("two", b), db.ingest("repeat", b+a)]
        return dict(status=status, common_orders=len(keys(a, "order") & keys(b, "order")),
                    common_deals=len(keys(a, "deal") & keys(b, "deal")), result=db.snapshot("MQ-01"))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--observers", nargs=2)
    args = p.parse_args()
    with TemporaryDirectory() as root:
        result = {k: synthetic(Path(root) / k, k == "orders_first") for k in ("orders_first", "deals_first")}
    if args.observers:
        result["archive"] = compare(*args.observers)
    print(json.dumps(result, indent=2))
