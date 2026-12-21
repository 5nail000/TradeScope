"""Private Tickmill investor history -> self-contained local TradeScope report.
Only the observed demo profile is supported. Never infer completeness from two reads.
"""
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import time

import tickmill_store as store
from statement_lab import Entry, settle
from order_timing import PROFILE, coverage, identifier as key, timing_snapshot

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT/"private"/"tickmill"
SRC = ROOT/"prototype"/"src"
PARTS = ("profit", "commission", "swap", "fee")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def cents(value):
    scaled = Decimal(str(value))*100
    require(scaled.is_finite() and abs(scaled-round(scaled)) < Decimal("0.000001"), "Not USD cents")
    return int(round(scaled))


def stamp(ms):
    require(type(ms) is int and ms > 0, "Invalid source time")
    # Render the MT5 time_msc scale without applying the Windows time zone.
    return datetime.fromtimestamp(ms//1000, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")+f".{ms%1000:03d}"


def project(data):
    require(data["profile"] in ("tickmill-demo-history-v1", PROFILE) and
            (data["server"], data["currency"]) == ("Tickmill-Demo", "USD"), "Wrong snapshot profile")
    unique = {}
    for d in data["deals"]:
        ticket = key(d["ticket"])
        require(ticket != "0", "Invalid ticket")
        require(unique.setdefault(ticket, d) == d, "Conflicting ticket")
    deals = sorted(unique.values(), key=lambda d: (d["time_msc"], int(d["ticket"])))
    require(deals, "Empty history")
    entries, funds, owners, volumes = [], [], {}, defaultdict(Decimal)
    for d in deals:
        parts = [cents(d[k]) for k in PARTS]
        require(d["type"] in (0, 1, 2), "Unclassified deal type")
        cash = d["type"] == 2
        entries.append(Entry(d["ticket"], 0, d["time_msc"], "external" if cash else "trade", *parts))
        if cash:
            funds.append([stamp(d["time_msc"]), sum(parts)])
            continue
        pid = key(d["position_id"])
        require(pid != "0" and d["entry"] in (0, 1, 3) and d["symbol"], "Unsupported lifecycle")
        if d["entry"] == 0:
            require(pid not in owners and d["reason"] in (0, 1, 2, 3), "Ambiguous opening")
            owners[pid] = d
    require(owners, "No trade history")
    ledger = settle(entries, 0, deals[-1]["time_msc"]+1)
    require(ledger["quality"] == "verified_components", "Unresolved cash flows")
    amounts = {ticket: net for ticket, _, net in ledger["rows"]}

    def owner(pid):
        opening = owners[pid]
        magic = key(opening["magic"])
        return magic if opening["reason"] == 3 else "manual"

    rows = []
    for d in deals:
        if d["type"] == 2:
            continue
        pid = d["position_id"]
        o = owners.get(pid)
        require(o and o["symbol"] == d["symbol"] and o["time_msc"] <= d["time_msc"]
                and (d["type"] == o["type"]) == (d["entry"] == 0), "Unmatched execution")
        volume = Decimal(str(d["volume"]))
        require(volume.is_finite() and volume > 0, "Invalid volume")
        volumes[pid] += volume if d["entry"] == 0 else -volume
        require(volumes[pid] >= 0, "Overclosed position")
        rows.append([stamp(d["time_msc"]), d["ticket"], key(d["order"]), pid, owner(pid), d["symbol"],
                     d["type"], d["entry"], d["reason"], key(d["magic"]), str(volume), str(d["price"]),
                     *(cents(d[k]) for k in PARTS), amounts[d["ticket"]]])
    positions, seen = [], set()
    for p in data["positions"]:
        pid = key(p["identifier"])
        o = owners.get(pid)
        require(pid not in seen and o and (p["symbol"], p["type"]) == (o["symbol"], o["type"])
                and volumes[pid] == Decimal(str(p["volume"])) > 0, "Position inventory mismatch")
        seen.add(pid)
        positions.append([pid, owner(pid), p["symbol"], p["type"], str(p["volume"]),
                          str(p["price_open"]), str(p["price_current"]), cents(p["profit"]), cents(p["swap"])])
    require(seen == {pid for pid, lots in volumes.items() if lots}, "Missing open positions")
    balance, equity = cents(data["balance"]), cents(data["equity"])
    require(sum(v for _, v in funds)+ledger["booked_cents"] == balance, "Balance mismatch")
    require(cents(data["credit"]) == 0 and balance + sum(p[7]+p[8] for p in positions) == equity,
            "Equity mismatch or unsupported credit")
    snapshot = dict(captured=data["captured"], build=data["build"], balance=balance, equity=equity,
                orders=data["orders"], funds=funds, rows=rows, positions=positions)
    if data["profile"] == PROFILE:
        snapshot["timing"] = timing_snapshot(data, deals)
        for order in data["order_rows"]:
            row = snapshot["timing"][order["ticket"]]
            # Keep dated exclusions and orders without fills in the registration cohort.
            setup = order["time_setup_msc"]
            row["setup"] = stamp(setup) if type(setup) is int and 0 < setup < 253402300800000 else None
            row["symbol"] = order["symbol"] if isinstance(order["symbol"], str) else ""
            row["side"] = {0: "BUY", 1: "SELL"}.get(order["type"])
            row["origin"] = order["reason"] if type(order["reason"]) is int else None
            row["volume"] = str(order["volume_initial"])
    return snapshot


def imported_snapshot(data, *, orders=False):
    """Project one saved export. Keep the collector's UTC clock separate from deal dates."""
    expected = PROFILE if orders else "tickmill-demo-history-v1"
    require(data.get("profile") == expected and not data.get("synthetic"), "Unexpected saved history profile")
    captured = datetime.fromisoformat(data["captured"])
    require(captured.tzinfo == timezone.utc, "Expected UTC capture time")
    model = project(data)
    # Cross-check the projected rows against source components, by MT5 day.
    # Repeated identical tickets have already been validated by project().
    def empty_day():
        return dict(count=0, booked=0, external=0)

    days = defaultdict(empty_day)
    for d in {d["ticket"]: d for d in data["deals"]}.values():
        day = days[stamp(d["time_msc"])[:10]]
        value = sum(cents(d[key]) for key in PARTS)
        if d["type"] == 2:
            day["external"] += value
        else:
            day["count"] += 1
            day["booked"] += value
    projected = defaultdict(empty_day)
    for row in model["rows"]:
        day = projected[row[0][:10]]
        day["count"] += 1
        day["booked"] += row[-1]
    for ts, amount in model["funds"]:
        projected[ts[:10]]["external"] += amount
    require(projected == days and sum(d["booked"]+d["external"] for d in days.values()) == model["balance"],
            "Daily posting mismatch")
    model["importedDays"] = dict(sorted(days.items()))
    if "source_ref" in data:
        ref = data["source_ref"]
        require(isinstance(ref, str) and re.fullmatch("[0-9a-f]{64}", ref), "Invalid source reference")
        model["sourceRef"] = ref
        unique = {d["ticket"]: d for d in data["deals"] if d["type"] == 2}
        model["fundTickets"] = sorted(unique, key=lambda k: (unique[k]["time_msc"], int(k)))
    return model


def render(snapshot, changes=None):
    """Compose the local HTML without accessing the terminal or filesystem outputs."""
    def read(path):
        return (SRC/path).read_text(encoding="utf-8").strip()
    def serialize(data):
        return json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    source = snapshot.get("sourceRef")
    snapshot = {k:v for k,v in snapshot.items() if k not in ("sourceRef", "fundTickets")}
    view = dict(snapshot, changes=changes) if changes else snapshot
    if "importedDays" in snapshot:
        view = dict(view, orderCoverage=coverage(snapshot))
    payload = serialize(view)
    # Adding archive evidence alone must not orphan the synthetic day's saved groups.
    settings = payload
    if source:
        # Browser preferences are scoped to one verified capture stream and format.
        settings = serialize(["tickmill-preferences-v1", source, "v2" if "timing" in snapshot else "v1"])
    elif "importedDays" in snapshot:
        # Retain the previously saved owner names and groups of this exact export.
        settings = serialize({k:v for k,v in snapshot.items() if k != "importedDays"})
    if snapshot.get("synthetic") and snapshot.get("labPage") and "archiveDay" in snapshot:
        settings = serialize({k: v for k, v in snapshot.items() if k != "archiveDay"})
    digest = sha256(settings.encode()).hexdigest()
    script = ";\n".join([read("components/icons.js"), read("charts/curve.js"),
                         read("analytics/history-tools.js"), "const historyData="+payload,
                         f'const settingsKey="tradescope.history.{"source" if source else "v1"}.{digest}"',
                         read("analytics/intervals.js"), read("analytics/history-orders.js"),
                         read("components/history-groups.js"), read("pages/history-orders.js"),
                         read("pages/history-response.js") if snapshot.get("synthetic") and snapshot.get("responseLab") else "",
                       read("pages/history-stops.js") if snapshot.get("synthetic") and snapshot.get("stops") else "",
                         read("pages/history-shift.js") if snapshot.get("synthetic") and snapshot.get("studies") else "",
                         read("pages/history-quotes.js") if snapshot.get("synthetic") and
                         (snapshot.get("quotes") or snapshot.get("spreadCases") or snapshot.get("fillQuotes")) else "",
                         read("pages/history-spreads.js") if snapshot.get("synthetic") and snapshot.get("spreadCases") else "",
                         read("pages/history-prices.js") if snapshot.get("synthetic") and
                         "price" in snapshot.get("spreadCases", {}) else "",
                         read("analytics/history-excursions.js") if snapshot.get("importedDays") or
                         (snapshot.get("synthetic") and snapshot.get("excursions")) else "",
                         read("pages/history-excursions.js") if snapshot.get("synthetic") and
                         (snapshot.get("excursions") or snapshot.get("openExcursions")) else "",
                         read("pages/history-money.js") if snapshot.get("synthetic") and
                         snapshot.get("moneyPaths") else "",
                         read("pages/history-drawdown.js") if snapshot.get("synthetic") and
                         snapshot.get("drawdownLab") else "",
                         read("analytics/history-assignments.js") if snapshot.get("synthetic") and
                       snapshot.get("assignment") and snapshot.get("previewDay") else "",
                       read("pages/history-assignments.js") if snapshot.get("synthetic") and
                       snapshot.get("assignment") and snapshot.get("previewDay") else "",
                       read("pages/history-quality.js") if snapshot.get("synthetic") and
                         "openExcursions" in snapshot and "floatingSnapshots" in snapshot else "",
                         read("analytics/history-report.js") if snapshot.get("synthetic") and snapshot.get("previewDay") else "",
                         read("pages/history-report.js") if snapshot.get("synthetic") and snapshot.get("previewDay") else "",
                         read("pages/history-lookup.js") if "importedDays" in snapshot else "",
                         read("pages/history.js")])
    require("</script" not in script.lower(), "Unexpected markup")
    html = f"""<!doctype html><html lang="ru" data-theme="dark"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'none'; base-uri 'none'; form-action 'none'">
<title>TradeScope · Tickmill Demo</title><style>{read("styles/base.css")}
{read("styles/history.css")}</style></head>
<body><div id="app"></div><dialog id="detail"></dialog><script>'use strict';(()=>{{
{script}
}})();</script></body></html>"""
    return html


def build(orders=False, *, restore=False):
    path = PRIVATE/("history-v2.json" if orders else "history.json")
    profile = PROFILE if orders else "tickmill-demo-history-v1"
    database = path.with_suffix(".sqlite")
    target = PRIVATE/("TradeScope-Tickmill-v2.html" if orders else "TradeScope-Tickmill.html")
    if restore:
        require(database.is_file(), "Missing local database")
    else:
        model = imported_snapshot(json.loads(path.read_text(encoding="utf-8-sig")), orders=orders)
    with closing(store.connect(database)) as db:
        if restore:
            current = store.newest(db, profile)
            require(current, "No saved snapshot")
            snapshot = store.read(db, current[0])
        else:
            snapshot = store.publish(db, profile, model)
        visible, changes = archive_view(db, snapshot)
        html = render(visible, changes)
        snapshot_id = store.identity(snapshot)
        # A second writer might have imported a newer version during rendering.
        with db:
            db.execute("BEGIN IMMEDIATE")
            require(store.newest(db, profile)[0] == snapshot_id, "Snapshot superseded")
            temp = target.with_suffix(".tmp")
            temp.write_text(html, encoding="utf-8")
            temp.replace(target)
    if changes and changes["pending"]:
        print("Review required. Showing previous snapshot.", flush=True)
    print("Private local dashboard built.", len(visible["rows"]), "trading deals.", flush=True)
    return snapshot_id, html, bool(changes and changes["pending"])


def check(orders=False):
    """Read-only comparison with the export, including every page and the final HTML."""
    path = PRIVATE/("history-v2.json" if orders else "history.json")
    target = PRIVATE/("TradeScope-Tickmill-v2.html" if orders else "TradeScope-Tickmill.html")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    model = imported_snapshot(data, orders=orders)
    uri = path.with_suffix(".sqlite").as_uri()+"?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        latest = store.newest(db, data["profile"])
        require(latest and latest[0] == store.identity(model), "Export differs from database")
        require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "Database integrity error")
        saved = store.read(db, latest[0])
        require(saved == model, "Read-back mismatch")
        trades, funds, pages = [], [], 0
        for day in model["importedDays"]:
            cursor = 0
            while batch := store.operations(db, latest[0], day, after=cursor):
                pages += 1
                for seq, kind, row in batch:
                    require(seq > cursor and row[0][:10] == day, "Invalid operation page")
                    cursor = seq
                    (trades if kind == "trade" else funds).append(row)
        require(trades == model["rows"] and funds == model["funds"], "Operation mismatch")
        visible, changes = archive_view(db, saved)
        require(target.read_text(encoding="utf-8") == render(visible, changes), "Dashboard differs from database")
        if changes and changes["pending"]:
            print("Review required. Candidate is not published.")
        print("Verified", len(model["importedDays"]), "days,", len(trades), "fills,", pages, "pages.")


def check_coverage(orders=False):
    """Read one export without building HTML, opening SQLite or starting MT5."""
    path = PRIVATE/("history-v2.json" if orders else "history.json")
    if not path.is_file():
        raise SystemExit("Missing local export: "+path.name)
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    snapshot = imported_snapshot(data, orders=orders)
    print(json.dumps(dict(profile=data["profile"], fills=len(snapshot["rows"]), **coverage(snapshot))))


def recent_updates(limit):
    """Audit archived v2 transitions, including intermediate fills and held revisions."""
    require(type(limit) is int and limit > 0, "Expected a positive update count")
    uri = (PRIVATE/"history-v2.sqlite").as_uri()+"?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        return archive_updates(db, limit)


def archive_view(db, snapshot):
    visible, changes = store.display(db, snapshot)
    if changes and not changes["pending"] and "timing" in visible:
        updates = archive_updates(db, 3, snapshot)
        if len(updates) > 1:
            changes["recent"] = updates
            changes["sinceFirst"] = since_first(db, visible)
    return visible, changes


def since_first(db, current):
    """Two verified endpoints, independent of the number of intervening revaluations."""
    key, profile = db.execute("SELECT id,profile FROM snapshots ORDER BY captured LIMIT 1").fetchone()
    require(profile == PROFILE, "Wrong initial snapshot profile")
    initial = store.read(db, key)
    delta = store.compare(initial, current)
    require(not delta["pending"], "Initial publication no longer matches accepted history")
    before = {row[1] for row in initial["rows"]}
    # Preserve MT5 order (time, numeric ticket) even for late arrivals. The full
    # current rows are already in the report, so send just the new identifiers.
    added = [row for row in current["rows"] if row[1] not in before]
    account = delta["account"]
    require(sum(row[-1] for row in added) == account["booked"], "New bookings mismatch")
    return dict(start=initial["captured"], end=current["captured"],
                tickets=[row[1] for row in added],
                **{k: account[k] for k in ("net","equity","external","booked","profit","openSwap","bookedSwap")})


def archive_updates(db, limit, snapshot=None):
    """Keep row links inside the local HTML only. CLI output is aggregate-only."""
    result = []
    versions = db.execute("""
        SELECT s.id,s.profile,c.base,c.pending FROM snapshots s
        LEFT JOIN comparisons c ON c.snapshot=s.id
        ORDER BY s.captured DESC LIMIT ?
    """, (limit+1,)).fetchall()
    require(versions, "No v2 snapshots")
    key, profile, base, pending = versions.pop()
    require(profile == PROFILE, "Unexpected archive profile")
    latest_id = store.identity(snapshot) if snapshot is not None else None
    accepted = base if pending else key
    previous = store.read(db, accepted)
    for key, profile, base, pending in reversed(versions):
        require(profile == PROFILE and base == accepted, "Invalid comparison chain")
        current = snapshot if key == latest_id else store.read(db, key)
        changes = store.compare(previous, current)
        require(changes["pending"] == pending, "Invalid review status")
        row = dict(captured=current["captured"], review=bool(pending),
                   revised=changes["revised"], missing=changes["missing"])
        if not pending:
            trades = len(current["rows"])-len(previous["rows"])
            funds = len(current["funds"])-len(previous["funds"])
            require(trades+funds == changes["added"], "Inconsistent addition count")
            account = changes["account"]
            row.update(fills=trades, cashFlows=funds, openPositions=len(current["positions"]),
                       changedPositions=len(account["positions"]), equityChanged=bool(account["equity"]),
                       swapChanged=bool(account["openSwap"]+account["bookedSwap"]))
            if snapshot is not None:
                added = [(change["after"]["time"], ticket, change["after"]["position"])
                         for day in changes["days"].values() for ticket, change in day["items"].items()
                         if change["after"]["kind"] == "trade"]
                require(len(added) == trades, "Missing fill links")
                row["links"] = sorted(added, key=lambda r:(r[0], int(r[1])), reverse=True)[:25]
            accepted, previous = key, current
        result.append(row)
    return result


def watch(orders=False, interval=5, *, notify=None):
    """Observe only the local export. The collector replaces the file atomically."""
    path = PRIVATE/("history-v2.json" if orders else "history.json")
    previous = None
    reported = None
    while True:
        try:
            info = path.stat()
            version = (info.st_ino, info.st_size, info.st_mtime_ns)
            if version != previous:
                result = build(orders)
                if notify:
                    notify(result)
                previous = version
            if reported:
                print("Export available again.", flush=True)
            reported = None
        except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError,
                InvalidOperation, sqlite3.Error) as exc:
            # Do not log source fields or untrusted input from a partial export.
            if reported != type(exc):
                print("Dashboard not refreshed.", type(exc).__name__, flush=True)
                reported = type(exc)
            if notify:
                notify(None)
            previous = None
        time.sleep(interval)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--orders", action="store_true", help="Build the separate v2 order snapshot")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--coverage", action="store_true", help="Check order and fill coverage from JSON only")
    mode.add_argument("--check", action="store_true", help="Compare export, database pages and HTML without writing")
    mode.add_argument("--recent", type=int, help="Read the last N archived v2 transitions without amounts or IDs")
    mode.add_argument("--restore", action="store_true", help="Rebuild from the latest verified local snapshot")
    mode.add_argument("--watch", action="store_true", help="Refresh the page when the local export changes")
    args = parser.parse_args()
    if args.recent is not None:
        if not args.orders or args.recent <= 0:
            parser.error("--recent requires --orders and a positive count")
        print(json.dumps(recent_updates(args.recent)))
    elif args.coverage:
        check_coverage(args.orders)
    elif args.check:
        check(args.orders)
    elif args.watch:
        try:
            watch(args.orders)
        except KeyboardInterrupt:
            pass
    else:
        build(args.orders, restore=args.restore)
