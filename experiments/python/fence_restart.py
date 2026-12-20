"""WARM-09. Local process-lifetime locks and authority checks in a disposable model.
Separate SQLite files emulate independent physical handles. No MT5 integration.
"""
from contextlib import contextmanager, closing
from dataclasses import dataclass
from pathlib import Path
import sqlite3

NAMES = ("leader","slot0","slot1")


class Quarantined(ValueError):
    """The same stream version stays excluded across dispatcher generations."""


def excluded(db, symbol):
    return db.execute("SELECT 1 FROM quarantine WHERE symbol=?", (symbol,)).fetchone() is not None


@dataclass(frozen=True)
class Scope:
    terminal: str
    account: str
    assignment: str


@dataclass(frozen=True)
class Grant:
    scope: Scope
    generation: int
    slot: int
    symbol: str


def initialize(folder,scope):
    """Only for a new, empty test folder. Reopening must never reseed a lost witness."""
    if any(folder.iterdir()) or not all((scope.terminal,scope.account,scope.assignment)):
        raise ValueError("Invalid fixture")
    for name in (*NAMES,"state"):
        with closing(sqlite3.connect(folder/(name+".sqlite"))) as db,db:
            db.execute("CREATE TABLE witness(name,terminal,account,assignment)")
            db.execute("INSERT INTO witness VALUES(?,?,?,?)",(name,scope.terminal,scope.account,scope.assignment))
            if name=="state":
                db.executescript("""
                    CREATE TABLE epoch(g INTEGER PRIMARY KEY, gap INTEGER NOT NULL);
                    INSERT INTO epoch VALUES(1,0);
                    CREATE TABLE work(g INTEGER, slot INTEGER, symbol TEXT, done INTEGER,
                        PRIMARY KEY(g,slot), UNIQUE(g,symbol));
                    CREATE TABLE ready(g INTEGER,symbol TEXT,PRIMARY KEY(g,symbol));
                    CREATE TABLE quarantine(symbol TEXT PRIMARY KEY, g INTEGER NOT NULL,
                        slot INTEGER NOT NULL, binding TEXT NOT NULL, seal BLOB NOT NULL,
                        reason TEXT NOT NULL, arrival INTEGER NOT NULL);
                """)


@contextmanager
def locked(folder,name,scope):
    if name not in (*NAMES,"state"):
        raise ValueError("Unexpected resource")
    path = (Path(folder)/(name+".sqlite")).resolve()
    with closing(sqlite3.connect(path.as_uri()+"?mode=rw",uri=True,timeout=0)) as db:
        try:
            db.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode!=sqlite3.SQLITE_BUSY:
                raise
            yield None
            return
        with db:
            if db.execute("SELECT * FROM witness").fetchall()!=[(name,scope.terminal,scope.account,scope.assignment)]:
                raise ValueError("Unverified authority")
            yield db


def generation(db):
    if db is None:
        raise RuntimeError("Authority busy")
    values = db.execute("SELECT g FROM epoch ORDER BY g").fetchall()
    if not values or values != [(i+1,) for i in range(len(values))]:
        raise ValueError("Invalid epoch chain")
    return len(values)


def busy(folder,scope):
    state=[]
    for slot in (0,1):
        with locked(folder,f"slot{slot}",scope) as guard:
            state.append(guard is None)
    return tuple(state)


@contextmanager
def recover(folder,scope,expected,*,crash=None):
    """Caller supplies an independent expected generation and reverified assignment."""
    with locked(folder,"leader",scope) as leader:
        if leader is None:
            raise RuntimeError("Supervisor alive")
        with locked(folder,"state",scope) as db:
            current=generation(db)
            if current!=expected:
                raise ValueError("Stale witness")
            # Scope and existence of both physical resources must be checked first.
            busy(folder,scope)
            db.execute("INSERT INTO epoch VALUES(?,1)",(current+1,))
            if crash:
                crash()
        yield Coordinator(folder,scope,current+1,leader)


@contextmanager
def acquire(folder,scope,epoch,symbol):
    """Hold the selected physical lock through the publication decision."""
    if not symbol:
        raise ValueError("Missing symbol")
    for slot in (0,1):
        with locked(folder,f"slot{slot}",scope) as guard:
            if guard is None:
                continue
            with locked(folder,"state",scope) as db:
                if epoch!=generation(db):
                    raise ValueError("Stale assignment")
                if excluded(db, symbol):
                    raise Quarantined(symbol)
                if db.execute("SELECT 1 FROM work WHERE g=? AND symbol=? UNION ALL "
                              "SELECT 1 FROM ready WHERE g=? AND symbol=?",(epoch,symbol,epoch,symbol)).fetchone():
                    raise ValueError("Duplicate work")
                if db.execute("SELECT 1 FROM work WHERE g=? AND slot=?",(epoch,slot)).fetchone():
                    continue
                old = db.execute("SELECT DISTINCT slot FROM work WHERE g<? AND symbol=?",(epoch,symbol))
                for (prior,) in old:
                    if prior!=slot:
                        with locked(folder,f"slot{prior}",scope) as witness:
                            if witness is None:
                                raise ValueError("Old symbol still in use")
                db.execute("INSERT INTO work VALUES(?,?,?,0)",(epoch,slot,symbol))
            yield Grant(scope,epoch,slot,symbol)
            return
    yield None


def submit(folder,grant):
    """A candidate is not readiness. The current dispatcher must accept it separately."""
    with locked(folder,"state",grant.scope) as db:
        if generation(db)!=grant.generation or excluded(db, grant.symbol):
            return False
        return db.execute("UPDATE work SET done=1 WHERE g=? AND slot=? AND symbol=? AND done=0",
                          (grant.generation,grant.slot,grant.symbol)).rowcount==1


@dataclass(frozen=True)
class Coordinator:
    folder: Path
    scope: Scope
    epoch: int
    leader: sqlite3.Connection

    def accept(self,slot,symbol):
        if slot not in (0,1) or not self.leader.in_transaction:
            raise ValueError("Invalid admission")
        with locked(self.folder,f"slot{slot}",self.scope) as guard:
            if guard is None:
                return False
            with locked(self.folder,"state",self.scope) as db:
                if generation(db)!=self.epoch or excluded(db, symbol):
                    return False
                if not db.execute("DELETE FROM work WHERE g=? AND slot=? AND symbol=? AND done=1",
                                  (self.epoch,slot,symbol)).rowcount:
                    return False
                db.execute("INSERT INTO ready VALUES(?,?)",(self.epoch,symbol))
                return True
