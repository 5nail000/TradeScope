"""TICKS-06. Two immutable offline snapshots spanning an interrupted tick journal."""
from contextlib import closing
from itertools import chain, groupby, islice, zip_longest

from stage_report import check
from tick_journal_report import pages
from tick_parallel import MID, STEP
from tick_recovery import (COMPLETE_SIZE, CUT, FIRST, LAST, PERIODS, connect, header,
                           records, restore, store, verify)

BOUNDARY = CUT + STEP//5*1000


def groups(src):
    check(src.rows == src.reference and src.rows and
          FIRST <= src.rows[0][0] <= src.rows[-1][0] <= LAST and
          all(a[0] <= b[0] for a, b in zip(src.rows, src.rows[1:])), "Unverified snapshot")
    return {t: tuple(group) for t, group in groupby(src.rows, key=lambda row: row[0])}


def differences(before, after):
    check(header(before) == header(after), "Source assignment changed")
    old, new = groups(before), groups(after)
    return {t: {old.get(t, ()), new.get(t, ())} for t in old.keys() | new.keys()
            if t <= BOUNDARY and old.get(t) != new.get(t)}


def prefix(before):
    return chain(records(before, 0, FIRST-1), islice(records(before, 1, CUT), STEP))


def tail(after):
    return islice(records(after, 1, CUT), STEP, None)


def check_pages(db, before, after, complete, *, reader=pages):
    # The replay retains an independent pre-crash witness. Never rewrite a saved page
    # to make it agree with the newer history, even if a different page was resealed.
    wanted = chain(prefix(before), tail(after) if complete else ())
    for actual, expected in zip_longest(reader(db), wanted):
        check(actual is not None and expected is not None and actual[1] == expected,
              "Snapshot and journal disagree")


def evidence(db, before, after, expected, *, reader=pages):
    check_pages(db, before, after, True, reader=reader)
    changes = []
    states, _ = restore(db, after, True, changes=changes, reader=reader)
    for state in states:
        check(state.conflicts == expected, "Wrong conflict versions")
        through = min(expected)-1 if expected else LAST
        check(state.confirmed == through and tuple(state.ticks(committed=True)) ==
              tuple(r for r in after.reference if r[0] <= through), "Unsafe confirmed path")
    return tuple(changes)


def resume_late(path, before, after, hook=None):
    """Append from the new snapshot only after authenticating the old replay prefix."""
    expected = differences(before, after)
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        heads = db.execute("SELECT id,seq,hash FROM head").fetchall()
        check(len(heads) == 1 and heads[0][0] == 1, "Missing or ambiguous cursor")
        _, seq, seal = heads[0]
        check(seq in (MID, COMPLETE_SIZE), "Unsupported cursor")
        if seq == MID:
            check_pages(db, before, after, False)
            store(db, seq, seal, tail(after))
            if hook:
                hook()
        trace = evidence(db, before, after, expected)
    # Reopen the persisted evidence with the same independent witnesses.
    with closing(connect(path, "ro")) as db:
        db.execute("BEGIN")
        check(evidence(db, before, after, expected) == trace, "Unstable conflict evidence")
    result = verify(path, after)
    check(result["status"] == ("conflict" if expected else "verified"), "Unsafe status")
    for mode in result["modes"]:
        check(mode["full_ticks"] == (None if expected else len(after.reference)), "False completeness")
    return result, [dict(period=PERIODS[idx], kind=kind, window_end_ms=end-FIRST,
                         conflicts_ms=[t-FIRST for t in stamps], confirmed_ms=confirmed-FIRST)
                    for idx, kind, end, stamps, confirmed in trace]
