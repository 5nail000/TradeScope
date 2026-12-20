"""OVERVIEW-01. Offline USD overview and operations from one checked account snapshot."""
from dataclasses import dataclass
from hashlib import sha256
import json

from protocol_lab import encode


@dataclass(frozen=True)
class Mark:
    """Complete pre-boundary inventory, one signed value per position. None means unavailable."""
    account: str
    before_ms: int
    source: str
    positions: tuple  # (position id, groups or None, marked cents including outstanding costs)

    def value(self, account, boundary, selected):
        if (self.account, self.before_ms) != (account, boundary) or not self.source:
            raise ValueError("Wrong boundary or account")
        seen = set()
        total = 0
        for position, groups, cents in self.positions:
            if not position or position in seen or type(cents) is not int:
                raise ValueError("Invalid position inventory")
            seen.add(position)
            if isinstance(groups, str):
                raise ValueError("Expected position groups")
            if selected and groups is None:
                total = None
            elif total is not None and (not selected or selected.intersection(groups)):
                total += cents
        return total


def usd(cents):
    if cents is None:
        return None
    major, minor = divmod(abs(cents), 100)
    return f"{'-' if cents < 0 else ''}{major}.{minor:02}"


def overview(projection, archive, scope, origin, start, stop, *, memberships, groups=(), available_groups=(),
             opening=None, closing=None):
    """Membership keys are (account, ticket, revision). An empty tuple means confirmed ungrouped."""
    selected = set(groups)
    if isinstance(groups, str) or any(not isinstance(g, str) or not g for g in selected):
        raise ValueError("Expected group identifiers")
    if not selected.issubset(available_groups):
        raise ValueError("Unknown group")
    report_id, statement = projection.verified_report(archive, scope, origin, start, stop)
    account = scope.account
    posted = statement["cents"]
    details = []
    if posted is not None:
        versions = {}
        for check in statement["checks"]:
            for raw in archive.saved(check)[5]:
                entry = json.loads(raw)
                versions[entry["ticket"], entry["revision"]] = entry
        for ticket, revision, cents in statement["rows"]:
            entry = versions[ticket, revision]
            owners = memberships.get((account, ticket, revision))
            if isinstance(owners, str):
                raise ValueError("Expected a group collection")
            details.append(dict(ticket=ticket, revision=revision, posted=usd(cents), ms=entry["ms"],
                                kind=entry["kind"], state=entry["state"],
                                components={k: usd(entry[k]) for k in ("profit", "commission", "swap", "fee")},
                                groups=None if owners is None else sorted(set(owners))))
    unknown = any(r["groups"] is None for r in details)
    matched = [not selected or bool(selected.intersection(r["groups"] or ())) for r in details]
    for row, included in zip(details, matched, strict=True):
        row["selected"] = None if selected and row["groups"] is None else included

    def summary(chosen):
        reason = None
        if posted is None:
            reason = statement["quality"]
        elif chosen and unknown:
            reason = "unknown_membership"
        rows = [r for r in details if not chosen or r["selected"]]
        amount = None if reason else sum(v[2] for v, include in zip(statement["rows"], matched, strict=True)
                                         if not chosen or include)
        initial = None if opening is None else opening.value(account, start, chosen)
        final = None if closing is None else closing.value(account, stop, chosen)
        delta = None if initial is None or final is None else final-initial
        if final is None:
            mark_reason = "missing_closing_mark" if closing is None else "unknown_closing_membership"
        elif initial is None:
            mark_reason = "missing_opening_mark" if opening is None else "unknown_opening_membership"
        else:
            mark_reason = None
        return dict(operations=None if reason else len(rows), posted=usd(amount),
                    floating_end=usd(final), floating_change=usd(delta),
                    contribution=usd(None if amount is None or delta is None else amount+delta),
                    posted_reason=reason, floating_reason=mark_reason, reason=reason or mark_reason)

    selection = summary(selected)
    selection.update(groups=sorted(selected), overlap=None if selection["posted_reason"] else
                     any(len(selected.intersection(r["groups"] or ())) > 1 for r in details))
    data = dict(profile="overview-usd-lab-v1", account_id=account, source=scope.source, currency="USD",
                clock=scope.clock, from_ms=start, until_ms=stop, report_id=report_id,
                methods=[statement["algorithm"], "period-value-v1"], quality=statement["quality"],
                gaps=statement["gaps"], issues=statement.get("issues", []),
                marks=[m.source if m else None for m in (opening, closing)],
                account=summary(set()), selection=selection, rows=details)
    payload = encode(data)
    snapshot = sha256(payload).hexdigest()
    with projection.db as db:
        db.execute("INSERT OR IGNORE INTO reports VALUES(?,?)", (snapshot, payload.decode()))
    data.pop("rows")
    return dict(snapshot_id=snapshot, **data)


def operations(projection, account, snapshot, *, selected=True):
    """Read pinned versions only. A missing snapshot never falls back to the current account."""
    record = projection.db.execute("SELECT payload FROM reports WHERE digest=?", (snapshot,)).fetchone()
    if not record or sha256(record[0].encode()).hexdigest() != snapshot:
        raise LookupError("Unavailable snapshot")
    data = json.loads(record[0])
    if data.get("profile") != "overview-usd-lab-v1" or data["account_id"] != account:
        raise LookupError("Unavailable snapshot")
    summary = data["selection" if selected else "account"]
    return dict(snapshot_id=snapshot, report_id=data["report_id"], reason=summary["posted_reason"],
                rows=None if summary["posted_reason"] else
                [r for r in data["rows"] if not selected or r["selected"]])
