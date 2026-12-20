"""BURST-06. One writer, bounded local deduplication index, synthetic events only."""
from hashlib import sha256
import json

from burst_dedup import Producer
from burst_store import unpack
from delivery import TRADE
from protocol_lab import encode, require


class BoundedProducer(Producer):
    """Retain old active bindings, evict finished ones first. A miss is not an ACK."""
    def __init__(self, db, scope, limit):
        super().__init__(db, scope)
        require(type(limit) is int and limit > 0, "invalid index budget")
        self.limit = limit
        self.bypassed = 0
        self.evicted = 0
        self.lookup_hits = 0
        require(self.count() <= limit, "index exceeds configured budget")
        # A corrupt membership list must not conceal an unindexed observation at restart.
        for n, ids, raw, digest in db.execute("SELECT n,ids,raw,digest FROM frames WHERE lane=? "
                                              "AND state IN ('waiting','pinned')", (TRADE,)):
            require(sha256(raw).digest() == digest, "damaged active packet")
            events = unpack(scope, n, raw)["events"]
            require(encode([int(e["seq"]) for e in events]) == ids, "different membership")
            for event in events:
                indexed = super().lookup(event)
                require(indexed is None or indexed == (sha256(encode(event)).digest(), n),
                        "wrong active binding")

    def count(self):
        return self.db.execute("SELECT COUNT(*) FROM seen").fetchone()[0]

    def lookup(self, data):
        old = super().lookup(data)
        if old is not None:
            return old
        # The bounded index may omit a NEW entry if every existing row is protected.
        # Its immutable packet remains the authority, including after a cold reopen.
        seq = int(data["seq"])
        rows = self.db.execute("SELECT n,ids,raw,digest FROM frames WHERE lane=? "
                               "AND state IN ('waiting','pinned') ORDER BY n", (TRADE,))
        for number, ids, raw, digest in rows:
            if seq not in json.loads(ids):
                continue
            require(sha256(raw).digest() == digest, "damaged active packet")
            events = unpack(self.scope, number, raw)["events"]
            require(encode([int(e["seq"]) for e in events]) == ids, "different membership")
            current = next(e for e in events if e["seq"] == data["seq"])
            self.lookup_hits += 1
            return sha256(encode(current)).digest(), number
        return None

    def register(self, db, frame, accepted):
        # Caller holds the queue's write transaction. No partial trim can become visible.
        super().register(db, frame, accepted)
        excess = self.count()-self.limit
        if excess <= 0:
            return
        removed = db.execute("""
            DELETE FROM seen WHERE rowid IN (
              SELECT s.rowid FROM seen s LEFT JOIN frames f
              ON f.lane=? AND f.n=s.accepted_n
              WHERE s.accepted_n IS NULL OR f.state='confirmed'
              ORDER BY s.rowid LIMIT ?
            )""", (TRADE, excess)).rowcount
        self.evicted += removed
        excess -= removed
        if excess:
            # No room to index all new rows. Never remove an older unacknowledged binding.
            require(accepted, "unexpected unindexed rejection")
            omitted = db.execute("DELETE FROM seen WHERE rowid IN (SELECT rowid FROM seen "
                                 "WHERE accepted_n=? ORDER BY rowid DESC LIMIT ?)",
                                 (frame.number, excess)).rowcount
            require(omitted == excess, "protected index full")
            self.bypassed += omitted
        require(self.count() <= self.limit, "index overflow")
