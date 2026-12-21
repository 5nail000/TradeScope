"""Read-only preflight of a local Tickmill USD export before storage conversion."""
import argparse
from collections import defaultdict
from contextlib import closing
from decimal import Decimal, localcontext
import json
import sqlite3

from protocol_lab import VOLUME, distinct, uint
from tickmill_dashboard import PARTS, PRIVATE, PROFILE, imported_snapshot, require, stamp, store

CENT = Decimal("0.01")


def number(raw):
    require(type(raw) in (str, int, Decimal), "Invalid source type")
    value = Decimal(raw)
    # Bound exact sums for this diagnostic. These are not server column limits.
    require(value.is_finite() and value.adjusted() <= 20 and value.as_tuple().exponent >= -40,
            "Outside precision audit range")
    return value


def volume(raw, *, remaining=False):
    value = number(raw)
    require(value >= 0 if remaining else value > 0, "Invalid volume")
    return bool(VOLUME.fullmatch(format(value, "f")))


def audit(raw, *, orders=True):
    data = json.loads(raw, parse_float=Decimal, object_pairs_hook=distinct)
    model = imported_snapshot(json.loads(raw), orders=orders)
    # The exact parser must yield the same dashboard, even if the original
    # components need more digits than the dashboard's USD-cent projection.
    with localcontext() as ctx:
        ctx.prec = 80
        require(imported_snapshot(data, orders=orders) == model, "Numeric parser changes projection")
        report = inspect(data, model)
    return report, model


def inspect(data, model):
    money = defaultdict(int)
    volumes = dict(fills=0, open=0, initial=0, remaining=0)
    daily = defaultdict(Decimal)
    identifiers = 0

    def keys(row, names):
        nonlocal identifiers
        for name in names:
            uint(row[name])
            identifiers += 1

    def amounts(row, fields):
        result = Decimal(0)
        for field in fields:
            value = number(row[field])
            money[field] += int(value != value.quantize(CENT))
            result += value
        return result

    # Duplicate tickets have already been checked for conflicting rows.
    for row in {r["ticket"]: r for r in data["deals"]}.values():
        keys(row, ("ticket", "order", "position_id", "magic"))
        value = amounts(row, PARTS)
        kind = "external" if row["type"] == 2 else "booked"
        daily[stamp(row["time_msc"])[:10], kind] += value
        if kind == "booked":
            volumes["fills"] += int(not volume(row["volume"]))
    floating = Decimal(0)
    for row in data["positions"]:
        keys(row, ("identifier",))
        floating += amounts(row, ("profit", "swap"))
        volumes["open"] += int(not volume(row["volume"]))
    for row in {r["ticket"]: r for r in data.get("order_rows", [])}.values():
        keys(row, ("ticket", "position_id", "position_by_id", "magic"))
        volumes["initial"] += int(not volume(row["volume_initial"]))
        volumes["remaining"] += int(not volume(row["volume_current"], remaining=True))
    amounts(data, ("balance", "equity", "credit"))
    mismatches = sum(value.quantize(CENT)*100 != model["importedDays"][day][kind]
                     for (day, kind), value in daily.items())
    balance = sum(daily.values(), Decimal(0))
    require(not mismatches and balance.quantize(CENT)*100 == model["balance"] and
            (balance+floating).quantize(CENT)*100 == model["equity"], "Rounded totals diverge")
    return dict(days=len(model["importedDays"]), fills=len(model["rows"]), identifiers=identifiers,
                offCentGrid=dict(money), outsideVolumeFormat=volumes, dailyDifferences=mismatches,
                requiresReview=bool(any(money.values()) or any(volumes.values())))


def check(*, orders=True):
    path = PRIVATE/("history-v2.json" if orders else "history.json")
    report, model = audit(path.read_bytes(), orders=orders)
    uri = path.with_suffix(".sqlite").as_uri()+"?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        latest = store.latest(db, PROFILE if orders else "tickmill-demo-history-v1")
        require(latest and store.read(db, latest[0]) == model, "Not the published snapshot")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v1", action="store_true", help="Audit the independent v1 history")
    parser.add_argument("--require-exact", action="store_true", help="Exit 2 if conversion requires review")
    args = parser.parse_args()
    try:
        report = check(orders=not args.v1)
    except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError, OSError, sqlite3.Error):
        raise SystemExit("Precision audit failed. Check the source and publication.") from None
    print(json.dumps(report))
    if args.require_exact and report["requiresReview"]:
        raise SystemExit(2)
