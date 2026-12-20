"""POC-011 offline SQLite experiment. Money in signed integer USD cents."""
from dataclasses import asdict, dataclass
from decimal import Decimal
import json
import sqlite3


@dataclass(frozen=True)
class Event:
    agent: str
    session: str
    seq: int
    uid: str
    account: str
    kind: str
    ticket: str
    parent: str = ""
    cents: int | None = None
    lots: str = ""
    revision: int = 0
    state: str = "active"
    detail: str = ""

    @property
    def key(self):
        return self.account, self.kind, self.ticket

    def payload(self):
        return json.dumps([self.parent, self.cents, self.lots, self.state, self.detail])

    def validate(self, confirmed):
        if not all(isinstance(s, str) and s for s in (*self.key, self.agent, self.session, self.uid)):
            raise ValueError("identity")
        if type(self.seq) is not int or self.seq < 0 or type(self.revision) is not int or self.revision < 0:
            raise ValueError("sequence")
        if self.revision and not confirmed:
            raise ValueError("unverified_revision")
        if self.kind not in ("order", "deal", "adjustment") or self.state not in ("active", "cancelled", "deleted"):
            raise ValueError("kind_or_state")
        if self.kind == "deal":
            try:
                volume = Decimal(self.lots)
            except (ArithmeticError, TypeError):
                raise ValueError("volume") from None
            if not volume.is_finite() or volume <= 0 or not self.parent:
                raise ValueError("volume")
        if self.cents is not None and type(self.cents) is not int:
            raise ValueError("amount")
        if (self.kind == "order" and self.cents is not None) or (self.kind == "adjustment" and self.cents is None):
            raise ValueError("amount")
        if self.state != "active" and (not self.revision or self.cents not in (0, None)):
            raise ValueError("invalid_reversal")


class Conflict(Exception):
    pass


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS packets(id TEXT PRIMARY KEY, body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS seen(uid TEXT PRIMARY KEY, agent TEXT, session TEXT, seq INT,
            account TEXT, kind TEXT, ticket TEXT, body TEXT, UNIQUE(agent,session,seq));
        CREATE TABLE IF NOT EXISTS versions(account TEXT, kind TEXT, ticket TEXT, revision INT,
            payload TEXT, source TEXT, PRIMARY KEY(account,kind,ticket,revision));
        CREATE TABLE IF NOT EXISTS conflicts(account TEXT, kind TEXT, ticket TEXT,
            packet TEXT, body TEXT, resolved_by TEXT, PRIMARY KEY(account,kind,ticket,packet,body));
        CREATE VIEW IF NOT EXISTS current AS
            SELECT v.* FROM versions v WHERE NOT EXISTS (
            SELECT 1 FROM versions n WHERE n.account=v.account AND n.kind=v.kind
            AND n.ticket=v.ticket AND n.revision>v.revision);
        """)

    def close(self):
        self.db.close()

    def ingest(self, packet, events, *, schema=1, confirmed=False, fail=None):
        """confirmed is supplied by the test history reconciler, never read from a payload."""
        if schema != 1:
            return "schema"
        if not packet or not events:
            return "empty"
        try:
            for e in events:
                e.validate(confirmed)
        except ValueError as exc:
            return str(exc)
        bodies = [json.dumps(asdict(e), sort_keys=True) for e in events]
        encoded = json.dumps(bodies)
        blocked = set()
        try:
            with self.db as db:
                db.execute("BEGIN IMMEDIATE")
                old = db.execute("SELECT body FROM packets WHERE id=?", (packet,)).fetchone()
                if old:
                    return "ack" if old[0] == encoded else "packet_conflict"
                for e, body in zip(events, bodies):
                    seen = db.execute("""SELECT account,kind,ticket,body FROM seen
                        WHERE uid=? OR (agent=? AND session=? AND seq=?)""",
                        (e.uid, e.agent, e.session, e.seq)).fetchall()
                    if seen:
                        if len(seen) == 1 and seen[0][3] == body:
                            continue
                        blocked.update(r[:3] for r in seen)
                        raise Conflict
                    db.execute("INSERT INTO seen VALUES (?,?,?,?,?,?,?,?)",
                               (e.uid, e.agent, e.session, e.seq, *e.key, body))
                    versions = db.execute("""SELECT revision,payload FROM versions
                        WHERE account=? AND kind=? AND ticket=? ORDER BY revision DESC""", e.key).fetchall()
                    prior = dict(versions).get(e.revision)
                    if prior is not None:
                        if prior != e.payload():
                            raise Conflict
                        continue
                    if e.revision != (versions[0][0]+1 if versions else 0):
                        raise ValueError("revision_gap")
                    db.execute("INSERT INTO versions VALUES (?,?,?,?,?,?)",
                               (*e.key, e.revision, e.payload(), e.uid))
                    if confirmed and e.revision:
                        db.execute("""UPDATE conflicts SET resolved_by=? WHERE account=? AND kind=?
                            AND ticket=? AND resolved_by IS NULL""", (e.uid, *e.key))
                db.execute("INSERT INTO packets VALUES (?,?)", (packet, encoded))
                if fail == "before":
                    raise InterruptedError("before commit")
        except Conflict:
            blocked.add(e.key)
            with self.db as db:
                for key in blocked:
                    db.execute("INSERT OR IGNORE INTO conflicts VALUES (?,?,?,?,?,NULL)",
                               (*key, packet, body))
            return "conflict"
        except ValueError as exc:
            return str(exc)
        if fail == "after":
            raise InterruptedError("ack lost")
        return "ack"

    def snapshot(self, account):
        rows = self.db.execute("SELECT kind,ticket,revision,payload FROM current WHERE account=?",
                               (account,)).fetchall()
        current = {(k,t): json.loads(p) for k,t,_,p in rows}
        def count(sql):
            return self.db.execute(sql, (account,)).fetchone()[0]

        blocked = count("SELECT count(*) FROM conflicts WHERE account=? AND resolved_by IS NULL")
        unresolved = 0
        amounts = []
        for (kind, ticket), (parent, cents, _, state, _) in current.items():
            if kind == "order" or state != "active":
                continue
            link = ("order" if kind == "deal" else "deal", parent)
            if parent and (link not in current or (kind == "deal" and current[link][3] != "active")):
                unresolved += 1
            amounts.append(cents)
        return dict(observed_deals=count("SELECT count(*) FROM seen WHERE account=? AND kind='deal'"),
                    operations=len(amounts), unresolved=unresolved, conflicts=blocked,
                    versions=count("SELECT count(*) FROM versions WHERE account=?"),
                    cents=None if blocked or None in amounts or not any(k != "order" for k,t in current)
                    else sum(amounts))
