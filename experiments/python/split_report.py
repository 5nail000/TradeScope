"""Measure whether tick collection progresses during blocked local HTTP requests."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

from load_report import rows, stats
from loopback_report import report as delivery_report


def publications(folder):
    packets = {}
    for path in folder.glob("ok_*.txt"):
        i, t, n = map(int, path.read_text(encoding="ascii").split(":"))
        if i in packets or path.name != f"ok_{i}.txt" or min(i, t, n) < 0:
            raise ValueError("Invalid queue entry")
        packets[i] = (t, n)
    return packets


def queue_stats(packets, trace, collector):
    sent, ack = {}, {}
    timeline, ages = [], []
    attempts = defaultdict(list)
    for t, body, ordinal, status, error, us, success in trace:
        if int(t) < 0:
            continue
        mode, seq, ticks = body.split(":")
        seq, t = int(seq), int(t)
        sent[seq] = int(ticks)
        end = t + int(us)/1000
        attempts[seq].append((mode, t, end, int(status), success == "true"))
        if success == "true":
            ack[seq] = end

    stream, total = {}, 0
    for t, count, gap in collector:
        total += count
        stream[t] = total
    matched = 0
    for seq, (t, ticks) in sorted(packets.items()):
        if seq in ack and sent.get(seq) == ticks == stream.get(t) and t <= ack[seq]:
            matched += 1
            ages.append(round(ack[seq]-t, 3))
        timeline.append((t, 1))
        if seq in ack:
            timeline.append((ack[seq], -1))
    peak = depth = 0
    for _, change in sorted(timeline, key=lambda pair: (pair[0], -pair[1])):
        depth += change
        peak = max(peak, depth)

    windows = []
    for seq, series in sorted(attempts.items()):
        kind, start, finish, code, success = series[0]
        if kind not in ("delay2000", "offline"):
            continue
        # End the offline window at the first successful retry's start.
        until = series[-1][1] if kind == "offline" else finish
        inside = [(t, count, gap) for t, count, gap in collector if start < t < until]
        outstanding = [i for i, (t, _) in packets.items()
                       if t <= until and ack.get(i, float("inf")) > until]
        drain = (max(ack[i] for i in outstanding) - until
                 if outstanding and all(i in ack for i in outstanding) else None)
        windows.append(dict(seq=seq, kind=kind, duration_ms=round(until-start, 3),
                            attempts=len(series), first_code=code, first_ack=success,
                            recovered=series[-1][4], collector_calls=len(inside),
                            backlog_at_retry=len(outstanding),
                            backlog_ack_ms=round(drain, 3) if drain is not None else None,
                            ticks=sum(c for _, c, _ in inside),
                            published=sum(start < t < until for t, _ in packets.values()),
                            max_gap_us=max((g for _, _, g in inside), default=None)))
    return dict(files=len(packets), matched=matched, peak_unconfirmed=peak,
                pending=depth, age_ms=stats(ages), windows=windows,
                aligned=(matched == len(packets) and set(packets) == set(ack) == set(sent)))


def report(folder, cpu, database, previous):
    result = delivery_report(folder, cpu, database, previous, split=True)
    records = [row for row in rows(folder / "load_1.tsv") if row[0] == "sample"]
    events = [(int(row[2]), int(row[5]), int(row[3])) for row in records]
    packets = publications(folder)
    published = {t for t, _ in packets.values()}
    q = queue_stats(packets, rows(folder / "http.tsv"), events)
    for emitted, key in ((True, "publish_work_us"), (False, "other_work_us")):
        q[key] = stats(int(row[4]) for row in records
                       if int(row[1]) < 3 and (int(row[2]) in published) == emitted)
    q["pending_files"] = len(list(folder.glob("pending_*.txt")))
    q["staging"] = (folder / "stage.tmp").exists()
    result["queue"] = q
    result["verified"] = (
        result["exact"] and result["monotonic"] and result["tick_balance"] and result["heartbeat"]
        and all(p["replay_matches"] and not p["errors"] and not p["offline"] for p in result["phases"])
        and q["aligned"] and q["files"] == 901 and q["pending_files"] == 0 and not q["staging"]
        and all(not result[name]["errors"] and not result[name]["disconnected"]
                for name in ("probe_drain", "sender_drain", "workers_drain", "control_drain"))
        and [v["seq"] for v in q["windows"]] == [30, 100, 330, 400, 630, 700]
        and all(w["recovered"] and not w["first_ack"] and w["collector_calls"] > 0
                and w["published"] > 0 and w["ticks"] > 0
                and w["kind"] == ("offline" if w["seq"] % 300 == 100 else "delay2000")
                and w["duration_ms"] >= (90000 if w["kind"] == "offline" else 950)
                for w in q["windows"]))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("folder", "cpu", "database", "previous"):
        parser.add_argument(name, type=Path)
    print(json.dumps(report(**vars(parser.parse_args())), indent=2))
