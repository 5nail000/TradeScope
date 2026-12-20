"""TICKS-10. Replay educational positions against all versions and a latest-only control."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from stage_report import check
from tick_excursions import portfolio
from tick_late import BOUNDARY
from tick_late_report import earlier
from tick_parallel_report import load
from tick_recovery import FIRST, LAST, OVERLAP
from tick_revision_report import cases
from tick_version_metrics import evaluate_versions
from tick_versions import observe, prepare
from tick_versions_report import interrupt, oracle
from tick_windows import TickWindow
from tick_witness import resume_checked
from tick_witness_report import capture


def fixture(folder, name, before):
    path, mark = folder/f"{name}.sqlite", folder/f"{name}-mark.sqlite"
    capture(path, mark, before)
    prepare(path, mark)
    return path, mark


def latest_only(positions, sources):
    streams = {}
    for src in sources:
        state = TickWindow(FIRST)
        state.push(FIRST, LAST, src.rows)
        streams[src.symbol] = state, True
    return portfolio(positions, streams)


def cold_sample(positions, advisers, journals):
    saved = [p.read_bytes() for path, mark, _ in journals.values() for p in (path, mark)]
    result = evaluate_versions(positions, advisers, journals)
    check(result == evaluate_versions(positions, advisers, journals), "Reopen changed metrics")
    check(saved == [p.read_bytes() for path, mark, _ in journals.values() for p in (path, mark)],
          "Metric read rewrote evidence")
    return result


def compare(latest, other, far_index, near_index):
    before = earlier(latest, {far_index, near_index})
    middle = earlier(latest, {far_index})
    far, near = latest.rows[far_index][0], latest.rows[near_index][0]
    positions, advisers = cases(before, other, far, near)
    baseline = latest_only(positions, (before, other))
    check(len(baseline["eligible"]) == 8, "Unexpected initial sample")
    scenarios = (
        ("missing_then_reverted", middle, "writing", (before, middle, before, latest, before)),
        ("committed_then_reverted", middle, "pages", (before, latest, before)),
        ("missing_then_new", middle, "writing", (latest, middle, before)),
        ("initially_clean", before, "pages", (middle, before, latest, before)),
    )
    report = {}
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        peer = fixture(folder, "peer", other)
        resume_checked(*peer, other)
        observe(*peer, other)
        for key, plan, point, arrivals in scenarios:
            pair = fixture(folder, key, before)
            interrupt(*pair, plan, point)
            available = [plan] if point == "pages" else []
            report[key] = []
            for src in arrivals:
                verdict = observe(*pair, src)
                available.append(src)
                disputed = oracle(before, *available)
                missing = plan not in available
                sample = cold_sample(positions, advisers,
                                     {before.symbol: (*pair, src), other.symbol: (*peer, other)})
                status = sample["coverage"][before.symbol]
                check(status == verdict and status["conflicts"] == disputed, "Lost version evidence")
                check(status["status"] == ("missing_plan" if missing else "conflict"),
                      "Unproven availability")
                check(status["confirmed"] == (None if missing else min(disputed)-1), "Wrong frontier")
                check(sample["coverage"][other.symbol]["status"] == "verified", "Neighbor unavailable")
                if missing:
                    expected = {"independent_buy", "independent_sell"}
                    check(set(sample["eligible"]) == expected, "Missing plan leaked a metric")
                    for row in sample["records"].values():
                        if row["symbol"] == before.symbol:
                            check(row["observed_points"] is not None and row["price"] is None
                                  and row["points"] is None, "Unsafe observed values")
                    check(all(g["mae"] is None and g["mfe"] is None for g in sample["groups"]
                              if g["symbol"] == before.symbol), "Stale mean")
                else:
                    # Check actual position identities, disputes and original denominators.
                    expected = ({"before_far", "independent_buy", "independent_sell"}
                                if far in disputed else set(advisers)-{"both", "near_only"})
                    check(set(sample["eligible"]) == expected, "Wrong restored sample")
                for name in sample["eligible"]:
                    check(sample["records"][name] == baseline["records"][name], "Changed survivor")
                naive = latest_only(positions, (src, other))
                check(len(naive["eligible"]) == 8, "Unexpected latest-only control")
                report[key].append(dict(snapshot="A" if src == before else "B" if src == middle else "C",
                                        status=status["status"], eligible=len(sample["eligible"]),
                                        only_last=len(naive["eligible"]), excluded=sample["excluded"],
                                        groups=sample["groups"]))
                if not missing:
                    validate_step(positions, advisers, sample, baseline, disputed)
    return report


def validate_step(positions, advisers, sample, baseline, disputed):
    for p in positions:
        if p.key in sample["eligible"]:
            continue
        row = sample["records"][p.key]
        included = sorted(t for t in disputed if p.opened <= t < p.closed)
        check(row["disputed_ms"] == included and row["price"] is None and row["points"] is None and
              row["reason"] == ("disputed_ticks" if included else "beyond_frontier"),
              "Wrong exclusion")
    for group in sample["groups"]:
        selected = [baseline["records"][p.key]["points"] for p in positions
                    if p.key in sample["eligible"] and p.symbol == group["symbol"]
                    and advisers[p.key] == group["adviser"]]
        check(group["eligible"] == len(selected), "Wrong denominator")
        for field in ("mae", "mfe"):
            mean = sum(row[field]["value"] for row in selected)/len(selected) if selected else None
            check(group[field] == mean, "Wrong average")


def report(inputs):
    other, src = inputs[:2]
    check((other.symbol, src.symbol) == ("EURUSD", "GBPUSD"), "Unexpected profile")
    near = max(i for i, row in enumerate(src.rows) if BOUNDARY-OVERLAP <= row[0] < BOUNDARY)
    far = max(i for i, row in enumerate(src.rows) if i and row[0] == src.rows[i-1][0]
              and row[0] < BOUNDARY-OVERLAP)
    return compare(src, other, far, near)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    for arg in ("reference", "baseline", "run"):
        cli.add_argument(arg, type=Path)
    args = cli.parse_args()
    print(json.dumps(report(load(args.reference, args.baseline, args.run)), indent=2, default=str))
