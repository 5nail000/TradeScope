"""BURST-03. Bounded active bodies with independent FIFO lanes, synthetic SQLite only."""
from dataclasses import dataclass
from hashlib import sha256

from burst_store import commit, database, proof, unpack
from delivery import BODY, CAP, DETAIL, HEADER, HEARTBEAT, TRADE
from protocol_lab import Inbox, encode, require

RESERVE = 256
LANES = (TRADE, DETAIL, HEARTBEAT)


@dataclass(frozen=True)
class Frame:
    lane: bytes
    number: int
    raw: bytes

    @property
    def digest(self):
        return sha256(self.raw).digest()

    def ids(self, scope):
        require(self.lane in LANES and type(self.number) is int and self.number > 0
                and type(self.raw) is bytes and 0 < len(self.raw) <= BODY, "bad frame")
        if self.lane == TRADE:
            return tuple(int(e["seq"]) for e in unpack(scope, self.number, self.raw)["events"])
        require(len(self.raw) >= HEADER.size and HEADER.unpack_from(self.raw) == (self.number, self.lane),
                "bad control frame")
        return (self.number,)

    def receipt(self, scope):
        if self.lane == TRADE:
            return proof(unpack(scope, self.number, self.raw), self.raw)
        return sha256(encode([scope.session, self.lane.hex(), self.number, self.digest.hex()])).digest()


def setup(folder, scope, limit):
    require(not any(folder.iterdir()) and type(limit) is int and RESERVE < limit <= CAP,
            "invalid fixture")
    path = folder/"active.sqlite"
    path.touch(exist_ok=False)
    with database(path) as db, db:
        db.execute("CREATE TABLE budget(session TEXT, capacity INTEGER)")
        db.execute("INSERT INTO budget VALUES(?,?)", (scope.session, limit))
        db.execute("""CREATE TABLE frames(
            lane BLOB, n INTEGER, state TEXT NOT NULL, raw BLOB, digest BLOB NOT NULL,
            ids BLOB NOT NULL, reply BLOB, PRIMARY KEY(lane,n),
            CHECK(state IN ('waiting','pinned','confirmed','evicted','overflow')),
            CHECK((state IN ('waiting','pinned'))=(raw IS NOT NULL)),
            CHECK((state='confirmed')=(reply IS NOT NULL)))""")
        db.execute("CREATE UNIQUE INDEX one_pin ON frames(lane) WHERE state='pinned'")
    box = Inbox(folder/"inbox.sqlite")
    try:
        box.db.execute("CREATE TABLE signals(lane BLOB,n INTEGER,digest BLOB,PRIMARY KEY(lane,n))")
    finally:
        box.close()


def capacity(db, scope):
    row = db.execute("SELECT session,capacity FROM budget").fetchall()
    require(len(row) == 1 and row[0][0] == scope.session and RESERVE < row[0][1] <= CAP,
            "unknown queue session")
    return row[0][1]


def usage(db):
    used = dict(db.execute("SELECT lane,SUM(length(raw)) FROM frames WHERE raw IS NOT NULL GROUP BY lane"))
    return used.get(TRADE, 0)+used.get(DETAIL, 0), used.get(HEARTBEAT, 0)


def append(db, scope, frame, *, record=None):
    """Space, disposition of each victim and the new record are one transaction."""
    ids = encode(frame.ids(scope))
    with db:
        db.execute("BEGIN IMMEDIATE")
        limit = capacity(db, scope)
        last = db.execute("SELECT COALESCE(MAX(n),0) FROM frames WHERE lane=?", (frame.lane,)).fetchone()[0]
        require(frame.number == last+1, "wrong input ordinal")
        regular, pulse = usage(db)
        need = len(frame.raw) + (pulse-RESERVE if frame.lane == HEARTBEAT else regular-(limit-RESERVE))
        victims = []
        if need > 0 and frame.lane == TRADE:
            for n, size in db.execute("SELECT n,length(raw) FROM frames WHERE lane=? "
                                      "AND state='waiting' ORDER BY n DESC", (DETAIL,)):
                victims.append((DETAIL, n))
                need -= size
                if need <= 0:
                    break
        accepted = need <= 0
        if accepted:
            db.executemany("UPDATE frames SET state='evicted',raw=NULL WHERE lane=? AND n=? "
                           "AND state='waiting'", victims)
        db.execute("INSERT INTO frames VALUES(?,?,?,?,?,?,NULL)",
                   (frame.lane, frame.number, "waiting" if accepted else "overflow",
                    frame.raw if accepted else None, frame.digest, ids))
        if record is not None:
            record(db, frame, accepted)
        regular, pulse = usage(db)
        require(regular <= limit-RESERVE and pulse <= RESERVE, "budget exceeded")
    return accepted


def pin(db, scope, lane):
    """Never hold a queue transaction over delivery or waiting for the reply."""
    require(lane in LANES)
    with db:
        db.execute("BEGIN IMMEDIATE")
        capacity(db, scope)
        row = db.execute("SELECT n,raw,digest,ids,state FROM frames WHERE lane=? AND raw IS NOT NULL "
                         "ORDER BY n LIMIT 1", (lane,)).fetchone()
        if row is None:
            return None
        n, raw, digest, ids, stage = row
        frame = Frame(lane, n, raw)
        require(frame.digest == digest and encode(frame.ids(scope)) == ids, "damaged head")
        if stage == "waiting":
            db.execute("UPDATE frames SET state='pinned' WHERE lane=? AND n=?", (lane, n))
    return frame


def confirm(db, scope, frame, reply):
    require(frame.receipt(scope) == reply, "wrong receipt")
    with db:
        db.execute("BEGIN IMMEDIATE")
        capacity(db, scope)
        changed = db.execute("UPDATE frames SET state='confirmed',raw=NULL,reply=? "
                             "WHERE lane=? AND n=? AND state='pinned' AND raw=? AND digest=? AND ids=?",
                             (reply, frame.lane, frame.number, frame.raw, frame.digest,
                              encode(frame.ids(scope))))
        require(changed.rowcount == 1, "stale or foreign receipt")


def receive(db, scope, frame):
    if frame.lane == TRADE:
        return commit(db, scope, frame.number, frame.raw)
    frame.ids(scope)
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT OR IGNORE INTO signals VALUES(?,?,?)", (frame.lane, frame.number, frame.digest))
        row = db.execute("SELECT digest FROM signals WHERE lane=? AND n=?",
                         (frame.lane, frame.number)).fetchone()
        require(row == (frame.digest,), "conflicting control record")
    return frame.receipt(scope)
