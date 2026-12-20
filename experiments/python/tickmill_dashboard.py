"""Private Tickmill investor history -> self-contained local TradeScope report.
Only the observed demo profile is supported. Never infer completeness from two reads.
"""
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

from statement_lab import Entry, settle
from order_timing import PROFILE, timing_snapshot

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


def key(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9]{1,20}", value), "Expected numeric identifier")
    return value


def stamp(ms):
    require(type(ms) is int and ms > 0, "Invalid source time")
    # Render the MT5 time_msc scale without applying the Windows time zone.
    return datetime.fromtimestamp(ms//1000, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")+f".{ms%1000:03d}"


def project(data):
    require(data["profile"] in ("tickmill-demo-history-v1", PROFILE) and
            (data["server"], data["currency"]) == ("Tickmill-Demo", "USD"), "Wrong snapshot profile")
    unique = {}
    for d in data["deals"]:
        require(unique.setdefault(key(d["ticket"]), d) == d, "Conflicting ticket")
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


def render(snapshot):
    """Compose the local HTML without accessing the terminal or filesystem outputs."""
    def read(path):
        return (SRC/path).read_text(encoding="utf-8").strip()
    payload = json.dumps(snapshot, ensure_ascii=True, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    digest = sha256(payload.encode()).hexdigest()
    script = ";\n".join([read("components/icons.js"), read("charts/curve.js"),
                         read("analytics/history-tools.js"), "const historyData="+payload,
                         f'const settingsKey="tradescope.history.v1.{digest}"',
                         read("analytics/intervals.js"), read("analytics/history-orders.js"),
                         read("components/history-groups.js"), read("pages/history-orders.js"),
                         read("pages/history-shift.js") if snapshot.get("synthetic") and snapshot.get("studies") else "",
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


def build(orders=False):
    path = PRIVATE/("history-v2.json" if orders else "history.json")
    snapshot = project(json.loads(path.read_text(encoding="utf-8")))
    html = render(snapshot)
    target = PRIVATE/("TradeScope-Tickmill-v2.html" if orders else "TradeScope-Tickmill.html")
    temp = target.with_suffix(".tmp")
    temp.write_text(html, encoding="utf-8")
    temp.replace(target)
    print("Private local dashboard built.", len(snapshot["rows"]), "trading deals.")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--orders", action="store_true", help="Build the separate v2 order snapshot")
    build(parser.parse_args().orders)
