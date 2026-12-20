"""Make an offline replay from the same verifier used by the audit controls."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from archive_lab import Archive, Controls, Read, Scope
from continuity_lab import Continuity, Witness
from history_projection import Projection
from protocol_lab import encode, accepted
from statement_lab import Entry

ROOT=Path(__file__).resolve().parents[1]
DAY=86400000


def samples(root, archive, projection, control):
    witness=Witness()
    path=root/"stream.db"
    lab=Continuity(path,witness,provision=True)
    identity=lab.assign("lab","A")
    session="first"
    lab.register(identity,session,symbols=["X","Y"])
    y=Scope("lab","A","ticks","Y","broker_ms")
    deals=Scope("lab","broker","deals","","utc_ms")
    initial=((100,"99","100"),)
    middle=((115,"98","99"),)
    tail=((125,"100","101"),(140,"101","102"))
    trade=Entry("D",0,10,"trade",profit=2000,commission=-100)
    revised=(trade,replace(trade,revision=1,state="cancelled",profit=0),
             Entry("R",0,DAY+1,"refund",profit=100,related="D"))
    pair=(Entry("U",0,15,"trade",profit=1000),Entry("V",0,16,"trade",profit=-1000))
    hold=Entry("A",0,17,"accrual",commission=-200,cost="K")
    paid=Entry("B",0,DAY,"charge",commission=-200,cost="K")
    original=(trade,*pair,hold,paid)
    updated=(*revised,*pair,hold,paid)

    def send(sid,seq,symbol,left,right,formed):
        item=dict(id="id"+str(seq),seq=str(seq),elapsed_us=str(seq),kind="symbol_health",
                  payload=dict(symbol=symbol,stream="ticks",clock="broker_ms",since_ms=str(left),
                               until_ms=str(right),formed_ms=str(formed),latest_tick_ms=None))
        packet=encode(dict(account="lab",agent="A",session=sid,assignment=identity.assignment,
                           v=2,packet="p"+str(seq),events=[item]))
        ack=lab.ingest(identity,packet,received_ms=formed+1)
        if not accepted(packet,200,ack,version=2):
            raise ValueError("Missing receipt")

    def verify(scope,left,right,rows,generation=1):
        control.record(scope,left,right,generation,"independent",rows)
        result=archive.verify(scope,left,right,Read("a",rows),Read("b",rows))
        if result[1]!="verified_archive":
            raise ValueError(result)

    states=[]
    def snapshot(now,end):
        def view(symbol):
            return lab.coverage(identity,symbol,100,end,archive,now_ms=now,heartbeat_limit=10)
        xview,yview=view("X"),view("Y")
        gaps=list(archive.missing(y,100,end))
        mae=None if gaps else archive.position(y,100,end,True,"100","1")["extremes"][0]
        _,report=projection.verified_report(archive,deals,0,0,2*DAY)
        states.append(dict(x=xview["heartbeat"],y=yview["heartbeat"],late=yview["late"],
                           end=end,holes=yview["holes"],pending=gaps,mae=mae,
                           booked=report["cents"],rows=report.get("rows",[])))

    send(session,1,"X",100,110,101)
    send(session,2,"Y",100,110,102)
    verify(y,100,110,initial)
    verify(deals,0,2*DAY,original)
    snapshot(105,110)

    lab=Continuity(path,witness)
    lab.register(identity,"second",symbols=["X","Y"])
    send("second",1,"X",110,150,200)
    send("first",3,"Y",110,150,201)
    # Both local statements omit the same cancelling pair. The control does not.
    incomplete=(trade,hold,paid)
    archive.verify(deals,0,2*DAY,Read("a",incomplete),Read("b",incomplete))
    snapshot(202,150)

    send("second",2,"Y",140,150,202)
    verify(y,110,120,middle)
    verify(y,140,150,tail[-1:])
    verify(deals,0,2*DAY,original)
    snapshot(204,150)
    verify(y,120,140,tail[:1])
    snapshot(205,150)

    late=((123,"93","94"),tail[0])
    control.record(y,120,140,2,"independent",late)
    control.record(deals,0,2*DAY,2,"independent",updated)
    snapshot(206,150)
    verify(y,120,140,late,2)
    verify(deals,0,2*DAY,updated,2)
    snapshot(207,150)
    return states


def render():
    controls=Controls()
    with TemporaryDirectory() as folder, closing(Archive(":memory:",controls)) as archive, closing(Projection(":memory:")) as projection:
        data=samples(Path(folder),archive,projection,controls)
    raw=json.dumps(data,ensure_ascii=True,separators=(",",":")).replace("<","\\u003c")
    return (ROOT/"web"/"coverage.html").read_text(encoding="utf-8").replace("/*DATA*/",raw)


if __name__=="__main__":
    path=ROOT/"preview"/"TradeScope-Coverage.html"
    path.write_bytes(render().encode())
    print(path.name,path.stat().st_size)
