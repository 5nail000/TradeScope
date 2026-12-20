"""Deterministic LAT-07 scenarios, relative ms and prices in hundredths."""
from dataclasses import replace
import json

from stop_versions import Cut, Level, Stop, reconstruct
from tick_windows import TickWindow, digest

START, END = -3_600_000, 80
SOURCE = "synthetic/session-A/symbol-X"
PROOF = dict(source=SOURCE, rule_known=True, versions_complete=True,
             coverage_verified=True, linked_same_clock=True)


def snapshot(rows, **kwargs):
    window = TickWindow(START)
    window.push(START, END, rows, **kwargs)
    return window


def cases(kind):
    side = 1 if kind == "BUY_STOP" else -1

    def tick(ms, delta, spread=2):
        price = 10000 + side * delta
        return (ms, price-spread, price) if side == 1 else (ms, price, price+spread)

    base = Stop(kind, START, END, (Level(1, START, 10000),), SOURCE, 10000 + 3*side)
    initial = Level(1, START, 10000 + side*10)
    revised = replace(base, levels=(initial, Level(2, -500, 10000)))
    rows = [tick(-2000, -1), tick(-1000, 1), tick(-100, -1), tick(0, 1)]
    history = snapshot(rows)
    out = {}

    def record(label, order, window, **overrides):
        out[label] = reconstruct(order, window, **(PROOF | overrides))

    record("original", base, snapshot(rows[2:]))
    record("touch", base, snapshot([rows[2], tick(0, 0)]))
    record("other_side_only", base, snapshot([rows[2], tick(0, -1, 1)]))
    record("stop_limit", replace(base, kind=kind+"_LIMIT"), history)
    record("revised", revised, history)
    record("final_level_only", base, history)
    record("revision_gap", revised, history, versions_complete=False)
    record("quote_gap", revised, snapshot(rows[:2]+rows[3:], partial_ms=-500))
    record("no_new_baseline", revised, snapshot(rows[:2]+rows[3:]))
    boundary_rows = [tick(-1000, -1), tick(-500, -1), tick(-500, 0), tick(0, 1)]
    same = snapshot(boundary_rows)
    record("same_unknown", revised, same)
    for count in (0, 1, 2):
        edit = Level(2, -500, 10000, Cut(count, digest(same.groups[-500])))
        record(f"same_after_{count}", replace(revised, levels=(initial, edit)), same)

    window = snapshot([rows[0], *rows[2:]])
    record("A", base, window)
    window.push(START, END, rows)
    record("AB", base, window)
    window = TickWindow.restore(window.checkpoint())
    window.push(START, END, [rows[0], *rows[2:]])
    record("ABA_restart", base, window)
    return out


if __name__ == "__main__":
    print(json.dumps({kind: {k: [v["state"], v["observed_ms"], v["jump"]]
                             for k, v in cases(kind).items()}
                      for kind in ("BUY_STOP", "SELL_STOP")}, indent=2))
