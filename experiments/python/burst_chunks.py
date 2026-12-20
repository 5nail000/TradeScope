"""BURST-04. Fixed useful detail payload, varying frame size. Offline only."""
from collections import Counter
import json
from random import Random

from burst_buffer import Frame
from burst_parallel import run
from delivery import DETAIL, HEADER, HEARTBEAT, SMALL, TRADE
from stage_report import check


SIZES = (64, 16, 4)
PAYLOAD = Random(79).randbytes(128 * 1024)
PROFILES = ((1024, "clean", DETAIL), (2048, "clean", DETAIL),
            (2048, "mixed", DETAIL), (2048, "mixed", TRADE))


def chunks(kib):
    check(type(kib) is int and kib in SIZES, "Unexpected chunk size")
    step = kib * 1024
    return [Frame(DETAIL, n, HEADER.pack(n, DETAIL)+PAYLOAD[i:i+step])
            for n, i in enumerate(range(0, len(PAYLOAD), step), 1)]


def numbers(values):
    """Retain exact IDs compactly. Ranges include both ends."""
    spans = []
    for value in values:
        if spans and spans[-1][1]+1 == value:
            spans[-1][1] = value
        else:
            spans.append([value, value])
    return spans


def accounting(details, trace, result):
    parts = [p.raw[HEADER.size:] for p in details]
    check(b"".join(parts) == PAYLOAD and len(set(map(len, parts))) == 1
          and all(p.lane == DETAIL and p.number == n and HEADER.unpack_from(p.raw) == (n, DETAIL)
                  for n, p in enumerate(details, 1)), "Changed or misordered input")
    calls = trace["attempts"]
    initial = calls[0][0]
    check(initial.lane.decode() == result["held"] and initial.number == 1,
          "Unexpected delayed frame")
    retry = [initial] if result["lost_ack"] else []
    sent = trace["sent"]
    check(Counter(p for p, _ in calls) == Counter(sent+retry), "Unexpected attempts or changed retry")
    check(all(type(n) is int and n > 0 for _, n in calls), "Missing reply size")
    check(sum(p.lane == HEARTBEAT for p, _ in calls) == 3, "Missing heartbeat")
    delivered = [p for p in sent if p.lane == DETAIL]
    check(delivered == details[:len(delivered)] and len(delivered)+result["evicted"] == len(details),
          "Wrong detail prefix")
    detail_calls = [(p, n) for p, n in calls if p.lane == DETAIL]
    check([p for p, _ in detail_calls] == [p for p in retry if p.lane == DETAIL]+delivered
          and all(n == 32 for _, n in detail_calls), "Wrong detail order or receipt")
    payload = sum(len(p.raw)-HEADER.size for p in delivered)
    repeated = sum(len(p.raw)-HEADER.size for p in retry if p.lane == DETAIL)
    framing = len(detail_calls)*HEADER.size
    replies = sum(n for _, n in detail_calls)
    check(sum(len(p.raw) for p, _ in detail_calls) == payload+repeated+framing,
          "Unbalanced detail bytes")
    check(len(trace["overflow"]) == result["overflow_gaps"]
          and len(trace["lost_sl"]) == result["missing_sl"]
          and set(trace["overflow_sl"]) == set(trace["overflow"]).intersection(trace["lost_sl"]),
          "Incorrect gap attribution")
    return dict(prepared=len(details), queued_headers=len(details)*HEADER.size,
                delivered_bytes=payload, evicted_bytes=len(PAYLOAD)-payload,
                detail_attempts=len(detail_calls), detail_retry_bytes=repeated,
                detail_headers=framing, detail_replies=replies,
                attempts=len(calls), retries=len(retry),
                retry_body_bytes=sum(len(p.raw) for p in retry),
                all_body_bytes=sum(len(p.raw) for p, _ in calls),
                generated_reply_bytes=sum(n for _, n in calls),
                overflow_ids=numbers(trace["overflow"]), overflow_sl_ids=numbers(trace["overflow_sl"]),
                overflow_sl=len(trace["overflow_sl"]))


def trial(size, mode, held, kib, loss):
    trace = {}
    details = chunks(kib)
    result = run(SMALL, mode, held, loss, size=size, details=details, trace=trace)
    return dict(size=size, chunk_kib=kib, **result, **accounting(details, trace, result))


def pair(size, mode, held, kib):
    normal, retry = [trial(size, mode, held, kib, loss) for loss in (False, True)]
    varying = {"producer_ms", "wait_ms", "lost_ack", "detail_attempts", "detail_retry_bytes",
               "detail_headers", "detail_replies", "attempts", "retries", "retry_body_bytes",
               "all_body_bytes", "generated_reply_bytes"}
    check(all(normal[k] == retry[k] for k in normal if k not in varying),
          "Retry changed delivery outcome")
    check(retry["attempts"] == normal["attempts"]+1 and
          retry["all_body_bytes"] == normal["all_body_bytes"]+retry["retry_body_bytes"]
          and retry["detail_attempts"] == normal["detail_attempts"]+int(held == DETAIL),
          "Incorrect retry cost")
    if held == DETAIL:
        check(retry["detail_retry_bytes"] == kib*1024 and
              retry["generated_reply_bytes"] == normal["generated_reply_bytes"]+32,
              "Wrong lost detail ACK")
    return normal, retry


def matrix():
    return [r for profile in PROFILES for kib in SIZES for r in pair(*profile, kib)]


if __name__ == "__main__":
    print(json.dumps(matrix(), indent=2))
