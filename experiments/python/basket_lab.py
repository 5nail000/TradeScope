"""Dialog 010. Synthetic hedging ledger. Confirmed fills and USD linear contracts only."""
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal as D

from position_path import Mark, evaluate

ZERO = D(0)


@dataclass(frozen=True)
class Fill:
    account: str
    ticket: str
    position: str
    symbol: str
    actor: str
    magic: int
    side: str
    entry: str
    lots: D
    price: D
    profit: D = ZERO
    charges: D = ZERO
    lane: str = ""  # optional, independently verified split within an opening rule


@dataclass(frozen=True)
class Quote:
    ms: int
    bid: D
    ask: D


@dataclass(frozen=True)
class Frame:
    ms: int
    quotes: dict
    fills: tuple = ()
    gaps: tuple = ()
    ordered: bool = True


@dataclass
class Leg:
    position: str
    volume: D = ZERO
    average: D = ZERO
    booked: D = ZERO
    charges: D = ZERO
    close_ms: int | None = None

    def apply(self, fill):
        if fill.entry == "in":
            cost = self.average*self.volume + fill.price*fill.lots
            self.volume += fill.lots
            self.average = cost/self.volume
        elif fill.entry == "out" and self.volume >= fill.lots:
            self.volume -= fill.lots
        else:
            raise ValueError("Unsupported exit or excessive volume")
        self.booked += fill.profit + fill.charges
        self.charges += fill.charges


@dataclass
class Cycle:
    owner: str
    magic: int
    symbol: str
    side: str
    lane: str
    number: int
    start: int | None
    end: int | None = None
    legs: dict = field(default_factory=dict)
    path: list = field(default_factory=list)
    actions: list = field(default_factory=list)
    peak_depth: int = 0
    peak_lots: D = ZERO
    adds: list = field(default_factory=list)

    @property
    def direction(self):
        return 1 if self.side == "BUY" else -1

    def live(self):
        return [leg for leg in self.legs.values() if leg.volume]

    def apply(self, fill, ms):
        if fill.position not in self.legs:
            self.legs[fill.position] = Leg(fill.position)
        leg = self.legs[fill.position]
        if fill.entry == "in" and not leg.volume:
            previous = next((self.legs[k] for k in reversed(self.legs) if self.legs[k].volume), None)
            if previous:
                self.adds.append(dict(ms=ms, step=self.direction*(previous.average-fill.price),
                                      multiplier=fill.lots/previous.volume))
        leg.apply(fill)
        if not leg.volume:
            leg.close_ms = ms
        self.actions.append((ms, fill))
        live = self.live()
        self.peak_depth = max(self.peak_depth, len(live))
        self.peak_lots = max(self.peak_lots, sum((x.volume for x in live), ZERO))
        if not live:
            self.end = ms

    def sample(self, ms, quote, contract, reason):
        legs = self.live()
        lots = sum((x.volume for x in legs), ZERO)
        cost = sum(x.volume*x.average for x in legs)
        booked = sum(x.booked for x in self.legs.values())
        avg = cost/lots if lots else None
        be = (cost - self.direction*booked/contract)/lots if lots and contract else None
        floating = ZERO
        marks = {}
        if lots:
            if reason:
                floating = None
            else:
                price = quote.bid if self.direction == 1 else quote.ask
                marks = {x.position:self.direction*(price-x.average)*contract*x.volume for x in legs}
                floating = sum(marks.values())
        total = None if floating is None else booked+floating
        point = dict(ms=ms, booked=booked, floating=floating, total=total, depth=len(legs),
                     lots=lots, average=avg, breakeven=be, leg_floating=marks,
                     gap=reason if lots else None)
        self.path.append(point)
        return point

    def summary(self):
        if self.start is None:
            raise ValueError("Cycle history predates the observation window")
        ordered = list(ordered_points(self.path))
        metrics = evaluate([Mark(p["ms"], p["booked"], p["floating"]) for p in ordered],
                           closed=self.end is not None)
        net = metrics["final_usd"]
        loss = metrics["loss_usd"]
        complete = metrics["quality"] == "complete"
        f = [p["floating"] for p in ordered] if complete else []
        # Compare final leg closures after the last addition; partial reductions alone do not start a batch.
        last_entry = max(ms for ms, fill in self.actions if fill.entry == "in")
        exits = [x.close_ms for x in self.legs.values() if x.close_ms is not None and x.close_ms >= last_entry]
        batch = self.end is not None and len(exits) >= 2
        return dict(owner=self.owner, magic=self.magic, symbol=self.symbol, side=self.side,
                    lane=self.lane, cycle=self.number, start=self.start, end=self.end,
                    peak_depth=self.peak_depth, peak_lots=self.peak_lots, additions=self.adds,
                    charges=sum(x.charges for x in self.legs.values()),
                    max_floating_loss=max(ZERO,-min(f)) if f else None,
                    max_floating_gain=max(ZERO,max(f)) if f else None,
                    risk_per_profit=loss/net if loss is not None and net is not None and net>0 else None,
                    exit_span_ms=max(exits)-min(exits) if batch else None,
                    cross_actor=[x.ticket for _,x in self.actions if x.actor!=self.owner or x.magic!=self.magic],
                    metrics=metrics, path=self.path)


@dataclass
class ReplayState:
    """Post-frame state, including the marks needed to reproduce historical extrema."""
    cycles: list = field(default_factory=list)
    timeline: list = field(default_factory=list)
    quotes: dict = field(default_factory=dict)
    gap_floor: dict = field(default_factory=dict)

    def report(self, account):
        summaries = [c.summary() for c in self.cycles]
        return dict(account=account, cycles=summaries, timeline=self.timeline,
                    portfolio=portfolio(self.timeline), closed_stats=cycle_stats(summaries))


def replay(account, frames, contracts, *, max_age_ms, ambiguous=()):
    state = ReplayState()
    advance(state, account, frames, contracts, max_age_ms=max_age_ms, ambiguous=ambiguous)
    return state.report(account)


def advance(state, account, frames, contracts, *, max_age_ms, ambiguous=()):
    """Apply ordered frames to a private working state. Discard it on failure."""
    if max_age_ms < 0 or any(not v.is_finite() or v <= 0 for v in contracts.values()):
        raise ValueError("Invalid valuation policy")
    known, owner, active = {}, {}, {}
    sequence = defaultdict(int)
    cycles, timeline, quotes = state.cycles, state.timeline, state.quotes
    last = timeline[-1]["ms"] if timeline else -1
    for cycle in cycles:
        key = (cycle.owner,cycle.magic,cycle.symbol,cycle.side,cycle.lane)
        sequence[key] = cycle.number
        if cycle.end is None:
            active[key] = cycle
        for position in cycle.legs:
            owner[position] = cycle
        for ms, fill in cycle.actions:
            known[fill.ticket] = ms, fill
    for frame in frames:
        if not frame.ordered or frame.ms <= last:
            raise ValueError("Expected distinct, ordered frame boundaries")
        last = frame.ms
        steps = []
        # A fresh endpoint cannot repair an interval which exceeded the age limit.
        lost = {c.symbol for c in active.values() if c.symbol in quotes and
                last-quotes[c.symbol].ms>max_age_ms}
        empty = {k for k,q in frame.quotes.items() if q.bid==0 and q.ask==0}
        for symbol in set(frame.gaps) | empty:
            state.gap_floor[symbol] = last
            quotes.pop(symbol,None)
        for symbol,q in frame.quotes.items():
            if symbol in empty and 0<=q.ms<=last:
                continue
            if q.ms>last or q.bid<=0 or q.ask<q.bid or (symbol in quotes and q.ms < quotes[symbol].ms):
                raise ValueError("Invalid quote sequence")
            if q.ms>state.gap_floor.get(symbol,-1):
                quotes[symbol] = q
        def sample(cycle, *, prior=False):
            if cycle.end is not None and cycle.path and cycle.path[-1]["depth"] == 0:
                return
            symbol = cycle.symbol
            q = quotes.get(symbol)
            reason = ("gap" if symbol in frame.gaps else "empty_book" if symbol in empty else "no_quote" if q is None
                      else "stale" if last-q.ms>max_age_ms else "no_contract" if symbol not in contracts else None)
            if prior and symbol in lost:
                reason = "stale"
            cycle.sample(last,q,contracts.get(symbol),reason)

        # A frame supplies the pre-fill quote followed by the confirmed fill order.
        if active and (frame.fills or lost):
            for cycle in active.values():
                sample(cycle,prior=True)
            steps.append(_aggregate(cycles,last))
        changed = []
        applied = False
        for f in frame.fills:
            if (f.account != account or f.lots<=0 or f.price<=0 or f.side not in ("BUY","SELL")
                    or not all((f.ticket,f.position,f.symbol,f.actor))):
                raise ValueError("Invalid or foreign fill")
            if f.ticket in known:
                if known[f.ticket] != (last,f):
                    raise ValueError("Conflicting execution")
                continue
            if applied:
                for current in [*active.values(), *changed]:
                    sample(current)
                steps.append(_aggregate(cycles,last))
            applied = True
            known[f.ticket] = last,f
            cycle = owner.get(f.position)
            if f.entry == "in":
                rule = (f.actor,f.magic,f.symbol,f.side)
                if rule in ambiguous and not f.lane:
                    raise ValueError("Unresolved basket membership")
                key = (*rule,f.lane)
                if cycle is None:
                    if key not in active:
                        sequence[key] += 1
                        active[key] = Cycle(*key, sequence[key], last)
                        cycles.append(active[key])
                    cycle = owner[f.position] = active[key]
                elif cycle is not active.get(key) or not cycle.legs[f.position].volume:
                    raise ValueError("Inconsistent opening identity")
            elif f.entry == "out":
                if cycle is None or cycle.end is not None or f.symbol != cycle.symbol or f.side == cycle.side:
                    raise ValueError("Unmatched exit")
                key = (cycle.owner,cycle.magic,cycle.symbol,cycle.side,cycle.lane)
            else:
                raise ValueError("Unverified entry type")
            cycle.apply(f,last)
            if cycle.end is not None:
                del active[key]
                changed.append(cycle)
        for cycle in [*active.values(), *changed]:
            sample(cycle)
        steps.append(_aggregate(cycles,last))
        for cycle in [*active.values(), *changed]:
            n = len(cycle.path)-1
            while n and cycle.path[n-1]["ms"]==last:
                n -= 1
            if n<len(cycle.path)-1:
                cycle.path[-1]["steps"] = cycle.path[n:-1]
                del cycle.path[n:-1]
        final = steps.pop()
        if steps:
            final["steps"] = steps
        timeline.append(final)


def _aggregate(cycles,last):
    owners = {}
    gross, net = defaultdict(lambda:ZERO), defaultdict(lambda:ZERO)
    for cycle in cycles:
        row = cycle.path[-1]
        v = owners.setdefault(cycle.owner,dict(booked=ZERO,floating=ZERO,positions=0))
        v["positions"] += row["depth"]
        v["booked"] += row["booked"]
        if row["floating"] is None or v["floating"] is None:
            v["floating"] = None
        else:
            v["floating"] += row["floating"]
        gross[cycle.symbol] += row["lots"]
        net[cycle.symbol] += cycle.direction*row["lots"]
    for v in owners.values():
        v["total"] = None if v["floating"] is None else v["booked"]+v["floating"]
    total = None if any(v["total"] is None for v in owners.values()) else sum((v["total"] for v in owners.values()),ZERO)
    return dict(ms=last, total=total, owners=owners, gross=dict(gross),net=dict(net))


def ordered_points(rows):
    for row in rows:
        yield from row.get("steps",())
        yield row


def cycle_stats(cycles):
    """Closed cycles only, one observation per cycle."""
    out = {}
    for owner in sorted({c["owner"] for c in cycles}):
        chosen = [c for c in cycles if c["owner"] == owner]
        net = [c["metrics"]["final_usd"] for c in chosen if c["end"] is not None]
        gains = sum((x for x in net if x>0),ZERO)
        losses = -sum((x for x in net if x<0),ZERO)
        out[owner] = dict(closed=len(net), open=len(chosen)-len(net),
                          profit_factor=gains/losses if losses else None,
                          win_rate=D(sum(x>0 for x in net))/len(net) if net else None,
                          expected=sum(net)/len(net) if net else None,
                          charges=sum(c["charges"] for c in chosen))
    return out


def selected(timeline, groups):
    """Membership union. Recompute the aggregate, never add group drawdowns."""
    keys = set().union(*groups)
    if not keys or not keys.issubset({name for t in timeline for name in t["owners"]}):
        raise ValueError("Empty or unknown selection")
    rows = []
    for frame in ordered_points(timeline):
        owners = {k:v for k,v in frame["owners"].items() if k in keys}
        values = [v["total"] for v in owners.values()]
        rows.append(dict(ms=frame["ms"],owners=owners,total=None if None in values else sum(values,ZERO)))
    return portfolio(rows)


def compare_experts(timeline, left, right, step_ms):
    """Only synchronous, equally spaced observations; no interpolation across gaps."""
    if step_ms<=0 or left == right or not timeline:
        raise ValueError("Invalid pair or frequency")
    if not {left,right}.issubset({name for r in timeline for name in r["owners"]}):
        raise ValueError("Unknown advisor")
    points = {}
    for r in timeline:
        if r["ms"] in points:
            raise ValueError("Repeated time")
        points[r["ms"]] = tuple(r["owners"][k]["total"] if k in r["owners"] else ZERO
                                for k in (left,right))
    start,end = min(points),max(points)
    changes = []
    for ms in sorted(points):
        if (ms-start)%step_ms:
            continue
        a,b = points.get(ms-step_ms),points.get(ms)
        if a and b and None not in a+b:
            changes.append((b[0]-a[0],b[1]-a[1]))
    n = len(changes)
    correlation = None
    if n>=3:
        avg_x,avg_y = [sum(column)/D(n) for column in zip(*changes)]
        centered = [(x-avg_x,y-avg_y) for x,y in changes]
        denom = (sum(x*x for x,y in centered)*sum(y*y for x,y in centered)).sqrt()
        if denom:
            correlation = sum(x*y for x,y in centered)/denom
    return dict(possible=(end-start)//step_ms,used=n,correlation=correlation)


def virtual(rows, owner, initial=None):
    """Capital is explicitly assigned by the caller. Always preserve absolute curves."""
    if initial is not None and initial<=0:
        raise ValueError("Invalid virtual capital")
    p = selected(rows,[{owner}])["experts"][owner]
    curve = []
    for r in rows:
        values = r["owners"].get(owner,dict(booked=ZERO,total=ZERO))
        total = values["total"]
        curve.append(dict(ms=r["ms"],balance=(initial or ZERO)+values["booked"],
                          equity=None if total is None else (initial or ZERO)+total,
                          return_fraction=total/initial if initial is not None and total is not None else None))
    end = rows[-1]["owners"][owner]["total"]
    return dict(curve=curve, capital=initial, recovery=end/p["equity_dd"] if p["equity_dd"] else None)


def portfolio(timeline):
    """Contributions are signed changes over ONE portfolio peak-to-trough interval."""
    timeline = list(ordered_points(timeline))
    owners = sorted({k for t in timeline for k in t["owners"]})
    def at(t, name, field="total"):
        return t["owners"].get(name,{}).get(field,ZERO)
    start = dict(ms=timeline[0]["ms"] if timeline else None,total=ZERO,owners={})
    def extrema(rows, value):
        peak = start
        maximum = ZERO
        pair = None
        for row in rows:
            x = value(row)
            if x is None:
                return None,None
            if x > value(peak):
                peak = row
            if value(peak)-x > maximum:
                maximum, pair = value(peak)-x, (peak,row)
        return maximum,pair
    experts = {}
    for name in owners:
        balance,_ = extrema(timeline,lambda t:at(t,name,"booked"))
        equity,_ = extrema(timeline,lambda t:at(t,name))
        exposure = sum(b["ms"]-a["ms"] for a,b in zip(timeline,timeline[1:])
                       if at(a,name,"positions") > 0)
        experts[name] = dict(balance_dd=balance,equity_dd=equity,exposure_ms=exposure)
    drawdown,pair = extrema(timeline,lambda t:t["total"]) if timeline else (None,None)
    parts = {k:at(pair[0],k)-at(pair[1],k) for k in owners} if pair else None
    return dict(drawdown=drawdown, peak_ms=pair[0]["ms"] if pair else None,
                trough_ms=pair[1]["ms"] if pair else None, contributions=parts, experts=experts,
                duration_to_trough_ms=pair[1]["ms"]-pair[0]["ms"] if pair else None,
                simultaneous_ms=sum(b["ms"]-a["ms"] for a,b in zip(timeline,timeline[1:])
                                    if sum(x["positions"]>0 for x in a["owners"].values())>1))
