"""WARM-13. Validate timing boundaries and an independent writer's rotation evidence."""
from hashlib import sha256
from statistics import median

from queue_report import check
from scale_report import FIRST, LAST


def rotation(path, ref, marker, history, attempts):
    tag = "1_0_0"
    for name in ("probe", "accessible", "rotate"):
        marker(name, tag)
    marker("rotated", tag + ":denied:2")
    symbol = next(iter(ref))
    body = (path / f"data_{tag}.tsv").read_bytes()
    check(body == "".join("\t".join(row)+"\r\n" for row in ref[symbol]).encode("ascii"),
          "Discarded bytes differ")
    n = len(ref[symbol])
    marker("offer_"+tag, f"{tag}:{symbol}:{FIRST}:{LAST}:{n}:{sha256(body).hexdigest().upper()}")
    check(len(history) >= 4 and [e[0] for e in history[:4]] == ["round", "grant", "discard", "round"],
          "Missing discard before restart")
    start, grant, discard, restart = history[:4]
    check(start[2:] == (1,-1,-1,0) and grant[2:] == (1,0,0,0) and discard[2:] == (1,0,0,5)
          and restart[2:] == (2,-1,-1,0), "Unexpected rotation")
    a = attempts.get((1,0))
    check(a and a["slot"] == 0 and a["status"] == "candidate" and
          grant[1] <= a["enter"] <= a["read"] <= a["decision"] <= a["leave"] <= discard[1],
          "Unexpected discarded owner")


def extract(path, ref, mode, marker, history, attempts):
    race = mode == 3
    if race:
        rotation(path, ref, marker, history, attempts)
    else:
        check(not any((path / (key+".txt")).exists() for key in
                      ("probe", "accessible", "rotate", "rotated")), "Unexpected rotation evidence")
    events, holds, totals, payloads, waits = [], [], [], [], []
    pos = 0
    while pos < len(history):
        row = history[pos]
        events.append(row)
        pos += 1
        if row[0] not in ("accept", "reject") and not (race and pos == 4):
            continue
        discarded = race and pos == 4
        decision = events[-2]
        check(decision[0] == ("discard" if discarded else "verify"), "Missing verification")
        timing = history[pos:pos+4]
        check([t[0] for t in timing] == ["before", "payload", "wait", "after"] and
              all(t[2:5] == decision[2:5] and t[5] >= 0 for t in timing), "Wrong timing sequence")
        pos += 4
        before, payload, wait, after = (t[5] for t in timing)
        if discarded:
            continue  # The explicit handshake adds an artificial wait.
        check(after >= decision[5], "Verification longer than its section")
        locked = mode == 4
        total = before + after + (payload + wait if locked else 0)
        holds.append(total if locked else max(before, after))
        totals.append(total)
        payloads.append(payload)
        waits.append(wait)
    check(len(holds) == len(attempts) - int(race) and holds, "Missing timings")
    return events[3:] if race else events, dict(
        discarded=int(race), hold_median_us=median(holds), hold_max_us=max(holds),
        total_locked_median_us=median(totals), payload_median_us=median(payloads),
        reacquire_median_us=median(waits) if mode != 4 else None,
        reacquire_max_us=max(waits) if mode != 4 else None)
