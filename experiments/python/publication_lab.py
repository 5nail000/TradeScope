"""PUB-01. Local scheduling model on DATA-01 synthetic revisions, not a network receiver."""
from dataclasses import dataclass
import json
import time

from revision_store import Store


@dataclass(frozen=True)
class Work:
    account: str
    generation: int
    attempt: int
    inputs: tuple


class Publication(Store):
    """Coalesce work by account. Each connection runs in its owning thread."""

    def __init__(self, path, clock=time.time):
        super().__init__(path)
        self.clock = clock
        self.db.execute("PRAGMA foreign_keys=ON")
        installed = self.db.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='schedule_revision'").fetchone()
        if installed:
            return
        self.db.executescript("""
            BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS work(
                account TEXT PRIMARY KEY, generation INTEGER NOT NULL,
                published INTEGER NOT NULL DEFAULT 0,
                attempt INTEGER NOT NULL DEFAULT 0, deadline REAL NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS results(
                account TEXT NOT NULL REFERENCES work(account),
                generation INTEGER NOT NULL, body TEXT NOT NULL,
                PRIMARY KEY(account,generation));
            CREATE TRIGGER IF NOT EXISTS schedule_revision AFTER INSERT ON versions
            BEGIN
                INSERT INTO work(account,generation) VALUES(NEW.account,1)
                ON CONFLICT(account) DO UPDATE SET generation=generation+1, deadline=0;
            END;
            INSERT OR IGNORE INTO work(account,generation)
                SELECT account,count(*) FROM versions GROUP BY account;
            COMMIT;
        """)

    def disputed(self, account):
        return self.db.execute("""SELECT 1 FROM conflicts
            WHERE account=? AND resolved_by IS NULL LIMIT 1""", (account,)).fetchone() is not None

    def claim(self, account, seconds):
        if type(seconds) is not int or seconds <= 0:
            raise ValueError("Invalid claim duration")
        with self.db as db:
            db.execute("BEGIN IMMEDIATE")
            now = self.clock()
            if self.disputed(account):
                return None
            taken = db.execute("""UPDATE work SET attempt=attempt+1, deadline=?
                WHERE account=? AND generation>published AND deadline<=?""",
                               (now+seconds, account, now))
            if not taken.rowcount:
                return None
            generation, attempt = db.execute("SELECT generation,attempt FROM work WHERE account=?",
                                             (account,)).fetchone()
        # Copy inputs under a read transaction. No transaction spans the calculation.
        with self.db as db:
            db.execute("BEGIN")
            if not self.valid(account, generation, attempt):
                return None
            inputs = tuple(db.execute("""SELECT kind,ticket,revision,payload FROM current
                WHERE account=? ORDER BY kind,ticket""", (account,)))
        return Work(account, generation, attempt, inputs)

    def valid(self, account, generation, attempt):
        row = self.db.execute("""SELECT deadline FROM work WHERE account=? AND generation=?
            AND attempt=? AND published<generation""", (account, generation, attempt)).fetchone()
        return bool(row and row[0] > self.clock() and not self.disputed(account))

    @staticmethod
    def calculate(inputs):
        """Synthetic USD bookings only. Preserve the exact revision keys for drill-down."""
        lines = []
        for kind, ticket, revision, payload in inputs:
            _, cents, _, state, _ = json.loads(payload)
            if kind != "order" and state == "active":
                lines.append([kind, ticket, revision, cents])
        known = any(kind != "order" for kind, *_ in inputs) and all(r[3] is not None for r in lines)
        return dict(lines=lines, cents=sum(r[3] for r in lines) if known else None)

    def publish(self, work, *, interrupt=False):
        body = json.dumps(self.calculate(work.inputs), separators=(",", ":"))
        with self.db as db:
            db.execute("BEGIN IMMEDIATE")
            if not self.valid(work.account, work.generation, work.attempt):
                return False
            db.execute("INSERT INTO results VALUES(?,?,?)", (work.account, work.generation, body))
            if interrupt:
                raise InterruptedError("Before publication")
            db.execute("UPDATE work SET published=?,deadline=0 WHERE account=?",
                       (work.generation, work.account))
        return True

    def read(self, account, generation=None):
        with self.db as db:
            db.execute("BEGIN")
            state = db.execute("SELECT generation,published FROM work WHERE account=?", (account,)).fetchone()
            if not state or not state[1]:
                if generation is not None:
                    raise LookupError("Unknown snapshot")
                if self.disputed(account):
                    return dict(generation=None, status="disputed", cents=None, lines=None)
                return None
            key = state[1] if generation is None else generation
            result = db.execute("SELECT body FROM results WHERE account=? AND generation=?",
                                (account, key)).fetchone()
            if not result:
                raise LookupError("Unknown snapshot")
            if self.disputed(account):
                return dict(generation=key, status="disputed", cents=None, lines=None)
            return dict(generation=key, status="current" if key == state[0] else "stale",
                        **json.loads(result[0]))
