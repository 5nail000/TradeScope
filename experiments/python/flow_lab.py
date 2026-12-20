"""FLOW-01. Serial, synthetic, fixed-window link between three offline prototypes."""
from contextlib import ExitStack, closing, contextmanager
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from history_projection import Posting, Projection
from ops_lab import checked_copy
from protocol_lab import Inbox, Principal, accepted, encode, example
from revision_store import Store, Event

ACCOUNT = "lab"
START = 1780473600000
STOP = START + 1000
DEAL = "9007199254740993"
CLOSE = str(int(DEAL) + 1)
GROUPS = ("grid", "author")
# External synthetic reconciliation fixture. UTC and amounts are independently supplied.
BASE = (Posting(DEAL, 0, START + 123, "trade", -50, "144", "33", GROUPS, True),
        Posting(CLOSE, 0, START + 500, "trade", 1250, "145", "33", GROUPS))
CORRECTION = replace(BASE[1], revision=1, cents=950)
CORRECTED = (BASE[0], CORRECTION)


def packet(agent="A", account=ACCOUNT):
    obj = example()
    obj.update(agent=agent, account=account)
    first = obj["events"][0]
    second = dict(first, id="e2", seq=str(2**64 - 1), elapsed_us="58000",
                  payload=dict(first["payload"], deal=CLOSE, order="145", broker_ms=str(START + 500)))
    obj["events"] = [first, second]
    return obj


@contextmanager
def opened(root, name="history.db"):
    with ExitStack() as stack:
        def attach(cls, filename):
            obj = cls(root / filename)
            stack.callback(obj.close)
            return obj
        yield attach(Inbox, "inbox.db"), attach(Store, "refs.db"), attach(Projection, name)


def replay(box, store, account):
    """Replay durable observations. Preserve v1 namespaces and the full unsigned seq range."""
    query = """SELECT agent, session, id, seq, body FROM observations
               WHERE account=? ORDER BY agent,session,length(seq),seq"""
    for agent, session, uid, seq, body in box.db.execute(query, (account,)):
        item = json.loads(body)
        if item["kind"] != "deal_ref":
            raise ValueError("This fixture supports only deal references")
        ref = item["payload"]
        identity = json.dumps([account, agent, session, uid])
        # SQLite INTEGER is signed. Split the high bit into the session namespace.
        high, low = divmod(int(seq), 2**63)
        event = Event(json.dumps([account, agent]), json.dumps([session, high]), low,
                      identity, account, "deal", ref["deal"], parent=ref["order"],
                      lots=format(Decimal(ref["lots"]).normalize(), "f"), detail=ref["position"])
        status = store.ingest(identity, [event])
        if status != "ack":
            raise ValueError(status)
    return store.snapshot(account)


def reconcile(box, store, history, job, rows, *, complete, interrupt=False, stop=STOP,
              history_only=frozenset()):
    """One full account window per job. Never take amounts or versions from the wire."""
    if type(stop) is not int or not START < stop <= STOP:
        raise ValueError("Invalid history boundary")
    snapshot = replay(box, store, ACCOUNT)
    if snapshot["conflicts"]:
        raise ValueError("Conflicting references")
    if not complete:
        history.add_gap(ACCOUNT, "deals", START, stop)
        return history.report(ACCOUNT, START, stop, GROUPS)
    refs = {}
    for ticket, payload in store.db.execute(
            "SELECT ticket,payload FROM current WHERE account=? AND kind='deal'", (ACCOUNT,)):
        order, _, _, _, position = json.loads(payload)
        refs[ticket] = (order, position)
    rows = tuple(rows)
    expected = {r.ticket: (r.order, r.position) for r in rows}
    # Only the external reconciler can name tickets absent from a confirmed observation gap.
    # Missing references cannot excuse an extra reference or a conflicting relation.
    if (not expected or len(expected) != len(rows)
            or expected.keys()-refs.keys() != set(history_only)
            or any(expected.get(t) != link for t,link in refs.items())
            or any(r.kind != "trade" or not START <= r.ms < stop for r in rows)):
        raise ValueError("Window and references disagree")
    result = history.import_page(ACCOUNT, job, 1, START, stop, rows, complete=True, interrupt=interrupt)
    if result == "conflict":
        raise ValueError("Conflicting history")
    return history.report(ACCOUNT, START, stop, GROUPS)


def current(report, verified, *, stop=STOP):
    """Compare the fixed-window report to a separately retained history checkpoint."""
    if not verified:
        return False
    expected = sorted([r.ticket, r.revision] for r in verified if r.state == "active")
    return (report["account"] == ACCOUNT and (report["start"], report["stop"]) == (START, stop)
            and report["groups"] == sorted(GROUPS) and report["quality"] == "complete"
            and sorted(report["inputs"]) == expected
            and report["cents"] == sum(r.cents for r in verified if r.state == "active"))


def export(report, verified):
    """Allowlist a synthetic aggregate only."""
    if not current(report, verified) or report["missing_open"]:
        raise ValueError("Not ready")
    return encode(dict(synthetic=True, currency="USD", cents=report["cents"],
                       operations=len(report["inputs"])))


def run():
    trace = []
    start = perf_counter_ns()

    def record(step, data):
        nonlocal start
        digest = sha256(encode(data)).hexdigest()
        now = perf_counter_ns()
        trace.append(dict(step=step, elapsed_us=(now-start)//1000, digest=digest, **data))
        start = now

    def observed(step, store):
        snap = store.snapshot(ACCOUNT)
        record(step, dict(quality="references", observations=snap["observed_deals"],
                          operations=snap["operations"], cents=snap["cents"]))

    def shown(step, result, verified):
        key, report = result
        quality = report["quality"]
        if quality == "complete" and not current(report, verified):
            quality = "stale"
        record(step, dict(quality=quality, operations=len(report["inputs"]),
                          cents=report["cents"] if quality == "complete" else None, report=key))
        return key, report

    with TemporaryDirectory() as folder:
        root = Path(folder)
        a = encode(packet())
        with opened(root) as (box, store, history):
            try:
                box.commit(Principal(ACCOUNT, "A"), a, interrupt="after")
            except InterruptedError:
                count = box.db.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
                record("lost_reply", dict(quality="stored", observations=count, cents=None))
        with opened(root) as (box, store, history):
            for agent in ("A", "B"):
                raw = encode(packet(agent))
                ack = box.commit(Principal(ACCOUNT, agent), raw)
                if not accepted(raw, 200, ack):
                    raise ValueError("Receipt")
                replay(box, store, ACCOUNT)
                observed("retry" if agent == "A" else "two_sources", store)
            shown("gap", reconcile(box, store, history, "first", (), complete=False), BASE)
            before, _ = shown("base", reconcile(box, store, history, "first", BASE, complete=True), BASE)
            backup = root / "backup.db"
            with closing(sqlite3.connect(backup)) as db:
                history.db.backup(db)
            checksum = sha256(backup.read_bytes()).hexdigest()
            corrected = CORRECTED
            try:
                reconcile(box, store, history, "fix", corrected, complete=True, interrupt=True)
            except InterruptedError:
                shown("rollback", history.report(ACCOUNT, START, STOP, GROUPS), corrected)
        with opened(root) as (box, store, history):
            after, report = shown("corrected", reconcile(box, store, history, "fix", corrected, complete=True), corrected)
            shown("repeat", reconcile(box, store, history, "fix", corrected, complete=True), corrected)
            record("export", json.loads(export(report, corrected)))
            if history.saved(before)["cents"] != 1200:
                raise ValueError("Original report mutated")
        checked_copy(backup, root / "restored.db", checksum)
        with opened(root, "restored.db") as (box, store, history):
            shown("restored_base", history.report(ACCOUNT, START, STOP, GROUPS), corrected)
            recovered, _ = shown("recovered", reconcile(box, store, history, "fix", corrected, complete=True), corrected)
            if after != recovered:
                raise ValueError("Restored projection diverged")
    return trace


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
