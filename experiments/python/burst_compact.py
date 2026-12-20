"""BURST-07. Reclaim a verified ACK prefix in an isolated synthetic trade lane."""
from hashlib import sha256

from burst_buffer import Frame, capacity
from burst_index import BoundedProducer
from burst_store import BATCH, packet
from delivery import TRADE
from protocol_lab import decode, encode, receipt, require


def seal(scope, through, issued):
    return sha256(encode(["BURST-07", scope.session, scope.last, scope.count,
                          TRADE.hex(), through, issued])).digest()


def initialize(db, scope):
    """Only enable for a fresh sender. Never recreate a lost checkpoint on reopen."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        capacity(db, scope)
        require(not db.execute("SELECT 1 FROM frames WHERE lane=?", (TRADE,)).fetchone()
                and not db.execute("SELECT 1 FROM seen").fetchone(), "nonempty sender")
        db.execute("""CREATE TABLE progress(
            singleton INTEGER PRIMARY KEY CHECK(singleton=1),
            through INTEGER NOT NULL, issued INTEGER NOT NULL, checksum BLOB NOT NULL)""")
        db.execute("INSERT INTO progress VALUES(1,0,0,?)", (seal(scope, 0, 0),))


def bounds(db, scope):
    capacity(db, scope)
    row = db.execute("SELECT through,issued,checksum FROM progress WHERE singleton=1").fetchone()
    require(row is not None, "lost checkpoint")
    through, issued, checksum = row
    require(type(through) is int and type(issued) is int and
            (through == issued == 0 or 0 <= through < issued <= scope.count) and
            seal(scope, through, issued) == checksum, "damaged checkpoint")
    return through, issued


def verify(db, scope, archive=None):
    """Caller owns the snapshot. A gap or a damaged receipt blocks reclamation."""
    through, issued = bounds(db, scope)
    refused = archive(db, scope, through, issued) if archive else {}
    expected = through
    prefix = through
    active = False
    indexed = {}
    for n, seq in db.execute("SELECT accepted_n,seq FROM seen WHERE accepted_n IS NOT NULL"):
        require(type(n) is int and through < n <= issued, "missing indexed frame")
        indexed.setdefault(n, set()).add(seq)
    for n, state, raw, digest, member, reply in db.execute(
            "SELECT n,state,raw,digest,ids,reply FROM frames WHERE lane=? ORDER BY n", (TRADE,)):
        expected += 1
        require(n == expected and type(n) is int, "ordinal gap")
        ids = decode(member, 4096)
        require(type(ids) is list and 1 <= len(ids) <= BATCH and
                all(type(i) is int and 1 <= i <= scope.last for i in ids) and
                len(set(ids)) == len(ids) and member == encode(ids) and
                type(digest) is bytes and len(digest) == 32, "invalid metadata")
        if n in indexed:
            require(state != "overflow" and indexed[n].issubset(map(str, ids)),
                    "wrong indexed membership")
        if state == "confirmed":
            # The synthetic ACK binds the digest and count. The original body is gone.
            proof = receipt(packet(scope.session, n, ids), digest.hex())
            require(not active and reply == encode(proof), "unverified confirmation")
            if n == prefix+1:
                prefix = n
        elif state in ("waiting", "pinned"):
            frame = Frame(TRADE, n, raw)
            require((not active or state == "waiting") and frame.digest == digest and
                    encode(frame.ids(scope)) == member, "damaged active frame")
            active = True
        else:
            require(state == "overflow", "unexpected trade disposition")
            if archive:
                require(refused.pop(n, None) == (digest, ids), "unverified refusal")
                if n == prefix+1:
                    prefix = n
    require(not refused, "wrong refusal disposition")
    require(expected == issued, "missing or extra tail")
    oldest = min(indexed, default=None)
    # Keep the MAX(n) anchor used by append() and all frames referenced by the index.
    return through, issued, min(prefix, max(0, issued-1), oldest-1 if oldest else issued)


class CompactProducer(BoundedProducer):
    archive = None

    def __init__(self, db, scope, limit):
        with db:
            db.execute("BEGIN IMMEDIATE")
            verify(db, scope, self.archive)
            super().__init__(db, scope, limit)

    def register(self, db, frame, accepted):
        through, issued = bounds(db, self.scope)
        require(frame.number == issued+1, "stale allocator")
        super().register(db, frame, accepted)
        db.execute("UPDATE progress SET issued=?,checksum=? WHERE singleton=1",
                   (frame.number, seal(self.scope, through, frame.number)))


def compact(db, scope, hook=None, *, archive=None):
    """BURST-07 stops at overflow. BURST-08 requires separate verified evidence."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        through, issued, end = verify(db, scope, archive)
        if end == through:
            return 0
        changed = db.execute("DELETE FROM frames WHERE lane=? AND n<=? AND state IN ('confirmed','overflow')",
                             (TRADE, end))
        require(changed.rowcount == end-through, "incomplete cleanup")
        if hook:
            hook("deleted")
        db.execute("UPDATE progress SET through=?,checksum=? WHERE singleton=1",
                   (end, seal(scope, end, issued)))
        if hook:
            hook("checkpoint")
    if hook:
        hook("committed")
    return end-through
