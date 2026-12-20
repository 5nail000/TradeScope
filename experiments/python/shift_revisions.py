"""LAT-08. As-of replay for a fixed synthetic order cohort, without live alerts."""
from dataclasses import dataclass

from latency_lab import Cohort, Sample, detect


@dataclass(frozen=True)
class Reading:
    sample: Sample
    revision: int = 1  # authoritative source revision, never the arrival sequence


@dataclass(frozen=True)
class Publication:
    at: int
    closed: int  # number of closed windows, including baseline
    updates: tuple[Reading, ...]


@dataclass(frozen=True, order=True)
class Signal:
    kind: str
    index: int
    ticket: int = 0


@dataclass(frozen=True)
class Change:
    signal: Signal
    action: str
    at: int
    first_at: int
    cause: str
    tickets: tuple[int, ...]


def replay(plan, publications, cohort=Cohort()):
    """Yield independent snapshots. Each publication is evaluated as one batch."""
    plan = tuple(tuple(block) for block in plan)
    slots = {}
    for index, block in enumerate(plan):
        if len(block) != 20:
            raise ValueError("Expected 20 reserved slots")
        for ticket in block:
            if type(ticket) is not int or ticket <= 0 or ticket in slots:
                raise ValueError("Invalid or repeated ticket in plan")
            slots[ticket] = index

    current, first_at, active = {}, {}, set()
    received = {}
    previous_at, closed = None, 0
    for pub in publications:
        if type(pub.at) is int and pub.at in received and received[pub.at] == pub:
            continue
        if (type(pub.at) is not int or (previous_at is not None and pub.at <= previous_at)
                or type(pub.closed) is not int or not closed <= pub.closed <= len(plan)):
            raise ValueError("Invalid publication order")
        received[pub.at] = pub
        changed = set()
        for reading in pub.updates:
            row, rev = reading.sample, reading.revision
            ticket = row.ticket
            if (type(ticket) is not int or slots.get(ticket, len(plan)) >= pub.closed
                    or row.cohort.account != cohort.account or type(rev) is not int or rev < 1):
                raise ValueError("Unplanned order, account or revision")
            prior, variants = current.get(ticket, (0, ()))
            if rev < prior or (rev == prior and row in variants):
                continue
            current[ticket] = (rev, (row,) if rev > prior else variants + (row,))
            changed.add(ticket)
        if pub.closed == closed and not changed:
            previous_at = pub.at
            continue

        def rows(block):
            for ticket in block:
                if ticket in current:
                    yield from current[ticket][1]
                else:
                    yield Sample(ticket, None, cohort)

        reports = list(detect((rows(block) for block in plan[:pub.closed]), cohort))
        signals = set()
        for report in reports:
            index = report["index"]
            # Keep one onset per uninterrupted run. A continuation isn't a new alarm.
            if report["first_signal"]:
                signals.add(Signal("shift", index))
            signals.update(Signal("outlier", index, t) for t in report["outliers"])
            for item in report["excluded"]:
                ticket = item["ticket"]
                if ticket not in current:
                    item["reason"] = "not_received"
                elif len(current[ticket][1]) > 1:
                    item["reason"] = "conflicting_observations"

        changes = []
        for signal in sorted(active - signals) + sorted(signals - active):
            index = signal.index
            if signal not in active:
                action = "reconfirmed" if signal in first_at else "published"
                cause = "threshold" if signal.kind == "outlier" else "two_slow_windows"
            else:
                action = "withdrawn"
                if signal.kind == "outlier":
                    cause = "threshold_not_confirmed"
                elif not reports[0]["complete"]:
                    cause = "incomplete_baseline"
                elif not all(r["complete"] for r in reports[index-1:index+1]):
                    cause = "incomplete_evidence"
                elif reports[index]["shift"]:
                    cause = "earlier_onset"
                else:
                    cause = "shift_not_confirmed"
            # Every prior window may affect where a run started.
            if signal.kind == "outlier":
                affected = (signal.ticket,)
            else:
                affected = tuple(sorted(t for t in changed if slots[t] <= index))
            changes.append(Change(signal, action, pub.at, first_at.setdefault(signal, pub.at),
                                  cause, affected))

        active, closed, previous_at = signals, pub.closed, pub.at
        yield dict(at=pub.at, reports=reports, signals=tuple(sorted(signals)),
                   changes=tuple(changes), revisions={t: v[0] for t, v in current.items()})
