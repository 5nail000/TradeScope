"""TICKS-07. Withdraw previously checked MAE/MFE as earlier conflicts appear."""
from contextlib import closing
from decimal import Decimal
from itertools import islice

from stage_report import check
from tick_excursions import portfolio
from tick_journal_report import pages, parse_rows
from tick_late import BOUNDARY, differences, evidence, resume_late
from tick_parallel import MID, STEP
from tick_recovery import CUT, FIRST, PERIODS, connect, records, restore, seed, store
from tick_windows import TickWindow


def prepare(path, before, after):
    """The interruption itself was tested in TICKS-06. Recreate its committed checkpoint."""
    seed(path, before)
    with closing(connect(path)) as db, db:
        seq, seal = db.execute("SELECT seq,hash FROM head").fetchone()
        store(db, seq, seal, islice(records(before, 1, CUT), STEP))
    return resume_late(path, before, after)


def stages(path, before, after):
    """Read immutable windows at the checkpoint, first new sample and full reconciliation."""
    with closing(connect(path, "ro")) as db:
        db.execute("BEGIN")
        evidence(db, before, after, differences(before, after))
        states = [TickWindow(FIRST) for _ in PERIODS]
        original, overlap = {}, {}
        stream = pages(db)
        next(stream)  # header already verified by evidence()
        for seq, body in stream:
            mode, lo, hi, kind, _, payload = body.split("|", 5)
            i = int(mode)
            if seq <= MID or i not in overlap:
                check(kind == "I", "Missing resume sample")
                states[i].push(int(lo), int(hi), parse_rows(payload))
                if seq > MID:
                    check(states[i].seen == BOUNDARY+PERIODS[i], "Unexpected first read")
                    overlap[i] = states[i]
            if seq == MID:
                for j, state in enumerate(states):
                    check(state.confirmed == BOUNDARY and tuple(state.ticks(committed=True)) ==
                          tuple(r for r in before.reference if r[0] <= BOUNDARY),
                          "No independently checked baseline")
                    original[j] = TickWindow.restore(state.checkpoint())
        final, _ = restore(db, after, True)
    return [(original[i], overlap[i], final[i]) for i in range(len(PERIODS))]


def summary(positions, advisers, sample):
    """Group by strategy and symbol. No cross-symbol averaging of point distances."""
    check(set(advisers) == set(sample["records"]), "Incomplete strategy assignments")
    groups = {}
    for p in positions:
        key = (advisers[p.key], p.symbol)
        groups.setdefault(key, []).append(sample["records"][p.key])
    result = []
    for (adviser, symbol), records in sorted(groups.items()):
        selected = [r["points"] for r in records if r["points"] is not None]
        means = {metric: sum((v[metric]["value"] for v in selected), Decimal(0))/len(selected)
                 if selected else None for metric in ("mae", "mfe")}
        result.append(dict(adviser=adviser, symbol=symbol, eligible=len(selected),
                           total=len(records), **means))
    return result


def revise(positions, advisers, windows):
    """The intermediate sample can retain earlier proven values, never promote new ones."""
    check(all(p.closed <= BOUNDARY and p.opened >= FIRST for p in positions),
          "Position outside initial witness")
    check(all(len(seq) == 3 and seq[0].confirmed == BOUNDARY for seq in windows.values()),
          "Missing initial confirmation")
    stages_out = []
    prior = None
    for index in range(3):
        streams = {symbol: (seq[index], True) for symbol, seq in windows.items()}
        sample = portfolio(positions, streams)
        current = set(sample["eligible"])
        if prior is not None:
            check(current <= prior, "Unproven reinstatement")
            for key in current:
                check(sample["records"][key] == stages_out[0]["records"][key],
                      "Unexpected revision of a retained position")
        sample["withdrawn"] = sorted(prior-current) if prior is not None else []
        sample["groups"] = summary(positions, advisers, sample)
        stages_out.append(sample)
        prior = current
    return stages_out
