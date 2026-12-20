"""Synthetic USD statements, including explicit component revisions. No MT5 connection."""
from dataclasses import dataclass, asdict

from protocol_lab import encode


@dataclass(frozen=True)
class Entry:
    ticket: str
    revision: int
    ms: int
    kind: str
    profit: int | None = 0
    commission: int | None = 0
    swap: int | None = 0
    fee: int | None = 0
    state: str = "active"
    # Immutable broker cost id for a pending accrual and its eventual posting.
    cost: str = ""
    related: str = ""  # independently confirmed ticket for an explicit refund

    def check(self):
        if not isinstance(self.ticket,str) or not self.ticket or type(self.revision) is not int or self.revision<0:
            raise ValueError("Invalid statement key")
        if type(self.ms) is not int or self.ms<0 or any(v is not None and type(v) is not int
                for v in (self.profit,self.commission,self.swap,self.fee)):
            raise ValueError("Expected integer cents and ms")
        if self.kind not in ("trade","accrual","charge","standalone","refund","external","unclassified"):
            raise ValueError("Unknown statement category")
        if self.state not in ("active","cancelled","deleted"):
            raise ValueError("Unknown state")
        if not all(isinstance(v,str) for v in (self.cost,self.related)):
            raise ValueError("Invalid relation")
        if self.state=="cancelled" and self.kind!="trade":
            raise ValueError("Unsupported cancellation")
        if self.state=="deleted" and any(v!=0 for v in (self.profit,self.commission,self.swap,self.fee)):
            raise ValueError("Deletion must be explicit and zero")
        if self.related and self.kind!="refund":
            raise ValueError("Unexpected refund reference")
        if self.cost and self.kind not in ("accrual","charge","trade"):
            raise ValueError("Unexpected cost reference")

    def raw(self):
        self.check()
        return encode(asdict(self)).decode()


def settle(entries, start, stop):
    """One account, full version chains and pre-period context supplied by the caller."""
    if not 0<=start<stop:
        raise ValueError("Invalid period")
    revisions = {}
    issues = set()
    for r in entries:
        r.check()
        if r.ms>=stop:
            continue
        chain = revisions.setdefault(r.ticket,{})
        if chain.setdefault(r.revision,r)!=r:
            issues.add((r.ticket,"conflicting_revision"))
    current = {}
    for ticket,chain in revisions.items():
        last = max(chain)
        if last+1!=len(chain):
            issues.add((ticket,"missing_predecessor"))
        if any((v.ms,v.kind)!=(chain[last].ms,chain[last].kind) for v in chain.values()):
            issues.add((ticket,"identity_changed"))
        current[ticket] = chain[last]
    active = {k:v for k,v in current.items() if v.state!="deleted"}
    accruals, paid = {}, {}
    amounts = []
    for r in sorted(active.values(),key=lambda x:(x.ms,x.ticket)):
        if r.state=="cancelled" and r.profit!=0:
            issues.add((r.ticket,"cancelled_profit"))
        if r.kind=="external":
            continue
        if r.kind=="unclassified":
            issues.add((r.ticket,"unclassified"))
            continue
        if r.kind=="refund":
            original = active.get(r.related)
            if not original or original.kind not in ("trade","charge","standalone") or original.ms>r.ms:
                issues.add((r.ticket,"unmatched_refund"))
        parts = (r.profit,r.commission,r.swap,r.fee)
        if None in parts:
            issues.add((r.ticket,"unknown_component"))
            continue
        if r.kind=="accrual":
            if not r.cost or r.cost in accruals:
                issues.add((r.ticket,"ambiguous_accrual"))
            else:
                accruals[r.cost] = r
            continue
        if r.kind=="charge" and not r.cost:
            issues.add((r.ticket,"unmatched_charge"))
        if r.cost:
            if r.cost in paid:
                issues.add((r.ticket,"duplicate_settlement"))
            paid[r.cost] = r
        if start<=r.ms:
            amounts.append((r.ticket,r.revision,sum(parts)))

    for cost,row in paid.items():
        if cost not in accruals:
            issues.add((row.ticket,"missing_accrual"))
    for cost,item in accruals.items():
        match = paid.get(cost)
        if any(v.kind=="trade" and v.commission and not v.cost and item.ms<=v.ms
               and (not match or v.ms<=match.ms) for v in active.values()):
            issues.add((item.ticket,"unclassified_commission_link"))
        if match and (match.ms<item.ms or sum((item.profit,item.commission,item.swap,item.fee)) !=
                      (match.commission if match.kind=="trade" else sum((match.profit,match.commission,
                                                                          match.swap,match.fee)))):
            issues.add((item.ticket,"inconsistent_settlement"))

    def outstanding(t):
        return sum(r.profit+r.commission+r.swap+r.fee for k,r in accruals.items()
                   if r.ms<t and (k not in paid or paid[k].ms>=t))

    opening,closing = outstanding(start),outstanding(stop)
    booked = sum(x[2] for x in amounts)
    return dict(quality="unresolved" if issues else "verified_components",issues=sorted(issues),
                rows=amounts,booked_cents=None if issues else booked,
                accrual_open=None if issues else opening,accrual_close=None if issues else closing,
                change_cents=None if issues else booked+closing-opening)
