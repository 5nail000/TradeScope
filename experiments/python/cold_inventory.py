"""GRID-06. Period-only valuation from reconciled balances, without historical fills."""
from dataclasses import dataclass
from decimal import Decimal
import json

from basket_cases import frames
from basket_lab import Cycle, Frame, Leg, ReplayState, advance
from grid_flow import LEDGER, POSITIONS, START
from restart_cases import POLICY
from risk_window import window

UNKNOWN = "<unassigned>"


@dataclass(frozen=True)
class Holding:
    position: str
    symbol: str
    side: str
    volume: Decimal
    average: Decimal
    owner: str | None
    magic: int | None
    lane: str = ""

    def facts(self):
        return self.symbol,self.side,self.volume,self.average


@dataclass(frozen=True)
class Inventory:
    account: str
    ms: int
    holdings: tuple
    complete: bool


def index_inventory(inventory, policy):
    if (inventory.account != policy.account or inventory.complete is not True
            or type(inventory.ms) is not int or inventory.ms<0):
        raise ValueError("Unconfirmed inventory")
    positions = {}
    for h in inventory.holdings:
        if (not h.position or h.position in positions or not h.symbol or h.side not in ("BUY","SELL")
                or not isinstance(h.volume,Decimal) or not isinstance(h.average,Decimal)
                or not h.volume.is_finite() or h.volume<=0 or not h.average.is_finite() or h.average<=0
                or h.owner==UNKNOWN):
            raise ValueError("Invalid holding")
        positions[h.position] = h
    return positions


def check_postings(start, stop, tail, ledger):
    """Independent, confirmed GRID-01/FLOW-02 money records in the same fixed clock."""
    if ledger is None:
        raise ValueError("Missing interval ledger")
    expected = {}
    for p in ledger:
        if not start.ms < p.ms-START <= stop.ms:
            continue
        if p.ticket in expected or p.kind!="trade" or p.state!="active":
            raise ValueError("Unresolved history")
        expected[p.ticket] = (p.ms-START,p.position,p.opening,p.cents)
    observed = {}
    for row in tail:
        for f in row.fills:
            facts = (row.ms,POSITIONS.get(f.position),f.entry=="in",100*(f.profit+f.charges))
            if observed.setdefault(f.ticket,facts)!=facts:
                raise ValueError("Conflicting execution")
    if observed!=expected:
        raise ValueError("Interval ledger mismatch")


def calculate(policy, start, opening_quotes, tail, stop, *, complete, ledger, groups=None):
    """Require independent inventory at each end and a verified interval of operations.
    Opening positions have no synthetic entry or attributed prior P&L.
    """
    if complete is not True or not tail or tail[-1].ms!=stop.ms or stop.ms<=start.ms:
        raise ValueError("Unverified interval")
    first = index_inventory(start,policy)
    last = index_inventory(stop,policy)
    check_postings(start, stop, tail, ledger)
    grouped = {}
    unknown = []
    for h in first.values():
        owner = h.owner if h.owner and h.magic is not None else UNKNOWN
        if owner == UNKNOWN:
            unknown.append(h.position)
        key = (owner,h.magic,h.symbol,h.side,h.lane)
        if key not in grouped:
            # Internal accumulator only. No cycle summary or opening time is inferred.
            grouped[key] = Cycle(*key,number=0,start=None)
        grouped[key].legs[h.position] = Leg(h.position,h.volume,h.average)
    if unknown and groups is not None:
        raise ValueError("Unknown group membership")
    if any(f.actor==UNKNOWN for row in tail for f in row.fills):
        raise ValueError("Reserved identity")
    state = ReplayState(cycles=list(grouped.values()))
    advance(state,policy.account,[Frame(start.ms,opening_quotes),*tail],
            dict(policy.contracts),max_age_ms=policy.max_age_ms,ambiguous=policy.ambiguous)
    actual = {leg.position:(c.symbol,c.side,leg.volume,leg.average)
              for c in state.cycles for leg in c.live()}
    if actual!={k:h.facts() for k,h in last.items()}:
        raise ValueError("Ending inventory mismatch")
    for cycle in state.cycles:
        for leg in cycle.live():
            holding = last[leg.position]
            if ((cycle.owner!=UNKNOWN and holding.owner and holding.owner!=cycle.owner)
                    or (cycle.magic is not None and holding.magic is not None and holding.magic!=cycle.magic)
                    or (holding.lane and holding.lane!=cycle.lane)):
                raise ValueError("Contradictory assignment")
    span = window(state.timeline,start.ms,stop.ms,groups)
    end, risk = span["changes"][-1], span["portfolio"]
    return dict(start=start.ms, stop=stop.ms, positions=len(first), final_positions=len(last),
                booked=end["booked"], floating_change=end["floating_change"], total=end["total"],
                drawdown=risk["drawdown"], peak_ms=risk["peak_ms"], trough_ms=risk["trough_ms"],
                contributions=None if unknown else risk["contributions"],
                unknown_positions=sorted(unknown), quality="partial" if span["missing_ms"] else "complete",
                prior_cycle_start=None, prior_cycle_mae=None, reason="no_pre_window_path")


def inventory(ms):
    """Independent post-fill holdings for GRID-01. No lookup of pre-window events."""
    if ms not in (0,100,200,300,400,500,580,700,800):
        raise ValueError("Not a fixture boundary")
    positions=[]
    if ms<500:
        positions.append(Holding("B1","X","BUY",Decimal("1" if ms<300 else "0.6"),Decimal(100),"Grid",42))
    if 100<=ms<580:
        positions.append(Holding("B2","X","BUY",Decimal(2),Decimal(99),"Grid",42))
    if ms<800:
        positions.append(Holding("S1","X","SELL",Decimal(1),Decimal(100),"Grid",42))
        positions.append(Holding("T1","Y","BUY",Decimal(1),Decimal(50),"Trend",99))
    return Inventory("LAB",ms,tuple(positions),True)


def sample(left=300,right=800):
    quotes = next(row.quotes for row in frames() if row.ms==left)
    tail = [row for row in frames() if left<row.ms<=right]
    return calculate(POLICY,inventory(left),quotes,tail,inventory(right),complete=True,ledger=LEDGER)


if __name__=="__main__":
    print(json.dumps(sample(),default=str,indent=2))
