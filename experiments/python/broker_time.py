"""POC-009. Explicit synthetic broker calendars, independent of the host time zone."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import csv

UTC = timezone.utc
MS = timedelta(milliseconds=1)


@dataclass(frozen=True)
class Offset:
    start: datetime
    end: datetime
    minutes: int
    source: str


@dataclass(frozen=True)
class Stamp:
    local: datetime
    state: str
    utc: datetime | None
    candidates: tuple
    offset_minutes: int | None = None
    source: str | None = None


class Calendar:
    """One continuous, evidenced UTC range. Keep uncovered times unresolved."""
    def __init__(self, *rules):
        self.rules = tuple(rules)
        for i, rule in enumerate(rules):
            if (rule.start.tzinfo != UTC or rule.end.tzinfo != UTC or rule.start >= rule.end
                    or not rule.source or not -1440 < rule.minutes < 1440
                    or (i and rules[i-1].end != rule.start)):
                raise ValueError("Invalid or discontinuous UTC evidence")

    def resolve(self, local, offset_minutes=None):
        if local.tzinfo is not None:
            raise ValueError("Expected raw broker wall time")
        matches = []
        previous_end = None
        skipped = False
        for rule in self.rules:
            delta = timedelta(minutes=rule.minutes)
            start = rule.start.replace(tzinfo=None) + delta
            end = rule.end.replace(tzinfo=None) + delta
            if previous_end is not None and previous_end <= local < start:
                skipped = True
            if start <= local < end:
                matches.append(((local - delta).replace(tzinfo=UTC), rule))
            previous_end = end
        candidates = tuple(t for t, _ in matches)
        if not matches:
            return Stamp(local, "skipped" if skipped else "uncovered", None, ())
        if offset_minutes is not None:
            matches = [(t, r) for t, r in matches if r.minutes == offset_minutes]
        if len(matches) != 1:
            return Stamp(local, "ambiguous" if matches else "conflict", None, candidates)
        instant, rule = matches[0]
        return Stamp(local, "resolved", instant, candidates, rule.minutes, rule.source)


def elapsed(start, end, uncertainty_ms=0, threshold=1000):
    """uncertainty_ms is the combined bound on the interval, not per endpoint."""
    if uncertainty_ms < 0:
        raise ValueError("Negative uncertainty")
    if start.utc is None or end.utc is None:
        return dict(ms=None, threshold_met=None, state="unresolved")
    delta = end.utc - start.utc
    if delta % MS:
        raise ValueError("Expected millisecond precision")
    ms = delta // MS
    if ms < 0:
        return dict(ms=None, threshold_met=None, state="conflict")
    if ms < uncertainty_ms:
        return dict(ms=None, threshold_met=None, state="uncertain_order")
    low, high = ms - uncertainty_ms, ms + uncertainty_ms
    return dict(ms=ms, threshold_met=True if low >= threshold else False if high < threshold else None,
                state="measured")


@dataclass(frozen=True)
class Record:
    id: str
    local: datetime  # deal time or order completion
    amount: Decimal | None
    groups: tuple = ()
    kind: str = "trade"
    setup: datetime | None = None
    offset_minutes: int | None = None


def history(rows, start, end):
    """Offline model of two inclusive second boundaries. Orders carry their done time."""
    if start.microsecond or end.microsecond or end < start:
        raise ValueError("Invalid history range")
    return [r for r in rows if start <= r.local.replace(microsecond=0) <= end]


def partition(rows, calendar, boundaries):
    """One account. Return a bucket per half-open UTC period and preserve exceptions."""
    if len(boundaries) < 2 or any(t.tzinfo != UTC for t in boundaries) or any(
            a >= b for a, b in zip(boundaries, boundaries[1:])):
        raise ValueError("Invalid UTC boundaries")
    unique = {}
    for row in rows:
        key = ("deal" if row.kind in ("cash", "trade") else row.kind, row.id)
        if unique.setdefault(key, row) != row:
            raise ValueError("Conflicting history versions")
    periods = [[] for _ in boundaries[1:]]
    pending, outside = [], []
    for row in unique.values():
        stamp = calendar.resolve(row.local, row.offset_minutes)
        if stamp.utc is None:
            pending.append((row, stamp))
            continue
        for i, (left, right) in enumerate(zip(boundaries, boundaries[1:])):
            if left <= stamp.utc < right:
                periods[i].append((stamp.utc, row))
                break
        else:
            outside.append(row)
    # Sorting by wall time would reverse events across the repeated hour.
    ordered = [[row for _, row in sorted(period, key=lambda item: (item[0], item[1].kind, item[1].id))]
               for period in periods]
    return ordered, pending, outside


def version_at(stamp, periods):
    if stamp.utc is None:
        return dict(state=stamp.state, version=None)
    matches = []
    for start, end, version in periods:
        if start is None or end is None:
            return dict(state="unresolved_boundary", version=None)
        if start.tzinfo != UTC or end.tzinfo != UTC or start >= end:
            raise ValueError("Invalid version period")
        if start <= stamp.utc < end:
            matches.append(version)
    if len(matches) == 1:
        return dict(state="assigned", version=matches[0])
    return dict(state="conflict" if matches else "unassigned", version=None)


def clock_summary(path):
    """Read only connected health rows of an existing TradeScopeAgent TSV."""
    samples = []
    with open(path, encoding="utf-8-sig", newline="") as src:
        for row in csv.reader(src, delimiter="\t"):
            if row and row[0] == "health" and row[4] == "1":
                samples.append(tuple(datetime.strptime(t, "%Y.%m.%d %H:%M:%S") for t in row[2:4]))
    if not samples:
        raise ValueError("No connected clock samples")
    diffs = [int((server - gmt).total_seconds()) for server, gmt in samples]
    return dict(samples=len(samples), min_delta_s=min(diffs), max_delta_s=max(diffs),
                server_span_s=int((samples[-1][0] - samples[0][0]).total_seconds()),
                gmt_span_s=int((samples[-1][1] - samples[0][1]).total_seconds()),
                trade_server=None, independent_utc=None)
