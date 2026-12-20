import json
from pathlib import Path
import tempfile
import unittest
from dataclasses import replace
from hashlib import sha256

from ops_lab import Gate, Grant, budget, checked_copy, drill, health
from protocol_lab import Inbox, MAX_BODY, accepted, encode, example


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.box=Inbox(":memory:")
        self.addCleanup(self.box.close)
        self.gate=Gate(self.box)
        self.user=Grant("owner","owner",frozenset(["lab"]),1)
        self.agent=Grant("observer-B","agent",frozenset(["lab"]),1)
        self.raw=encode(example())
        self.gate.rotate(self.agent,0)
        self.gate.rotate(self.user,0)

    def test_denies_access_outside_assignment(self):
        for who,action,account,status in [(None,"read","lab",401),(self.user,"read","lab",200),
                (self.user,"ingest","lab",403),(self.agent,"read","lab",403),
                (self.agent,"ingest","other",403),(self.agent,"change_settings","lab",403)]:
            self.assertEqual(self.gate.call(who,action,account,1,self.raw)[0],status)
        other=encode(example()|dict(account="other"))
        self.assertEqual(self.gate.call(self.agent,"ingest","lab",2,other)[0],403)
        self.assertEqual(self.box.db.execute("SELECT COUNT(*) FROM packets").fetchone()[0],0)

    def test_rotation_and_revocation(self):
        new=replace(self.agent,generation=2)
        self.gate.rotate(new,10)
        self.assertEqual(self.gate.call(self.agent,"ingest","lab",11,self.raw)[0],401)
        self.assertTrue(accepted(self.raw,*self.gate.call(new,"ingest","lab",12,self.raw)))
        self.gate.revoke(new.subject,13)
        self.assertEqual(self.gate.call(new,"ingest","lab",14,self.raw)[0],401)
        with self.assertRaises(ValueError):
            self.gate.rotate(self.agent,15)

    def test_boundaries_and_budget_isolation(self):
        oversized=self.raw.ljust(MAX_BODY+1)
        self.assertEqual(self.gate.call(self.agent,"ingest","lab",0,oversized)[0],413)
        exact=self.raw.ljust(MAX_BODY)
        for t in (0,1):
            self.assertTrue(accepted(exact,*self.gate.call(self.agent,"ingest","lab",t,exact)))
        new=replace(self.agent,generation=2)
        self.gate.rotate(new,2)
        self.assertEqual(self.gate.call(new,"ingest","lab",999,exact)[0],429)
        self.assertEqual(self.gate.call(self.user,"read","lab",999)[0],200)
        self.assertEqual(self.gate.call(new,"ingest","lab",1000,exact)[0],200)
        with self.assertRaises(ValueError):
            self.gate.call(new,"ingest","lab",500,exact)

    def test_no_payload_or_external_text_in_audit(self):
        marker="PRIVATE_CANARY"
        self.gate.call(replace(self.agent,subject=marker),marker,marker,0,self.raw)
        code,body=self.gate.call(self.agent,"ingest","lab",1,encode(example()|dict(extra=marker)))
        self.assertEqual((code,body),(422,None))
        self.assertNotIn(marker,json.dumps(self.gate.audit))
        self.assertEqual(self.gate.audit[-1]["status"],422)


class OperationsTests(unittest.TestCase):
    def test_drill(self):
        r=drill()
        self.assertEqual((r["tables"],r["versions"],r["backup_cents"]),(7,101,9700))
        self.assertEqual((r["observed_at_restore"],r["missing"],r["quality"]),(100,5,"partial"))
        self.assertEqual((r["final_cents"],r["residual_gaps"]),(10200,[["ticks",20,30]]))
        self.assertGreaterEqual(r["including_tail_ms"],r["restore_ms"])

    def test_tampered_backup_and_existing_destination(self):
        with tempfile.TemporaryDirectory() as folder:
            src,dst=Path(folder)/"backup",Path(folder)/"restored"
            src.write_bytes(b"damaged")
            with self.assertRaises(ValueError):
                checked_copy(src,dst,sha256(b"before").hexdigest())
            self.assertFalse(dst.exists())
            dst.write_bytes(b"preserve")
            with self.assertRaises(FileExistsError):
                checked_copy(src,dst,sha256(src.read_bytes()).hexdigest())
            self.assertEqual(dst.read_bytes(),b"preserve")

    def test_storage(self):
        self.assertEqual(budget(7,100000,64,90,copies=2),8064000000)
        with self.assertRaises(ValueError):
            budget(7,100000,64,-1)

    def test_weekend_is_per_symbol(self):
        def status(api=True,hb=20,online=True,session="closed",tick=65):
            return health(api,hb,online,session,tick,heartbeat_limit=90,quote_limit=60)
        self.assertEqual(status(),"session_closed")
        self.assertEqual(status(session="active",tick=1),"ticks_fresh")
        self.assertEqual(status(session="unknown"),"no_recent_quotes")
        self.assertEqual(status(tick=1),"schedule_conflict")
        self.assertEqual(status(hb=91),"heartbeat_missing")
        self.assertEqual(status(online=False),"broker_disconnected")
        self.assertEqual(status(api=False),"api_stale")
        self.assertEqual(status(tick=-1),"clock_conflict")


if __name__=="__main__":
    unittest.main()
