"""Local Tickmill dashboard snapshots. One trusted export stream per private database.

Deal days are labels on the source MT5 clock, never confirmed UTC boundaries.
Only the capture timestamp is UTC. No terminal, network or account credentials.
"""
from datetime import datetime
from hashlib import sha256
import json
import sqlite3

TIMING_BLOCK_SIZE = 256


def encode(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def identity(model):
    return sha256(encode(model).encode("ascii")).hexdigest()


def connect(path):
    db = sqlite3.connect(path, timeout=15)
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS snapshots(
                id TEXT PRIMARY KEY, captured TEXT NOT NULL UNIQUE,
                profile TEXT NOT NULL, header TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS bookings(
                snapshot TEXT NOT NULL REFERENCES snapshots(id),
                seq INTEGER NOT NULL, day TEXT NOT NULL, ticket TEXT,
                cents INTEGER NOT NULL, body TEXT NOT NULL,
                PRIMARY KEY(snapshot, seq), UNIQUE(snapshot, ticket));
            CREATE INDEX IF NOT EXISTS day_bookings ON bookings(snapshot, day, seq);
            CREATE TABLE IF NOT EXISTS comparisons(
                snapshot TEXT PRIMARY KEY REFERENCES snapshots(id),
                base TEXT NOT NULL REFERENCES snapshots(id), pending INTEGER NOT NULL CHECK(pending IN (0,1)));
            CREATE TABLE IF NOT EXISTS day_refs(
                snapshot TEXT NOT NULL REFERENCES snapshots(id), day TEXT NOT NULL,
                origin TEXT NOT NULL REFERENCES snapshots(id), CHECK(origin <> snapshot),
                PRIMARY KEY(snapshot, day)) WITHOUT ROWID;
            CREATE TABLE IF NOT EXISTS timing_blocks(
                digest TEXT PRIMARY KEY, body TEXT NOT NULL) WITHOUT ROWID;
            CREATE VIEW IF NOT EXISTS snapshot_bookings AS
                SELECT snapshot, seq, day, ticket, cents, body FROM bookings
                UNION ALL
                SELECT r.snapshot, b.seq, b.day, b.ticket, b.cents, b.body
                FROM day_refs r JOIN bookings b ON b.snapshot=r.origin AND b.day=r.day;
        """)
        return db
    except Exception:
        db.close()
        raise


def newest(db, profile):
    row = db.execute("SELECT id, captured, profile FROM snapshots ORDER BY captured DESC LIMIT 1").fetchone()
    if row and row[2] != profile:
        raise ValueError("Wrong database profile")
    return row


def latest(db, profile):
    """Last published version. A later observation may still require review."""
    row = newest(db, profile)
    if row:
        base = db.execute("SELECT base FROM comparisons WHERE snapshot=? AND pending=1", (row[0],)).fetchone()
        if base:
            return db.execute("SELECT id,captured,profile FROM snapshots WHERE id=?", base).fetchone()
    return row


def indexed(model):
    records = {r[1]: ("trade", r) for r in model["rows"]}
    for ticket, row in zip(model["fundTickets"], model["funds"], strict=True):
        if ticket in records:
            raise ValueError("Duplicate funding ticket")
        records[ticket] = ("cash", row)
    return records


def equity_change(base, candidate, days, added_trades):
    """Observed account change only. Never infer marks on calendar boundaries."""
    booked = sum(day["booked"] for day in days.values())
    external = sum(day["external"] for day in days.values())
    balance = candidate["balance"] - base["balance"]
    equity = candidate["equity"] - base["equity"]
    parts = {}

    def position(pid):
        return parts.setdefault(pid, dict(pid=pid, booked=0, bookedSwap=0, profit=0, openSwap=0))

    for row in added_trades:
        p = position(row[3])
        p["booked"] += row[-1]
        p["bookedSwap"] += row[-3]
    for model, sign in ((base, -1), (candidate, 1)):
        for row in model["positions"]:
            p = position(row[0])
            p["profit"] += sign * row[7]
            p["openSwap"] += sign * row[8]
    for p in parts.values():
        p["net"] = p["booked"] + p["profit"] + p["openSwap"]
    if (balance != booked + external or booked != sum(p["booked"] for p in parts.values())
            or equity != external + sum(p["net"] for p in parts.values())):
        raise ValueError("Account change mismatch")
    changed = [p for p in parts.values() if any(p[k] for k in ("booked", "bookedSwap", "profit", "openSwap"))]
    return dict(booked=booked, external=external, balance=balance, equity=equity, net=equity-external,
                profit=sum(p["profit"] for p in changed), openSwap=sum(p["openSwap"] for p in changed),
                bookedSwap=sum(p["bookedSwap"] for p in changed),
                positions=sorted(changed, key=lambda p: (-abs(p["net"]), int(p["pid"]))))


def compare(base, candidate):
    if not base.get("sourceRef") or base["sourceRef"] != candidate.get("sourceRef"):
        raise ValueError("Different or unbound source")
    before, after = indexed(base), indexed(candidate)
    result = dict(previous=base["captured"], current=candidate["captured"],
                  added=0, revised=0, missing=0, days={})
    for ticket in sorted(before.keys() | after.keys(), key=int):
        old, new = before.get(ticket), after.get(ticket)
        if old == new:
            continue
        status = "added" if not old else "missing" if not new else "revised"
        result[status] += 1
        for side, entry in (("before", old), ("after", new)):
            if not entry:
                continue
            kind, row = entry
            date = row[0][:10]
            day = result["days"].setdefault(date, dict(booked=0, external=0, items={}))
            day["booked" if kind == "trade" else "external"] += row[-1] * (1 if side == "after" else -1)
            change = day["items"].setdefault(ticket, dict(status=status))
            change[side] = dict(kind=kind, time=row[0], amount=row[-1],
                                position=row[3] if kind == "trade" else None)
            if old and new and old[0] == new[0] == "trade":
                fields = ("time_msc", "ticket", "order", "position_id", "owner", "symbol", "type",
                          "entry", "reason", "magic", "volume", "price", "profit", "commission",
                          "swap", "fee", "net")
                change["fields"] = {name: [a, b] for name, a, b in zip(fields, old[1], new[1], strict=True)
                                    if a != b and name not in ("net", "time_msc")}
    for date in base["importedDays"].keys() | candidate["importedDays"].keys():
        for field in ("booked", "external"):
            a = base["importedDays"].get(date, {}).get(field, 0)
            b = candidate["importedDays"].get(date, {}).get(field, 0)
            if b-a != result["days"].get(date, {}).get(field, 0):
                raise ValueError("Change totals mismatch")
    result["pending"] = bool(result["missing"] or result["revised"])
    if not result["pending"]:
        added = (row for ticket, (kind, row) in after.items() if kind == "trade" and ticket not in before)
        result["account"] = equity_change(base, candidate, result["days"], added)
    return result


def display(db, observation):
    if not observation.get("sourceRef"):
        return observation, None
    link = db.execute("SELECT base,pending FROM comparisons WHERE snapshot=?",
                      (identity(observation),)).fetchone()
    if not link:
        if db.execute("SELECT 1 FROM snapshots WHERE captured<? LIMIT 1",
                      (datetime.fromisoformat(observation["captured"]).isoformat(timespec="microseconds"),)).fetchone():
            raise ValueError("Missing publication state")
        return observation, None
    base = read(db, link[0])
    changes = compare(base, observation)
    if changes["pending"] != link[1]:
        raise ValueError("Inconsistent publication state")
    return (base if changes["pending"] else observation), changes


def booking_table(db):
    # Read-only --check also supports a database created before day sharing.
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='view' AND name='snapshot_bookings'").fetchone():
        return "snapshot_bookings"
    return "bookings"


def overview(db, snapshot_id):
    if not db.execute("SELECT 1 FROM snapshots WHERE id=?", (snapshot_id,)).fetchone():
        raise ValueError("Unknown snapshot")
    return {day: dict(count=n, booked=trade, external=cash)
            for day, n, trade, cash in db.execute(f"""
                SELECT day, COUNT(ticket),
                       SUM(CASE WHEN ticket IS NOT NULL THEN cents ELSE 0 END),
                       SUM(CASE WHEN ticket IS NULL THEN cents ELSE 0 END)
                FROM {booking_table(db)} WHERE snapshot=? GROUP BY day ORDER BY day
            """, (snapshot_id,))}


def operations(db, snapshot_id, day, *, after=0, limit=25):
    """Page a single day on an explicitly pinned snapshot, including external flows."""
    if type(limit) is not int or not 1 <= limit <= 500 or type(after) is not int or after < 0:
        raise ValueError("Invalid page")
    if not db.execute("SELECT 1 FROM snapshots WHERE id=?", (snapshot_id,)).fetchone():
        raise ValueError("Unknown snapshot")
    return [(seq, "cash" if ticket is None else "trade", json.loads(body))
            for seq, ticket, body in db.execute(f"""
                SELECT seq, ticket, body FROM {booking_table(db)}
                WHERE snapshot=? AND day=? AND seq>? ORDER BY seq LIMIT ?
            """, (snapshot_id, day, after, limit))]


def share_timing(db, timing):
    # Preserve the importer's numeric ticket order, including orders without fills.
    entries = list(timing.items())
    manifest = []
    for start in range(0, len(entries), TIMING_BLOCK_SIZE):
        body = encode(entries[start:start+TIMING_BLOCK_SIZE])
        digest = sha256(body.encode("ascii")).hexdigest()
        db.execute("INSERT INTO timing_blocks VALUES(?,?) ON CONFLICT(digest) DO NOTHING",
                   (digest, body))
        manifest.append(digest)
    return manifest


def restore_timing(db, manifest):
    timing = {}
    for digest in manifest:
        row = db.execute("SELECT body FROM timing_blocks WHERE digest=?", (digest,)).fetchone()
        if not row or sha256(row[0].encode("ascii")).hexdigest() != digest:
            raise ValueError("Missing or damaged timing block")
        block = json.loads(row[0])
        before = len(timing)
        timing.update(block)
        if len(timing) != before + len(block):
            raise ValueError("Duplicate timing entry")
    return timing


def read(db, snapshot_id):
    days = overview(db, snapshot_id)
    model = json.loads(db.execute("SELECT header FROM snapshots WHERE id=?", (snapshot_id,)).fetchone()[0])
    # Older snapshots store the complete mapping in the header. No migration on read.
    if isinstance(model.get("timing"), list):
        model["timing"] = restore_timing(db, model["timing"])
    model["importedDays"] = days
    for day, ticket, cents, body in db.execute(f"""
            SELECT day, ticket, cents, body FROM {booking_table(db)} WHERE snapshot=? ORDER BY day,seq
            """, (snapshot_id,)):
        row = json.loads(body)
        if row[0][:10] != day or row[-1] != cents or (ticket is not None and row[1] != ticket):
            raise ValueError("Booking mismatch")
        model["funds" if ticket is None else "rows"].append(row)
    if identity(model) != snapshot_id:
        raise ValueError("Snapshot mismatch")
    return model


def publish(db, profile, model):
    """Validate an entire read-back before committing. Never replace an older version."""
    snapshot_id = identity(model)
    captured = datetime.fromisoformat(model["captured"]).isoformat(timespec="microseconds")
    with db:
        db.execute("BEGIN IMMEDIATE")
        previous = newest(db, profile)
        if previous and previous[0] == snapshot_id:
            return read(db, snapshot_id)
        if previous and captured <= previous[1]:
            raise ValueError("Older or conflicting capture")
        reused = {}
        if previous:
            base_id = latest(db, profile)[0]
            base = read(db, base_id)
            changes = compare(base, model)
            # Keep direct references to physical rows. Repeated imports never
            # create a chain and an unresolved candidate cannot become a base.
            origins = dict(db.execute("SELECT day,origin FROM day_refs WHERE snapshot=?", (base_id,)))
            reused = {day: origins.get(day, base_id) for day in model["importedDays"]
                      if day in base["importedDays"] and day not in changes["days"]}
        header = dict(model, rows=[], funds=[], importedDays={})
        if "timing" in model:
            header["timing"] = share_timing(db, model["timing"])
        db.execute("INSERT INTO snapshots VALUES(?,?,?,?)", (snapshot_id, captured, profile, encode(header)))
        db.executemany("INSERT INTO day_refs VALUES(?,?,?)",
                       ((snapshot_id, day, origin) for day, origin in reused.items()))
        db.executemany("INSERT INTO bookings VALUES(?,?,?,?,?,?)",
                       ((snapshot_id, i, row[0][:10], row[1], row[-1], encode(row))
                        for i, row in enumerate(model["rows"], 1) if row[0][:10] not in reused))
        db.executemany("INSERT INTO bookings VALUES(?,?,?,?,?,?)",
                       ((snapshot_id, i, row[0][:10], None, row[-1], encode(row))
                        for i, row in enumerate(model["funds"], len(model["rows"])+1)
                        if row[0][:10] not in reused))
        saved = read(db, snapshot_id)
        if previous:
            db.execute("INSERT INTO comparisons VALUES(?,?,?)", (snapshot_id, base_id, changes["pending"]))
        return saved
