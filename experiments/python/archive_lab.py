"""Synthetic CHECK-02. Verified archive partitions, never a claim about a primary feed."""
from dataclasses import dataclass, asdict
from decimal import Decimal as D
from hashlib import sha256
import json
import sqlite3

from protocol_lab import encode
from statement_lab import Entry, settle
from tick_windows import TickWindow, points


@dataclass(frozen=True)
class Scope:
    account: str
    source: str
    stream: str
    symbol: str
    clock: str

    def key(self):
        if not self.account or not self.source or (self.stream,self.clock) not in (
                ("ticks","broker_ms"),("deals","utc_ms")) or bool(self.symbol)!=(self.stream=="ticks"):
            raise ValueError("Invalid source scope")
        return encode(asdict(self)).decode()


@dataclass(frozen=True)
class Read:
    attempt: str
    rows: tuple
    error: str = ""  # timeout, buffer, partial group or other read fault


def normalize(scope, left, right, rows):
    if scope.stream=="deals":
        # Complete statement history for the partition, not just the net or latest amount.
        if any(not isinstance(r,Entry) or not left<=r.ms<right for r in rows):
            raise ValueError("Statement outside partition")
        return sorted({r.raw() for r in rows})
    ticks = [tuple(t) for t in rows]
    if any(len(t)<3 or type(t[0]) is not int or not left<=t[0]<right for t in ticks):
        raise ValueError("Tick outside partition")
    for row in ticks:
        for value in row[1:3]:
            if not isinstance(value,str) or not D(value).is_finite():
                raise ValueError("Expected finite decimal strings")
    if any(a[0]>b[0] for a,b in zip(ticks,ticks[1:])):
        raise ValueError("Tick order")
    return ticks  # including equal timestamps, duplicates, flags and original order


def fingerprint(key, left, right, data):
    return sha256(encode([key,left,right,data])).hexdigest()


class Controls:
    """Trusted test harness, outside both local exports. Not populated by the receiver."""
    def __init__(self):
        self.by_range = {}

    def record(self, scope, left, right, generation, origin, rows):
        key = scope.key()
        if not origin or origin==scope.source or type(generation) is not int or generation<=0:
            raise ValueError("Independent source and positive generation required")
        data = normalize(scope,left,right,rows)
        stamp = generation,origin,len(data),fingerprint(key,left,right,data)
        old = self.by_range.get((key,left,right))
        if old and stamp!=old and generation<=old[0]:
            raise ValueError("Stale or conflicting control")
        self.by_range[key,left,right] = stamp


class Archive:
    """One local writer. Keep immutable attempts and a replaceable head per fixed range."""
    def __init__(self, path, controls):
        self.db = sqlite3.connect(path)
        self.controls = controls
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS checks(
          id INTEGER PRIMARY KEY, scope TEXT, lo INTEGER, hi INTEGER, status TEXT,
          stamp TEXT, data TEXT, evidence TEXT);
        CREATE TABLE IF NOT EXISTS heads(
          scope TEXT, lo INTEGER, hi INTEGER, id INTEGER, generation INTEGER, stamp TEXT,
          PRIMARY KEY(scope,lo,hi));
        """)

    def close(self):
        self.db.close()

    def _stamp(self,key,left,right):
        return self.controls.by_range.get((key,left,right))

    def verify(self,scope,left,right,first,second,*,interrupt=False):
        if not 0<=left<right:
            raise ValueError("Empty partition")
        key = scope.key()
        stamp = self._stamp(key,left,right)
        data = []
        status = "verified_archive"
        try:
            data = normalize(scope,left,right,first.rows)
            again = normalize(scope,left,right,second.rows)
            if first.error or second.error:
                status = "partial_read"
            elif not first.attempt or not second.attempt or first.attempt==second.attempt or data!=again:
                status = "unstable"
            elif not stamp:
                status = "unverified"
            elif (len(data),fingerprint(key,left,right,data))!=stamp[2:]:
                status = "mismatch"
        except (ValueError,TypeError,ArithmeticError):
            status = "invalid"
        serial = encode(stamp).decode()
        evidence = encode([asdict(first),asdict(second)]).decode()
        with self.db as db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute("SELECT lo,hi,generation,stamp FROM heads WHERE scope=? AND lo<? AND hi>?",
                               (key,right,left)).fetchall()
            if any((a,b)!=(left,right) for a,b,_,_ in prior):
                raise ValueError("Use the existing partition boundaries")
            generation, anchor = prior[0][2:] if prior else (0,"")
            if stamp:
                if stamp[0]<generation or (stamp[0]==generation and anchor!=serial):
                    status = "stale_control"
                else:
                    generation,anchor = stamp[0],serial
            if status=="verified_archive":
                head=db.execute("SELECT id FROM heads WHERE scope=? AND lo=? AND hi=?",
                                (key,left,right)).fetchone()
                if head:
                    old=self.saved(head[0])
                    if old[3]==status and old[4]==list(stamp) and encode(old[5])==encode(data):
                        return head[0],status
            uid = db.execute("INSERT INTO checks(scope,lo,hi,status,stamp,data,evidence) VALUES(?,?,?,?,?,?,?)",
                             (key,left,right,status,serial,encode(data).decode(),evidence)).lastrowid
            if interrupt:
                raise InterruptedError("before checkpoint")
            db.execute("INSERT OR REPLACE INTO heads VALUES(?,?,?,?,?,?)",
                       (key,left,right,uid,generation,anchor))
        return uid,status

    def saved(self,uid):
        row = self.db.execute("SELECT scope,lo,hi,status,stamp,data FROM checks WHERE id=?",(uid,)).fetchone()
        if not row:
            raise ValueError("Unknown attempt")
        key,left,right,status,serial,raw = row
        stamp,data = json.loads(serial),json.loads(raw)
        if status=="verified_archive" and (not stamp or stamp[2:]!=[len(data),fingerprint(key,left,right,data)]):
            raise ValueError("Damaged archive")
        return Scope(**json.loads(key)),left,right,status,stamp,data

    def verified(self,scope):
        key = scope.key()
        for left,right,uid in self.db.execute("SELECT lo,hi,id FROM heads WHERE scope=? ORDER BY lo",(key,)):
            source,a,b,status,stamp,data = self.saved(uid)
            if (source,a,b)!=(scope,left,right):
                raise ValueError("Damaged head")
            if status=="verified_archive" and tuple(stamp)==self._stamp(key,left,right):
                yield left,right,uid,data

    def missing(self,scope,left,right):
        if not 0<=left<right:
            raise ValueError("Invalid window")
        cursor = left
        for a,b,_,_ in self.verified(scope):
            if a>=right:
                break
            if cursor<a:
                yield cursor,a
            cursor = max(cursor,b)
        if cursor<right:
            yield cursor,right

    def read(self,scope,left,right):
        parts = list(self.verified(scope))
        cursor,ids,rows = left,[],[]
        for a,b,uid,data in parts:
            if b<=left or a>=right:
                continue
            if a>cursor:
                break
            ids.append(uid)
            cursor = b
            rows.extend(data)
        if cursor<right or left>=right or left<0:
            raise ValueError("Unverified coverage")
        if scope.stream=="deals":
            return ids,[r for raw in rows if left<=(r:=Entry(**json.loads(raw))).ms<right]
        return ids,[t for t in rows if left<=t[0]<right]

    def statement(self,scope,origin,start,stop):
        if scope.stream!="deals" or origin>start:
            raise ValueError("Statement context required")
        ids,rows = self.read(scope,origin,stop)
        return dict(checks=ids,**settle(rows,start,stop))

    def position(self,scope,left,right,buy,entry,point):
        if scope.stream!="ticks":
            raise ValueError("Tick scope required")
        ids,ticks = self.read(scope,left,right)
        if any(D(t[1])<=0 or D(t[2])<D(t[1]) for t in ticks):
            return dict(checks=ids,extremes=None,reason="no_quote")
        window = TickWindow(left)
        window.push(left,right-1,[tuple(t) for t in ticks])
        return dict(checks=ids,extremes=points(window.ticks(committed=True),buy,D(entry),D(point)))
