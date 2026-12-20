"""Dialog 007. Offline projection of independently confirmed USD history pages."""
from dataclasses import dataclass, asdict
from hashlib import sha256
import json
import sqlite3


@dataclass(frozen=True)
class Posting:
    ticket: str
    revision: int
    ms: int  # confirmed UTC; ambiguous clock readings stay out of this projection
    kind: str
    cents: int
    order: str = ""
    position: str = ""
    groups: tuple = ()
    opening: bool = False
    state: str = "active"

    def check(self):
        if not self.ticket or self.kind not in ("trade","cash","adjustment"):
            raise ValueError("Posting identity")
        if type(self.ms) is not int or type(self.cents) is not int or type(self.revision) is not int:
            raise ValueError("Expected integer milliseconds, cents and revision")
        if self.ms < 0 or self.revision < 0 or self.state not in ("active","cancelled","deleted"):
            raise ValueError("Invalid version")
        if self.state != "active" and self.cents != 0:
            raise ValueError("Tombstone must have zero effect")
        if self.kind == "trade" and not (self.order and self.position):
            raise ValueError("Missing position or order")
        if self.kind == "cash" and self.groups:
            raise ValueError("Cash cannot be assigned to EA groups")


def body(row):
    return json.dumps(asdict(row), sort_keys=True, separators=(",",":"))


class Projection:
    """Linear verified pages, local SQLite. No implicit revisions from arrival order."""
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS pages(
          account TEXT, job TEXT, page INTEGER, digest TEXT, start INTEGER, cut INTEGER,
          PRIMARY KEY(account,job,page));
        CREATE TABLE IF NOT EXISTS revisions(
          account TEXT, ticket TEXT, rev INTEGER, body TEXT, job TEXT, page INTEGER,
          PRIMARY KEY(account,ticket,rev));
        CREATE TABLE IF NOT EXISTS pending(
          account TEXT, ticket TEXT, rev INTEGER, body TEXT, job TEXT, page INTEGER,
          PRIMARY KEY(account,ticket,rev,body));
        CREATE TABLE IF NOT EXISTS gaps(
          account TEXT, stream TEXT, start INTEGER, stop INTEGER,
          PRIMARY KEY(account,stream,start,stop));
        CREATE TABLE IF NOT EXISTS reports(
          digest TEXT PRIMARY KEY, payload TEXT NOT NULL);
        """)

    def close(self):
        self.db.close()

    def checkpoint(self, account, job):
        return self.db.execute("""SELECT page,cut FROM pages WHERE account=? AND job=?
                                ORDER BY page DESC LIMIT 1""",(account,job)).fetchone() or (0,0)

    def add_gap(self, account, stream, start, stop):
        if not 0 <= start < stop:
            raise ValueError("Invalid gap")
        with self.db as db:
            db.execute("INSERT OR IGNORE INTO gaps VALUES(?,?,?,?)",(account,stream,start,stop))

    def _apply(self, account, job, page, start, stop, rows, *, complete, interrupt=False):
        """start/stop delimit the verified range. Rows may include earlier context or old corrections."""
        if not complete or not account or not job or not 0 <= start < stop or page < 1:
            raise ValueError("Unconfirmed page")
        rows = list(rows)
        for r in rows:
            r.check()
            if r.ms >= stop:
                raise ValueError("Right boundary belongs to the next page")
        text = json.dumps([start,stop,sorted(map(body, rows))])
        digest = sha256(text.encode()).hexdigest()
        with self.db as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT digest FROM pages WHERE account=? AND job=? AND page=?",
                             (account,job,page)).fetchone()
            if old:
                if old[0] != digest:
                    raise ValueError("Page changed; open a new job")
                return "duplicate"
            prior,cut = self.checkpoint(account,job)
            if page != prior+1 or (prior and (start > cut or stop <= cut)):
                raise ValueError("Checkpoint gap or regression")
            for r in sorted(rows,key=lambda x:(x.ticket,x.revision)):
                key = (account,r.ticket)
                current = db.execute("""SELECT rev,body FROM revisions WHERE account=? AND ticket=?
                                      ORDER BY rev DESC LIMIT 1""",key).fetchone()
                if current and r.revision <= current[0]:
                    saved = db.execute("SELECT body FROM revisions WHERE account=? AND ticket=? AND rev=?",
                                       (*key,r.revision)).fetchone()
                    if saved != (body(r),):
                        raise Dispute(r)
                    continue
                if r.revision != (current[0]+1 if current else 0):
                    raise ValueError("Missing predecessor")
                db.execute("INSERT INTO revisions VALUES(?,?,?,?,?,?)",(*key,r.revision,body(r),job,page))
                db.execute("DELETE FROM pending WHERE account=? AND ticket=? AND rev<?",(*key,r.revision))
            overlaps = db.execute("""SELECT start,stop FROM gaps WHERE account=? AND stream='deals'
                                   AND start<? AND stop>?""",(account,stop,start)).fetchall()
            for a,b in overlaps:
                db.execute("DELETE FROM gaps WHERE account=? AND stream='deals' AND start=? AND stop=?",
                           (account,a,b))
                for u,v in ((a,start),(stop,b)):
                    if u < v:
                        db.execute("INSERT OR IGNORE INTO gaps VALUES(?,'deals',?,?)",(account,u,v))
            if interrupt:
                raise InterruptedError("Before checkpoint")
            db.execute("INSERT INTO pages VALUES(?,?,?,?,?,?)",(account,job,page,digest,start,stop))
        return "applied"

    def import_page(self, account, job, page, start, stop, rows, *, complete, interrupt=False):
        try:
            return self._apply(account,job,page,start,stop,rows,complete=complete,interrupt=interrupt)
        except Dispute as exc:
            r = exc.args[0]
            with self.db as db:
                db.execute("INSERT OR IGNORE INTO pending VALUES(?,?,?,?,?,?)",
                           (account,r.ticket,r.revision,body(r),job,page))
            return "conflict"

    def report(self, account, start, stop, groups=()):
        """Whole-account trade coverage is required. Period uses [start,stop)."""
        if not 0 <= start < stop:
            raise ValueError("Invalid report range")
        active = {}
        for (text,) in self.db.execute("SELECT body FROM revisions WHERE account=? ORDER BY rev",(account,)):
            r = Posting(**json.loads(text))
            active[r.ticket] = r
        opened = {}
        for r in active.values():
            if r.opening and r.state == "active":
                opened[r.position] = min(r.ms,opened.get(r.position,r.ms))
        gaps = sorted(self.db.execute("""SELECT stream,max(start,?),min(stop,?) FROM gaps
                                    WHERE account=? AND start<? AND stop>?""",
                                    (start,stop,account,stop,start)).fetchall())
        conflict = self.db.execute("SELECT 1 FROM pending WHERE account=? LIMIT 1",(account,)).fetchone()
        covered = start
        # A page may start before its predecessor's end. Keep its explicit left edge.
        for left,right in self.db.execute("SELECT start,cut FROM pages WHERE account=? ORDER BY start",(account,)):
            if left <= covered:
                covered = max(covered,right)
        partial = covered < stop or any(g[0]=="deals" for g in gaps)
        quality = "conflict" if conflict else "partial" if partial else "complete"
        chosen = set(groups)
        rows = [r for r in active.values() if start <= r.ms < stop and r.state=="active"
                and r.kind!="cash" and (not chosen or chosen.intersection(r.groups))]
        rows.sort(key=lambda r:(r.ms,r.ticket))
        total = sum(r.cents for r in rows)
        report = dict(algorithm="posted-usd-v1", account=account, start=start, stop=stop, groups=sorted(chosen),
                      quality=quality, cents=total if quality=="complete" else None,
                      observed_cents=None if conflict else total, gaps=gaps,
                      inputs=[(r.ticket,r.revision) for r in rows],
                      missing_open=sorted({r.position for r in rows if r.kind=="trade"
                                           and opened.get(r.position,r.ms+1)>r.ms}))
        payload = json.dumps(report,sort_keys=True)
        digest = sha256(payload.encode()).hexdigest()
        with self.db as db:
            db.execute("INSERT OR IGNORE INTO reports VALUES(?,?)",(digest,payload))
        return digest,json.loads(payload)

    def verified_report(self, archive, scope, origin, start, stop):
        """CHECK-02. Publish from the current verified partitions, never the v1 complete flag."""
        if scope.stream!="deals" or not 0<=origin<=start<stop:
            raise ValueError("Invalid statement scope")
        gaps = list(archive.missing(scope,origin,stop))
        report = dict(algorithm="posted-usd-v2",scope=asdict(scope),origin=origin,start=start,
                      stop=stop,gaps=gaps,quality="unverified",cents=None,change_cents=None)
        if not gaps:
            settled = archive.statement(scope,origin,start,stop)
            report.update(settled)
            report["cents"] = settled["booked_cents"]
            report["controls"] = [archive.saved(uid)[4] for uid in settled["checks"]]
        payload = json.dumps(report,sort_keys=True)
        digest = sha256(payload.encode()).hexdigest()
        with self.db as db:
            db.execute("INSERT OR IGNORE INTO reports VALUES(?,?)",(digest,payload))
        return digest,json.loads(payload)

    def saved(self, key):
        return json.loads(self.db.execute("SELECT payload FROM reports WHERE digest=?",(key,)).fetchone()[0])


class Dispute(Exception):
    pass
