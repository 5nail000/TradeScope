"""Synthetic two-instrument rollback controls using only disposable SQLite files."""
from dataclasses import replace
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from stage_report import check
from tick_anchors import advance_anchor, evaluate_anchored, initial_anchor
from tick_excursions import Position
from tick_late import BOUNDARY
from tick_recovery import FIRST, LAST, OVERLAP, Source
from tick_version_metrics import evaluate_versions
from tick_version_metrics_report import fixture
from tick_versions import observe
from tick_witness import resume_checked

EDGE = BOUNDARY - OVERLAP


def source(flags="6"):
    rows = tuple((ms, "100", "101", "0", f, "0", "0")
                 for ms, f in ((FIRST, "6"), (EDGE, flags), (LAST, "6")))
    return Source(0, "S", "A"*64, rows, rows)


def start(folder, label, src):
    journal = (*fixture(folder, label, src), src)
    resume_checked(*journal)
    observe(*journal)
    return journal


def branch(folder, label, flags):
    journal = start(folder, label, source())
    for flag in flags:
        observe(*journal[:2], source(flag))
    return journal


def save(journal):
    return tuple(p.read_bytes() for p in journal[:2])


def report():
    positions = [Position(k, symbol, "SELL", Decimal(100), Decimal(1), FIRST, end, 0, 0)
                 for k, symbol, end in (("before", "S", EDGE), ("hit", "S", EDGE+1),
                                        ("peer", "T", EDGE+1))]
    advisers = {p.key: "one" for p in positions}
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        local = start(folder, "local", source())
        peer = start(folder, "peer", replace(source(), symbol="T", role=1))
        peer_anchor = initial_anchor(peer)
        old = initial_anchor(local)
        original = save(local)
        cases = {}

        def record(label, journal, proof, status, expected, *, legacy=False):
            journals = {"S": journal, "T": peer}
            anchors = {"T": peer_anchor}
            if proof is not None:
                anchors["S"] = proof
            saved = save(journal), save(peer)
            if legacy:
                result = evaluate_versions(positions, advisers, journals)
            else:
                result = evaluate_anchored(positions, advisers, journals, anchors)
            coverage = result["coverage"]["S"]
            reason = coverage.get("error", coverage["status"])
            check(reason == status and result["eligible"] == expected, label)
            check(result["coverage"]["T"]["status"] == "verified"
                  and result["groups"][1]["eligible"] == 1, "Peer was affected")
            check(saved == (save(journal), save(peer)), "Read changed a journal")
            cases[label] = dict(state=reason, eligible=expected)

        all_keys = ["before", "hit", "peer"]
        record("initial", local, old, "verified", all_keys)
        observe(*local[:2], source("4"))
        observe(*local)
        current = advance_anchor(local, old)
        record("unacknowledged", local, old, "UnconfirmedTail", ["peer"])
        record("confirmed", local, current, "conflict", ["before", "peer"])
        record("missing", local, None, "MissingAnchor", ["peer"])
        record("wrong_stream", local, peer_anchor, "InvalidAnchor", ["peer"])
        other = branch(folder, "fork", ["2", "6"])
        record("equal_length", other, current, "DifferentBranch", ["peer"])
        observe(*other[:2], source("4"))
        observe(*other)
        record("longer_fork", other, current, "DifferentBranch", ["peer"])
        for path, data in zip(local[:2], original):
            path.write_bytes(data)
        record("pair_only", local, None, "verified", all_keys, legacy=True)
        record("pair_rollback", local, current, "JournalBehind", ["peer"])
        record("all_rollback", local, old, "verified", all_keys)
        return cases


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
