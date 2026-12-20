"""BURST-10. One immutable event list per distinct ordered refusal block in a synthetic session."""
from hashlib import sha256

from burst_gaps import GapProducer, head, prepare_archive, valid_digest
from burst_store import BATCH
from protocol_lab import encode, require


def seed(scope):
    return sha256(encode(["BURST-10", scope.session, scope.last, scope.count])).digest()


def configure(db, scope):
    # Only called in the transaction creating a fresh, empty archive.
    db.execute("ALTER TABLE refusals ADD COLUMN block INTEGER NOT NULL DEFAULT 0")
    db.execute("ALTER TABLE refusals ADD COLUMN fingerprint BLOB")
    db.execute("CREATE UNIQUE INDEX first_block ON refusals(fingerprint) WHERE fingerprint IS NOT NULL")
    db.execute("UPDATE refusal_head SET seal=? WHERE id=1", (seed(scope),))


def fingerprint(entries):
    return sha256(encode([seq for seq, _ in entries]) + b"".join(d for _, d in entries)).digest()


def extend(previous, number, packet_digest, block, key):
    return sha256(previous + encode([number, block]) + packet_digest + key).digest()


def members(db, scope, block):
    entries = []
    for ordinal, seq, digest in db.execute(
            "SELECT ordinal,seq,digest FROM refused_events WHERE n=? ORDER BY ordinal", (block,)):
        require(ordinal == len(entries) and type(seq) is int and
                0 < seq <= scope.last and valid_digest(digest), "bad shared member")
        entries.append((seq, digest))
    require(0 < len(entries) <= BATCH and len({seq for seq, _ in entries}) == len(entries),
            "bad shared block size")
    return entries


def archive(db, scope, through, issued):
    chain = seed(scope)
    blocks = {}
    pending = {}
    total = 0
    for n, digest, block, key in db.execute(
            "SELECT n,digest,block,fingerprint FROM refusals ORDER BY n"):
        require(type(block) is int and 0 < block <= n <= issued and valid_digest(digest),
                "bad shared refusal")
        if block == n:
            entries = members(db, scope, block)
            require(key == fingerprint(entries), "damaged shared block")
            blocks[n] = key
            total += len(entries)
        else:
            require(key is None and block in blocks, "missing shared block")
            key = blocks[block]
        chain = extend(chain, n, digest, block, key)
        if n > through:
            entries = members(db, scope, block) if block != n else entries
            pending[n] = digest, [seq for seq, _ in entries]
    require(total == db.execute("SELECT COUNT(*) FROM refused_events").fetchone()[0] and
            chain == head(db), "damaged shared history")
    return pending


class SharedProducer(GapProducer):
    archive = staticmethod(archive)

    @staticmethod
    def prepare(db, scope):
        prepare_archive(db, scope, configure=configure)

    def record_refusal(self, db, frame, entries):
        key = fingerprint(entries)
        row = db.execute("SELECT n FROM refusals WHERE fingerprint=?", (key,)).fetchone()
        n = frame.number
        block = n if row is None else row[0]
        if row is not None:
            require(members(db, self.scope, block) == entries, "different shared content")
        chain = extend(head(db), n, frame.digest, block, key)
        db.execute("INSERT INTO refusals(n,digest,block,fingerprint) VALUES(?,?,?,?)",
                   (n, frame.digest, block, key if row is None else None))
        if row is None:
            db.executemany("INSERT INTO refused_events VALUES(?,?,?,?)",
                           ((n, i, seq, value) for i, (seq, value) in enumerate(entries)))
        db.execute("UPDATE refusal_head SET seal=? WHERE id=1", (chain,))
