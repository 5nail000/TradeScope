"""Dialog 012. Offline deployment slices and bounded synthetic comparison."""
from dataclasses import dataclass
from decimal import Decimal as D
from functools import lru_cache
from hashlib import sha256
import json
import re


def _read(raw, fields):
    """Deliberately narrow fixture grammar. No .set file access, no output of user values."""
    try:
        text=raw.decode("utf-16" if raw.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig")
    except UnicodeError:
        raise ValueError("Unsupported encoding") from None
    mapped={}
    for line in text.splitlines():
        if line.startswith(";") or not line.strip():
            continue
        name,eq,value=line.partition("=")
        if not eq or name not in fields or name in mapped or "||" in value or "\x00" in line:
            raise ValueError("Unsupported or duplicate parameter")
        kind=fields[name]
        if kind=="number":
            if not re.fullmatch(r"[+-]?[0-9]{1,14}(?:\.[0-9]{1,12})?",value):
                raise ValueError("Invalid numeric input")
            v=D(value)
            value=format(v.normalize(),"f") if v else "0"
        elif kind=="bool":
            if value.lower() not in ("true","false"):
                raise ValueError("Expected boolean")
            value=value.lower()
        elif kind!="text":
            raise ValueError("Unsupported type")
        mapped[name]=(kind,value)
    if not mapped or mapped.keys()!=fields.keys():
        raise ValueError("Incomplete configuration")
    return mapped


def changed_fields(before,after,fields):
    a,b=_read(before,fields),_read(after,fields)
    return sorted(k for k in fields if a[k]!=b[k])


def settings(raw, fields):
    mapped=_read(raw,fields)
    canonical=json.dumps(["settings-lab-v1",mapped],sort_keys=True,separators=(",",":")).encode()
    return dict(raw=sha256(raw).hexdigest(),normalized=sha256(canonical).hexdigest(),
                count=len(mapped))


@dataclass(frozen=True)
class Deployment:
    account: str
    instance: str
    version: str | None
    config: str | None
    trading_host: str
    start: int
    end: int
    effective: bool = True


def attribution(rows,account,instance,opened,closed):
    """Integer UTC ms, closed instant included. Source schedule represents actual use."""
    if closed<opened:
        raise ValueError("Negative duration")
    candidates=[d for d in rows if (d.account,d.instance)==(account,instance)]
    if any(d.end<=d.start for d in candidates):
        raise ValueError("Invalid deployment")
    relevant=[d for d in candidates if d.end>opened and d.start<=closed]
    cuts={opened,closed}
    for d in relevant:
        cuts.update(t for t in (d.start,d.end) if opened<t<closed)
    def lookup(ms):
        matches=[d for d in relevant if d.start<=ms<d.end]
        if len(matches)!=1:
            return dict(state="conflict" if matches else "unassigned")
        d=matches[0]
        if not d.effective or not d.version or not d.config:
            return dict(state="unconfirmed")
        return dict(state="assigned",version=d.version,config=d.config,trading_host=d.trading_host)
    ordered=sorted(cuts)
    periods=[dict(start=a,end=b,**lookup(a)) for a,b in zip(ordered,ordered[1:])]
    entry,exit=lookup(opened),lookup(closed)
    states=[entry,*periods,exit]
    complete=all(d["state"]=="assigned" for d in states)
    return dict(entry=entry,exit=exit,periods=periods,complete=complete,
                mixed_version=len({d["version"] for d in states})>1 if complete else None,
                mixed_config=len({d["config"] for d in states})>1 if complete else None,
                transferred=len({d["trading_host"] for d in states})>1 if complete else None)


@dataclass(frozen=True)
class Run:
    product: str
    version: str | None
    config: str | None
    start: int
    end: int
    symbol: str
    currency: str
    clock: str
    environment: str  # verified comparable history, trading specification and opening state
    mode: str


def compare_runs(pairs, intent):
    """Explicit intent, no fallback to another mode. Caller verifies environment metadata."""
    if intent not in ("exact","segments","retrospective") or not pairs:
        raise ValueError("Unknown request")
    issues=set()
    if (intent=="exact" and len(pairs)!=1) or (intent=="segments" and len(pairs)<2):
        issues.add("segment_count")
    previous=None
    reference=pairs[0][0]
    for real,test in pairs:
        for x in (real,test):
            if x.start>=x.end:
                issues.add("invalid_range")
            if not all((x.product,x.version,x.config,x.symbol,x.currency,x.clock,x.environment,x.mode)):
                issues.add("missing_metadata")
            if (x.product,x.symbol,x.currency,x.clock)!=(reference.product,reference.symbol,
                                                         reference.currency,reference.clock):
                issues.add("scope")
        if real.mode!="live" or test.mode!="single":
            issues.add("source")
        if (real.start,real.end)!=(test.start,test.end):
            issues.add("range")
        if previous is not None and real.start!=previous:
            issues.add("discontinuous")
        previous=real.end
        if real.environment!=test.environment:
            issues.add("environment")
        if intent!="retrospective":
            if real.version!=test.version:
                issues.add("version")
            if real.config!=test.config:
                issues.add("configuration")
        elif (test.version,test.config)!=(pairs[0][1].version,pairs[0][1].config):
            issues.add("retrospective_target")
    return dict(intent=intent,eligible=not issues,issues=sorted(issues),
                exact_match=not issues and intent=="exact")


@dataclass(frozen=True)
class Trade:
    uid: str
    symbol: str
    side: str
    entered: int
    exited: int
    lots: D
    entry_price: D
    exit_price: D
    commission: D
    swap: D
    net: D


def align(real,test,tolerance_ms):
    """Small oracle. Maximize matches, minimize entry distance. No use of future P&L in scoring."""
    if tolerance_ms<0 or max(len(real),len(test))>10:
        raise ValueError("Outside bounded oracle")
    for group in (real,test):
        if len({r.uid for r in group})!=len(group) or any(
                r.side not in ("BUY","SELL") or r.lots<=0 or r.entered>r.exited for r in group):
            raise ValueError("Unverified trade")
    @lru_cache(None)
    def best(i,mask):
        if i==len(real):
            return (0,0),frozenset(),frozenset()
        candidates=[best(i+1,mask)]
        a=real[i]
        for j,b in enumerate(test):
            if mask & (1<<j) or (a.symbol,a.side)!=(b.symbol,b.side):
                continue
            cost=abs(a.entered-b.entered)
            if cost>tolerance_ms:
                continue
            score,common,possible=best(i+1,mask | (1<<j))
            candidates.append(((score[0]-1,score[1]+cost),common|{(i,j)},possible|{(i,j)}))
        optimum=min(c[0] for c in candidates)
        tied=[c for c in candidates if c[0]==optimum]
        return (optimum,frozenset.intersection(*(c[1] for c in tied)),
                frozenset.union(*(c[2] for c in tied)))
    score,certain,possible=best(0,0)
    pairs=[]
    for i,j in sorted(certain,key=lambda ij:real[ij[0]].entered):
        a,b=real[i],test[j]
        diff={k:getattr(a,k)-getattr(b,k) for k in ("entered","exited","lots","entry_price",
                                                   "exit_price","commission","swap","net")}
        pairs.append(dict(real=a.uid,test=b.uid,difference=diff))
    inversions=sum((real[i].entered-real[k].entered)*(test[j].entered-test[l].entered)<0
                   for i,j in certain for k,l in certain if i<k)
    return dict(pairs=pairs,matched=len(pairs),ambiguities=sorted((real[i].uid,test[j].uid)
                for i,j in possible-certain),unmatched_real=[r.uid for i,r in enumerate(real)
                if not any(k==i for k,_ in possible)],unmatched_test=[t.uid for j,t in enumerate(test)
                if not any(k==j for _,k in possible)],inversions=inversions,
                possible_matches=-score[0])
