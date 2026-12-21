"""HISTORY-09. Fixed synthetic plans only. No terminal, files or live alerts."""
from dataclasses import asdict, replace
from decimal import Decimal, InvalidOperation

from latency_cases import blocks
from latency_lab import Cohort, Sample, detect
from order_timing import PROFILE
from tickmill_dashboard import project


def compare(model, plan, metadata, target, magic):
    """Measure projected orders. Deployment and exact timing evidence belong to the fixture."""
    if model.get("synthetic") is not True:
        raise ValueError("Synthetic study only")
    if (not all(isinstance(v, str) and v.strip() for v in asdict(target).values())
            or target.method != "registration_to_first" or target.operation != "market_entry"):
        raise ValueError("Incomplete or unsupported target")
    expected = asdict(target)
    entries = {row[2]: row for row in model["rows"] if row[7] == 0}
    samples, reasons = [], {}
    previous = None
    for block in plan:
        if len(block) != 20:
            raise ValueError("Expected 20 planned slots")
        batch = []
        for ticket in block:
            row = model["timing"][ticket]
            setup = row["setup"]
            if not setup or (previous and setup <= previous):
                raise ValueError("Expected distinct registrations in plan order")
            previous = setup
            entry = entries.get(ticket)
            meta = metadata.get(ticket)
            different = (["context"] if meta is None else
                         [key for key, value in expected.items() if getattr(meta, key) != value])
            # Validate the study labels and the imported operation independently.
            actual = replace(target, symbol=row["symbol"], side=row["side"],
                             lots=row["volume"], operation="market_entry" if entry else "other")
            try:
                if Decimal(actual.lots) == Decimal(target.lots):
                    actual = replace(actual, lots=target.lots)
            except InvalidOperation:
                pass  # An unreadable volume cannot match this plan.
            different.extend(key for key, value in expected.items()
                             if key not in different and getattr(actual, key) != value)
            if row["origin"] != 3 or not entry or entry[4] != magic or entry[9] != magic:
                different.append("owner")
            if row["quality"] != "observed" or row["first_ms"] is None:
                different.append("time")
            if different:
                reasons[ticket] = different
            batch.append(Sample(ticket, None if different else row["first_ms"], meta or actual))
        samples.append(batch)
    windows = list(detect(samples, target))
    for report, block in zip(windows, plan):
        report["orders"] = block
        for item in report["excluded"]:
            item["fields"] = reasons[item["ticket"]]
    return dict(target=asdict(target), magic=magic, windows=windows)


def sample(scenarios):
    """Rebuild LAT-01 controls as synthetic v2 orders and fixed plans."""
    start = 1704099600000  # 2024-01-01 09:00 on the synthetic calendar
    data = dict(synthetic=True, profile=PROFILE, server="Tickmill-Demo", currency="USD", build=0,
                captured="2024-01-05T00:00:00+00:00", positions=[], balance=100,
                equity=100, credit=0, deals=[], order_rows=[])
    studies = {}
    for day, scenario in enumerate(scenarios):
        magic = str(101+day)
        target = Cohort()
        plan, metadata, pings = [], {}, set()
        for block in blocks("shift" if scenario == "unknown" else scenario):
            slots = []
            for sample in block:
                ticket = str(day*1000 + sample.ticket)
                slots.append(ticket)
                source = sample.cohort
                if scenario == "unknown":
                    source = replace(source, version="", settings="", session="")
                metadata[ticket] = source
                pings.add(sample.ping_us)
                setup = start + day*86400000 + (sample.ticket-1)*60000
                for leg in (0, 1):
                    number = ticket if not leg else str(10000+int(ticket))
                    placed = setup + leg*10000
                    filled = placed + (45 if leg else sample.ms)
                    order = dict(ticket=number, position_id=ticket, position_by_id="0",
                                 magic=magic, reason=3, type=leg, state=4, time_setup_msc=placed,
                                 time_done_msc=filled, volume_initial=0.1, volume_current=0, symbol="EURUSD")
                    deal = dict(ticket=str(20000+int(number)), order=number, position_id=ticket,
                                magic=magic, reason=3, type=leg, entry=leg, time_msc=filled,
                                volume=0.1, price=1.1, commission=0, profit=0, swap=0, fee=0, symbol="EURUSD")
                    data["order_rows"].append(order)
                    data["deals"].append(deal)
            plan.append(slots)
        studies[scenario] = (target, magic, plan, metadata, pings)
    data["deals"].append(dict(data["deals"][0], type=2, ticket="90000", time_msc=start-1000, profit=100))
    data["orders"] = len(data["order_rows"])
    return data, studies


def project_study(data, studies):
    if data.get("synthetic") is not True:
        raise ValueError("Synthetic study only")
    model = project(data)
    model.update(synthetic=True, previewOrders=True, studies={})
    for name, (target, magic, plan, metadata, pings) in studies.items():
        result = compare(model, plan, metadata, target, magic)
        result["ping_us"] = next(iter(pings)) if len(pings) == 1 else None
        model["studies"][name] = result
    return model


def study():
    return project_study(*sample(("shift", "isolated", "partial", "unknown")))
