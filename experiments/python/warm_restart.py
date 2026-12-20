"""WARM-02. Deterministic readiness checks on GRID-06. No calls to a terminal."""
from dataclasses import dataclass, field, replace
import json

from basket_cases import frames
from cold_inventory import calculate, inventory, POLICY
from grid_flow import LEDGER, START


@dataclass
class Source:
    attempts: int = 0
    retry_at: int = 0
    warmed: bool = False
    quotes: dict = field(default_factory=dict)
    reason: str = "waiting"


class WarmRestart:
    """One reconciliation interval. Delays use synthetic monotonic milliseconds."""
    def __init__(self, session, opening, tail, stop, symbols, capacity=2048):
        if not session or capacity<1 or not symbols or len(set(symbols))!=len(symbols):
            raise ValueError("Invalid observer configuration")
        self.session = session
        self.opening, self.tail, self.stop = opening,tuple(tail),stop
        self.times = (opening.ms,*(f.ms for f in tail))
        if (self.times[-1]!=stop.ms or sorted(set(self.times))!=list(self.times)
                or any(f.quotes for f in tail)):
            raise ValueError("Expected ordered events without prefetched prices")
        required = {p.symbol for p in opening.holdings} | {f.symbol for row in tail for f in row.fills}
        if not required <= set(symbols):
            raise ValueError("Untracked symbol")
        self.sources = {name:Source() for name in symbols}
        self.capacity = capacity
        self.recent = {}
        self.sequence = self.lost = 0
        self.conflict = False
        self.verified = None
        self.turn = 0
        self.monotonic = -1
        self.pending = None

    def begin_history(self):
        return self.session,self.opening.ms,self.stop.ms,self.sequence

    def observe(self, session, sequence, ticket):
        if session!=self.session or type(sequence) is not int or sequence<1:
            raise ValueError("Foreign observation")
        if sequence<=self.sequence:
            if self.recent.get(sequence)==ticket:
                return
            self.verified = None
            self.conflict = True
            raise ValueError("Unknown or conflicting replay")
        self.lost += sequence-self.sequence-1
        if len(self.recent)==self.capacity:
            self.lost += 1
            del self.recent[next(iter(self.recent))]
        self.recent[sequence] = ticket
        self.sequence = sequence
        self.verified = None

    def finish_history(self, token, ledger, *, complete):
        if (self.conflict or complete is not True or token!=self.begin_history() or not ledger
                or not set(self.recent.values()) <= {p.ticket for p in ledger
                    if self.opening.ms < p.ms-START <= self.stop.ms}):
            self.verified = None
            return False
        self.verified = None
        # The independent complete ledger and end holdings must match, even with no prices.
        calculate(POLICY,self.opening,{},self.tail,self.stop,complete=True,ledger=ledger)
        self.verified = tuple(ledger)
        return True

    def next_read(self, now):
        if self.pending is not None or now<self.monotonic:
            raise ValueError("Overlapping or stale read")
        self.monotonic = now
        names = tuple(self.sources)
        for offset in range(len(names)):
            idx = (self.turn+offset)%len(names)
            symbol = names[idx]
            state = self.sources[symbol]
            if state.reason=="ready" or now<state.retry_at:
                continue
            self.turn = (idx+1)%len(names)
            action = "capture" if state.warmed else "warm"
            self.pending = (self.session,symbol,action,now,state.attempts)
            return self.pending
        return None

    def finish_read(self, token, now, prices, *, error=False):
        if not token or token!=self.pending or now<self.monotonic:
            raise ValueError("Invalid response")
        self.pending = None
        self.monotonic = now
        _,symbol,action,_,_ = token
        state = self.sources[symbol]
        state.attempts += 1
        if error or not prices:
            state.reason = "error" if error else "empty"
        elif not all(t in self.times and q.ms==t and 0<q.bid<=q.ask for t,q in prices.items()):
            state.reason = "invalid"
        elif action=="warm":
            state.warmed = True
            state.attempts = 0
            state.reason = "warmed"
            return
        elif set(prices)!=set(self.times):
            state.reason = "partial"
        else:
            state.quotes = dict(prices)
            state.reason = "ready"
            return
        state.retry_at = now+1000*min(30,2**min(5,state.attempts-1))

    def status(self, groups=None):
        coverage = {k:v.reason for k,v in self.sources.items()}
        result = dict(coverage=coverage, notification_gaps=self.lost,
                      history="verified" if self.verified is not None else "pending",
                      booked=None,total=None,drawdown=None)
        if self.verified is not None:
            def quotes(ms):
                return {k:v.quotes[ms] for k,v in self.sources.items() if v.reason=="ready"}
            rows = [replace(f,quotes=quotes(f.ms)) for f in self.tail]
            period = calculate(POLICY,self.opening,quotes(self.opening.ms),rows,
                               self.stop,complete=True,groups=groups,ledger=self.verified)
            for k in ("booked","total","drawdown"):
                result[k] = period[k]
        return result


def fixture(capacity=2048):
    rows = frames()[3:]
    observer = WarmRestart("demo",inventory(300),[replace(r,quotes={}) for r in rows[1:]],
                           inventory(800),("X","Y"),capacity)
    prices = {s:{r.ms:r.quotes[s] for r in rows} for s in observer.sources}
    return observer,prices


def scenario():
    obs,prices = fixture()
    first = obs.begin_history()
    read = obs.next_read(0)
    obs.observe("demo",1,"6")
    obs.finish_read(read,10,prices["X"])
    if obs.finish_history(first,LEDGER,complete=True):
        raise AssertionError("Published a moving history boundary")
    stages = {"changed":obs.status()}
    obs.finish_history(obs.begin_history(),LEDGER,complete=True)
    obs.finish_read(obs.next_read(20),25,{})
    obs.finish_read(obs.next_read(30),40,prices["X"])
    stages.update(grid=obs.status([{"Grid"}]), portfolio=obs.status())
    obs.finish_read(obs.next_read(1025),1030,prices["Y"])
    obs.finish_read(obs.next_read(1040),1045,prices["Y"])
    stages["ready"] = obs.status()
    return stages


if __name__=="__main__":
    print(json.dumps(scenario(),default=str,indent=2))
