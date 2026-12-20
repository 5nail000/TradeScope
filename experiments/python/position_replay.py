"""Offline POC-008. One hedging account per book, quantities and money in Decimal."""
from dataclasses import dataclass, field
from decimal import Decimal as D

from evidence import durations

ZERO = D(0)


@dataclass(frozen=True)
class Order:
    account: str
    id: str
    position: str
    side: str
    volume: D
    setup_ms: int
    done_ms: int
    status: str = "filled"
    position_by: str | None = None
    cancelled_volume: D = ZERO


@dataclass(frozen=True)
class Deal:
    account: str
    id: str
    order: str
    position: str
    side: str
    entry: str
    ms: int
    volume: D
    price: D
    magic: int
    reason: str
    profit: D = ZERO
    commission: D = ZERO
    swap: D = ZERO
    fee: D = ZERO

    @property
    def cash(self):
        return self.profit + self.commission + self.swap + self.fee


def deviation(side, price, reference):
    if side not in ("BUY", "SELL"):
        raise ValueError("Invalid execution side")
    if price is None or reference is None:
        return None
    return price-reference if side == "BUY" else reference-price


def execution(order, fills, *, reference=None, quote=None):
    """Single-side orders only. Link by account and order, not by delivery sequence."""
    if order.position_by is not None or order.volume <= 0 or order.side not in ("BUY", "SELL"):
        raise ValueError("Expected a single-side order")
    if order.status not in ("filled", "cancelled") or not 0 < order.setup_ms <= order.done_ms:
        raise ValueError("Expected a terminal order state")
    cancelled = order.cancelled_volume
    if not 0 <= cancelled <= order.volume or (cancelled > 0) != (order.status == "cancelled"):
        raise ValueError("Expected confirmed cancelled volume")
    unique = {}
    for d in fills:
        if ((d.account, d.order, d.position, d.side) !=
                (order.account, order.id, order.position, order.side)
                or d.entry not in ("in", "out") or d.volume <= 0
                or not order.setup_ms <= d.ms <= order.done_ms):
            raise ValueError("Mismatched execution")
        if unique.setdefault(d.id, d) != d:
            raise ValueError("Conflicting execution versions")
    deals = sorted(unique.values(), key=lambda d: (d.ms, d.id))
    amount = sum((d.volume for d in deals), ZERO)
    missing = order.volume - amount - cancelled
    if missing < 0 or len({d.entry for d in deals}) > 1:
        raise ValueError("Volume and order state disagree")
    vwap = sum(d.volume*d.price for d in deals)/amount if amount and not missing else None
    first, full = durations(order.setup_ms, [(d.ms, d.volume) for d in deals], order.volume)
    spread = None
    if quote is not None:
        bid, ask = quote
        if bid is not None and ask is not None:
            if bid <= 0 or ask < bid:
                raise ValueError("Invalid spread")
            spread = ask-bid
    return dict(order=order.id, status=order.status, executed=amount,
                unaccounted=missing, cancelled=cancelled,
                vwap=vwap, first_ms=first if not missing else None, full_ms=full,
                span_ms=deals[-1].ms-deals[0].ms if len(deals) > 1 and not missing else None,
                done_ms=order.done_ms-order.setup_ms, spread=spread,
                adverse=deviation(order.side, vwap, reference),
                fills=[(d.id, d.ms-order.setup_ms, d.volume, d.price) for d in deals])


@dataclass
class Position:
    side: str
    author: int
    volume: D = ZERO
    average: D = ZERO
    realized: D = ZERO
    deals: list = field(default_factory=list)

    def apply(self, deal):
        if deal.volume <= 0 or deal.side not in ("BUY", "SELL"):
            raise ValueError("Invalid fill")
        if deal.entry == "in":
            if deal.side != self.side or (self.deals and not self.volume):
                raise ValueError("Invalid entry into a hedged position")
            cost = self.volume*self.average + deal.volume*deal.price
            self.volume += deal.volume
            self.average = cost/self.volume
        elif deal.entry in ("out", "out_by"):
            if deal.side == self.side or deal.volume > self.volume:
                raise ValueError("Wrong direction or excessive exit")
            self.volume -= deal.volume
        else:
            raise ValueError("Unsupported entry type")
        self.realized += deal.cash
        self.deals.append(deal)

    def mark(self, bid, ask, multiplier, conversion):
        """Synthetic linear quote-currency value. Excludes posted amounts."""
        buy = self.side == "BUY"
        price = bid if buy else ask
        value = None
        if self.volume and price is not None and conversion is not None:
            if conversion <= 0 or multiplier <= 0:
                raise ValueError("Invalid conversion or multiplier")
            value = (price-self.average if buy else self.average-price)*self.volume*multiplier*conversion
        return dict(quote=price, floating=value, realized=self.realized, volume=self.volume)


def close_by_legs(order, fills):
    """Keep distinct OUT_BY deals per link, including incomplete observations."""
    links = (order.position, order.position_by)
    if (order.side != "CLOSE_BY" or order.status != "filled" or order.cancelled_volume
            or not 0 < order.setup_ms <= order.done_ms or not all(links)
            or links[0] == links[1] or order.volume <= 0):
        raise ValueError("Invalid Close By order")
    unique = {}
    for d in fills:
        if ((d.account, d.order) != (order.account, order.id) or d.position not in links
                or d.entry != "out_by" or d.volume <= 0 or d.side not in ("BUY", "SELL")
                or not order.setup_ms <= d.ms <= order.done_ms):
            raise ValueError("Mismatched Close By deal")
        if unique.setdefault(d.id, d) != d:
            raise ValueError("Conflicting Close By versions")
    legs = {}
    for key in links:
        rows = [d for d in unique.values() if d.position == key]
        if len({d.side for d in rows}) > 1 or sum((d.volume for d in rows), ZERO) > order.volume:
            raise ValueError("Inconsistent Close By leg")
        legs[key] = sorted(rows, key=lambda d: (d.ms, d.id))  # display only
    if all(legs.values()) and legs[links[0]][0].side == legs[links[1]][0].side:
        raise ValueError("Expected opposite Close By legs")
    return legs


def close_by_view(order, fills, before, owners):
    """One synthetic same-symbol offset. 'before' is the verified pre-offset cut."""
    legs = close_by_legs(order, fills)
    if (not legs.keys() <= before.keys()
            or {before[k].side for k in legs} != {"BUY", "SELL"}
            or min(before[k].volume for k in legs) != order.volume):
        raise ValueError("Inconsistent pre-offset positions")
    seen = {d.id for rows in legs.values() for d in rows}
    first = min((d.ms for rows in legs.values() for d in rows), default=order.done_ms)
    for key, rows in legs.items():
        position = before[key]
        if (not position.deals or any(d.account != order.account or d.position != key
                or d.id in seen or d.order == order.id or d.ms >= first for d in position.deals)
                or any(d.side == position.side for d in rows)):
            raise ValueError("Invalid pre-offset history or exit direction")
    missing = {k: order.volume - sum((d.volume for d in rows), ZERO) for k, rows in legs.items()}
    cash = {k: sum((d.cash for d in rows), ZERO) if rows else None for k, rows in legs.items()}
    observed = sum((x for x in cash.values() if x is not None), ZERO) if seen else None
    status = "pending" if any(missing.values()) else "matched"
    if any(d.profit != ZERO for d in legs[order.position_by]):
        status = "review"
    elif any(len({d.ms for d in rows}) != len(rows) for rows in legs.values()):
        status = "ambiguous_order"
    complete = status == "matched"
    result = {}
    for key, rows in legs.items():
        pos = before[key]
        left = pos.volume - order.volume if complete else None
        net = pos.realized + cash[key] if complete else None
        outcome = None
        if complete:
            outcome = "open" if left else "profit" if net > 0 else "loss" if net < 0 else "flat"
        result[key] = dict(owner=owners.get(key), primary=key == order.position,
                           deals=tuple(d.id for d in rows), observed_cash=cash[key],
                           missing_volume=missing[key], remaining=left, posted_lifetime=net,
                           outcome=outcome)
    owner_ids = {owners.get(k) for k in legs}
    attribution = ("unknown" if None in owner_ids else
                   "same_owner" if len(owner_ids) == 1 else "order_dependent")
    return dict(account=order.account, order=order.id, status=status, legs=result,
                observed_cash=observed, pair_net=observed if complete else None,
                matched_volume=order.volume if complete else None, attribution=attribution,
                owner_total_comparable=complete and attribution == "same_owner",
                position_comparable=False)


class Book:
    """Immutable input versions. Rebuild only after identifying both sides of any Close By."""
    def __init__(self, account, events):
        self.orders, self.deals = {}, {}
        self.offset_windows = {}
        for event in events:
            if event.account != account:
                raise ValueError("Wrong account")
            index = self.orders if isinstance(event, Order) else self.deals
            if index.setdefault(event.id, event) != event:
                raise ValueError("Conflicting versions")
        if any(d.order not in self.orders for d in self.deals.values()):
            raise ValueError("Missing order in account stream")
        for order in self.orders.values():
            fills = [d for d in self.deals.values() if d.order == order.id]
            if order.position_by is None:
                result = execution(order, fills)
                if result["unaccounted"]:
                    raise ValueError("Missing executions")
            else:
                legs = close_by_legs(order, fills)
                if any(sum((d.volume for d in rows), ZERO) != order.volume for rows in legs.values()):
                    raise ValueError("Incomplete or inconsistent Close By")
                self.offset_windows[order.id] = (min(d.ms for d in fills), max(d.ms for d in fills))

    def history(self, position, *, both_links=True):
        orders = sorted(o.id for o in self.orders.values() if o.position == position
                        or (both_links and o.position_by == position))
        deals = sorted(d.id for d in self.deals.values() if d.position == position)
        return dict(orders=orders, deals=deals)

    def at(self, ms):
        if any(start <= ms < end for start, end in self.offset_windows.values()):
            raise ValueError("Cut crosses a partial Close By; use close_by_view for provisional facts")
        positions = {}
        for deal in sorted(self.deals.values(), key=lambda d: d.ms):
            if deal.ms > ms:
                break
            if deal.position not in positions:
                if deal.entry != "in":
                    raise ValueError("Missing opening deal")
                positions[deal.position] = Position(deal.side, deal.magic)
            pos = positions[deal.position]
            if pos.deals and pos.deals[-1].ms == deal.ms:
                raise ValueError("Ambiguous within-position order")
            pos.apply(deal)
        return positions


@dataclass(frozen=True)
class Snapshot:
    account: str
    position: str
    ticket: str
    observed_ms: int
    volume_update_ms: int
    volume: D
    sl: D | None
    tp: D | None


def transitions(before, after, *, notice_ms=None, gap=False):
    """Observed endpoint differences. No inference of intermediate prices or exact stop time."""
    if (before.account != after.account or before.position != after.position
            or before.observed_ms >= after.observed_ms):
        raise ValueError("Invalid snapshot pair")
    changes = {k: (getattr(before, k), getattr(after, k)) for k in ("ticket", "volume", "sl", "tp")
               if getattr(before, k) != getattr(after, k)}
    return dict(position=before.position, observation_window_ms=(before.observed_ms, after.observed_ms),
                volume_update_ms=after.volume_update_ms, notice_ms=notice_ms,
                stop_effective_ms=None, endpoint_changes=changes, coverage="gap" if gap else "observed")
