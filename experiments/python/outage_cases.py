"""GRID-04. Trades while a synthetic observer is offline. No fabricated live events."""
from contextlib import closing
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from basket_lab import Frame
from basket_restart import Journal
from flow_lab import START, opened
from grid_flow import LEDGER, deliver, marks, packet, project

OUTAGE = (300,700)
SYMBOLS = ("X","Y")


def missing_quotes(rows, outage=OUTAGE):
    """Retain independently verified fills. Mark the beginning even without a fill."""
    left, right = outage
    if not rows[0].ms < left < right <= rows[-1].ms:
        raise ValueError("Require observed boundaries")
    out = []
    for frame in rows:
        if left <= frame.ms < right:
            frame = replace(frame,quotes={},gaps=SYMBOLS)
        out.append(frame)
    if not any(frame.ms==left for frame in out):
        out.append(Frame(left,{},gaps=SYMBOLS))
    return sorted(out,key=lambda f:f.ms)


def deliver_if_present(box, agent, tag, rows):
    obj = packet(agent,tag,rows)
    if obj["events"]:
        deliver(box,obj)


def exercise(root, outage=OUTAGE, *, secondary=False):
    left,right = outage
    full = marks()
    gap = missing_quotes(full,outage)
    prefix = [r for r in full if r.ms < left]
    suffix = [r for r in full if r.ms >= right]
    opening = tuple(p for p in LEDGER if p.ms < START+left)
    path = root/"grid.db"
    with opened(root) as con, closing(Journal(path)) as j:
        deliver_if_present(con[0],"A","pre",prefix)
        before = project(con,j,"pre",prefix,opening,flat_start=True)
    with opened(root) as con, closing(Journal(path)) as j:
        deliver_if_present(con[0],"A","post",suffix)
        if secondary:
            deliver_if_present(con[0],"B","other",full)
        # A partial page cannot establish an all-account cash value.
        try:
            project(con,j,"partial",gap,opening,flat_start=True,complete=False,outage=outage)
        except ValueError as exc:
            if str(exc)!="Incomplete history":
                raise
        else:
            raise AssertionError("Published unconfirmed history")
        partial = con[2].report("lab",START,START+full[-1].ms+1)[1]
        ledger = tuple(reversed(LEDGER))
        recovered = project(con,j,"cash",gap,ledger,flat_start=True,outage=outage)
    with opened(root) as con, closing(Journal(path)) as j:
        deliver_if_present(con[0],"A","post",suffix)
        replayed = project(con,j,"cash",gap,LEDGER,flat_start=True,outage=outage)
        # The independent quote archive is made available only in the final step.
        prices = project(con,j,"cash",full,LEDGER,flat_start=True,outage=outage)
        if replayed["head"]!=recovered["head"] or replayed["history"]!=recovered["history"]:
            raise AssertionError("Non-idempotent restart")
    return dict(before=before, partial=dict(quality=partial["quality"],cents=partial["cents"]),
                recovered=recovered,replayed=replayed,prices=prices)


def demo():
    with TemporaryDirectory() as folder:
        return exercise(Path(folder))


if __name__=="__main__":
    print(json.dumps(demo(), default=str, indent=2))
