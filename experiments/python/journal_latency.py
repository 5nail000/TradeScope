"""LAT-03. A deliberately synthetic journal grammar. No MT5 files or clock-based pairing."""
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
import re

from stage_report import check


@dataclass(frozen=True)
class Scope:
    account: str
    session: str
    source: str
    build: str
    locale: str
    zone: str
    profile: str = "synthetic-v1"


@dataclass(frozen=True)
class Page:
    scope: Scope
    first: int
    rows: tuple  # immutable (channel, synthetic message) pairs


@dataclass(frozen=True)
class Action:
    kind: str
    ticket: str | None
    symbol: str
    side: str
    volume: Decimal

    def __post_init__(self):
        check(self.kind in ("market", "place", "modify", "cancel", "activate", "reject"),
              "Unknown action")
        check(self.ticket is None or re.fullmatch(r"[1-9][0-9]{0,19}", self.ticket), "Bad ticket")
        check(self.side in ("buy", "sell") and re.fullmatch(r"[A-Z]{6}", self.symbol),
              "Invalid action terms")
        check(type(self.volume) is Decimal and self.volume.is_finite() and self.volume > 0,
              "Invalid volume")


@dataclass(frozen=True)
class Request:
    key: str
    scope: Scope
    mode: str
    action: Action


@dataclass(frozen=True)
class Duration:
    literal: str
    unit: str
    ms: Decimal
    quantum: Decimal


@dataclass(frozen=True)
class Decision:
    request: Request
    candidates: tuple
    status: str
    duration: Duration | None


@dataclass(frozen=True)
class Frozen:
    scope: Scope
    rows: tuple
    repeats: int
    ignored: int
    unlinked: tuple
    decisions: tuple


# The action and object fields are supplied by the synthetic fixture.
TERMS = re.compile(r"(market|place|modify|cancel|activate|reject) (#(?:[1-9][0-9]{0,19})|-)"
                   r" (buy|sell) ([A-Z]{6}) ([0-9]{1,6}(?:[.][0-9]{1,8})?)(?: (.*))?")
ELAPSED = re.compile(r"done in ([0-9]{1,9}(?:[.,][0-9]{1,6})?) (ms)")


def parse(text):
    fields = TERMS.fullmatch(text)
    check(fields is not None, "Unrecognized synthetic trade row")
    kind, ticket, side, symbol, volume, suffix = fields.groups()
    action = Action(kind, None if ticket == "-" else ticket[1:], symbol, side, Decimal(volume))
    duration = ELAPSED.fullmatch(suffix or "")
    if not duration:
        return action, None
    literal, unit = duration.groups()
    number = Decimal(literal.replace(",", "."))
    return action, Duration(literal, unit, number, Decimal(1).scaleb(number.as_tuple().exponent))


def compatible(a, b):
    # A missing ticket can cause ambiguity but cannot establish a match.
    return ((a.kind, a.symbol, a.side, a.volume) == (b.kind, b.symbol, b.side, b.volume)
            and (a.ticket is None or b.ticket is None or a.ticket == b.ticket))


def freeze(scope, requests, pages, *, first, last):
    """Make all linkage decisions without access to any reference timer or expected match."""
    check(scope.profile == "synthetic-v1" and scope.source in ("local", "vps") and
          all(isinstance(v, str) and v.strip() for v in vars(scope).values()), "Missing scope")
    check(type(first) is int and type(last) is int and 0 <= first <= last, "Missing bounds")
    requests = tuple(requests)
    check(all(r.scope == scope and r.key and r.mode in ("sync", "async") for r in requests)
          and len({r.key for r in requests}) == len(requests), "Unscoped or duplicate request")
    seen = {}
    repeats = 0
    for page in pages:
        check(page.scope == scope and type(page.first) is int and page.rows, "Foreign or empty page")
        for number, row in enumerate(page.rows, page.first):
            check(first <= number <= last, "Page outside capture")
            check(type(row) is tuple and len(row) == 2 and row[0] in ("Trades", "Experts")
                  and isinstance(row[1], str), "Unknown row source")
            if number in seen:
                check(seen[number] == row, "Page overlap disagrees")
                repeats += 1
            seen[number] = row
    check(len(seen) == last-first+1, "Incomplete capture")
    rows = {n: parse(text) for n, (channel, text) in sorted(seen.items()) if channel == "Trades"}
    # A row with an unusable duration still participates in identity checks.
    candidates = {r.key: tuple(n for n, (action, _) in rows.items() if compatible(action, r.action))
                  for r in requests}
    degrees = Counter(n for numbers in candidates.values() for n in numbers)
    decisions = []
    for r in requests:
        numbers = candidates[r.key]
        if r.action.kind in ("activate", "reject"):
            status = "unsupported"
        elif not numbers:
            status = "missing"
        elif len(numbers) != 1 or degrees[numbers[0]] != 1:
            status = "ambiguous"
        else:
            action, elapsed = rows[numbers[0]]
            if action.ticket is None or r.action.ticket is None:
                status = "no_ticket"
            elif elapsed is None:
                status = "invalid_duration"
            else:
                status = "linked"
        value = rows[numbers[0]][1] if status == "linked" else None
        decisions.append(Decision(r, numbers, status, value))
    return Frozen(scope, tuple((n, a, d) for n, (a, d) in rows.items()), repeats,
                  len(seen)-len(rows), tuple(n for n in rows if not degrees[n]), tuple(decisions))


@dataclass(frozen=True)
class Reference:
    scope: Scope
    key: str
    call_us: int
    reply_us: int
    first_ms: int | None
    error_us: int | None
    server_error_ms: int | None = None


def compare(frozen, references):
    """Only compare durations. No conversion between clock origins, no ping correction."""
    references = tuple(references)
    by_key = {r.key: r for r in references}
    check(len(by_key) == len(references) and set(by_key) == {d.request.key for d in frozen.decisions}
          and all(r.scope == frozen.scope for r in references), "Reference mismatch")
    result = {}
    for d in frozen.decisions:
        if d.status != "linked":
            continue
        r = by_key[d.request.key]
        values = (r.call_us, r.reply_us)
        optional = (r.error_us, r.first_ms, r.server_error_ms)
        check(all(type(x) is int and x >= 0 for x in values) and
              all(x is None or type(x) is int and x >= 0 for x in optional), "Bad reference")
        check(r.call_us <= r.reply_us, "Reply handler predates return")
        check(r.first_ms is None or d.request.action.kind == "market", "Wrong server interval")
        timer_error = None if r.error_us is None else Decimal(r.error_us)/1000
        row = {}
        for name, value, error in (("call", Decimal(r.call_us)/1000, timer_error),
                                   ("reply", Decimal(r.reply_us)/1000, timer_error),
                                   ("first", r.first_ms, r.server_error_ms)):
            if value is None:
                continue
            delta = d.duration.ms-value
            allowed = None if error is None else d.duration.quantum+error
            row[name] = dict(delta_ms=delta, tolerance_ms=allowed,
                             within=None if allowed is None else abs(delta) <= allowed)
        result[r.key] = row
    return result
