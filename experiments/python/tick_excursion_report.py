"""TICKS-04. Compare position metrics before and after the late TICKS-03 observations."""
import argparse
from contextlib import closing
from decimal import Decimal as D
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from repair_report import report as verify_warm
from stage_report import check, references
from tick_excursions import Position, evaluate, portfolio
from tick_recovery import CUT, FIRST, OVERLAP, PERIODS, connect, restore, resume, seed, sources
from tick_windows import TickWindow, fixture, points

POINT = D("0.00001")


def values(record, key="points"):
    pair = record[key]
    return None if pair is None else [format(pair[k]["value"], "f") for k in ("mae", "mfe")]


def check_reference(p, ticks, record):
    """Cross-check at source precision, then separately at the TICKS-02 display precision."""
    buy = p.side == "BUY"
    prices = [D(t[1 if buy else 2]) for t in ticks]
    distance = ((p.entry-min(prices), max(prices)-p.entry) if buy
                else (max(prices)-p.entry, p.entry-min(prices)))
    price = tuple(max(D(0), v) for v in distance)
    scaled = tuple(v/p.point for v in price)
    check(tuple(map(D, values(record, "price"))) == price
          and tuple(map(D, values(record))) == scaled, "Exact extrema differ")
    check(tuple(round(float(v), 6) for v in scaled) == points(ticks, buy, p.entry, p.point),
          "TICKS-02 display differs")


def synthetic():
    # Two distinct disclosures. The first changes MAE, the second only multiplicity.
    p = Position("test", "S", "SELL", D(100), D("0.01"), 0, 10001)
    def quotes(extra):
        return [(*row, "0", "6", "0", "0") for row in fixture(extra)]
    result = {}
    for case, early, final in (("extreme", quotes(False)[:3]+quotes(False)[4:], quotes(False)),
                               ("copy", quotes(False), quotes(True))):
        state = TickWindow(0)
        state.push(0, 10001, early)
        original = evaluate(p, "S", state, checked=False)
        state.push(0, 10001, final)
        disputed = evaluate(p, "S", state, checked=True)
        reference = TickWindow(0)
        reference.push(0, 10001, final)
        control = evaluate(p, "S", reference, checked=True)
        check(disputed["quality"] == "conflict" and disputed["points"] is None
              and disputed["price"] is None and original["points"] is None,
              "Conflicting trajectory leaked")
        result[case] = dict(first=values(original, "observed_points"),
                            full=values(disputed), reference=values(control),
                            sizes=sorted(map(len, state.conflicts[7250])))
    return result


def recover(src, omit):
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"ticks.sqlite"
        seed(path, src, omit)
        with closing(connect(path, "ro")) as db:
            prior, _ = restore(db, src, False)
        resume(path, src)
        with closing(connect(path, "ro")) as db:
            current, detected = restore(db, src, True)
        for state in current:
            if omit is None:
                check(not state.conflicts and tuple(state.ticks(committed=True)) == src.reference,
                      "Invalid control")
            else:
                check(set(state.conflicts) == {src.rows[omit][0]}, "Unexpected disagreement")
        return prior, current, detected


def positions(inputs, omissions):
    result = []
    for src in inputs:
        def add(name, side, start, stop):
            opening = next(t for t in src.rows if start <= t[0] < stop)
            entry = D(opening[2 if side == "BUY" else 1])
            # Synthetic events before all quotes at either equal timestamp.
            result.append(Position(f"{src.role}-{name}", src.symbol, side, entry, POINT,
                                   start, stop, 0, 0))
        if src.role in omissions:
            add("before", "BUY", FIRST, src.rows[omissions[src.role]][0])
        add("buy", "BUY", FIRST, CUT+1)
        add("sell", "SELL", FIRST+30000, CUT+1)
    return result


def compare(inputs):
    check([src.symbol for src in inputs] == ["EURUSD", "GBPUSD", "USDCHF"], "Unexpected sources")
    omissions = {
        0:max(i for i, t in enumerate(inputs[0].rows) if CUT-OVERLAP <= t[0] <= CUT),
        1:next(i for i, t in enumerate(inputs[1].rows)
               if i and t[0] == inputs[1].rows[i-1][0] and t[0] < CUT-OVERLAP),
    }
    cases = positions(inputs, omissions)
    control = {src.symbol:recover(src, None)[1] for src in inputs}
    report = {}
    for src in inputs[:2]:
        idx = omissions[src.role]
        stamp = src.rows[idx][0]
        prior, current, detected = recover(src, idx)
        target = {p.key for p in cases if p.symbol == src.symbol and p.opened <= stamp < p.closed}
        check(len(target) == 2, "Fixture must affect BUY and SELL")
        variants = []
        for mode in range(len(PERIODS)):
            streams = {sym:(states[mode], True) for sym, states in control.items()}
            base = portfolio(cases, streams)
            check(len(base["eligible"]) == len(cases), "Incomplete control sample")
            original = portfolio(cases, {**streams, src.symbol:(prior[mode], False)})
            revised = portfolio(cases, {**streams, src.symbol:(current[mode], True)})
            check(set(base["eligible"])-set(revised["eligible"]) == target
                  and revised["excluded"] == {"disputed_ticks":2}, "Incorrect sample exclusions")
            changed = {}
            for p in cases:
                before = base["records"][p.key]
                after = revised["records"][p.key]
                origin = next(s for s in inputs if s.symbol == p.symbol)
                selected = [t for t in origin.reference if p.opened <= t[0] < p.closed]
                check_reference(p, selected, before)
                if p.key not in target:
                    check(before == after, "Unrelated position changed")
                    continue
                raw = original["records"][p.key]
                check(raw["points"] is None and after["price"] is None and after["points"] is None
                      and after["disputed_ms"] == [stamp], "False full result")
                check(raw["observed_ticks"]+1 == before["observed_ticks"], "Wrong tick count")
                changed[p.side] = dict(initial_observed=values(raw, "observed_points"),
                                       reference=values(before), full_after=values(after),
                                       count_before=raw["observed_ticks"], count_reference=len(selected))
            variants.append(dict(eligible=len(revised["eligible"]), total=len(cases), changed=changed))
            check(detected[mode][0] == ("I" if src.role == 0 else "R"), "Wrong detection stage")
        check(variants[0] == variants[1], "Different metrics at the two cadences")
        report[src.symbol] = dict(offset_ms=stamp-FIRST, **variants[0])
    return report


def report(ref, baseline, run):
    verify_warm(ref, baseline, run)
    inputs = [s for s in sources(run, ref) if s.role in (0, 1, 3)]
    return dict(archive=compare(inputs), synthetic=synthetic())


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    for arg in ("reference", "baseline", "run"):
        cli.add_argument(arg, type=Path)
    args = cli.parse_args()
    print(json.dumps(report(references(args.reference), args.baseline, args.run), indent=2))
