"""FLOW-02. Link the synthetic GRID-01 replay to confirmed FLOW-01 amounts."""
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from basket_cases import frames
from basket_restart import Journal, confirmed, digest, pack
from flow_lab import ACCOUNT, GROUPS, START, current, opened, reconcile
from history_projection import Posting, body
from protocol_lab import Principal, accepted, encode
from restart_cases import POLICY, revised

# Hand-checked history. Position keys on the synthetic wire are numeric.
POSITIONS = {"B1":"11", "B2":"12", "S1":"13", "T1":"14"}
TRADES = (
    ("1", 0, "11", 0, True), ("2", 0, "13", 0, True), ("3", 0, "14", 0, True),
    ("4", 100, "12", 0, True), ("5", 300, "11", 2400, False),
    ("6", 500, "11", -6000, False), ("7", 580, "12", 12000, False),
    ("8", 800, "13", 5000, False), ("9", 800, "14", 2000, False),
)
LEDGER = tuple(Posting(ticket, 0, START+ms, "trade", cents, "1"+ticket, position,
                       GROUPS if position!="14" else ("author",), opening)
               for ticket,ms,position,cents,opening in TRADES)
AMENDED = tuple(replace(p, revision=1, cents=2100) if p.ticket=="5" else p for p in LEDGER)
PROFILE = replace(POLICY, account=ACCOUNT)


def marks():
    return [replace(row, fills=tuple(replace(f, account=ACCOUNT) for f in row.fills))
            for row in frames()]


def packet(agent, tag, rows):
    events = []
    for row in rows:
        for f in row.fills:
            events.append(dict(id="d"+f.ticket, seq=f.ticket, kind="deal_ref",
                               elapsed_us=str(1000*row.ms+int(f.ticket)),
                               payload=dict(order="1"+f.ticket, position=POSITIONS[f.position],
                                            deal=f.ticket, lots=str(f.lots), broker_ms=str(START+row.ms))))
    return dict(v=1, account=ACCOUNT, agent=agent, session="run-1", packet=tag, events=events)


def deliver(box, obj, *, interrupt=None):
    raw = encode(obj)
    ack = box.commit(Principal(ACCOUNT,obj["agent"]),raw,interrupt=interrupt)
    if not accepted(raw,200,ack):
        raise ValueError("Invalid receipt")


def check_inputs(box, rows, ledger):
    """Fixed test clock. Never infer UTC or owner from a live deal_ref."""
    postings = {p.ticket:p for p in ledger}
    fills = {}
    evidence = {}
    for row in rows:
        sources = []
        for f in row.fills:
            p = postings.get(f.ticket)
            if (not p or f.account != ACCOUNT or p.state != "active" or p.kind != "trade"
                    or p.position != POSITIONS.get(f.position) or p.ms != START+row.ms
                    or p.opening != (f.entry=="in") or p.cents != 100*(f.profit+f.charges)):
                raise ValueError("Fill and verified history disagree")
            if f.ticket in fills and fills[f.ticket] != f:
                raise ValueError("Inconsistent fill")
            fills[f.ticket] = f
            sources.append(body(p))
        evidence[row.ms] = digest(pack(sorted(set(sources))))
    if fills.keys()!=postings.keys() or len(ledger)!=len(fills):
        raise ValueError("Incomplete history")
    for raw, in box.db.execute("SELECT body FROM observations WHERE account=?", (ACCOUNT,)):
        item = json.loads(raw)
        if item["kind"] != "deal_ref":
            raise ValueError("Expected deal references")
        ref = item["payload"]
        key = ref["deal"]
        if (key not in fills or Decimal(ref["lots"])!=fills[key].lots
                or int(ref["broker_ms"])!=postings[key].ms):
            raise ValueError("Observation does not match the confirmed fill")
    return evidence


def project(connection, journal, job, rows, ledger, *, flat_start, complete=True, outage=None):
    box, store, history = connection
    stop = START+rows[-1].ms+1
    if not complete:
        reconcile(box,store,history,job,(),complete=False,stop=stop)
        raise ValueError("Incomplete history")
    evidence = check_inputs(box,rows,ledger)
    manifest = confirmed(PROFILE,rows,flat_start=flat_start,sources=evidence)
    manifest.links()
    recovered = set()
    if outage is not None:
        left, right = outage
        if not 0 <= left < right <= stop-START:
            raise ValueError("Invalid outage window")
        observed = {json.loads(raw)["payload"]["deal"] for raw, in box.db.execute(
            "SELECT body FROM observations WHERE account=?", (ACCOUNT,))}
        recovered = {p.ticket for p in ledger
                     if START+left <= p.ms < START+right and p.ticket not in observed}
        for stream in ("live_deal_ref","live_ticks"):
            history.add_gap(ACCOUNT,stream,START+left,START+right)
    key, report = reconcile(box,store,history,job,ledger,complete=True,stop=stop,history_only=recovered)
    if not current(report,ledger,stop=stop) or report["missing_open"]:
        raise ValueError("Stale or incomplete projection")
    journal.record(rows)
    result = journal.resume(manifest,save=True)
    last = result.report["timeline"][-1]
    booked = sum(x["booked"] for x in last["owners"].values())
    if 100*booked != report["cents"]:
        raise ValueError("Reconciliation failed")
    return dict(observations=store.snapshot(ACCOUNT)["observed_deals"],
                history_only=sorted(recovered), source_gaps=report["gaps"],
                deals=len(report["inputs"]), booked=booked, total=last["total"],
                drawdown=result.report["portfolio"]["drawdown"], restored=result.restored,
                applied=result.applied, history=key, head=result.head)


def scenario():
    rows = marks()
    with TemporaryDirectory() as folder:
        root = Path(folder)
        db = root/"grid.db"
        first = packet("A","prefix",rows[:4])
        with opened(root) as con, closing(Journal(db)) as journal:
            deliver(con[0],packet("A","open",rows[:3]))
            project(con,journal,"open",rows[:3],LEDGER[:4],flat_start=True)
            deliver(con[0],first)
            before = project(con,journal,"prefix",rows[:4],LEDGER[:5],flat_start=True)
            try:
                deliver(con[0],packet("B","full",rows),interrupt="after")
            except InterruptedError:
                pass
        with opened(root) as con, closing(Journal(db)) as journal:
            deliver(con[0],first)
            deliver(con[0],packet("B","full",rows))
            deliver(con[0],packet("A","last",rows[4:]))
            base = project(con,journal,"all",rows,LEDGER,flat_start=True)
            amended = project(con,journal,"amended",revised(rows),AMENDED,flat_start=True)
        with opened(root) as con, closing(Journal(db)) as journal:
            repeated = project(con,journal,"amended",revised(rows),AMENDED,flat_start=True)
        return dict(before=before,resumed=base,amended=amended,repeated=repeated)


if __name__=="__main__":
    print(json.dumps(scenario(),default=str,indent=2))
