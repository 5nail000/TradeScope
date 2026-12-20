"""BURST-05. Single producer, synthetic observations only. Never deduplicate quote values."""
from hashlib import sha256

from burst_buffer import Frame, append, capacity
from burst_store import BATCH, item, observation, packet, unpack
from delivery import TRADE
from protocol_lab import encode, require


def prepare(db):
    with db:
        db.execute("""CREATE TABLE seen(
            account TEXT,agent TEXT,session TEXT,id TEXT,seq TEXT,digest BLOB NOT NULL,
            accepted_n INTEGER,PRIMARY KEY(account,agent,session,id),
            UNIQUE(account,agent,session,seq))""")
        db.execute("""CREATE TABLE conflicts(
            account TEXT,agent TEXT,session TEXT,id TEXT,seq TEXT,
            original BLOB NOT NULL,other BLOB NOT NULL)""")


def key(scope, data):
    observation(data, scope.last)
    return ("synthetic", "A", scope.session, data["id"], data["seq"])


def previous(db, scope, data):
    identity = key(scope, data)
    row = db.execute("SELECT digest,accepted_n FROM seen WHERE account=? AND agent=? "
                     "AND session=? AND id=? AND seq=?", identity).fetchone()
    if row is None:
        return None
    if row[1] is not None:
        frame = db.execute("SELECT state FROM frames WHERE lane=? AND n=?", (TRADE, row[1])).fetchone()
        require(frame and frame[0] in ("waiting", "pinned", "confirmed"), "lost queue evidence")
    return row


class Producer:
    """Only accepted observations and exact repeats within one batch may be coalesced."""
    def __init__(self, db, scope):
        capacity(db, scope)
        self.db = db
        self.scope = scope
        self.number = db.execute("SELECT COALESCE(MAX(n),0) FROM frames WHERE lane=?", (TRADE,)).fetchone()[0]
        self.pending = {}
        self.copies = []
        self.suppressed = 0
        self.history = []

    def conflict(self, data, original):
        with self.db:
            self.db.execute("INSERT INTO conflicts VALUES(?,?,?,?,?,?,?)",
                            (*key(self.scope, data), original, encode(data)))
        raise ValueError("conflicting observation")

    def lookup(self, data):
        return previous(self.db, self.scope, data)

    def push(self, event):
        data = item(event)
        old = self.lookup(data)
        if old is not None:
            if old[0] != sha256(encode(data)).digest():
                self.conflict(data, old[0])
            if old[1] is not None:
                self.suppressed += 1
                return
        if event.seq in self.pending:
            first = self.pending[event.seq]
            if first != data:
                self.conflict(data, sha256(encode(first)).digest())
            self.copies.append(event)
            return
        self.pending[event.seq] = data
        if len(self.pending) == BATCH:
            self.flush()

    def register(self, db, frame, accepted):
        # Same SQLite transaction as the queue decision. Rejected originals remain retryable.
        for data in unpack(self.scope, frame.number, frame.raw)["events"]:
            prior = previous(db, self.scope, data)
            digest = sha256(encode(data)).digest()
            require(prior is None or prior == (digest, None), "changed index")
            db.execute("INSERT OR REPLACE INTO seen VALUES(?,?,?,?,?,?,?)",
                       (*key(self.scope, data), digest, frame.number if accepted else None))

    def flush(self):
        if not self.pending:
            return
        number = self.number+1
        raw = encode(packet(self.scope.session, number, list(self.pending.values())))
        frame = Frame(TRADE, number, raw)
        accepted = append(self.db, self.scope, frame, record=self.register)
        self.number = number
        self.history.append(frame)
        self.pending.clear()
        copies, self.copies = self.copies, []
        if accepted:
            self.suppressed += len(copies)
        else:
            # One further attempt per actual copy. Never synthesize a retry.
            for event in copies:
                self.push(event)
                self.flush()
