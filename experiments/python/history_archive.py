"""HISTORY-53. Reconcile the built-in synthetic day with a separate control register."""
from contextlib import closing
from dataclasses import replace

from archive_lab import Archive, Controls, Read, Scope
import history_open
from history_money import open_path
from history_projection import Projection
from overview_lab import Mark, operations, overview
from statement_lab import Entry
from tickmill_dashboard import PARTS, cents, stamp


SCOPE = Scope("LAB", "history-v2", "deals", "", "utc_ms")
ORIGIN = 1704067200000  # 2024-01-01 00:00 LAB-UTC
START = ORIGIN + 86_400_000
STOP = START + 43_200_000 + 1  # Include the noon observation, not the rest of the day.
OPEN = Mark("LAB", START, "lab-midnight", (("103", (), 600),))
CLOSE = Mark("LAB", STOP, "lab-noon", (
    ("301", (), -3000), ("302", (), -650), ("303", (), 3000), ("304", (), 500), ("305", (), 0)))


def reference():
    """Expected synthetic statement in cents. Never infer coverage from the two reads."""
    morning = ORIGIN + 36_000_000
    opening = STOP - 1 - 10_000
    return (
        Entry("9", 0, morning-1000, "external", 10000),
        *(Entry(ticket, 0, morning, "trade") for ticket in ("11010", "11020", "11040", "11050")),
        Entry("11060", 0, morning+6000, "trade", commission=-200),
        Entry("11051", 0, morning+7000, "trade"),
        Entry("11041", 0, morning+8000, "trade", -2000),
        Entry("11061", 0, morning+9000, "trade", 100),
        Entry("11011", 0, morning+10001, "trade", 12000),
        Entry("11021", 0, morning+10001, "trade", 12000),
        Entry("11030", 0, START-5000, "trade"),
        Entry("11031", 0, START-2000, "trade", 400),
        Entry("11032", 0, START+4000, "trade", 1200),
        *(Entry(ticket, 0, opening, "trade", commission=-100 if ticket == "13020" else 0)
          for ticket in ("13010", "13020", "13030", "13040", "13050")),
        Entry("13021", 0, opening+3000, "trade", 400),
    )


def read_entries(*, corrected=False):
    data, _, cutoff = history_open.inputs(corrected=corrected)
    if (data["sourceClock"], data["currency"], cutoff) != ("LAB-UTC", "USD", STOP-1):
        raise ValueError("Unexpected lesson clock, currency or cutoff")
    kinds = {0: "trade", 1: "trade", 2: "external"}
    entries = tuple(Entry(d["ticket"], 0, d["time_msc"], kinds[d["type"]],
                          *(cents(d[key]) for key in PARTS)) for d in data["deals"])
    if not corrected:
        return entries
    # The current export supplies the new row. Keep its predecessor from the original export.
    previous = next(e for e in read_entries() if e.ticket == "13020")
    return (previous, *(replace(e, revision=1) if e.ticket == previous.ticket else e for e in entries))


def snapshot(archive, projection, start=START, stop=STOP):
    marks = {ORIGIN: None, START: OPEN, STOP: CLOSE}
    return overview(projection, archive, SCOPE, ORIGIN, start, stop,
                    memberships={}, opening=marks[start], closing=marks[stop])


def checked_period(model, archive, projection, start, stop):
    """A missing opening mark blocks contribution but not verified postings."""
    view = snapshot(archive, projection, start, stop)
    account = view["account"]
    if account["posted_reason"] or account["floating_reason"] != (
            "missing_opening_mark" if start == ORIGIN else None):
        raise ValueError("Unavailable archive result: " + account["reason"])
    detail = operations(projection, SCOPE.account, view["snapshot_id"], selected=False)
    expected = {r["ticket"]: (stamp(r["ms"]), *(cents(r["components"][k]) for k in PARTS),
                              cents(r["posted"])) for r in detail["rows"]}
    left, right = stamp(start), stamp(stop)
    rows = [r for r in model["rows"] if left <= r[0] < right]
    if (len(rows) != len(expected) or
            {r[1]: (r[0], *r[12:]) for r in rows} != expected):
        raise ValueError("Day postings differ from the archived snapshot")
    # External movements are intentionally absent from the trading statement.
    # This fixture supports original cash entries only, never implicit cash revisions.
    flows = []
    for entry in archive.read(SCOPE, start, stop)[1]:
        if entry.kind != "external":
            continue
        if (entry.revision or entry.state != "active" or entry.profit is None or
                (entry.commission, entry.swap, entry.fee) != (0, 0, 0)):
            raise ValueError("Unsupported funding entry")
        flows.append([stamp(entry.ms), entry.profit])
    if sorted(flows) != sorted(f for f in model["funds"] if left <= f[0] < right):
        raise ValueError("Funding differs from the archive")

    def amount(field):
        value = account[field]
        return None if value is None else cents(value)

    return dict(start=left[:10], end=stamp(stop-1)[:10], snapshot=view["snapshot_id"],
                methods=view["methods"], booked=amount("posted"), after=amount("floating_end"),
                change=amount("floating_change"), value=amount("contribution"),
                reason=account["floating_reason"], funds=sorted(flows),
                versions=[[r["ticket"], r["revision"]] for r in detail["rows"]])


def prior_reports(model, data, feeds):
    """Use the entry from the same synthetic series and the prior inventory only."""
    if (model.get("synthetic") is not True or data.get("synthetic") is not True or
            data.get("sourceClock") != "LAB-UTC" or data.get("currency") != "USD"):
        raise ValueError("Expected aligned synthetic ticks")
    reports = {}
    for pid in history_open.PRIOR_POSITIONS:
        rows = [r for r in model["rows"] if r[3] == pid and r[0] < stamp(START)]
        deals = sorted((d for d in data["deals"] if d["type"] in (0, 1) and
                        d["position_id"] == pid and d["time_msc"] < START), key=lambda d:d["time_msc"])
        if not deals or deals[0]["entry"] or any(not d["entry"] for d in deals[1:]):
            raise ValueError("Missing or ambiguous prior opening")
        path = []
        for row, deal in zip(rows, deals, strict=True):
            if (row[0], row[1], row[5], row[6], row[7], row[10], row[11]) != (
                    stamp(deal["time_msc"]), deal["ticket"], deal["symbol"], deal["type"],
                    deal["entry"], str(deal["volume"]), str(deal["price"])):
                raise ValueError("Prior fill does not match the day")
            path.append((deal["time_msc"], row))
        entry = deals[0]
        report = history_open.open_excursion(entry, START-1, feeds.get(entry["symbol"]))
        lots, _, swap = history_open.PRIOR_POSITIONS[pid]
        specs = history_open.contracts(data, closed_symbols=[entry["symbol"]])
        recorded = model["floatingSnapshots"][stamp(START-1)[:10]][pid]
        report["moneyPath"] = open_path(path, report, specs, (), START-1, lots=lots,
                                        snapshot=recorded, swap=cents(swap), opening_flat=True)
        reports[pid] = report
    return reports


def checked_day(model, archive, projection):
    """Check all three calendar windows before publishing either revision."""
    if model.get("synthetic") is not True or model["cutoff"] != stamp(STOP-1):
        raise ValueError("Expected the synthetic day")
    if any(not stamp(ORIGIN) <= r[0] < stamp(STOP) for r in [*model["rows"], *model["funds"]]):
        raise ValueError("Operation outside verified coverage")
    proof = checked_period(model, archive, projection, START, STOP)
    yesterday = checked_period(model, archive, projection, ORIGIN, START)
    both = checked_period(model, archive, projection, ORIGIN, STOP)
    if both["booked"] != yesterday["booked"] + proof["booked"]:
        raise ValueError("Inconsistent calendar windows")
    prior = stamp(START-1)[:10]
    unseen = stamp(ORIGIN-1)[:10]
    if unseen in model["floatingSnapshots"] or unseen in model["accountSnapshots"]:
        raise ValueError("Unexpected opening snapshot")
    if (len(model["positions"]) != len(CLOSE.positions) or
            model["floatingSnapshots"].get(prior) != {p: v for p, _, v in OPEN.positions} or
            {r[0]: r[7]+r[8] for r in model["positions"]} != {p: v for p, _, v in CLOSE.positions}):
        raise ValueError("Day inventory differs from boundary marks")
    before = model["accountSnapshots"][prior]
    if (proof["funds"] or
            before["equity"] - before["balance"] != OPEN.value(SCOPE.account, START, set()) or
            model["balance"] - before["balance"] != proof["booked"] or
            model["equity"] - before["equity"] != proof["value"]):
        raise ValueError("Day account changes differ from the archive")
    yesterday["openLots"] = {pid: lots for pid, (lots, _, _) in history_open.PRIOR_POSITIONS.items()}
    # Both editions share the same synthetic tick source and entry before the correction.
    data, feeds, _ = history_open.inputs()
    yesterday["openExcursions"] = prior_reports(model, data, feeds)
    proof.update(day=proof["start"], periods=[yesterday, both])
    return dict(model, previewOpen=False, previewDay=True, archiveDay=proof)


def compare_days(original, corrected):
    """A single commission correction must explain every changed amount in this lesson."""
    old, new = original["archiveDay"], corrected["archiveDay"]
    before, after = ({r[1]: r for r in m["rows"]} for m in (original, corrected))
    changed = [ticket for ticket in before if before[ticket] != after.get(ticket)]
    if (changed != ["13020"] or before.keys() != after.keys() or
            dict(old["versions"]).get("13020") != 0 or dict(new["versions"]).get("13020") != 1):
        raise ValueError("Expected only the revision of #13020")
    ticket = changed[0]
    a, b = before[ticket], after[ticket]
    delta = b[13] - a[13]
    if (not delta or a[:13] != b[:13] or a[14:16] != b[14:16] or b[16]-a[16] != delta or
            new["booked"]-old["booked"] != delta or new["value"]-old["value"] != delta or
            original["positions"] != corrected["positions"] or
            original["accountSnapshots"] != corrected["accountSnapshots"]):
        raise ValueError("Unexpected changes outside the commission")
    # A stale intraday Equity sample can survive reconciliation of both endpoints.
    for first, second in zip(original["dayDrawdown"]["points"], corrected["dayDrawdown"]["points"], strict=True):
        shift = delta if first["at"] >= a[0] else 0
        if (first["at"] != second["at"] or
                any(second[k]-first[k] != shift for k in ("balance", "equity"))):
            raise ValueError("Account observations disagree with the correction")
    def summary(model, row):
        proof = model["archiveDay"]
        return dict(commission=row[13], booked=proof["booked"], value=proof["value"],
                    balance=model["balance"], equity=model["equity"], snapshot=proof["snapshot"])
    comparison = dict(ticket=ticket, delta=delta, original=summary(original, a), corrected=summary(corrected, b))
    for proof, current in ((old, "original"), (new, "corrected")):
        proof["comparison"] = dict(comparison, current=current)


def lessons():
    controls = Controls()
    controls.record(SCOPE, ORIGIN, STOP, 1, "lab-register", reference())
    with closing(Archive(":memory:", controls)) as archive, closing(Projection(":memory:")) as projection:
        archive.verify(SCOPE, ORIGIN, STOP, Read("first", read_entries()), Read("second", read_entries()))
        original = checked_day(history_open.lesson(), archive, projection)
        correction = Entry("13020", 1, STOP-10001, "trade", commission=-125)
        controls.record(SCOPE, ORIGIN, STOP, 2, "lab-register", (*reference(), correction))
        archive.verify(SCOPE, ORIGIN, STOP, Read("third", read_entries(corrected=True)),
                       Read("fourth", read_entries(corrected=True)))
        corrected = checked_day(history_open.lesson(corrected=True), archive, projection)
        compare_days(original, corrected)
        return original, corrected


def lesson():
    return lessons()[0]
