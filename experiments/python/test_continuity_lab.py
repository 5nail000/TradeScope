"""WIRE-02. Synthetic data only. No listener or real credentials."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from continuity_lab import Continuity, Witness
from protocol_lab import Reject, accepted, encode, example, parse


DEAL = example()["events"][0]["payload"]["deal"]


def wire(who,session="s1",packet="p1"):
    data = example()
    data.update(v=2,agent=who.agent,account=who.account,assignment=who.assignment,
                session=session,packet=packet,events=data["events"][:1])
    return encode(data)


class ContinuityTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.log = self.root/"journal.db"
        self.node = self.root/"node.db"
        self.bound = Witness()
        self.lab = Continuity(self.log,self.bound,provision=True)
        self.a = self.lab.assign("lab","A")
        self.lab.register(self.a,"s1")
        self.raw = wire(self.a)
        self.ref = ("lab","A","s1","e1")

    def test_scoped_evidence_and_repacked_observations(self):
        b = self.lab.assign("lab","B")
        self.lab.register(b,"s1")
        self.lab.register(self.a,"s2")
        refs = []
        for who,sid in ((self.a,"s1"),(b,"s1"),(self.a,"s2")):
            for pid in ("p1","p2","p1"):
                raw = wire(who,sid,pid)
                ack = self.lab.ingest(who,raw)
                self.assertTrue(accepted(raw,200,ack,version=2))
            refs.append(("lab",who.agent,sid,"e1"))
        for _ in range(2):
            self.lab.revise("lab",DEAL,0,"EA1",2000,refs)
        self.lab.restore(self.node)
        self.assertEqual(self.lab.snapshot(self.node,"lab"),([(DEAL,0,"EA1",2000)],[3,3,6]))

    def test_scope_and_revision_rollback(self):
        self.lab.ingest(self.a,self.raw)
        foreign = self.lab.assign("other","A")
        self.lab.register(foreign,"s1")
        self.lab.ingest(foreign,wire(foreign))
        before = self.bound.digest
        for deal,ref in ((DEAL,("other","A","s1","e1")),("77",self.ref),
                         (DEAL,("lab","A","s1","e9"))):
            with self.assertRaises(Reject):
                self.lab.revise("lab",deal,0,"EA1",2000,[self.ref,ref])
            self.assertEqual(self.bound.digest,before)
        with self.assertRaises(Reject):
            self.lab.ingest(self.a,wire(foreign))

    def test_restore_correction_even_if_total_matches(self):
        pending = self.root/"pending"
        pending.write_bytes(self.raw)
        ack = self.lab.ingest(self.a,pending.read_bytes())
        self.assertTrue(accepted(self.raw,200,ack,version=2))
        pending.unlink()
        self.lab.revise("lab",DEAL,0,"EA1",2000,[self.ref])
        self.lab.restore(self.node)
        self.lab.revise("lab",DEAL,1,"EA2",2000,[self.ref])
        with self.assertRaisesRegex(Reject,"unverified coverage"):
            self.lab.snapshot(self.node,"lab")
        self.node.unlink()
        fresh = Continuity(self.log,self.bound)
        fresh.restore(self.node)
        self.assertEqual(fresh.snapshot(self.node,"lab"),([(DEAL,1,"EA2",2000)],[1,2,1]))

    def test_lost_reply_and_rollback(self):
        before = self.bound.digest
        for fault in ("before","after"):
            with self.assertRaises(InterruptedError):
                self.lab.ingest(self.a,self.raw,interrupt=fault)
            self.assertEqual(self.bound.digest==before,fault=="before")
        for _ in range(2):
            reply = self.lab.ingest(self.a,self.raw)
            self.assertTrue(accepted(self.raw,200,reply,version=2))
        self.lab.restore(self.node)
        self.assertEqual(self.lab.snapshot(self.node,"lab")[1],[1,0,1])

    def test_rotation_retains_old_tail(self):
        self.lab.ingest(self.a,self.raw)
        latest = self.lab.change(self.a)
        with self.assertRaises(Reject):
            self.lab.ingest(self.a,self.raw)
        for pid in ("p1","p2"):
            raw = wire(self.a,packet=pid)
            self.assertTrue(accepted(raw,200,self.lab.ingest(latest,raw),version=2))

    def test_reassignment_and_old_backup(self):
        self.lab.ingest(self.a,self.raw)
        self.lab.restore(self.node)
        self.lab.change(self.a,revoke=True)
        new = self.lab.assign("lab","A")
        for raw in (self.raw,wire(self.a,packet="never"),wire(new)):
            with self.assertRaises(Reject):
                self.lab.ingest(new,raw)
        with self.assertRaises(Reject):
            self.lab.register(new,"s1")
        self.lab.register(new,"s2")
        self.lab.ingest(new,wire(new,"s2"))
        stale = Continuity(self.node,self.bound)
        with self.assertRaisesRegex(Reject,"stale journal"):
            stale.ingest(self.a,self.raw)

    def test_revocation_after_parse_before_write(self):
        def revoke(raw,**kwargs):
            packet = parse(raw,**kwargs)
            self.lab.change(self.a,revoke=True)
            return packet
        with patch("continuity_lab.parse",side_effect=revoke):
            with self.assertRaisesRegex(Reject,"denied"):
                self.lab.ingest(self.a,self.raw)
        self.lab.restore(self.node)
        self.assertEqual(self.lab.snapshot(self.node,"lab")[1],[0,0,0])

    def test_missing_authority_blocks_ack_and_recovery(self):
        self.log.unlink()
        with self.assertRaises(Reject):
            self.lab.ingest(self.a,self.raw)
        with self.assertRaises(Reject):
            self.lab.restore(self.node)
        self.assertFalse(self.node.exists())

    def test_profile_and_ack_binding(self):
        with self.assertRaises(Reject):
            self.lab.ingest(self.a,encode(example()))
        ack = self.lab.ingest(self.a,self.raw)
        self.assertFalse(accepted(self.raw,200,ack))
        self.assertFalse(accepted(self.raw,200,encode(dict(json.loads(ack),assignment="2")),version=2))
        for value in (0,"0","01",True,None):
            with self.assertRaises(Reject):
                self.lab.ingest(self.a,encode(dict(json.loads(self.raw),assignment=value)))
