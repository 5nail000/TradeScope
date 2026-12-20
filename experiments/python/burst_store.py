"""BURST-02. Two disposable databases, one synthetic stream. No network or MT5."""
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from hashlib import sha256
import sqlite3

from burst import Fact, Observation
from protocol_lab import MAX_BODY, Inbox, decode, encode, receipt, require

# This offline fixture has order, fill and SL bodies. It is not a wire schema.
PROFILE = "BURST-02"
BATCH = 64


@dataclass(frozen=True)
class Manifest:
    session: str
    last: int
    count: int
    peak: int
    seal: str


def item(event):
    return dict(id=f"e{event.seq}", seq=str(event.seq), fact=asdict(event.fact))


def packet(session, number, events):
    return dict(v=PROFILE, account="synthetic", agent="A", session=session,
                packet=f"p{number}", events=events)


def batches(session, arrivals):
    """Keep first arrivals in order. Separate retries from the same packet."""
    number = 0
    for start in range(0, len(arrivals), BATCH):
        first, retry = {}, {}
        for event in arrivals[start:start+BATCH]:
            target = retry if event.seq in first else first
            require(event.seq not in target, "more than one source retry")
            target[event.seq] = item(event)
        for group in (first, retry):
            if group:
                number += 1
                yield encode(packet(session, number, list(group.values())))


def observation(data, last):
    require(type(data) is dict and type(data.get("seq")) is str and data["seq"].isdigit())
    seq = int(data["seq"])
    require(1 <= seq <= last and type(data.get("fact")) is dict)
    raw = data["fact"]
    require(set(raw) == set(Fact.__dataclass_fields__) and raw["kind"] in
            ("open_order", "open_fill", "close_order", "close_fill", "sl"))
    require(all(type(raw[k]) is int for k in ("position", "order", "deal", "cents")))
    require(type(raw["stop_points"]) is int if raw["kind"] == "sl" else raw["stop_points"] is None)
    value = Observation(seq, Fact(**raw))
    require(data == item(value), "invalid observation")
    return value


def unpack(manifest, number, raw):
    data = decode(raw, MAX_BODY)
    require(type(data) is dict and type(data.get("events")) is list)
    events = data["events"]
    require(1 <= len(events) <= BATCH and 1 <= number <= manifest.count)
    ids = {observation(row, manifest.last).seq for row in events}
    require(len(ids) == len(events) and raw == encode(packet(manifest.session, number, events)),
            "wrong scope or duplicate event")
    return data


def seal(session, last, bodies):
    digests = [sha256(body).hexdigest() for body in bodies]
    return sha256(encode([session, last, digests])).hexdigest()


def proof(packet_data, raw):
    return encode(receipt(packet_data, sha256(raw).hexdigest()))


@contextmanager
def database(path):
    # Reopening must fail on a lost file, never silently reseed it.
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=rw", uri=True, timeout=1)) as db:
        db.execute("PRAGMA synchronous=FULL")
        yield db


def provision(folder, session, last, arrivals):
    require(not any(folder.iterdir()) and last > 0 and arrivals, "expected fresh fixture")
    bodies = list(batches(session, arrivals))
    manifest = Manifest(session, last, len(bodies), len(arrivals), seal(session, last, bodies))
    queue = folder/"queue.sqlite"
    queue.touch(exist_ok=False)
    with database(queue) as db, db:
        db.execute("CREATE TABLE outbox(n INTEGER PRIMARY KEY,body BLOB NOT NULL,ack BLOB)")
        db.executemany("INSERT INTO outbox(n,body) VALUES(?,?)", enumerate(bodies, 1))
    with closing(Inbox(folder/"inbox.sqlite")):
        pass
    return manifest


def pending(db, manifest):
    """Cold recovery. Retain acknowledged bytes for the independent final audit."""
    require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "broken queue")
    rows = db.execute("SELECT n,body,ack FROM outbox ORDER BY n").fetchall()
    require(len(rows) == manifest.count and
            seal(manifest.session, manifest.last, [r[1] for r in rows]) == manifest.seal,
            "missing or altered packet")
    remaining, total = [], 0
    for expected, (number, raw, reply) in enumerate(rows, 1):
        require(number == expected, "packet gap")
        data = unpack(manifest, number, raw)
        total += len(data["events"])
        if reply is None:
            remaining.append((number, raw))
        else:
            require(not remaining and reply == proof(data, raw), "invalid receipt prefix")
    require(total == manifest.peak, "wrong peak")
    return remaining


def commit(inbox, manifest, number, raw, hook=None):
    data = unpack(manifest, number, raw)
    with inbox:
        inbox.execute("BEGIN IMMEDIATE")
        digest = Inbox._insert(inbox, data, raw)
        if hook:
            hook("before")
    if hook:
        hook("after")
    return encode(receipt(data, digest))


def acknowledge(queue, manifest, number, raw, reply, hook=None):
    data = unpack(manifest, number, raw)
    require(reply == proof(data, raw), "unbound receipt")
    with queue:
        queue.execute("BEGIN IMMEDIATE")
        head = queue.execute("SELECT n,body FROM outbox WHERE ack IS NULL ORDER BY n LIMIT 1").fetchone()
        require(head == (number, raw), "receipt for a different packet")
        changed = queue.execute("UPDATE outbox SET ack=? WHERE n=? AND ack IS NULL", (reply, number))
        require(changed.rowcount == 1, "stale receipt")
        if hook:
            hook("ack")


def deliver(queue, inbox, manifest, number, raw, hook=None):
    reply = commit(inbox, manifest, number, raw, hook)
    acknowledge(queue, manifest, number, raw, reply, hook)


def audit(inbox, manifest, expected):
    """Verify every packet, membership and unique observation, including the lost-ACK tail."""
    require(inbox.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "broken inbox")
    packets, links, observations = set(), set(), {}
    for number, raw in expected:
        data = unpack(manifest, number, raw)
        scope = data["account"], data["agent"], data["session"]
        pk = (*scope, data["packet"])
        packets.add((*pk, sha256(raw).hexdigest()))
        for event in data["events"]:
            links.add((*pk, event["id"]))
            key = (*scope, event["id"], event["seq"])
            body = encode(event)
            require(observations.setdefault(key, body) == body, "conflicting source")
    require(set(inbox.execute("SELECT * FROM packets")) == packets, "wrong committed packets")
    require(set(inbox.execute("SELECT * FROM membership")) == links, "wrong membership")
    received = inbox.execute("SELECT * FROM observations ORDER BY rowid").fetchall()
    require({row[:-1]:row[-1] for row in received} == observations, "wrong durable observations")
    return [observation(decode(row[-1], MAX_BODY), manifest.last) for row in received]
