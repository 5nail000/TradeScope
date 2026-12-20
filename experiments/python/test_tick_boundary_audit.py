"""POC-003 / POC-007. Synthetic delayed publication on a fixed polling grid."""
from decimal import Decimal
import unittest

from tick_windows import TickWindow, fixture, points


def simulate(period, lag, *, lookback, extra=False):
    """Compare old filtering (None), boundary only (0) and a deeper reread (ms).

    All times in ms. A successful response contains all *currently* published
    rows. The last row of the 7250 group appears lag ms after the first poll
    covering it. The independent final reread occurs after publication.
    """
    reference = fixture(extra)
    at = reference[-2][0]
    ends = range(period, 10001, period)
    first_poll = next(end for end in ends if end >= at)
    publication = first_poll + lag
    state = TickWindow(1)
    previous = 0
    for end in ends:
        begin = max(1, previous - (lookback or 0))
        rows = [r for i, r in enumerate(reference)
                if begin <= r[0] <= end and
                (i != len(reference)-2 or end >= publication)]
        if lookback is not None:
            state.push(begin, end, rows)
        else:
            # Negative control: ReadWindow in TradeScopeAgent 1.10
            # requests the boundary again but emits only time_msc > prev.
            state.push(previous+1, end, [r for r in rows if r[0] > previous])
        previous = end
    state = TickWindow.restore(state.checkpoint())
    ticks = state.ticks(committed=True)
    observed = points(ticks, False, Decimal("100"), Decimal("0.01"))
    before = state.confirmed
    state.push(1, 10000, reference)
    return observed, before, state


class TickBoundaryAudit(unittest.TestCase):
    def test_on_time_both_cadences_keep_every_copy(self):
        for period in (250, 1000):
            for lookback in (None, 0, 2000):
                for extra in (False, True):
                    observed, before, state = simulate(period, 0, lookback=lookback, extra=extra)
                    self.assertEqual((observed, before), ((50, 300), 10000))
                    self.assertEqual(state.ticks(committed=True), fixture(extra))
                    self.assertFalse(state.conflicts)

    def test_late_tick_and_full_reread(self):
        for period in (250, 1000):
            for lag in (1, 250, 251, 1000, 1001):
                for lookback in (None, 0, 2000):
                    for extra in (False, True):
                        with self.subTest(period=period, lag=lag, lookback=lookback, extra=extra):
                            observed, before, state = simulate(period, lag, lookback=lookback, extra=extra)
                            # At 1000 ms, 7250 is already inside the 7000..8000 window.
                            detected = lookback == 2000 or (lookback == 0 and period == 250 and lag <= 250)
                            self.assertEqual(before, 7249 if detected else 10000)
                            # Before a detected conflict only T1 and T2 are committed.
                            self.assertEqual(observed, (2, 300) if detected else (10, 300))
                            self.assertEqual(state.confirmed, 7249)
                            self.assertEqual(set(state.conflicts), {7250})
                            self.assertEqual(len(state.conflicts[7250]), 2)
                            self.assertEqual(state.ticks(committed=True), fixture(extra)[:2])

    def test_change_after_last_poll_still_needs_an_independent_read(self):
        for period in (250, 1000):
            observed, before, state = simulate(period, 3000, lookback=2000)
            self.assertEqual((observed, before), ((10, 300), 10000))
            self.assertEqual(state.confirmed, 7249)
            self.assertIn(7250, state.conflicts)


if __name__ == "__main__":
    unittest.main()
