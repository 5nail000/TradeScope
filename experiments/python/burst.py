"""POC-006. Deterministic, offline replay. No terminal, network, or broker access."""
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
import json
from time import perf_counter_ns

from evidence import distribution


SIZES = (256, 1024, 2048)
MODES = ("clean", "swap", "duplicate", "drop", "mixed")


@dataclass(frozen=True)
class Fact:
    kind: str
    position: int
    order: int = 0
    deal: int = 0
    cents: int = 0
    stop_points: int | None = None

    def key(self):
        if self.kind in ("open_order", "close_order"):
            return "order", self.order
        if self.kind in ("open_fill", "close_fill"):
            return "deal", self.deal
        raise ValueError("Only orders and fills have history identities")


@dataclass(frozen=True)
class Observation:
    seq: int
    fact: Fact


def fixture(size):
    """Four positions per synthetic grid. All closing pairs form one final burst."""
    if size not in SIZES:
        raise ValueError("Unknown fixture size")
    opening, closing = [], []
    for i in range(size // 8):
        pos, order, deal = i + 1, 2001 + 2*i, 5001 + 2*i
        opening += [Fact("open_order", pos, order), Fact("open_fill", pos, order, deal, -5)]
        opening.extend(Fact("sl", pos, stop_points=1000 + i*10 + j) for j in range(4))
        profit = (1200, -700, 400, -200)[i % 4]
        closing += [Fact("close_order", pos, order+1),
                    Fact("close_fill", pos, order+1, deal+1, profit-5)]
    return [Observation(n, x) for n, x in enumerate(opening + closing, 1)]


def distort(source, mode):
    if mode not in MODES:
        raise ValueError("Unknown replay mode")
    items = list(source)
    if mode in ("swap", "mixed"):
        for i in range(0, len(items)-9, 10):
            items[i+1], items[i+2] = items[i+2], items[i+1]
    for event in items:
        if mode in ("drop", "mixed") and event.seq % 17 == 0:
            continue
        yield event
        if mode in ("duplicate", "mixed") and event.seq % 5 == 0:
            yield event


class Conflict(ValueError):
    """A conflicting version must not silently overwrite a known fact."""


class Ledger:
    """One account. Delivery IDs are scoped to one agent session; business IDs are not."""
    def __init__(self, account):
        self.account = account
        self.streams = defaultdict(dict)
        self.operations = {}
        self.duplicates = 0
        self.conflicts = []

    def _check(self, old, new):
        if old is not None and old != new:
            self.conflicts.append((old, new))
            raise Conflict("Unresolved versions: confirmed total unavailable")

    def _merge(self, fact):
        key = fact.key()
        self._check(self.operations.get(key), fact)
        self.operations[key] = fact

    def observe(self, account, session, event):
        if account != self.account or event.seq < 1:
            raise ValueError("Wrong account or invalid stream number")
        stream = self.streams[session]
        prior = stream.get(event.seq)
        self._check(prior, event.fact)
        if prior is not None:
            self.duplicates += 1
            return
        if event.fact.kind != "sl":
            self._merge(event.fact)
        stream[event.seq] = event.fact

    def ordered(self, session, last):
        # The producer announces 'last' independently. A missing tail stays visible.
        stream = self.streams[session]
        if last < max(stream, default=0):
            raise ValueError("Last sequence precedes accepted observations")
        return [stream.get(n) for n in range(1, last+1)]

    def reconcile(self, account, history):
        if account != self.account:
            raise ValueError("History from another account")
        # H supplies neither observer sequence numbers nor intermediate SL changes.
        added = Counter()
        for fact in history:
            if fact.key() not in self.operations:
                added[fact.kind] += 1
            self._merge(fact)
        return added

    def balance(self):
        if self.conflicts:
            raise Conflict("Unresolved versions")
        linked = 0
        pnl = {}
        for (kind, _), fill in self.operations.items():
            if kind != "deal":
                continue
            order = self.operations.get(("order", fill.order))
            if order is not None:
                if (order.position != fill.position or
                        order.kind != fill.kind.replace("_fill", "_order")):
                    raise Conflict("Incompatible fill and order")
                linked += 1
            pnl[fill.position] = pnl.get(fill.position, 0) + fill.cents
        # A partial balance is diagnostic, never a claim of full history coverage.
        return linked, pnl


def replay(size, mode, *, capacity=None, repeats=31):
    if repeats < 1 or (capacity is not None and capacity < 1):
        raise ValueError("Invalid benchmark parameters")
    control = fixture(size)
    # Reverse history order to force explicit identity matching. No ordinal is retained.
    history = [event.fact for event in reversed(control) if event.fact.kind != "sl"]
    queue = deque()
    dropped = []
    peak = 0
    for event in distort(control, mode):
        if capacity is not None and len(queue) >= capacity:
            dropped.append(event.seq)
            continue
        queue.append(event)
        peak = max(peak, len(queue))
    # Network returns. Drain the actual queue before reading the history snapshot.
    arrivals = []
    while queue:
        arrivals.append(queue.popleft())

    def ingest():
        ledger = Ledger("demo")
        for event in arrivals:
            ledger.observe("demo", "A", event)
        return ledger

    ledger = ingest()
    ordered = ledger.ordered("A", size)
    gaps = [n for n, fact in enumerate(ordered, 1) if fact is None]
    omitted = set(range(17, size+1, 17)) if mode in ("drop", "mixed") else set()
    rejected_ids = set(dropped) - {x.seq for x in arrivals}
    excluded = omitted | rejected_ids
    expected = [None if e.seq in excluded else e.fact for e in control]
    if ordered != expected or gaps != sorted(excluded):
        raise AssertionError("Reordered observations or missing IDs disagree with control")
    links_before, partial = ledger.balance()
    added = ledger.reconcile("demo", history)
    linked, pnl = ledger.balance()
    # The control classifies lost events after the replay; the ledger cannot infer their type.
    lost = Counter(control[n-1].fact.kind for n in gaps)
    unknown_sl = lost.pop("sl", 0)
    expected_pnl = {i+1: (1190, -710, 390, -210)[i % 4] for i in range(size//8)}
    baskets = defaultdict(int)
    for pos, cents in pnl.items():
        baskets[(pos-1)//4] += cents
    if (added != lost or linked != size//4 or pnl != expected_pnl
            or sum(pnl.values()) != size//32*660
            or dict(baskets) != {i: 660 for i in range(size//32)}
            or len(ledger.operations) != len(history) or set(ledger.operations.values()) != set(history)
            or ledger.ordered("A", size) != expected):
        raise AssertionError("History reconciliation failed")
    # Simulate redelivery of the entire history and observer stream after reconnect.
    if ledger.reconcile("demo", reversed(history)):
        raise AssertionError("History applied twice")
    duplicates = ledger.duplicates
    for event in reversed(arrivals):
        ledger.observe("demo", "A", event)
    if (ledger.balance() != (linked, pnl) or ledger.ordered("A", size) != expected
            or ledger.duplicates-duplicates != len(arrivals)):
        raise AssertionError("Duplicate delivery changed the result")

    durations = []
    for _ in range(repeats):
        fresh = ingest()
        start = perf_counter_ns()
        fresh.reconcile("demo", history)
        fresh.balance()
        durations.append((perf_counter_ns()-start) / 1000)
    return dict(size=size, mode=mode, capacity=capacity, peak=peak, queue_rejected=len(dropped),
                omitted=len(omitted), rejected_unique=len(rejected_ids), baskets=len(baskets),
                received=len(arrivals), duplicates=duplicates, missing_ids=gaps,
                unique=size-len(gaps), added=dict(added), missing_sl=unknown_sl,
                links_before=links_before, links_after=linked, positions=len(pnl),
                partial_cents=sum(partial.values()), net_cents=sum(pnl.values()),
                stream_complete=not gaps, operations_match_control=True,
                reconciliation_us=distribution(durations, milliseconds=False))


def main():
    report = [replay(n, mode) for n in SIZES for mode in MODES]
    overflow = [replay(2048, "clean", capacity=1024),
                replay(2048, "mixed", capacity=2048)]
    print(json.dumps({"synthetic": True, "cases": report, "bounded": overflow}, indent=2))


if __name__ == "__main__":
    main()
