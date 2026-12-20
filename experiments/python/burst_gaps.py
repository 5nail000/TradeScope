"""BURST-08. Durable refusal evidence for one synthetic SQLite queue."""
from hashlib import sha256

from burst_compact import CompactProducer, bounds, compact, verify
from burst_store import BATCH, unpack
from protocol_lab import encode, require


def seed(scope):
    return sha256(encode(["BURST-08", scope.session, scope.last, scope.count])).digest()


def extend(previous, number, digest, entries):
    return sha256(previous + encode([number, [seq for seq, _ in entries]]) +
                  digest + b"".join(value for _, value in entries)).digest()


def prepare_archive(db, scope, *, configure=None):
    with db:
        db.execute("BEGIN IMMEDIATE")
        require(bounds(db, scope) == (0, 0), "fresh queue required")
        db.execute("CREATE TABLE refusal_head(id INTEGER PRIMARY KEY CHECK(id=1), seal BLOB NOT NULL)")
        db.execute("INSERT INTO refusal_head VALUES(1,?)", (seed(scope),))
        db.execute("CREATE TABLE refusals(n INTEGER PRIMARY KEY, digest BLOB NOT NULL)")
        db.execute("""CREATE TABLE refused_events(
            n INTEGER, ordinal INTEGER, seq INTEGER NOT NULL, digest BLOB NOT NULL,
            PRIMARY KEY(n,ordinal))""")
        db.execute("CREATE INDEX refused_seq ON refused_events(seq)")
        if configure is not None:
            configure(db, scope)


def head(db):
    row = db.execute("SELECT seal FROM refusal_head WHERE id=1").fetchone()
    require(row and type(row[0]) is bytes and len(row[0]) == 32, "missing refusal checksum")
    return row[0]


def valid_digest(value):
    return type(value) is bytes and len(value) == 32


def archive(db, scope, through, issued):
    """Check all historical evidence before admitting another deletion or restart."""
    pending = {}
    chain = seed(scope)
    total = 0
    for n, digest in db.execute("SELECT n,digest FROM refusals ORDER BY n"):
        require(0 < n <= issued and valid_digest(digest), "bad refusal")
        entries = []
        for ordinal, seq, value in db.execute(
                "SELECT ordinal,seq,digest FROM refused_events WHERE n=? ORDER BY ordinal", (n,)):
            require(ordinal == len(entries) and type(seq) is int and
                    0 < seq <= scope.last and valid_digest(value), "invalid refusal member")
            entries.append((seq, value))
        ids = [seq for seq, _ in entries]
        require(0 < len(ids) <= BATCH and len(set(ids)) == len(ids), "invalid refusal count")
        total += len(ids)
        chain = extend(chain, n, digest, entries)
        if n > through:
            pending[n] = digest, ids
    require(total == db.execute("SELECT COUNT(*) FROM refused_events").fetchone()[0] and
            chain == head(db), "damaged refusal history")
    return pending


class GapProducer(CompactProducer):
    archive = staticmethod(archive)
    prepare = staticmethod(prepare_archive)

    def lookup(self, data):
        indexed = super().lookup(data)
        if indexed is not None:
            return indexed
        # The bounded index can evict a refusal. A matching retry remains admissible.
        row = self.db.execute("SELECT digest FROM refused_events WHERE seq=? LIMIT 1",
                              (int(data["seq"]),)).fetchone()
        return (row[0], None) if row else None

    def register(self, db, frame, accepted):
        super().register(db, frame, accepted)
        if accepted:
            return
        events = unpack(self.scope, frame.number, frame.raw)["events"]
        entries = [(int(e["seq"]), sha256(encode(e)).digest()) for e in events]
        self.record_refusal(db, frame, entries)

    def record_refusal(self, db, frame, entries):
        chain = extend(head(db), frame.number, frame.digest, entries)
        db.execute("INSERT INTO refusals VALUES(?,?)", (frame.number, frame.digest))
        db.executemany("INSERT INTO refused_events VALUES(?,?,?,?)",
                       ((frame.number, i, seq, digest) for i, (seq, digest) in enumerate(entries)))
        db.execute("UPDATE refusal_head SET seal=? WHERE id=1", (chain,))


def reclaim(db, scope, hook=None):
    return compact(db, scope, hook, archive=archive)


def reconcile(db, inbox, scope, *, reader=archive):
    """Compare two quiescent test databases. An observation can have several refusals."""
    result = {"matched": set(), "missing": set(), "conflict": set()}
    with db, inbox:
        db.execute("BEGIN")
        inbox.execute("BEGIN")
        verify(db, scope, reader)
        for seq, digest in db.execute("SELECT DISTINCT seq,digest FROM refused_events"):
            match = inbox.execute("""SELECT id,seq,body FROM observations
                WHERE account='synthetic' AND agent='A' AND session=? AND (id=? OR seq=?)""",
                                  (scope.session, f"e{seq}", str(seq))).fetchall()
            status = "missing"
            if match:
                status = "conflict"
                if len(match) == 1 and match[0][:2] == (f"e{seq}", str(seq)) and \
                        sha256(match[0][2]).digest() == digest:
                    status = "matched"
            result[status].add(seq)
    return result
