"""GRID-03. Lab only. Confirmed synthetic streams, post-frame checkpoints, no MT5."""
from dataclasses import asdict, dataclass, fields
from decimal import Decimal
from hashlib import sha256
import json
import sqlite3

from basket_lab import Cycle, Fill, Frame, Leg, Quote, ReplayState, advance


def _decimal(value):
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError("Invalid money or volume")
    return {"$decimal": str(value)}


def _decode(value):
    if len(value) == 1 and isinstance(value.get("$decimal"), str):
        return Decimal(value["$decimal"])
    return value


def pack(value):
    # Leg insertion order matters for grid steps. Never sort these dictionaries.
    return json.dumps(value, default=_decimal, allow_nan=False, separators=(",", ":")).encode()


def unpack(raw):
    return json.loads(raw, object_hook=_decode)


def digest(payload):
    return sha256(payload).hexdigest()


def frame_bytes(frame):
    obj = asdict(frame)
    obj["quotes"] = dict(sorted(obj["quotes"].items()))
    return pack(obj)


def decode_frame(raw):
    f = unpack(raw)
    return Frame(f["ms"], {k: Quote(**q) for k,q in f["quotes"].items()},
                 tuple(Fill(**v) for v in f["fills"]), tuple(f["gaps"]), f["ordered"])


def state_bytes(state):
    # Avoid dataclasses.asdict on defaultdict. Persist only domain data, no executable objects.
    cycles = []
    for c in state.cycles:
        record = {f.name: getattr(c, f.name) for f in fields(c)}
        record["legs"] = [asdict(leg) for leg in c.legs.values()]
        record["actions"] = [[ms, asdict(fill)] for ms, fill in c.actions]
        cycles.append(record)
    return pack(dict(cycles=cycles, timeline=state.timeline, gap_floor=state.gap_floor,
                     quotes={k: asdict(q) for k,q in state.quotes.items()}))


def restore(raw):
    obj = unpack(raw)
    cycles = []
    for record in obj["cycles"]:
        record["legs"] = {leg["position"]: Leg(**leg) for leg in record["legs"]}
        record["actions"] = [(ms, Fill(**fill)) for ms,fill in record["actions"]]
        cycles.append(Cycle(**record))
    return ReplayState(cycles, obj["timeline"], {k: Quote(**q) for k,q in obj["quotes"].items()},
                       obj["gap_floor"])


@dataclass(frozen=True)
class Policy:
    account: str
    contracts: tuple
    max_age_ms: int
    ambiguous: tuple = ()
    rule: str = "basket-cycle-v1/grid-path-v2/sync-portfolio-v2/checkpoint-2"

    def anchor(self):
        if not self.account or not self.rule or len(dict(self.contracts)) != len(self.contracts):
            raise ValueError("Invalid policy")
        return digest(pack(asdict(self)))


@dataclass(frozen=True)
class Entry:
    ms: int
    revision: int
    payload: str
    sources: str = ""

    def link(self, previous):
        return digest(pack([previous, self.ms, self.revision, self.payload, self.sources]))


@dataclass(frozen=True)
class Manifest:
    """Independent reconciliation result. Only identities and hashes, no events."""
    policy: Policy
    entries: tuple
    flat_start: bool

    def links(self):
        if self.flat_start is not True:
            raise ValueError("Unknown initial inventory")
        if not self.entries:
            raise ValueError("Empty window")
        links = [self.policy.anchor()]
        last = -1
        for e in self.entries:
            if type(e.ms) is not int or e.ms <= last or type(e.revision) is not int or e.revision < 0:
                raise ValueError("Invalid confirmed sequence")
            links.append(e.link(links[-1]))
            last = e.ms
        return links


def confirmed(policy, frames, *, flat_start, revisions=None, sources=None):
    """Fixture for the separate history verifier. Never trust a client-supplied flat flag."""
    revisions = {} if revisions is None else revisions
    sources = {} if sources is None else sources
    entries = tuple(Entry(f.ms, revisions.get(f.ms, 0), digest(frame_bytes(f)),
                          sources.get(f.ms,"")) for f in frames)
    if (revisions.keys() | sources.keys()) - {e.ms for e in entries}:
        raise ValueError("Revision outside window")
    return Manifest(policy, entries, flat_start)


@dataclass
class Result:
    report: dict
    restored: int
    applied: int
    head: str


class Journal:
    """Single writer. Caller supplies a trusted manifest again after every restart."""
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS frames(
                digest TEXT PRIMARY KEY, body BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS snapshots(
                head TEXT PRIMARY KEY, checksum TEXT NOT NULL, body BLOB NOT NULL);
        """)

    def close(self):
        self.db.close()

    def record(self, frames):
        with self.db as db:
            for frame in frames:
                raw = frame_bytes(frame)
                db.execute("INSERT OR IGNORE INTO frames VALUES (?,?)", (digest(raw),raw))

    def _read(self, entry):
        row = self.db.execute("SELECT body FROM frames WHERE digest=?", (entry.payload,)).fetchone()
        if not row or digest(row[0]) != entry.payload:
            raise ValueError("Missing or damaged journal frame")
        frame = decode_frame(row[0])
        if frame.ms != entry.ms:
            raise ValueError("Frame time mismatch")
        return frame

    def _start(self, links, entries):
        for count in range(len(entries), 0, -1):
            head = links[count]
            row = self.db.execute("SELECT checksum,body FROM snapshots WHERE head=?", (head,)).fetchone()
            if row is None:
                continue
            checksum, raw = row
            if digest(head.encode()+raw) != checksum:
                continue  # try an older snapshot, or rebuild from verified frames
            state = restore(raw)
            if len(state.timeline) != count or state.timeline[-1]["ms"] != entries[count-1].ms:
                raise ValueError("Checkpoint boundary mismatch")
            return count, state
        return 0, ReplayState()

    def resume(self, manifest, *, save=False, before_commit=None):
        links = manifest.links()
        policy, entries = manifest.policy, manifest.entries
        count, state = self._start(links, entries)
        tail = (self._read(e) for e in entries[count:])
        advance(state, policy.account, tail, dict(policy.contracts),
                max_age_ms=policy.max_age_ms, ambiguous=policy.ambiguous)
        result = Result(state.report(policy.account), count, len(entries)-count, links[-1])
        if save and count < len(entries):
            self._save(state, links, count, before_commit)
        return result

    def _save(self, state, links, count, before_commit):
        raw = state_bytes(state)
        head = links[-1]
        checksum = digest(head.encode()+raw)
        with self.db as db:
            db.execute("INSERT OR REPLACE INTO snapshots VALUES (?,?,?)", (head,checksum,raw))
            if before_commit is not None:
                before_commit()
