"""Synthetic CHECK-02 and WIRE-03 controls."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from archive_lab import Archive, Controls, Read, Scope
from continuity_lab import Continuity, Witness
from protocol_lab import Reject, accepted, encode, parse
from statement_lab import Entry


X=Scope("lab","A","ticks","X","broker_ms")
Y=replace(X,symbol="Y")
DEALS=Scope("lab","A","deals","","utc_ms")
BASE=((100,"99","100",6),(110,"98","99",6),(110,"98","99",6),(140,"101","102",6))


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.controls=Controls()
        self.archive=Archive(self.root/"history.db",self.controls)
        self.addCleanup(lambda: self.archive.close())

    def check_range(self,scope,rows,a=100,b=150,gen=1):
        self.controls.record(scope,a,b,gen,"reference",rows)
        uid,status=self.archive.verify(scope,a,b,Read("one",rows),Read("two",rows))
        self.assertEqual(status,"verified_archive")
        return uid

    def test_equal_empty_reads_are_not_proof(self):
        self.assertEqual(self.archive.verify(X,100,150,Read("one",()),Read("two",()))[1],"unverified")
        self.assertEqual(list(self.archive.missing(X,100,150)),[(100,150)])
        self.check_range(X,())
        self.assertEqual(self.archive.position(X,100,150,True,"100","1")["extremes"],None)
        self.assertEqual(list(self.archive.missing(Y,100,150)),[(100,150)])
        self.assertEqual(list(self.archive.missing(replace(X,account="other"),100,150)),[(100,150)])

    def test_partial_or_ambiguous_millisecond(self):
        self.check_range(X,BASE)
        partial=BASE[:2]+BASE[3:]
        for first,second,expected in [
                (Read("a",BASE,"timeout"),Read("b",BASE),"partial_read"),
                (Read("a",partial,"partial_group"),Read("b",partial),"partial_read"),
                (Read("a",partial),Read("b",partial),"mismatch"),
                (Read("a",BASE),Read("a",BASE),"unstable"),
                (Read("a",partial),Read("b",BASE),"unstable"),
                (Read("a",BASE[::-1]),Read("b",BASE),"invalid")]:
            self.assertEqual(self.archive.verify(X,100,150,first,second)[1],expected)
            with self.assertRaises(ValueError):
                self.archive.position(X,100,150,True,"100","1")
        self.check_range(X,BASE)
        self.assertEqual(len(self.archive.read(X,100,150)[1]),4)

    def test_late_insert_reopens_only_its_partition(self):
        uid=self.check_range(X,BASE)
        self.check_range(X,(),150,160)
        self.check_range(Y,BASE)
        before=self.archive.position(X,100,160,True,"100","1")
        self.assertEqual(before["extremes"],(2,1))
        revised=BASE[:3]+((111,"93","94",6),)+BASE[3:]
        self.controls.record(X,100,150,2,"reference",revised)
        self.assertEqual(list(self.archive.missing(X,100,160)),[(100,150)])
        self.assertEqual(list(self.archive.missing(Y,100,150)),[])
        with self.assertRaises(ValueError):
            self.archive.position(X,100,160,True,"100","1")
        with self.assertRaises(InterruptedError):
            self.archive.verify(X,100,150,Read("c",revised),Read("d",revised),interrupt=True)
        self.archive.close()
        self.archive=Archive(self.root/"history.db",self.controls)
        self.assertEqual(list(self.archive.missing(X,100,160)),[(100,150)])
        self.check_range(X,revised,gen=2)
        after=self.archive.position(X,100,160,True,"100","1")
        self.assertEqual(after["extremes"],(7,1))
        self.assertNotEqual(before["checks"],after["checks"])
        self.assertEqual(self.archive.saved(uid)[-1],list(map(list,BASE)))
        with self.assertRaises(ValueError):
            self.controls.record(X,100,150,1,"reference",BASE)

    def test_control_cannot_be_a_replay_of_the_source(self):
        with self.assertRaises(ValueError):
            self.controls.record(X,100,150,1,"A",BASE)
        self.check_range(X,BASE)
        self.controls.by_range.clear()
        self.assertEqual(list(self.archive.missing(X,100,150)),[(100,150)])
        with self.assertRaises(ValueError):
            self.archive.verify(X,110,160,Read("x",()),Read("y",()))

    def test_balanced_common_omission(self):
        entries=(Entry("1",0,110,"trade",1000),Entry("2",0,120,"trade",-1000))
        self.controls.record(DEALS,100,150,1,"statement",entries)
        self.assertEqual(self.archive.verify(DEALS,100,150,Read("x",()),Read("y",()))[1],"mismatch")
        with self.assertRaises(ValueError):
            self.archive.statement(DEALS,100,100,150)
        self.assertEqual(self.archive.verify(DEALS,100,150,Read("x",entries),Read("y",entries[::-1]))[1],
                         "verified_archive")
        r=self.archive.statement(DEALS,100,100,150)
        self.assertEqual((r["booked_cents"],len(r["rows"])),(0,2))

    def test_wire_restart_delayed_heartbeat_partial_recovery(self):
        lab,who,witness=self.start()
        self.send(lab,who,"old",1,"X",100,110)
        self.send(lab,who,"old",2,"Y",100,110)
        lab=Continuity(self.root/"wire.db",witness)
        lab.register(who,"new",symbols=["X","Y"])
        self.send(lab,who,"new",1,"X",110,150)
        self.send(lab,who,"old",3,"Y",110,150,received=201)
        lab.register(who,"old",symbols=["X","Y"])
        view=lambda name:lab.coverage(who,name,100,150,self.archive,now_ms=205,heartbeat_limit=10)
        self.assertEqual((view("X")["heartbeat"],view("X")["holes"]),("fresh",[]))
        y=view("Y")
        self.assertEqual((y["heartbeat"],y["late"],y["unresolved"]),("missing",1,[(110,150)]))
        self.assertEqual(y["boundaries"],[(110,None,"restart","old")])
        self.send(lab,who,"new",2,"Y",140,150)
        self.assertEqual(view("Y")["unresolved"],[(110,140)])
        self.check_range(X,(),110,120)
        self.assertEqual(view("Y")["unresolved"],[(110,140)])
        self.check_range(Y,(),110,120)
        self.assertEqual(view("Y")["unresolved"],[(120,140)])
        self.check_range(Y,(),120,140)
        self.assertEqual(view("Y")["history"],"archive_reconciled")
        self.assertEqual(view("Y")["holes"],[(110,140)])
        self.controls.record(Y,110,120,2,"reference",((117,"99","100"),))
        self.assertEqual(view("Y")["unresolved"],[(110,120)])

    def start(self):
        witness=Witness()
        lab=Continuity(self.root/"wire.db",witness,provision=True)
        who=lab.assign("lab","A")
        lab.register(who,"old",symbols=["X","Y"])
        return lab,who,witness

    def send(self,lab,who,session,seq,symbol,a,b,*,received=200,formed=199,gap=False):
        payload=dict(stream="ticks",symbol=symbol,clock="broker_ms",until_ms=str(b) if b else None)
        if gap:
            payload.update(from_ms=str(a) if a is not None else None,reason="restart")
        else:
            payload.update(since_ms=str(a) if a is not None else None,formed_ms=str(formed),latest_tick_ms=None)
        event=dict(id="e"+str(seq),seq=str(seq),elapsed_us=str(seq),kind="symbol_gap" if gap else "symbol_health",
                   payload=payload)
        raw=encode(dict(v=2,agent="A",account="lab",assignment=who.assignment,session=session,
                        packet="p"+str(seq),events=[event]))
        ack=lab.ingest(who,raw,received_ms=received)
        self.assertTrue(accepted(raw,200,ack,version=2))
        return raw

    def test_signal_age_not_receipt_age_and_null_start(self):
        lab,who,_=self.start()
        unknown=lab.coverage(who,"Y",100,150,self.archive,now_ms=205,heartbeat_limit=10)
        self.assertEqual(unknown["unresolved"],[(100,150)])
        raw=self.send(lab,who,"old",1,"X",100,150,formed=100)
        lab.ingest(who,raw,received_ms=204)
        self.send(lab,who,"old",2,"X",None,130,gap=True)
        r=lab.coverage(who,"X",100,150,self.archive,now_ms=205,heartbeat_limit=10)
        self.assertEqual((r["heartbeat"],r["signal"]["received_ms"]),("stale",200))
        self.assertEqual(r["boundaries"],[(None,130,"restart","old")])
        self.assertEqual(r["unresolved"],[(100,130)])
        with self.assertRaises(Reject):
            parse(raw,version=1)
        with self.assertRaises(Reject):
            self.send(lab,who,"old",3,"Z",100,150)
        with self.assertRaises(Reject):
            self.send(lab,who,"old",3,"X",150,100)
        with self.assertRaises(Reject):
            lab.register(who,"old",symbols=["X"])
