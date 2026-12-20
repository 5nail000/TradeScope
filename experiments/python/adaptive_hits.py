"""ADAPT-02. First hit of each nonzero price excursion in a single verified Packed snapshot."""
from dataclasses import dataclass

from adaptive_excursions import MINUTE


@dataclass(frozen=True, slots=True)
class Hit:
    points: int
    price_points: int | None
    ms: int | None
    ordinal: int | None  # zero based within the group of equal millisecond stamps
    index: int | None    # zero based within the position


ZERO = Hit(0, None, None, None, None)


def first_hits(packed, case, threshold=240*MINUTE):
    """Return (MAE, MFE) on [start, stop). None means no observed quotes.
    threshold=None scans the full path. 0 requests the index even for short positions.
    """
    t, q = packed.stamps, packed.prices[case.sell]
    a, b = case.start, case.stop
    if a >= b or a < t[0] or b > t[-1]+1:
        raise ValueError("Outside archive")
    i, j = int(t.searchsorted(a)), int(t.searchsorted(b))
    if i == j:
        return None

    def scan(start, stop):
        part = q[start:stop]
        return start+int(part.argmin()), start+int(part.argmax())

    left, right = -(-a//MINUTE)*MINUTE, b//MINUTE*MINUTE
    indexed = threshold is not None and b-a >= threshold and left < right
    if indexed:
        minutes = packed.minutes
        m, n = int(minutes.searchsorted(left)), int(minutes.searchsorted(right))
        indexed = n > m
    if not indexed:
        low, high = scan(i, j)
    else:
        lows, highs = packed.bounds[case.sell]
        low_slot = m+int(lows[m:n].argmin())
        high_slot = m+int(highs[m:n].argmax())
        lo, hi = lows[low_slot], highs[high_slot]
        low = high = None
        # The left edge wins ties. The right edge must improve the current bound.
        x, y = int(t.searchsorted(left)), int(t.searchsorted(right))
        if i < x:
            u, v = scan(i, x)
            if q[u] <= lo:
                lo, low = q[u], u
            if q[v] >= hi:
                hi, high = q[v], v
        if y < j:
            u, v = scan(y, j)
            if q[u] < lo:
                lo, low = q[u], u
            if q[v] > hi:
                hi, high = q[v], v

        def refine(slot, value, minimum):
            stamp = minutes[slot]
            start = int(t.searchsorted(stamp))
            part = q[start:int(t.searchsorted(stamp+MINUTE))]
            idx = start+int(part.argmin() if minimum else part.argmax())
            if q[idx] != value:
                raise ValueError("Minute index disagrees with quotes")
            return idx

        if low is None and lo < case.entry:
            low = refine(low_slot, lo, True)
        if high is None and hi > case.entry:
            high = refine(high_slot, hi, False)

    def hit(k, direction):
        if k is None:
            return ZERO
        price = int(q[k])
        size = (price-case.entry)*direction
        if size <= 0:
            return ZERO
        ms = int(t[k])
        return Hit(size, price, ms, k-int(t.searchsorted(ms)), k-i)

    down, up = hit(low, -1), hit(high, 1)
    return (up, down) if case.sell else (down, up)
