"""Synthetic TEST-DASH-001 replay. No terminal files or network required."""
from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from archive_lab import Archive, Controls, Read, Scope
from broker_time import MS, UTC
from history_projection import Projection
from overview_lab import Mark, operations, overview
from statement_lab import Entry
from time_cases import DAY, FIXED, GROUPS, MIDNIGHT, rows


def utc_ms(local):
    return (FIXED.resolve(local).utc - datetime(1970, 1, 1, tzinfo=UTC)) // MS


SCOPE = Scope("lab", "synthetic-history", "deals", "", "utc_ms")
START, STOP = utc_ms(DAY), utc_ms(MIDNIGHT)
ENTRIES = tuple(Entry(r.id, 0, utc_ms(r.local), "external" if r.kind == "cash" else "trade",
                      profit=int(100*r.amount)) for r in rows())
OWNERS = {(SCOPE.account, r.id, 0): r.groups for r in rows() if r.kind == "trade"}
CATALOG = (*GROUPS, "trend")
OPEN = Mark("lab", START, "synthetic-start", (("P1", GROUPS, -10000),))
CLOSE = Mark("lab", STOP, "synthetic-end", (("P1", GROUPS, -3000),))


def verify(archive, controls, entries=ENTRIES, version=1):
    controls.record(SCOPE, START, STOP+1, version, "synthetic-reference", entries)
    return archive.verify(SCOPE, START, STOP+1, Read("first", entries), Read("second", entries[::-1]))


def example():
    with TemporaryDirectory() as tmp:
        controls = Controls()
        archive = Archive(Path(tmp)/"archive.db", controls)
        projection = Projection(Path(tmp)/"projection.db")
        try:
            verify(archive, controls)
            result = overview(projection, archive, SCOPE, START, START, STOP,
                              memberships=OWNERS, groups=GROUPS, available_groups=CATALOG,
                              opening=OPEN, closing=CLOSE)
            return dict(synthetic=True, overview=result,
                        operations=operations(projection, "lab", result["snapshot_id"]))
        finally:
            projection.close()
            archive.close()


if __name__ == "__main__":
    print(json.dumps(example(), indent=2))
