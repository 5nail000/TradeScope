"""POC-013. Builds synthetic offline views. No real trade data or HTML imports."""
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import random

from latency_cases import blocks
from latency_lab import detect
from money_cases import path

ROOT = Path(__file__).resolve().parents[1]
SEED = 587005
END = date(2026, 12, 18)
NAMES = ("Breakout Pro", "Gold Scalper", "Night Pulse", "Gold Grid", "Orbit Grid", "EUR Scalper",
         "Trend Line", "Momentum", "Range Trader", "Session Pro", "Mean Return", "Index Flow")
SYMBOLS = ("EURUSD","XAUUSD","GBPUSD","XAUUSD","EURJPY","EURUSD",
           "USDJPY","AUDUSD","EURJPY","GBPUSD","USDJPY","US100")
GROUPS = ("speed", "grid", "swing")
FLAGS = ("regular","rollover","spread","mixed","split","gap","reconnect","sl","grid","risk",
         "slippage","cancel","conversion","version","migration","dst","isolated","tester","ticks","shift")


def generate():
    rng = random.Random(SEED)
    rows = []
    def add(day, ea, pnl, mae, delay, flag="regular", *, minute=600, alt=False, opened=False, window=-1):
        version = 2 if ea in (1, 6, 7) and day >= 75 else 1
        rows.append(dict(account=int(alt), day=day, ea=ea, symbol=SYMBOLS[ea], group=0 if ea<3 else 1 if ea<5 else 2,
                         version=version, preset=version, minute=minute, profit=pnl, mae=mae, ms=delay,
                         flag=flag, side=int(flag=="ticks" or (flag not in ("shift","split") and len(rows)%2)),
                         opened=opened, window=window, ping=32, spread=96 if flag in ("sl","spread") else 12,
                         slip=54 if flag=="slippage" else rng.randrange(-4, 9),
                         witnesses=1 if flag in ("reconnect","gap") else 2,
                         raw_id="PRIVATE_TICKET_"+str(len(rows)), private="PRIVATE_MARK_"+str(ea)))
    for day in range(120):
        if (END - timedelta(days=119-day)).weekday() >= 5:
            continue
        for ea in range(12):
            if rng.randrange(5) == 0:
                continue
            gain = rng.randrange(-5400, 7700)
            risk = rng.randrange(500, 10100)
            delay = rng.randrange(24, 84)
            flag = "regular"
            if ea == 1:
                gain, risk = rng.randrange(-450, 2250), rng.randrange(500, 1800)
            if ea == 8:
                gain = 1450 if day % 13 else -8600
                risk = rng.randrange(13000, 38000)
            if ea in (3,4):
                gain, risk = rng.randrange(100, 1600), rng.randrange(10000, 43000)
            if ea == 6 and day >= 75:
                gain, risk, flag = gain + 1650, risk*3, "version"
            if ea == 2 and day % 3 == 0:
                flag, delay = "rollover", 443
            if ea == 0 and day % 4 == 0:
                flag = "slippage"
            add(day, ea, gain, max(-gain, risk), delay, flag, minute=1438 if flag=="rollover" else 570+ea*32)
        add(day, 7, rng.randrange(-4000, 5000), 5700, 56, alt=True)
    for i, flag in enumerate(("spread","mixed","split","gap","reconnect","sl","slippage","cancel",
                              "conversion","migration","dst","isolated","tester")):
        day = 119-i//4
        pnl = dict(cancel=0, conversion=5500, sl=-6400).get(flag, 1330)
        delay = dict(isolated=1000, split=20, gap=None).get(flag, 54)
        add(day, 1 if flag=="mixed" else i%3, pnl, None if flag=="gap" else 7400, delay, flag,
            minute=710+i*4)
    for j in range(6):
        add(119, 3, 1040+j*90, 12200+j*3000, 72+j, "grid", minute=885)
    add(119, 1, 12000, 5000, 53, "ticks", minute=601)
    add(119, 1, -14300, 23900, 63, "risk", opened=True, minute=944)
    for i, block in enumerate(blocks("shift")):
        for sample in block:
            add(119, 0, rng.randrange(-740, 930), 1250, sample.ms, "shift", minute=945+sample.ticket, window=i)
    return sorted(rows, key=lambda x:(x["day"], x["minute"]))


def project(source, restricted=False):
    """Build only from lab codes. Never copy free text, identifiers or private fields."""
    records = []
    for r in source:
        if restricted and (r["account"] != 0 or r["group"] != 0):
            continue
        if not (0 <= r["ea"] < len(NAMES) and r["flag"] in FLAGS and r["account"] in (0,1)
                and r["group"] == (0 if r["ea"]<3 else 1 if r["ea"]<5 else 2)):
            raise ValueError("Invalid lab identity")
        keys = "account day ea group version preset minute profit mae ms side opened window ping spread slip witnesses".split()
        if any(type(r[k]) not in (int,bool) and not (k in ("mae","ms") and r[k] is None) for k in keys):
            raise ValueError("Unexpected value in export")
        public = {k:r[k] for k in keys}
        public.update(id=f"P{len(records)+1:04}", flag=r["flag"], symbol=SYMBOLS[r["ea"]])
        records.append(public)
    windows = list(detect(blocks("shift")))
    for w in windows:
        del w["tickets"]
        for limit in (500,1000):
            key = f"at_least_{limit}"
            # Only the fraction belongs in this legacy preview, never per-order IDs.
            w[key] = {"fraction": w[key]["fraction"]}
    return dict(seed=SEED, report=restricted, end=END.isoformat(), names=NAMES[:3] if restricted else NAMES,
                rows=records, windows=windows, tickPath=[int(x*100) for x in path()["path"]])


def render(data):
    template = (ROOT/"web"/"preview.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    return template.replace("/*DATA*/", payload)


def build(folder):
    folder.mkdir(exist_ok=True, parents=True)
    source = generate()
    for limited, name in [(False,"TradeScope"),(True,"TradeScope-Report")]:
        data = project(source, limited)
        html = render(data)
        if "PRIVATE_" in html:
            raise ValueError("Leaked private field")
        out = folder/(name+".html")
        out.write_bytes(html.encode())
        print(name, len(data["rows"]), sum(r["profit"] for r in data["rows"] if not r["opened"]),
              out.stat().st_size, sha256(out.read_bytes()).hexdigest()[:16])


if __name__ == "__main__":
    build(ROOT/"preview")
