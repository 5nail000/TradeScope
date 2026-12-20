"""TICKS-07. Eight synthetic positions on two replayed instruments. Aggregate output only."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from stage_report import check
from tick_excursion_report import POINT, check_reference
from tick_excursions import Position
from tick_late import BOUNDARY
from tick_late_report import earlier
from tick_parallel_report import load
from tick_recovery import FIRST, OVERLAP, PERIODS
from tick_revision import prepare, revise, stages


def cases(before, other, far, near):
    positions, advisers = [], {}

    def add(src, adviser, key, side, start, stop):
        tick = next(row for row in src.rows if start <= row[0] < stop)
        entry = Decimal(tick[2 if side == "BUY" else 1])
        positions.append(Position(key, src.symbol, side, entry, POINT, start, stop, 0, 0))
        advisers[key] = adviser

    add(before, "A", "before_far", "BUY", FIRST, far)
    add(before, "A", "through_far", "SELL", FIRST, far+1)
    add(before, "A", "both", "SELL", FIRST, BOUNDARY)
    add(before, "B", "from_far", "BUY", far, near)
    add(before, "B", "between", "SELL", far+1, near)
    add(before, "B", "near_only", "BUY", far+1, BOUNDARY)
    add(other, "C", "independent_buy", "BUY", FIRST, BOUNDARY)
    add(other, "C", "independent_sell", "SELL", FIRST, BOUNDARY)
    return positions, advisers


def validate(samples, positions, advisers, original, far, near):
    affected = {"through_far": [far], "both": [far, near], "from_far": [far],
                "between": [], "near_only": [near]}
    expected = ({}, {"both": [near], "near_only": [near]}, affected)
    for p in positions:
        ticks = [row for row in original[p.symbol].reference if p.opened <= row[0] < p.closed]
        check_reference(p, ticks, samples[0]["records"][p.key])
    for sample, exclusions in zip(samples, expected, strict=True):
        check(set(sample["eligible"]) == set(advisers)-exclusions.keys(), "Wrong eligible sample")
        for key, stamps in exclusions.items():
            row = sample["records"][key]
            check(row["reason"] == ("disputed_ticks" if stamps else "beyond_frontier") and
                  row["disputed_ms"] == stamps and row["points"] is None and row["price"] is None
                  and row["observed_points"] is not None, "Lost evidence or false completeness")
        for group in sample["groups"]:
            keys = [k for k, a in advisers.items() if a == group["adviser"] and k not in exclusions]
            check(group["eligible"] == len(keys), "Wrong group denominator")
            for metric in ("mae", "mfe"):
                values = [samples[0]["records"][k]["points"][metric]["value"] for k in keys]
                check(group[metric] == (sum(values)/len(values) if keys else None), "Stale mean")
    check(samples[0]["groups"][-1] == samples[1]["groups"][-1] == samples[2]["groups"][-1],
          "Independent strategy changed")


def compare(after, other, far_index, near_index):
    far, near = after.rows[far_index][0], after.rows[near_index][0]
    check(after.symbol != other.symbol and FIRST < far < BOUNDARY-OVERLAP <= near < BOUNDARY,
          "Wrong profile")
    before = earlier(after, {far_index, near_index})
    positions, advisers = cases(before, other, far, near)
    with TemporaryDirectory() as tmp:
        target = Path(tmp)/"target.sqlite"
        peer = Path(tmp)/"control.sqlite"
        prepare(target, before, after)
        prepare(peer, other, other)
        saved = (target.read_bytes(), peer.read_bytes())
        baseline = None
        for _ in range(2):
            selected, independent = stages(target, before, after), stages(peer, other, other)
            for i in range(len(PERIODS)):
                windows = {before.symbol: selected[i], other.symbol: independent[i]}
                samples = revise(positions, advisers, windows)
                validate(samples, positions, advisers, {before.symbol: before, other.symbol: other}, far, near)
                if baseline is None:
                    baseline = samples
                check(samples == baseline, "Different cadence or reopened result")
        check(saved == (target.read_bytes(), peer.read_bytes()), "Read changed a journal")
    return [dict(eligible=len(s["eligible"]), withdrawn=s["withdrawn"], excluded=s["excluded"],
                 groups=s["groups"]) for s in baseline]


def report(inputs):
    other, after = inputs[:2]
    check((other.symbol, after.symbol) == ("EURUSD", "GBPUSD"), "Unexpected archive")
    rows = after.rows
    near = max(i for i, row in enumerate(rows) if BOUNDARY-OVERLAP <= row[0] < BOUNDARY)
    far = max(i for i, row in enumerate(rows) if i and row[0] == rows[i-1][0]
              and row[0] < BOUNDARY-OVERLAP)
    return compare(after, other, far, near)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    for arg in ("reference", "baseline", "run"):
        cli.add_argument(arg, type=Path)
    args = cli.parse_args()
    print(json.dumps(report(load(args.reference, args.baseline, args.run)), indent=2, default=str))
