"""HISTORY-07. Link archived MT5 orders to their fills in one isolated demo snapshot."""
from collections import defaultdict
from decimal import Decimal

from position_replay import Deal, Order, execution
from protocol_lab import uint

PROFILE = "tickmill-demo-history-v2"
ORDER_FIELDS = ("ticket symbol type state reason magic position_id position_by_id "
                "time_setup_msc time_done_msc volume_initial volume_current").split()
STATUS = {2: "cancelled", 4: "filled", 5: "rejected", 6: "expired"}
SIDE = {0: "BUY", 1: "SELL"}


def identifier(value):
    uint(value)
    return value


def lots(raw):
    value = Decimal(str(raw))
    if not value.is_finite() or value < 0:
        raise ValueError("Invalid lots")
    # Normalize insignificant double representation noise without assuming a lot step.
    rounded = value.quantize(Decimal("0.00000001"))
    if abs(value-rounded) > Decimal("0.000000000001"):
        raise ValueError("Unsupported lot precision")
    return rounded


def inspect_order(row, fills):
    """Report only observations. The source does not prove continuous coverage."""
    ticket = identifier(row["ticket"])
    kind, state, reason = row["type"], row["state"], row["reason"]
    status = STATUS.get(state, "other")
    setup, done = row["time_setup_msc"], row["time_done_msc"]
    out = dict(status=status, quality="conflict", fills=len(fills),
               first_ms=None, full_ms=None, span_ms=None, done_ms=None)
    if any(type(x) is not int for x in (kind, state, reason, setup, done)):
        return out
    if kind not in SIDE or reason not in (0, 1, 2, 3):
        if kind in range(2, 8):
            out["quality"] = "pending"
        elif kind == 8:
            out["quality"] = "close_by"
        elif kind in SIDE and reason in (4, 5, 6):
            out["quality"] = "protective"
        else:
            out["quality"] = "unsupported"
        return out
    if status not in ("cancelled", "filled"):
        return dict(out, quality="other_state")
    if not (0 < setup <= done):
        return out
    try:
        if (identifier(row["position_by_id"]) != "0" or not row["symbol"]
                or (fills and row["position_id"] == "0")
                or any(d["symbol"] != row["symbol"] for d in fills)):
            return out
        volume, remaining = lots(row["volume_initial"]), lots(row["volume_current"])
        if status == "filled" and remaining:
            return out
        order = Order("snapshot", ticket, identifier(row["position_id"]), SIDE[kind],
                      volume, setup, done, status, cancelled_volume=remaining)
        parts = [Deal("snapshot", d["ticket"], d["order"], d["position_id"], SIDE[d["type"]],
                      {0:"in", 1:"out"}.get(d["entry"], "other"), d["time_msc"],
                      lots(d["volume"]), Decimal(str(d["price"])), int(d["magic"]), str(d["reason"]))
                 for d in fills]
        result = execution(order, parts)
    except (ValueError, ArithmeticError):
        return out
    out["done_ms"] = result["done_ms"]
    if result["unaccounted"]:
        return dict(out, quality="missing_volume")
    out.update(quality="observed", first_ms=result["first_ms"], span_ms=result["span_ms"],
               full_ms=result["full_ms"] if status == "filled" else None)
    return out


def timing_snapshot(data, deals):
    """Use deals already deduplicated and validated by the financial importer."""
    by_order = defaultdict(list)
    for d in deals:
        if d["type"] in SIDE:
            by_order[d["order"]].append(d)
    source = data.get("order_rows")
    if not isinstance(source, list):
        raise ValueError("Expected order rows")
    unique = {}
    for row in source:
        if not isinstance(row, dict) or not set(ORDER_FIELDS).issubset(row):
            raise ValueError("Incomplete order row")
        key = identifier(row["ticket"])
        for field in ("position_id", "position_by_id", "magic"):
            identifier(row[field])
        if key == "0" or unique.setdefault(key, row) != row:
            raise ValueError("Conflicting order ticket")
    if len(unique) != data["orders"] or not by_order.keys() <= unique.keys():
        raise ValueError("Missing linked orders or order count mismatch")
    timing = {}
    for key in sorted(unique, key=int):
        fills = by_order.get(key, ())
        row = timing[key] = inspect_order(unique[key], fills)
        verify_intervals(unique[key], fills, row)
    return timing


def verify_intervals(order, fills, result):
    """Check measured endpoints directly against the source milliseconds."""
    observed = result["quality"] == "observed"
    first = full = span = done = None
    if observed or result["quality"] == "missing_volume":
        setup = order["time_setup_msc"]
        done = order["time_done_msc"] - setup
        if observed and fills:
            times = [d["time_msc"] for d in fills]
            first = min(times) - setup
            if order["state"] == 4:
                full = max(times) - setup
            if len(times) > 1:
                span = max(times) - min(times)
    actual = tuple(result[field] for field in ("first_ms", "full_ms", "span_ms", "done_ms"))
    if result["fills"] != len(fills) or actual != (first, full, span, done):
        raise ValueError("Order interval mismatch")


def coverage(model):
    """Whole export only. An order reference in v1 is not an order record."""
    counts = defaultdict(int)
    for row in model["rows"]:
        counts[row[2]] += 1
    unlinked = counts.pop("0", 0)
    total = model["orders"]
    gap = total - len(counts) if type(total) is int and total >= len(counts) else None
    summary = dict(orders=total, linked=len(counts), unlinkedFills=unlinked,
                   multiple=sum(n > 1 for n in counts.values()), difference=gap, measured=None)
    if "timing" not in model:
        return summary
    timing = model["timing"]
    if (unlinked or len(timing) != total or not counts.keys() <= timing.keys()
            or any(r["fills"] != counts.get(k, 0) for k, r in timing.items())):
        raise ValueError("Order coverage mismatch")
    fields = ("first_ms", "full_ms", "span_ms", "done_ms")
    summary["measured"] = {k: sum(row[k] is not None for row in timing.values()) for k in fields}
    summary["undated"] = sum(row["setup"] is None for row in timing.values())
    # Partial cancellations have fills. Do not put them in the count gap.
    statuses = {status: 0 for status in (*STATUS.values(), "other")}
    for row in timing.values():
        if not row["fills"]:
            statuses[row["status"]] += 1
    summary["withoutFills"] = statuses
    return summary
