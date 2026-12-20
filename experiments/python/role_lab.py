"""VER-02. Frozen synthetic assignments, UTC ms. No account or file access."""
from dataclasses import dataclass
from decimal import Decimal
from deployment_lab import attribution


@dataclass(frozen=True)
class Link:
    account: str
    symbol: str
    magic: int
    instance: str
    start: int
    end: int


@dataclass(frozen=True)
class Membership:
    account: str
    instance: str
    group: str
    start: int
    end: int


@dataclass(frozen=True)
class Posting:
    account: str
    uid: str
    position: str
    symbol: str
    entry_magic: int
    exit_magic: int
    placed: int
    entered: int
    posted: int
    exited: int
    cash: Decimal
    # Verified role evidence, independent of symbol and Magic.
    origin: str | None = None
    owner: str | None = None
    manager: str | None = None


@dataclass(frozen=True)
class Role:
    state: str
    instance: str | None
    version: str | None
    config: str | None
    candidates: tuple


@dataclass(frozen=True)
class Slice:
    revision: str
    links: tuple
    deployments: tuple
    memberships: tuple

    def __post_init__(self):
        if not self.revision:
            raise ValueError("Missing revision")
        for field in ("links","deployments","memberships"):
            rows = tuple(getattr(self, field))
            if any(row.start >= row.end or not row.instance for row in rows):
                raise ValueError("Invalid timeline")
            object.__setattr__(self, field, rows)

    def role(self, posting, ms, magic, evidence):
        keys = tuple(sorted({r.instance for r in self.links if
                            (r.account,r.symbol,r.magic) == (posting.account,posting.symbol,magic)
                            and r.start <= ms < r.end}))
        if not evidence:
            state = "ambiguous" if len(keys)>1 else "candidate" if keys else "unknown"
            return Role(state,None,None,None,keys)
        if evidence not in keys:
            return Role("conflict",None,None,None,keys)
        info = attribution(self.deployments,posting.account,evidence,ms,ms)["entry"]
        return Role(info["state"], evidence, info.get("version"), info.get("config"), keys)

    def report(self, account, rows, at, groups=None, clock="entry"):
        """Only closed synthetic positions. Amounts already signed in one account currency."""
        if clock not in ("entry","posting","report"):
            raise ValueError("Unknown group clock")
        selected = None if groups is None else frozenset(groups)
        unique, positions = {}, {}
        for p in rows:
            if (not account or p.account != account or not p.uid or not p.position
                    or not p.placed <= p.entered <= p.posted <= p.exited <= at
                    or not isinstance(p.cash,Decimal) or not p.cash.is_finite()):
                raise ValueError("Invalid posting scope")
            if unique.setdefault(p.uid,p) != p:
                raise ValueError("Conflicting posting")
            identity = (p.symbol,p.entry_magic,p.placed,p.entered,p.exited,p.origin,p.owner)
            if positions.setdefault(p.position,identity) != identity:
                raise ValueError("Conflicting position")
        lines = []
        for p in sorted(unique.values(),key=lambda x:x.uid):
            placed = self.role(p,p.placed,p.entry_magic,p.origin)
            executed = self.role(p,p.entered,p.entry_magic,p.owner)
            schedule = tuple(self.role(p,p.entered,p.entry_magic,k) for k in executed.candidates)
            closed = self.role(p,p.exited,p.exit_magic,p.manager)
            owner = executed.instance
            path = attribution(self.deployments,account,owner,p.entered,p.exited) if owner else None
            stamp = {"entry":p.entered,"posting":p.posted,"report":at}[clock]
            member = tuple(sorted({m.group for m in self.memberships if m.account == account
                            and m.instance == owner and m.start <= stamp < m.end}))
            lines.append(dict(id=p.uid,position=p.position,cash=p.cash,placement=placed,
                              execution=executed,active_at_fill=schedule,owner=owner,exit=closed,path=path,
                              membership_at=stamp,groups=member,
                              included=selected is None or bool(selected.intersection(member))))
        def total(condition):
            return sum((item["cash"] for item in lines if condition(item)),Decimal(0))
        return dict(revision=self.revision,at=at,clock=clock,account=account,
                    selected_groups=None if selected is None else tuple(sorted(selected)),
                    account_cash=total(lambda x:True),selected_cash=total(lambda x:x["included"]),
                    unassigned_cash=total(lambda x:x["owner"] is None),lines=lines)
