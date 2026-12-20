"""Dialog 013. Synthetic authorization policy, capacity and isolated backup drill."""
from collections import defaultdict,deque
from contextlib import closing
from dataclasses import dataclass,replace
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import tempfile
from time import perf_counter_ns

from history_projection import Posting, Projection
from protocol_lab import MAX_BODY, Principal, Reject


@dataclass(frozen=True)
class Grant:
    subject: str
    role: str
    accounts: frozenset
    generation: int


class Gate:
    """Verified identity only. No credentials, real authentication or network in this model."""
    def __init__(self,box,capacity=2,interval=1000):
        if capacity<=0 or interval<=0:
            raise ValueError("Invalid budget")
        self.box,self.capacity,self.interval=box,capacity,interval
        self.active={}
        self.highest={}
        self.windows=defaultdict(deque)
        self.audit=[]
        self.last=0

    def audit_event(self,at,key,action,status):
        self.audit.append(dict(ms=at,principal=key,action=action,status=status))

    def advance(self,at):
        if at<self.last:
            raise ValueError("Time regression")
        self.last=at

    def rotate(self,grant,at):
        self.advance(at)
        if grant.role not in ("agent","owner") or not grant.accounts or grant.generation<=self.highest.get(grant.subject,0):
            raise ValueError("Invalid assignment")
        self.active[grant.subject]=grant
        self.highest[grant.subject]=grant.generation
        self.audit_event(at,grant.subject,"assign",200)

    def revoke(self,subject,at):
        self.advance(at)
        self.active.pop(subject,None)
        self.audit_event(at,subject,"revoke",200)

    def call(self,identity,action,account,at,raw=b""):
        self.advance(at)
        grant=self.active.get(identity.subject) if identity else None
        authorized=grant is not None and grant==identity
        safe_action=action if action in ("ingest","read") else "unknown"
        principal=grant.subject if authorized else None

        def done(status,reply=None):
            self.audit_event(at,principal,safe_action,status)
            return status,reply

        if not authorized:
            return done(401)
        if account not in grant.accounts or (grant.role,safe_action) not in (("agent","ingest"),("owner","read")):
            return done(403)
        if len(raw)>MAX_BODY:
            return done(413)
        recent=self.windows[principal,safe_action]
        while recent and recent[0]<=at-self.interval:
            recent.popleft()
        if len(recent)>=self.capacity:
            return done(429)
        recent.append(at)
        if safe_action=="read":
            return done(200)  # permission decision only
        try:
            ack=self.box.commit(Principal(account,principal),raw)
        except Reject as error:
            reason=str(error)
            return done(403 if reason=="denied" else 409 if reason.endswith("conflict") else 422)
        return done(200,ack)


def health(api_ok, heartbeat_age, connected, schedule, tick_age, *, heartbeat_limit, quote_limit):
    if not api_ok:
        return "api_stale"
    if heartbeat_age is None or heartbeat_age>heartbeat_limit:
        return "heartbeat_missing"
    if heartbeat_age<0 or (tick_age is not None and tick_age<0):
        return "clock_conflict"
    if connected is False:
        return "broker_disconnected"
    if connected is not True:
        return "connection_unknown"
    fresh=tick_age is not None and tick_age<=quote_limit
    if schedule=="closed":
        return "schedule_conflict" if fresh else "session_closed"
    return "ticks_fresh" if fresh else "no_recent_quotes"


def budget(symbols, ticks_per_day, bytes_per_tick, days, *, copies=1):
    """Pure dimensional estimate. Excludes indexes, redundancy within DB, overhead and WAL."""
    values=(symbols,ticks_per_day,bytes_per_tick,days,copies)
    if any(type(x) is not int or x<=0 for x in values):
        raise ValueError("Positive integer inputs required")
    return symbols*ticks_per_day*bytes_per_tick*days*copies


def manifest(db):
    result={}
    for table in ("pages","revisions","pending","gaps","reports","assignments","audit"):
        rows=sorted(json.dumps(list(r),separators=(",",":")) for r in db.execute("SELECT * FROM "+table))
        result[table]=dict(count=len(rows),digest=sha256(json.dumps(rows).encode()).hexdigest())
    return result


def checked_copy(source,target,expected_digest):
    payload=source.read_bytes()
    if sha256(payload).hexdigest()!=expected_digest:
        raise ValueError("Checksum mismatch")
    with target.open("xb") as f:
        f.write(payload)


def drill():
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        backup=root/"snapshot.db"
        restored=root/"restore.db"
        def post(n):
            return Posting("deal-"+str(n),0,n,"trade",100,"order-"+str(n),"p"+str(n),("grid",),True)
        with closing(Projection(root/"original.db")) as source:
            source.db.executescript("""
                CREATE TABLE assignments(agent TEXT, account TEXT, generation INTEGER);
                INSERT INTO assignments VALUES('observer-A','LAB',2);
                CREATE TABLE audit(ms INTEGER, action TEXT);
                INSERT INTO audit VALUES(0,'start'),(99,'revision');
            """)
            source.import_page("LAB","history",1,0,100,[post(n) for n in range(100)],complete=True)
            source.import_page("LAB","patch",1,0,100,[replace(post(1),revision=1,cents=-200)],complete=True)
            source.add_gap("LAB","ticks",20,30)
            old_key,old_result=source.report("LAB",0,100)
            evidence=manifest(source.db)
            with closing(sqlite3.connect(backup)) as target:
                source.db.backup(target)
            digest=sha256(backup.read_bytes()).hexdigest()
            tail=[post(n) for n in range(100,105)]
            source.import_page("LAB","history",2,100,105,tail,complete=True)
            expected=source.report("LAB",0,105)

        started=perf_counter_ns()
        checked_copy(backup,restored,digest)
        with closing(Projection(restored)) as recovery:
            if recovery.db.execute("PRAGMA integrity_check").fetchone()!=("ok",) or manifest(recovery.db)!=evidence:
                raise AssertionError("Restored data differ")
            if recovery.saved(old_key)!=old_result or recovery.report("LAB",0,100)!=(old_key,old_result):
                raise AssertionError("Historical result changed")
            restore_ms=(perf_counter_ns()-started)/1e6
            unknown=recovery.report("LAB",0,105)[1]
            if unknown["quality"]!="partial" or unknown["cents"] is not None:
                raise AssertionError("Missing tail should not be confirmed")
            recovery.import_page("LAB","history",2,100,105,tail,complete=True)
            current=recovery.report("LAB",0,105)
            if current!=expected:
                raise AssertionError("Recovery mismatch")
            total_ms=(perf_counter_ns()-started)/1e6
            return dict(synthetic=True, tables=len(evidence),versions=evidence["revisions"]["count"],
                        backup_cents=old_result["cents"],observed_at_restore=len(unknown["inputs"]),
                        missing=len(expected[1]["inputs"])-len(unknown["inputs"]),quality=unknown["quality"],
                        final_cents=current[1]["cents"],residual_gaps=current[1]["gaps"],
                        restore_ms=round(restore_ms,3),including_tail_ms=round(total_ms,3))


if __name__=="__main__":
    print(json.dumps(drill(),indent=2))
