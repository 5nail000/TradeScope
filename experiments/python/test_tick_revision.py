"""TICKS-07. Small deterministic synthetic snapshots; no private data needed."""
from contextlib import closing
from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tick_excursions import Position
from tick_late import BOUNDARY
from tick_recovery import FIRST, Source, connect
from tick_revision import prepare, revise, stages
from tick_revision_report import compare
from tick_windows import TickWindow


def source(role, name):
    def row(t, value):
        return (t, str(value), str(value+1), "0", "6", "0", "0")
    far = BOUNDARY-30000
    rows = (row(FIRST, 100), row(FIRST+1, 101), row(far, 98), row(far, 98),
            row(far+1, 97), row(far+2, 99), row(BOUNDARY-1, 104))
    return Source(role, name, "A"*64, rows, rows)


def fixture(name="A", symbol="S", side="BUY", close=BOUNDARY):
    return Position(name, symbol, side, D(100), D(1), FIRST, close, 0, 0)


def window(*ticks):
    state = TickWindow(FIRST)
    state.push(FIRST, BOUNDARY, [(FIRST+i, str(bid), str(ask), "0", "6", "0", "0")
                                 for i, (bid, ask) in enumerate(ticks)])
    return state


class RevisionTests(unittest.TestCase):
    def test_two_revisions_and_reopen(self):
        rows = compare(source(1, "X"), source(0, "Y"), 3, 6)
        self.assertEqual([r["eligible"] for r in rows], [8, 6, 3])
        self.assertEqual(rows[1]["withdrawn"], ["both", "near_only"])
        self.assertEqual(rows[2]["withdrawn"], ["between", "from_far", "through_far"])
        self.assertEqual(rows[2]["excluded"], {"disputed_ticks": 4, "beyond_frontier": 1})
        self.assertEqual(rows[2]["groups"][1],
                         dict(adviser="B", symbol="X", eligible=0, total=3, mae=None, mfe=None))
        self.assertEqual(rows[2]["groups"][2], rows[0]["groups"][2])

    def test_repeated_boundary_before_first_tick_and_direct_overlap(self):
        state = window((100, 101), (98, 99))
        changed = TickWindow.restore(state.checkpoint())
        changed.push(FIRST+1, BOUNDARY, [*state.groups[FIRST+1], *state.groups[FIRST+1]])
        positions = [fixture(close=FIRST+1), fixture("B", close=FIRST+2)]
        result = revise(positions, {"A": "one", "B": "one"}, {"S": (state, changed, changed)})
        self.assertEqual(result[1]["eligible"], ["A"])
        self.assertEqual(result[1]["records"]["B"]["disputed_ms"], [FIRST+1])
        self.assertEqual(result[2]["withdrawn"], [])
        self.assertEqual(result[2]["groups"][0]["mae"], D(0))
        self.assertEqual(result[2]["groups"][0]["mfe"], D(0))

    def test_same_adviser_distinct_symbols_and_executable_sides(self):
        buy = window((99, 102), (104, 105))
        sell = window((97, 98), (101, 108))
        result = revise([fixture(), fixture("B", "T", "SELL")], {"A": "one", "B": "one"},
                        {"S": (buy,)*3, "T": (sell,)*3})
        self.assertEqual([(r["symbol"], r["mae"], r["mfe"]) for r in result[2]["groups"]],
                         [("S", D(1), D(4)), ("T", D(8), D(2))])

    def test_unavailable_symbol_has_no_numeric_average(self):
        results = revise([fixture()], {"A": "one"}, {})
        for sample in results:
            self.assertEqual(sample["excluded"], {"unavailable_stream": 1})
            self.assertIsNone(sample["groups"][0]["mae"])

    def test_reinstatement_without_evidence_fails(self):
        original = window((99, 100))
        blocked = TickWindow.restore(original.checkpoint())
        blocked.push(FIRST, BOUNDARY, [])
        with self.assertRaisesRegex(ValueError, "reinstatement"):
            revise([fixture()], {"A": "one"}, {"S": (original, blocked, original)})

    def test_unrelated_change_is_not_silently_accepted(self):
        original = window((99, 100))
        changed = window((95, 100))
        with self.assertRaisesRegex(ValueError, "retained"):
            revise([fixture()], {"A": "one"}, {"S": (original, changed, changed)})

    def test_unknown_strategy_and_uncovered_initial_path_rejected(self):
        original = window((99, 100))
        with self.assertRaisesRegex(ValueError, "strategy"):
            revise([fixture()], {}, {"S": (original,)*3})
        with self.assertRaisesRegex(ValueError, "outside"):
            revise([fixture(close=BOUNDARY+1)], {"A": "one"}, {"S": (original,)*3})

    def test_damaged_journal_and_foreign_assignment_block_replay(self):
        src = source(0, "S")
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"s.sqlite"
            prepare(path, src, src)
            with self.assertRaisesRegex(ValueError, "assignment"):
                stages(path, src, replace(src, assignment="B"*64))
            with closing(connect(path)) as db, db:
                db.execute("UPDATE pages SET body='bad' WHERE seq=2")
            with self.assertRaises(ValueError):
                stages(path, src, src)
