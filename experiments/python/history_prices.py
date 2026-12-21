"""HISTORY-12. First-fill comparisons in points, restricted to the synthetic lab."""
from decimal import Decimal as D
from statistics import median

from history_spreads import POINT, lesson as spreads
from position_replay import deviation


def first_prices(report, side, point):
    """Use the first actual fill, never an order VWAP or the requested price."""
    if side not in ("BUY", "SELL") or report["side"] != side:
        raise ValueError("Incompatible execution side")
    if not point.is_finite() or point <= 0:
        raise ValueError("Invalid point")
    start, first, *rest = report["events"]
    if rest and rest[0]["event"] <= first["event"]:
        return dict(movement=None, residual=None, total=None, ambiguous=True)
    field = "ask" if side == "BUY" else "bid"

    def price(event):
        return D(event[field]) if event["state"] == "ok" else None

    def points(a, b):
        value = deviation(side, a, b)
        return value / point if value is not None else None

    initial, last, fill = price(start), price(first), D(first["price"])
    return dict(movement=points(last, initial), residual=points(fill, last),
                total=points(fill, initial), ambiguous=False)


def summarize(window, reports, side, point):
    """window comes from paired(), with source, method and symbol already checked."""
    rows = {key: first_prices(reports[key], side, point) for key in window["rows"] if key in reports}
    complete = [r for r in rows.values() if r["movement"] is not None]

    def show(value):
        return None if value is None else format(value, "f")

    fields = ("movement", "residual", "total")
    medians = {k: show(median(r[k] for r in complete)) if complete else None for k in fields}
    for key, row in rows.items():
        window["rows"][key]["prices"] = {k: show(row[k]) for k in fields}
        window["rows"][key]["prices"]["ambiguous"] = row["ambiguous"]
    window["prices"] = dict(n=len(complete), **medians)


def lesson():
    model = spreads(("price", "stable", "wide", "gaps"))
    side = model["studies"]["shift"]["target"]["side"]
    for case in model["spreadCases"].values():
        for window in case["windows"]:
            summarize(window, case["quotes"], side, POINT)
    return model
