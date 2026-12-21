"""Synthetic v2 order history with independent level and tick evidence. No terminal."""
from decimal import Decimal as D

from order_timing import PROFILE
from stop_versions import Level, Stop, reconstruct
from tick_windows import TickWindow
from tickmill_dashboard import project, stamp


def price(units):
    return None if units is None else format(D(units)/100, ".2f")


def sample():
    start = 1704103200000  # 2024-01-01 10:00:00, synthetic LAB-UTC
    data = dict(synthetic=True, profile=PROFILE, server="Tickmill-Demo", currency="USD", build=0,
                captured="2024-01-01T12:00:00+00:00", positions=[], balance=100,
                equity=100, credit=0, deals=[], order_rows=[])
    evidence = {}
    for i,(side,case) in enumerate([(0,"jump"), (1,"jump"), (1,"touch"), (0,"revised"),
                                    (1,"gap"), (0,"no_baseline"), (1,"unknown_level")]):
        pid = str(501+i)
        symbol = "LAB-STOP-"+str(i+1)
        source = "LAB-1/"+symbol
        setup = start+i*60000
        at = setup+3600000
        sign = 1-2*side
        fill = 10000+sign*3
        kind = "SELL_STOP" if side else "BUY_STOP"
        levels = (Level(1,setup,10000),)
        def quote(ms,distance):
            value = 10000+sign*distance
            return (ms,value,value+2) if side else (ms,value-2,value)

        ticks = [quote(at-100,-1),quote(at,0 if case=="touch" else 1)]
        if case=="revised":
            levels = (Level(1,setup,10010),Level(2,at-500,10000))
            ticks = [quote(at-2000,-1),quote(at-1000,1)]+ticks
        if case=="no_baseline":
            ticks = ticks[1:]
        window = TickWindow(setup)
        window.push(setup,at+80,ticks,partial_ms=at if case=="gap" else None)
        stop = Stop(kind,setup,at+80,levels,source,fill)
        evidence[pid] = (stop,window,case!="unknown_level")
        for leg in (0,1):
            order = str(int(pid)+leg*100)
            done = at+80 if not leg else at+1045
            common = dict(position_id=pid,symbol=symbol,magic="101",reason=3)
            data["order_rows"].append(dict(common,ticket=order,position_by_id="0",
                type=4+side if not leg else 1-side,state=4,time_setup_msc=setup if not leg else at+1000,
                time_done_msc=done,volume_initial="0.1",volume_current=0))
            data["deals"].append(dict(common,ticket=str(1000+int(order)),order=order,entry=leg,
                type=side if not leg else 1-side,time_msc=done,price=price(fill),volume="0.1",
                commission=0,swap=0,fee=0,profit=0))
    data["deals"].append(dict(data["deals"][0],ticket="90000",type=2,profit=100,time_msc=start-1))
    data["orders"] = len(data["order_rows"])
    return data,evidence


def attach(data, evidence):
    if data.get("synthetic") is not True or data.get("profile") != PROFILE:
        raise ValueError("Expected synthetic v2 history")
    model = project(data)
    orders = {r["ticket"]:r for r in data["order_rows"]}
    entries = {r[2]:r for r in model["rows"] if not r[7]}
    reports = {}
    for ticket,(stop,window,complete) in evidence.items():
        order,entry = orders.get(ticket),entries.get(ticket)
        side = {"BUY_STOP":0,"SELL_STOP":1}.get(stop.kind)
        if (side is None or not entry or not order or order["type"] != 4+side
                or order["position_id"] != entry[3] or order["symbol"] != entry[5] or side != entry[6]
                or order["time_setup_msc"] != stop.placed or entry[0] != stamp(stop.first_fill)
                or model["timing"][ticket]["fills"] != 1 or D(entry[11]) != D(price(stop.fill_price))):
            raise ValueError("Stop evidence differs from linked synthetic order")
        result = reconstruct(stop,window,source="LAB-1/"+entry[5],rule_known=True,
                             versions_complete=complete,coverage_verified=True,linked_same_clock=True)
        trigger = result["trigger_quote_ms"]
        reports[ticket] = dict(kind=stop.kind,state=result["state"],source=result["source"],
            level=price(result["level"]),revision=result["revision"],jump=result["jump"],
            waiting=None if trigger is None else trigger-stop.placed,delay=result["observed_ms"],
            trigger=None if trigger is None else stamp(trigger),fill=entry[0],price=entry[11],
            deal=entry[1],setup=stamp(stop.placed),
            levels=[[v.revision,stamp(v.ms),price(v.price)] for v in stop.levels] if complete else [],
            ticks=[] if result["state"]=="unlinked" else [
                [stamp(ms),price(bid),price(ask)] for ms,bid,ask in window.ticks(committed=True)])
    return dict(model,synthetic=True,stops=reports)


def lesson():
    return attach(*sample())
