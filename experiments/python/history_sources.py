"""Independent synthetic monitoring of A and B, with no reads from a terminal or API."""
from datetime import datetime, timedelta

from ops_lab import health

HEARTBEAT_LIMIT, QUOTE_LIMIT = 90, 60


def monitoring(cutoff):
    now = datetime.fromisoformat(cutoff)+timedelta(seconds=120)

    def at(seconds):
        return (now-timedelta(seconds=seconds)).isoformat(" ",timespec="seconds")

    def terminal(name, *, api=True, heartbeat=5, connected=True, schedule="active",
                 age=8, pending=0, gap=False, recovered=False):
        def symbol(code, calendar, tick_age):
            status = health(api,heartbeat,connected,calendar,tick_age,
                            heartbeat_limit=HEARTBEAT_LIMIT,quote_limit=QUOTE_LIMIT)
            return dict(symbol=code, schedule=calendar, tick=at(tick_age), age=tick_age, status=status)

        gaps = []
        if gap:
            gaps.append(dict(symbol="LAB-FX", start=at(100), end=at(20) if recovered else None))
        return dict(name=name, version="LAB-1.0", session=name+"-01", heartbeat=at(heartbeat),
                    age=heartbeat, connected=connected, lastAck=at(heartbeat), pending=pending,
                    error="timeout" if pending else None, trades=0 if api and heartbeat<=HEARTBEAT_LIMIT
                    and connected and not pending else None, reconciled=recovered, gaps=gaps,
                    symbols=[symbol("LAB-FX",schedule,age),symbol("LAB-24","active",heartbeat+1)])

    def scenario(api=True, **kwargs):
        delay = 120 if not api else 0
        return dict(api=api, asOf=at(delay), age=delay,
                    agents=[terminal("A",api=api,**kwargs),
                            terminal("B",api=api,heartbeat=delay+3,age=delay+7)])

    return dict(now=at(0), heartbeatLimit=HEARTBEAT_LIMIT, quoteLimit=QUOTE_LIMIT, cases=dict(
        quiet=scenario(),
        closed=scenario(schedule="closed",age=125),
        quotes=scenario(schedule="unknown",age=125,gap=True),
        offline=scenario(connected=False,age=125),
        lost=scenario(heartbeat=120,age=125),
        stale=scenario(api=False,heartbeat=125,age=128),
        queue=scenario(pending=8,age=125,gap=True),
        restored=scenario(gap=True,recovered=True),
        conflict=scenario(schedule="closed")))
