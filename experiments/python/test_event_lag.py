"""Synthetic negative controls for observer timing and external event accounting."""
import unittest

from event_lag import result, percentile, paired, COUNTS, CASES
from observer_replay import replay


class TimingTests(unittest.TestCase):
    def setUp(self):
        self.sent=[(1,1,100,100,4,0),(2,1,101,102,5,0),(3,1,102,102,7,4105)]
        self.got=[(1,1,100,1600,1,0)]

    def test_denominators(self):
        r=result(self.sent,self.got)
        self.assertEqual((r["attempts"],r["rejected"],r["accepted"],r["received"],r["unobserved"]),
                         (3,1,2,1,1))
        self.assertEqual((r["entry_max_ms"],r["copy_p99_us"],r["first_missing"]),(1500,1,2))
        self.assertEqual(r["errors"],{4104:1})
        self.assertIsNone(r["drain_ms"])
        self.assertFalse(r["complete"])

    def test_tail_drains_without_recovering_rejection(self):
        r=result(self.sent,self.got+[(2,1,101,1601,2,0)])
        self.assertEqual(r["drain_ms"],1499)
        self.assertEqual(r["unobserved"],0)
        self.assertFalse(r["complete"])

    def test_unknown_and_duplicate(self):
        for other in ((3,1,102,103,1,0),(4,1,102,103,1,0),self.got[0]):
            with self.assertRaises(ValueError):
                result(self.sent,self.got+[other])
        with self.assertRaises(ValueError):
            result(self.sent+self.sent,self.got)

    def test_clock_and_identity(self):
        for other in ((2,1,101,99,1,0),(2,1,100,102,1,0)):
            with self.assertRaises(ValueError):
                result(self.sent,self.got+[other])

    def test_no_deliveries(self):
        r=result(self.sent,[])
        self.assertIsNone(r["entry_max_ms"])
        self.assertIsNone(r["copy_p99_us"])
        self.assertEqual(r["unobserved"],2)

    def test_nearest_rank(self):
        self.assertEqual(percentile(list(range(100,0,-1)),99),99)

    def test_no_false_paired_control(self):
        trial=dict(pulse="independent",worker_errors=[0]*10,
                   stages=[dict(combined=dict(mode="http_unconfirmed"),
                                split=dict(mode=case)) for case in CASES])
        self.assertEqual(paired([trial]),[])
        for phase,n in enumerate(COUNTS):
            trial["stages"][phase]["combined"]=dict(mode=CASES[phase],io_start_ms=310,inside=n)
        self.assertEqual(paired([trial]),[])


class SaturationTests(unittest.TestCase):
    def test_first_queue_hides_loss(self):
        r=replay()
        self.assertEqual((r["offered"],r["entered"],r["missing"],r["local_seq_gaps"]),(1100,1024,76,0))
        self.assertEqual(r["service_us"],100)
        self.assertGreater(r["max_wait_us"],1_000_000)
        self.assertEqual(r["pre_entry"]["request_rejected"],7)

    def test_history_does_not_restore_sl_or_requests(self):
        for policy in ("oldest","newest"):
            r=replay(evict=policy)
            self.assertEqual(r["history_operations"],400)
            self.assertEqual(r["restored_operations"]+sum(r["unresolved"].values()),76)
            self.assertEqual(r["unresolved"]["sl1"],7)
            self.assertEqual(r["coverage"],"partial")
        self.assertNotEqual(replay()["pre_entry"],replay(evict="newest")["pre_entry"])

    def test_loss_can_move_to_outbox(self):
        safe=replay(split=True)
        small=replay(split=True,buffer=1024)
        self.assertEqual((safe["entered"],safe["delivered"],safe["peak_out"]),(1100,1100,1100))
        self.assertEqual((small["entered"],small["delivered"]),(1100,1024))
        self.assertEqual(small["pre_entry"],{})
        self.assertEqual(sum(small["post_entry"].values()),76)
        self.assertGreater(safe["max_outbox_us"],1_000_000)

    def test_offered_only_when_externally_known(self):
        r=replay(external=False)
        self.assertEqual(r["coverage"],"unknown")
        self.assertIsNone(r["missing"])
        self.assertIsNone(r["max_wait_us"])
        self.assertEqual(replay(role="B")["offered"],600)

    def test_nonblocking_control(self):
        r=replay(hold_us=0)
        self.assertEqual((r["missing"],r["max_wait_us"]),(0,0))
        self.assertEqual(r["coverage"],"complete")
