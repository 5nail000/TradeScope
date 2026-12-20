"""WARM-16. Offline reconciliation of one interrupted verdict in the WARM-09 model.

Only a dedicated fixture has these tables. No commands or connections to MT5.
Each trial starts with an independent, trusted assignment and reference manifest.
"""
from contextlib import ExitStack
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import re

from fence_restart import Scope, generation, initialize, locked
from recover_report import seal
from scale_report import FIRST, LAST, check


def digest(body):
    return sha256(body).hexdigest().upper()


@dataclass(frozen=True)
class Assignment:
    context: str
    epoch: int
    slot: int
    owners: tuple
    symbols: tuple
    count: int
    reference: str

    def __post_init__(self):
        check(type(self.epoch) is int and self.epoch >= 1
              and type(self.slot) is int and self.slot in (0, 1)
              and type(self.count) is int and self.count > 0, "Invalid assignment")
        check(isinstance(self.symbols, tuple) and len(self.symbols) == 10
              and len(set(self.symbols)) == 10
              and all(re.fullmatch(r"[A-Za-z0-9._-]+", s) for s in self.symbols), "Bad symbol set")
        check(isinstance(self.owners, tuple) and len(self.owners) == 2
              and all(type(r) is int and -1 <= r < 10 for r in self.owners)
              and self.owners[0] != self.owners[1] and self.role >= 0, "Bad owners")
        check(all(re.fullmatch(r"[A-F0-9]{64}", s) for s in (self.context, self.reference)),
              "Bad witness")

    @property
    def role(self):
        return self.owners[self.slot]

    @property
    def symbol(self):
        return self.symbols[self.role]

    @property
    def tag(self):
        return f"{self.epoch}_{self.slot}_{self.role}"

    @property
    def binding(self):
        return f"{self.tag}:{self.symbol}:{FIRST}:{LAST}:{self.count}:"

    @property
    def scope(self):
        # The WARM context includes session, account, terminal and ordered symbols.
        return Scope("fixture", self.context, digest(json.dumps(asdict(self), sort_keys=True).encode()))

    def queue(self, released=False):
        roles = list(self.owners)
        if released:
            roles[self.slot] = -1
        return f"{self.epoch}:{roles[0]}:{roles[1]}"

    def marker(self, key, value):
        return (seal(f"{self.context}:{key}:{value}")+"\r\n").encode("ascii")


def prepare(folder, assignment):
    """Seed one grant snapshot. Never called by recovery itself."""
    a = assignment
    check(a.epoch in (1,2), "Expected WARM-16 generation")
    initialize(folder, a.scope)
    with locked(folder, "state", a.scope) as db:
        db.execute("""CREATE TABLE receipts(
            g INTEGER NOT NULL, slot INTEGER NOT NULL, role INTEGER NOT NULL, symbol TEXT NOT NULL,
            reason INTEGER NOT NULL, fingerprint TEXT NOT NULL,
            PRIMARY KEY(g,role), UNIQUE(g,symbol))""")
        if a.epoch == 2:
            db.execute("INSERT INTO epoch VALUES(2,1)")
        for slot, role in enumerate(a.owners):
            if role >= 0:
                db.execute("INSERT INTO work VALUES(?,?,?,?)",
                           (a.epoch, slot, a.symbols[role], int(slot == a.slot)))


def validate(a, files):
    """The input is a frozen subset for this grant, not the full session directory."""
    check(a.epoch in (1,2), "Expected WARM-16 generation")
    remaining = dict(files)
    check(remaining.pop("epoch", None) == a.marker("epoch", a.epoch), "Wrong marker: epoch")
    if a.epoch > 1:
        check(remaining.pop("gap", None) == a.marker("gap", "1:2"), "Missing generation gap")
    check(remaining.pop("queue", None) in (a.marker("queue", a.queue()), a.marker("queue", a.queue(True))),
          "Queue contradicts the assignment")
    reason, _ = validate_result(a, remaining)
    fingerprint = digest(json.dumps({k:digest(v) for k,v in files.items()}, sort_keys=True).encode())
    return reason, fingerprint


def validate_result(a, files):
    """Validate just the role evidence. The caller must independently verify queue authority."""
    tag = a.tag
    verified, rejected = "verified_"+tag, "rejected_"+tag
    check((verified in files) != (rejected in files), "Missing or competing verdict")
    verdict = verified if verified in files else rejected
    required = {"entered_"+tag, "candidate_"+tag, "offer_"+tag, "data_"+tag, verdict}
    check(set(files) == required and all(type(v) is bytes for v in files.values()),
          "Incomplete or unexpected evidence")
    for key, value in (("entered_"+tag, 1), ("candidate_"+tag, a.count)):
        check(files[key] == a.marker(key, value), "Wrong marker: "+key)
    payload = files["data_"+tag]
    check(0 < len(payload) <= 131072 and payload.endswith(b"\r\n") and
          payload.count(b"\r\n") == a.count, "Unexpected payload length")
    actual = digest(payload)
    key = "offer_"+tag
    raw = files[key].decode("ascii")
    prefix = f"{a.context}:{key}:"
    check(raw.startswith(prefix), "Foreign offer")
    proof = raw[len(prefix):].split("|", 1)[0]
    check(proof and "\r" not in proof and "\n" not in proof
          and files[key] == a.marker(key, proof), "Malformed offer")
    # Match the experimental ContentReason for a readable archive. Missing bytes block.
    if not proof.startswith(a.binding):
        reason = 2
    elif proof != a.binding+actual:
        reason = 3
    elif actual != a.reference:
        reason = 4
    else:
        reason = 0
    check(verdict == (rejected if reason else verified)
          and files[verdict] == a.marker(verdict, f"{reason}:{a.binding}{actual}"),
          "Verdict conflicts with evidence")
    fingerprint = digest(json.dumps({k:digest(v) for k,v in files.items()}, sort_keys=True).encode())
    return reason, fingerprint


def reconcile(folder, assignment, files, *, checkpoint=None):
    """Reconcile a verified historical decision. No new-generation readiness is awarded.

    The caller supplies immutable bytes from an isolated snapshot. checkpoint is a local
    fault-injection hook. The transaction covers the receipt, old owner and epoch gap.
    """
    a = assignment
    reason, fingerprint = validate(a, dict(files))
    record = (a.epoch, a.slot, a.role, a.symbol, reason, fingerprint)
    with locked(folder, "leader", a.scope) as leader, ExitStack() as held:
        if leader is None:
            raise RuntimeError("Dispatcher still active")
        with locked(folder, "state", a.scope) as db:
            head = generation(db)
            chain = db.execute("SELECT g,gap FROM epoch ORDER BY g").fetchall()
            check(chain == [(i, int(i>1)) for i in range(1,head+1)], "Invalid gap history")
            existing = db.execute("SELECT * FROM receipts").fetchall()
            if existing:
                check(existing == [record] and head > a.epoch and
                      not db.execute("SELECT 1 FROM work WHERE g=? AND (slot=? OR symbol=?)",
                                     (a.epoch,a.slot,a.symbol)).fetchone(), "Conflicting replay")
                return "already_recorded"
            check(head == a.epoch, "Stale generation")
            expected = [(s,a.symbols[r],int(s==a.slot)) for s,r in enumerate(a.owners) if r>=0]
            check(db.execute("SELECT slot,symbol,done FROM work WHERE g=? ORDER BY slot",
                             (head,)).fetchall() == expected, "Wrong durable assignment")
            check(not db.execute("SELECT 1 FROM ready WHERE g=? AND symbol=?",
                                 (head,a.symbol)).fetchone(), "Conflicting readiness")
            # Keep leader and owner through commit. A busy peer is never displaced.
            physical = held.enter_context(locked(folder, f"slot{a.slot}", a.scope))
            if physical is None:
                raise RuntimeError("Reader still active")
            peer = held.enter_context(locked(folder, f"slot{1-a.slot}", a.scope))
            check(peer is not None or a.owners[1-a.slot] >= 0, "Busy unassigned peer")
            db.execute("INSERT INTO receipts VALUES(?,?,?,?,?,?)", record)
            if checkpoint:
                checkpoint("receipt")
            deleted = db.execute("DELETE FROM work WHERE g=? AND slot=? AND symbol=? AND done=1",
                                 (head,a.slot,a.symbol))
            check(deleted.rowcount == 1, "Grant lost")
            if checkpoint:
                checkpoint("release")
            db.execute("INSERT INTO epoch VALUES(?,1)", (head+1,))
            if checkpoint:
                checkpoint("epoch")
        if checkpoint:
            checkpoint("committed")
    return "recorded_rejection" if reason else "recorded_verification"
