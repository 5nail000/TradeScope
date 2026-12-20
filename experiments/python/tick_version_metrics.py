"""TICKS-10. Compute eligibility from the entire witnessed history of each instrument."""
from collections import Counter
from decimal import DecimalException
import sqlite3

from stage_report import check
from tick_excursions import portfolio
from tick_revision import summary
from tick_versions import read_view


def evaluate_versions(positions, advisers, journals, *, reader=read_view):
    """Read each symbol once. A missing planned body leaves no proven time frontier."""
    streams, coverage = {}, {}
    for symbol in sorted({p.symbol for p in positions}):
        if symbol not in journals:
            coverage[symbol] = dict(status="unavailable", confirmed=None)
            continue
        path, mark, latest = journals[symbol]
        try:
            check(latest.symbol == symbol, "Wrong instrument")
            state, verdict = reader(path, mark, latest)
            checked = verdict["status"] in ("verified", "conflict")
            check(verdict["confirmed"] == (state.confirmed if checked else None),
                  "Inconsistent coverage")
        except (sqlite3.Error, ValueError, DecimalException, OSError) as exc:
            coverage[symbol] = dict(status="blocked", confirmed=None, error=type(exc).__name__)
            continue
        streams[symbol] = state, checked
        coverage[symbol] = verdict

    sample = portfolio(positions, streams)
    for row in sample["records"].values():
        status = coverage[row["symbol"]]["status"]
        if status == "missing_plan":
            check(row["price"] is None and row["points"] is None, "Published without a plan")
            # Keep directly observed disputes visible. Other positions on this symbol
            # have no proven coverage even if the currently available snapshots agree.
            if row["reason"] in ("pending_reference", "beyond_frontier"):
                row["reason"] = "missing_plan"
        elif status == "blocked":
            row["reason"] = "blocked_journal"
    sample["excluded"] = dict(Counter(row["reason"] or "no_point"
                                      for row in sample["records"].values() if row["points"] is None))
    sample["coverage"] = coverage
    sample["groups"] = summary(positions, advisers, sample)
    check(sum(sample["excluded"].values()) + len(sample["eligible"]) == len(positions),
          "Wrong sample size")
    return sample
