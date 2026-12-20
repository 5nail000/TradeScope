"""Synthetic WIRE-02. Serial writer, independent journal, disposable node replica.
A trusted surviving witness is supplied by the test. No production authentication.
"""
from contextlib import contextmanager, closing
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
import json
import sqlite3
from threading import RLock

from protocol_lab import Inbox, encode, identifier, parse, receipt, require, symbol_id, uint


@dataclass(frozen=True)
class Identity:
    account: str
    agent: str
    assignment: str
    key_version: int


@dataclass
class Witness:
    digest: str | None = None
    lock: object = field(default_factory=RLock)


SCHEMA = """
CREATE TABLE grants(account TEXT,agent TEXT,assignment TEXT,key_version INTEGER,active INTEGER,
    PRIMARY KEY(account,agent));
CREATE TABLE sessions(account TEXT,agent TEXT,session TEXT,assignment TEXT,
    PRIMARY KEY(account,agent,session));
CREATE TABLE tracking(ordinal INTEGER PRIMARY KEY,account TEXT,agent TEXT,session TEXT,symbols TEXT,
    UNIQUE(account,agent,session));
CREATE TABLE arrivals(account TEXT,agent TEXT,session TEXT,id TEXT,received_ms INTEGER,current_session INTEGER,
    PRIMARY KEY(account,agent,session,id),
    FOREIGN KEY(account,agent,session,id) REFERENCES observations(account,agent,session,id));
CREATE TABLE revisions(account TEXT,deal TEXT,revision INTEGER,owner TEXT,cents INTEGER,
    PRIMARY KEY(account,deal,revision));
CREATE TABLE evidence(account TEXT,deal TEXT,revision INTEGER,agent TEXT,session TEXT,id TEXT,role TEXT,
    PRIMARY KEY(account,deal,revision,agent,session,id,role),
    FOREIGN KEY(account,deal,revision) REFERENCES revisions(account,deal,revision),
    FOREIGN KEY(account,agent,session,id) REFERENCES observations(account,agent,session,id));
CREATE VIEW current_postings AS SELECT * FROM revisions r WHERE revision=(
    SELECT max(revision) FROM revisions WHERE account=r.account AND deal=r.deal);
"""


def fingerprint(db):
    h = sha256()
    for table in ("grants","sessions","tracking","arrivals","packets","observations","membership","revisions","evidence"):
        h.update(table.encode())
        for row in sorted(db.execute("SELECT * FROM "+table)):
            h.update(json.dumps(row,default=bytes.hex,separators=(",",":")).encode()+b"\n")
    return h.hexdigest()


class Continuity:
    def __init__(self, path, witness, *, provision=False):
        self.path = Path(path)
        self.witness = witness
        with witness.lock:
            if provision:
                require(witness.digest is None and not self.path.exists(),"already provisioned")
                with closing(Inbox(self.path)) as box:
                    box.db.executescript(SCHEMA)
                    witness.digest = fingerprint(box.db)
            require(self.path.is_file() and witness.digest is not None, "missing authority")

    @contextmanager
    def _write(self):
        # The in-memory witness and writer survive simulated loss of the serving node.
        with self.witness.lock:
            require(self.path.is_file(),"missing journal")
            with closing(sqlite3.connect(self.path.resolve().as_uri()+"?mode=rw",uri=True)) as db:
                db.execute("PRAGMA foreign_keys=ON")
                db.execute("PRAGMA synchronous=FULL")
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    require(fingerprint(db)==self.witness.digest,"stale journal")
                    yield db
                    digest = fingerprint(db)
                self.witness.digest = digest

    @staticmethod
    def _authorize(db, who):
        require(isinstance(who,Identity) and type(who.key_version) is int,"denied")
        grant = db.execute("SELECT assignment,key_version,active FROM grants WHERE account=? AND agent=?",
                           (who.account,who.agent)).fetchone()
        require(grant==(who.assignment,who.key_version,1),"denied")

    def assign(self, account, agent):
        identifier(account)
        identifier(agent)
        with self._write() as db:
            prior = db.execute("SELECT assignment,active FROM grants WHERE account=? AND agent=?",
                               (account,agent)).fetchone()
            require(not prior or not prior[1],"revoke first")
            assignment = str(int(prior[0])+1) if prior else "1"
            uint(assignment)
            db.execute("INSERT OR REPLACE INTO grants VALUES (?,?,?,1,1)",(account,agent,assignment))
        return Identity(account,agent,assignment,1)

    def change(self, who, *, revoke=False):
        with self._write() as db:
            self._authorize(db,who)
            db.execute("UPDATE grants SET active=?,key_version=key_version+1 WHERE account=? AND agent=?",
                       (int(not revoke),who.account,who.agent))
        if not revoke:
            return Identity(who.account,who.agent,who.assignment,who.key_version+1)

    def register(self, who, session, *, symbols=()):
        identifier(session)
        require(isinstance(symbols,(list,tuple)),"expected instrument list")
        for symbol in symbols:
            symbol_id(symbol)
        roster = encode(sorted(set(symbols))).decode()
        with self._write() as db:
            self._authorize(db,who)
            db.execute("INSERT OR IGNORE INTO sessions VALUES (?,?,?,?)",
                       (who.account,who.agent,session,who.assignment))
            self._session(db,who,session)
            key = who.account,who.agent,session
            db.execute("INSERT OR IGNORE INTO tracking(account,agent,session,symbols) VALUES (?,?,?,?)",
                       (*key,roster))
            require(db.execute("SELECT symbols FROM tracking WHERE account=? AND agent=? AND session=?",
                               key).fetchone()==(roster,),"session scope changed")

    @staticmethod
    def _session(db, who, session):
        require(db.execute("SELECT assignment FROM sessions WHERE account=? AND agent=? AND session=?",
                           (who.account,who.agent,session)).fetchone()==(who.assignment,), "session denied")

    def ingest(self, who, raw, *, interrupt=None, received_ms=None):
        packet = parse(raw,version=2)
        with self._write() as db:
            self._authorize(db,who)
            require((packet["account"],packet["agent"],packet["assignment"])==
                    (who.account,who.agent,who.assignment),"denied")
            self._session(db,who,packet["session"])
            digest = Inbox._insert(db,packet,raw)
            key = who.account,who.agent,packet["session"]
            for item in packet["events"]:
                if item["kind"] not in ("symbol_health","symbol_gap"):
                    continue
                require(type(received_ms) is int and 0<=received_ms<2**63,"receipt time required")
                ordinal,roster = db.execute("SELECT ordinal,symbols FROM tracking WHERE account=? AND agent=? "
                                            "AND session=?",key).fetchone()
                require(item["payload"]["symbol"] in json.loads(roster),"unregistered symbol")
                newest = db.execute("SELECT MAX(ordinal) FROM tracking WHERE account=? AND agent=?",key[:2]).fetchone()[0]
                db.execute("INSERT OR IGNORE INTO arrivals VALUES(?,?,?,?,?,?)",
                           (*key,item["id"],received_ms,int(ordinal==newest)))
            if interrupt=="before":
                raise InterruptedError("uncommitted")
        if interrupt=="after":
            raise InterruptedError("lost reply")
        return encode(receipt(packet,digest))

    def coverage(self, who, symbol, left, right, archive, *, now_ms, heartbeat_limit):
        from stream_lab import coverage
        with self._write() as db:
            self._authorize(db,who)
            return coverage(db,who,symbol,left,right,archive,now_ms,heartbeat_limit)

    def revise(self, account, deal, revision, owner, cents, refs):
        """Trusted reconciliation input only. Never take amounts or owner from the agent."""
        identifier(owner)
        require(type(cents) is int and type(revision) is int and revision>=0 and refs)
        with self._write() as db:
            current = db.execute("SELECT revision,owner,cents FROM current_postings WHERE account=? AND deal=?",
                                 (account,deal)).fetchone()
            if current != (revision,owner,cents):
                require(revision==(current[0]+1 if current else 0),"revision conflict")
                db.execute("INSERT INTO revisions VALUES (?,?,?,?,?)",(account,deal,revision,owner,cents))
            for source,agent,session,uid in refs:
                require(source==account,"foreign account")
                row = db.execute("SELECT body FROM observations WHERE account=? AND agent=? AND session=? AND id=?",
                                 (source,agent,session,uid)).fetchone()
                require(row,"unknown observation")
                item = json.loads(row[0])
                require(item["kind"]=="deal_ref" and item["payload"]["deal"]==deal,"wrong operation")
                db.execute("INSERT OR IGNORE INTO evidence VALUES (?,?,?,?,?,?,?)",
                           (account,deal,revision,agent,session,uid,"support"))

    def restore(self, node):
        """Produce a new replica. A stale or inaccessible journal never authorizes publication."""
        node = Path(node)
        with self.witness.lock:
            require(not node.exists() and self.path.is_file(),"unsafe restore")
            with closing(sqlite3.connect(self.path.resolve().as_uri()+"?mode=ro",uri=True)) as source:
                require(fingerprint(source)==self.witness.digest,"stale journal")
                with closing(sqlite3.connect(node)) as replica:
                    source.backup(replica)
                    require(fingerprint(replica)==self.witness.digest and
                            not replica.execute("PRAGMA foreign_key_check").fetchall(),"incomplete restore")

    def snapshot(self, node, account):
        with self.witness.lock:
            require(self.witness.digest is not None and Path(node).is_file(),"no replica")
            with closing(sqlite3.connect(Path(node).resolve().as_uri()+"?mode=ro",uri=True)) as db:
                db.execute("BEGIN")
                require(fingerprint(db)==self.witness.digest,"unverified coverage")
                postings = db.execute("SELECT deal,revision,owner,cents FROM current_postings "
                                      "WHERE account=? ORDER BY deal",(account,)).fetchall()
                counts = [db.execute("SELECT count(*) FROM "+t+" WHERE account=?",(account,)).fetchone()[0]
                          for t in ("observations","evidence","packets")]
                return postings,counts
