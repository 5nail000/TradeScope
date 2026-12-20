"""LAT-05. Correlate two handler entries, with identifiable calibration exchanges."""
from dataclasses import dataclass

from latency_lab import arrival_difference, consistent_offsets


@dataclass(frozen=True)
class Endpoint:
    role: str
    agent: str
    session: str
    assignment: str
    clock: str  # includes the shared reference clock generation
    block: str


@dataclass(frozen=True)
class Event:
    account: str
    symbol: str
    ticket: str
    kind: str
    revision: str


@dataclass(frozen=True)
class Exchange:
    endpoint: Endpoint
    key: str
    sent: int
    server: int
    received: int


@dataclass(frozen=True)
class Observation:
    endpoint: Endpoint
    event: Event
    entry: int
    probes: tuple
    # Total absolute timestamp error per exchange, including event resolution.
    error_us: int | None
    drift_ppm: int | None


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def label(value):
    return type(value) is str and bool(value.strip())


def timestamp(value):
    return type(value) is int and value >= 0


def allowance(distance, ppm):
    # Round drift outward. Work in integer microseconds until display.
    return (distance*ppm+999999)//1000000


def calibrate(obs):
    require(all(label(x) for x in vars(obs.endpoint).values()), "unknown_source")
    require(timestamp(obs.entry), "invalid_event_time")
    require(timestamp(obs.error_us) and timestamp(obs.drift_ppm), "unknown_uncertainty")
    by_id = {}
    for p in obs.probes:
        require(p.endpoint == obs.endpoint, "foreign_probe")
        require(label(p.key), "missing_probe_id")
        require(all(timestamp(t) for t in (p.sent, p.server, p.received)) and
                p.sent <= p.received, "invalid_probe_time")
        require(by_id.setdefault(p.key, p) == p, "conflicting_probe")
    probes = tuple(by_id.values())
    require(len(probes) == 10, "wrong_probe_count")
    require(len({(p.sent, p.received) for p in probes}) == 10, "repeated_window")
    require(sum(p.received < obs.entry for p in probes) == 5 and
            sum(p.sent > obs.entry for p in probes) == 5, "unbracketed_event")

    def offsets(p):
        return p.server-p.received-obs.error_us, p.server-p.sent+obs.error_us

    # Reject mutually impossible offsets even when distances to the event
    # permit a wide intersection. No symmetry of transit times is assumed.
    windows = [(p.sent, p.received, *offsets(p)) for p in probes]
    require(consistent_offsets(windows, lambda distance: allowance(distance, obs.drift_ppm)),
            "incompatible_probes")

    bounds = []
    for p in probes:
        lo, hi = offsets(p)
        radius = allowance(max(abs(obs.entry-p.sent), abs(p.received-obs.entry)), obs.drift_ppm)
        bounds.append((obs.entry+lo-radius, obs.entry+hi+radius))
    first, last = max(x for x, _ in bounds), min(y for _, y in bounds)
    require(first <= last, "empty_intersection")
    return (first, last), len(obs.probes)-len(probes)


def compare(a, b):
    try:
        require(a.endpoint.role == "A" and b.endpoint.role == "B" and
                a.endpoint.agent != b.endpoint.agent, "wrong_roles")
        require(a.endpoint.clock == b.endpoint.clock and a.endpoint.block == b.endpoint.block,
                "different_reference")
        require(a.event == b.event and all(label(x) for x in vars(a.event).values())
                and a.event.kind in ("deal_added", "deal_changed"), "different_event")
        left, copies_a = calibrate(a)
        right, copies_b = calibrate(b)
    except ValueError as exc:
        return dict(order="unavailable", interval_us=None, reason=str(exc))
    result = arrival_difference(left, right)
    return dict(order=result["order"], interval_us=result["interval"], reason=None,
                repeats=(copies_a, copies_b), a_us=left, b_us=right)
