"""WARM-17. Disposable two-slot journal and cold replay from committed records only."""
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass, field
import json
import re

from fence_restart import Scope, initialize, locked
from queue_report import TIERS, check
from verdict_recovery import Assignment, digest, validate_result

PRIORITIES = (0, *TIERS[1:])  # Same fixed urgent role as WARM-15.


def encode(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True)


@dataclass(frozen=True)
class Catalog:
    context: str
    symbols: tuple
    counts: tuple
    hashes: tuple

    def __post_init__(self):
        check(all(isinstance(v,tuple) and len(v)==10 for v in
                  (self.symbols,self.counts,self.hashes)), "Incomplete reference")
        for role in range(10):
            Assignment(self.context,1,0,(role,-1),self.symbols,self.counts[role],self.hashes[role])

    @property
    def scope(self):
        manifest = encode((self.context,self.symbols,self.counts,self.hashes,PRIORITIES))
        return Scope("journal-fixture",self.context,digest(manifest.encode()))


@dataclass(frozen=True)
class Ticket:
    scope: Scope
    epoch: int
    slot: int
    role: int
    ordinal: int


@dataclass
class State:
    scope: Scope
    head: str
    seq: int = 0
    epoch: int = 0
    owners: dict = field(default_factory=dict)
    entered: set = field(default_factory=set)
    receipts: dict = field(default_factory=dict)
    done: set = field(default_factory=set)
    ready: set = field(default_factory=set)

    def next_role(self):
        waiting = set(range(10))-self.done-{t.role for t in self.owners.values()}
        return min(waiting,key=lambda r:(PRIORITIES[r],r)) if waiting else None

    def apply(self, action):
        # The same transition checks run for both new operations and cold replay.
        check(type(action) is list and action and type(action[0]) is str, "Malformed event")
        kind, *args = action
        check(all(type(x) is int for x in (args[:-1] if kind=="verdict" else args)), "Bad event type")
        if kind == "open":
            check(args == [self.epoch+1], "Broken generation chain")
            self.epoch += 1
            self.done.clear()
            self.ready.clear()
            # Prior owners remain fenced until the new leader can prove physical release.
        elif kind == "grant":
            check(self.epoch and len(args)==2 and args[0] in (0,1) and args[0] not in self.owners
                  and args[1]==self.next_role(), "Invalid grant or priority")
            slot, role = args
            self.owners[slot] = Ticket(self.scope,self.epoch,slot,role,self.seq+1)
        else:
            check(len(args)==(4 if kind=="verdict" else 2) and args[0] in self.owners,
                  "Unknown assignment")
            slot, ordinal = args[:2]
            ticket = self.owners[slot]
            check(ticket.ordinal==ordinal and (ticket.epoch < self.epoch if kind=="retire"
                  else ticket.epoch==self.epoch), "Stale owner")
            if kind=="enter":
                check(ticket not in self.entered, "Second reader")
                self.entered.add(ticket)
            elif kind=="verdict":
                check(ticket in self.entered and ticket not in self.receipts
                      and args[2] in (0,2,3,4) and type(args[3]) is str
                      and re.fullmatch("[0-9A-F]{64}",args[3]), "Invalid verdict")
                self.receipts[ticket] = (args[2],args[3])
            elif kind=="release":
                check(ticket in self.receipts, "No committed verdict")
                self.done.add(ticket.role)
                if self.receipts[ticket][0] == 0:
                    self.ready.add(ticket.role)
                del self.owners[slot]
            else:
                check(kind=="retire", "Unknown operation")
                del self.owners[slot]
        self.seq += 1
        self.head = digest(encode([self.head,self.seq,action]).encode())


def create(folder, catalog):
    """New synthetic fixture only. Takeover never initializes storage."""
    scope = catalog.scope
    initialize(folder,scope)
    with locked(folder,"state",scope) as db:
        db.execute("CREATE TABLE journal(seq INTEGER PRIMARY KEY, body TEXT NOT NULL, hash TEXT NOT NULL)")
        db.execute("CREATE TABLE head(singleton INTEGER PRIMARY KEY CHECK(singleton=1), n INTEGER, hash TEXT)")
        db.execute("INSERT INTO head VALUES(1,0,?)",(scope.assignment,))


def replay(db, scope):
    if db is None:
        raise RuntimeError("State busy")
    state = State(scope,scope.assignment)
    for seq,body,checksum in db.execute("SELECT seq,body,hash FROM journal ORDER BY seq"):
        check(seq==state.seq+1 and type(body) is str, "Missing journal entry")
        action = json.loads(body)
        check(encode(action)==body, "Noncanonical event")
        state.apply(action)
        check(checksum==state.head, "Broken journal chain")
    check(db.execute("SELECT * FROM head").fetchall()==[(1,state.seq,state.head)], "Wrong journal head")
    epochs = [(i,int(i>1)) for i in range(1,max(1,state.epoch)+1)]
    check(db.execute("SELECT g,gap FROM epoch ORDER BY g").fetchall()==epochs, "Wrong gap history")
    return state


def read_state(folder,catalog):
    with locked(folder,"state",catalog.scope) as db:
        return replay(db,catalog.scope)


def append(db, state, action, fault=None):
    old = state.head
    state.apply(action)
    db.execute("INSERT INTO journal VALUES(?,?,?)",(state.seq,encode(action),state.head))
    if fault:
        fault("event")
    if action[0]=="open" and state.epoch>1:
        db.execute("INSERT INTO epoch VALUES(?,1)",(state.epoch,))
    changed = db.execute("UPDATE head SET n=?,hash=? WHERE singleton=1 AND n=? AND hash=?",
                         (state.seq,state.head,state.seq-1,old))
    check(changed.rowcount==1, "Head moved")
    if fault:
        fault("head")


@contextmanager
def dispatch(folder,catalog,expected,*,fault=None):
    """Every new dispatcher opens a fresh generation, including a second reserve."""
    scope = catalog.scope
    with locked(folder,"leader",scope) as leader:
        if leader is None:
            raise RuntimeError("Dispatcher active")
        with ExitStack() as witnesses, locked(folder,"state",scope) as db:
            state = replay(db,scope)
            check(type(expected) is int and state.epoch==expected, "Wrong generation")
            for slot in (0,1):
                handle = witnesses.enter_context(locked(folder,f"slot{slot}",scope))
                check(handle is not None or slot in state.owners, "Unassigned busy slot")
            append(db,state,["open",expected+1],fault)
        if fault:
            fault("committed")
        yield Dispatcher(folder,catalog,leader,state.epoch)


@contextmanager
def reading(folder,catalog,ticket,*,fault=None):
    """The reader cannot start until its durable grant and entrance are visible."""
    scope = catalog.scope
    with locked(folder,f"slot{ticket.slot}",scope) as owner:
        if owner is None:
            raise RuntimeError("Reader active")
        with locked(folder,"state",scope) as db:
            state = replay(db,scope)
            check(state.owners.get(ticket.slot)==ticket and ticket.epoch==state.epoch, "Stale reader")
            append(db,state,["enter",ticket.slot,ticket.ordinal],fault)
        if fault:
            fault("committed")
        yield ticket


@dataclass(frozen=True)
class Dispatcher:
    folder: object
    catalog: Catalog
    leader: object
    epoch: int

    @contextmanager
    def transaction(self, slot):
        check(self.leader.in_transaction and type(slot) is int and slot in (0,1), "Invalid dispatcher")
        scope = self.catalog.scope
        with locked(self.folder,f"slot{slot}",scope) as guard:
            if guard is None:
                raise RuntimeError("Reader active")
            with locked(self.folder,"state",scope) as db:
                state = replay(db,scope)
                check(self.epoch==state.epoch, "Stale dispatcher")
                yield db,state

    def grant(self,slot,*,fault=None):
        with self.transaction(slot) as (db,state):
            role = state.next_role()
            check(role is not None, "No waiting role")
            append(db,state,["grant",slot,role],fault)
            ticket = state.owners[slot]
        if fault:
            fault("committed")
        return ticket

    def decide(self,ticket,files,*,fault=None):
        with self.transaction(ticket.slot) as (db,state):
            check(state.owners.get(ticket.slot)==ticket and ticket.epoch==self.epoch,
                  "Stale verdict")
            c = self.catalog
            owners = tuple(state.owners[s].role if s in state.owners else -1 for s in (0,1))
            a = Assignment(c.context,self.epoch,ticket.slot,owners,c.symbols,
                           c.counts[ticket.role],c.hashes[ticket.role])
            result = validate_result(a,dict(files))
            if ticket in state.receipts:
                check(state.receipts[ticket]==result, "Conflicting verdict")
                return False
            append(db,state,["verdict",ticket.slot,ticket.ordinal,*result],fault)
        if fault:
            fault("committed")
        return True

    def release(self,ticket,*,fault=None):
        with self.transaction(ticket.slot) as (db,state):
            check(state.owners.get(ticket.slot)==ticket, "Foreign ticket")
            kind = "retire" if ticket.epoch < self.epoch else "release"
            append(db,state,[kind,ticket.slot,ticket.ordinal],fault)
        if fault:
            fault("committed")
