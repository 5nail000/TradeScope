"""MATCH-01. Component-level gate for the bounded comparison oracle."""
from hashlib import sha256
import json
from dataclasses import asdict

from deployment_lab import align


def freeze_matches(real, test, tolerance, *, actual, requested, segments):
    """Entry ranges in UTC milliseconds, exclusive right bounds. One verified segment map."""
    if (type(tolerance) is not int or tolerance < 0 or len(actual) != 2 or
            any(a >= b for a,b in (*actual,requested)) or not segments):
        raise ValueError("Invalid coverage")
    if any(a >= b or not label for a,b,label in segments) or any(
            x[1] > y[0] for x,y in zip(segments,segments[1:])):
        raise ValueError("Overlapping or invalid versions")
    nodes = {}
    for side,rows in enumerate((real,test)):
        start,end = actual[side]
        for t in rows:
            key = (side,t.uid)
            if (not t.uid or key in nodes or t.side not in ("BUY","SELL") or t.lots <= 0
                    or t.exited < t.entered or not start <= t.entered < end):
                raise ValueError("Unverified comparison row")
            nodes[key] = t
    graph = {k:set() for k in nodes}
    for l,a in nodes.items():
        if l[0]:
            continue
        for r,b in nodes.items():
            if (r[0] and (a.symbol,a.side) == (b.symbol,b.side)
                    and abs(a.entered-b.entered) <= tolerance):
                graph[l].add(r)
                graph[r].add(l)
    data = ["match-window-v1",tolerance,actual,requested,segments,
            [(k,asdict(nodes[k])) for k in sorted(nodes)]]
    digest = sha256(json.dumps(data,sort_keys=True,default=str).encode()).hexdigest()
    pending = set(nodes)
    components, confirmed = [], []
    while pending:
        stack, group = [min(pending)], set()
        while stack:
            key = stack.pop()
            if key not in pending:
                continue
            pending.remove(key)
            group.add(key)
            stack.extend(graph[key]-group)
        reasons, spans = set(), set()
        series = ([],[])
        for side,uid in sorted(group):
            row = nodes[side,uid]
            series[side].append(row)
            start,end = actual[1-side]
            if row.entered-tolerance < start:
                reasons.add("open_left")
            if row.entered+tolerance >= end:
                reasons.add("open_right")
            segment = next((i for i,(a,b,_) in enumerate(segments) if a <= row.entered < b),None)
            if segment is None:
                reasons.add("unknown_segment")
            else:
                spans.add(segment)
                if row.exited >= segments[segment][1]:
                    reasons.add("spanning_position")
        if len(spans)>1:
            reasons.add("version_boundary")
        if max(map(len,series)) > 10:
            reasons.add("over_limit")
        result = None
        if not reasons:
            result = align(*series,tolerance)
            confirmed.extend(result["pairs"])
        components.append(dict(keys=sorted(group),issues=sorted(reasons),result=result))
    return dict(cut=digest,components=components,pairs=confirmed,
                coverage=tuple(tuple(r) for r in actual),
                shifted=any(tuple(r)!=tuple(requested) for r in actual))
