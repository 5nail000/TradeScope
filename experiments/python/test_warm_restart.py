"""Synthetic schedule only. No timing claims about MetaTrader."""
import unittest
from warm_restart import fixture, scenario, LEDGER


class WarmTests(unittest.TestCase):
    def test_partial_and_full(self):
        stages=scenario()
        self.assertIsNone(stages["changed"]["booked"])
        self.assertEqual(stages["grid"]["total"],-186)
        self.assertEqual(stages["grid"]["drawdown"],336)
        self.assertEqual(stages["portfolio"]["booked"],130)
        self.assertIsNone(stages["portfolio"]["drawdown"])
        self.assertEqual(stages["ready"]["total"],-246)
        self.assertEqual(stages["ready"]["drawdown"],516)

    def test_warm_does_not_count_as_capture(self):
        obs,p=fixture()
        obs.finish_history(obs.begin_history(),LEDGER,complete=True)
        for i,k in enumerate(("X","Y")):
            obs.finish_read(obs.next_read(i),i,p[k])
            self.assertFalse(obs.sources[k].quotes)
        self.assertIsNone(obs.status()["total"])
        obs.finish_read(obs.next_read(5),7,{300:p["X"][300]})
        self.assertEqual(obs.sources["X"].reason,"partial")
        obs.finish_read(obs.next_read(9),10,p["Y"])
        self.assertEqual(obs.status([{"Trend"}])["total"],-60)
        self.assertIsNone(obs.status()["total"])
        self.assertIsNone(obs.next_read(1006))
        obs.finish_read(obs.next_read(1007),1010,p["X"])
        self.assertEqual(obs.status()["total"],-246)

    def test_backoff_completion_clock_and_wrong_response(self):
        obs,p=fixture()
        token=obs.next_read(0)
        with self.assertRaises(ValueError):
            obs.next_read(10)
        with self.assertRaises(ValueError):
            obs.finish_read(("other",*token[1:]),11,p["X"])
        obs.finish_read(token,3000,p["X"],error=True)
        self.assertEqual(obs.sources["X"].retry_at,4000)
        obs.finish_read(obs.next_read(3001),3002,p["Y"])
        obs.finish_read(obs.next_read(3003),3004,p["Y"])
        for n in (2,4,8,16,30,30):
            now=obs.sources["X"].retry_at
            request=obs.next_read(now)
            obs.finish_read(request,now+1,{})
            self.assertEqual(obs.sources["X"].retry_at-now-1,1000*n)
        self.assertEqual(obs.sources["Y"].reason,"ready")

    def test_duplicate_and_conflict(self):
        obs,_=fixture()
        obs.observe("demo",1,"6")
        token=obs.begin_history()
        obs.observe("demo",1,"6")
        self.assertTrue(obs.finish_history(token,LEDGER,complete=True))
        with self.assertRaisesRegex(ValueError,"conflicting"):
            obs.observe("demo",1,"7")
        self.assertFalse(obs.finish_history(token,LEDGER,complete=True))
        self.assertIsNone(obs.status()["booked"])

    def test_burst_during_read_and_buffer_limit(self):
        for size in (256,1024,2048,2049):
            obs,p=fixture()
            token=obs.begin_history()
            read=obs.next_read(0)
            for i in range(size):
                obs.observe("demo",i+1,str(6+i%4))
            obs.finish_read(read,5000,p["X"])
            self.assertFalse(obs.finish_history(token,LEDGER,complete=True))
            self.assertTrue(obs.finish_history(obs.begin_history(),LEDGER,complete=True))
            self.assertEqual(obs.status()["booked"],130)
            self.assertEqual(obs.status()["notification_gaps"],max(0,size-2048))
            self.assertEqual(len(obs.recent),min(size,2048))

    def test_incomplete_history_and_foreign_ticket(self):
        obs,_=fixture()
        self.assertFalse(obs.finish_history(obs.begin_history(),LEDGER,complete=False))
        with self.assertRaises(ValueError):
            obs.observe("other",1,"6")
        obs.observe("demo",1,"unconfirmed")
        self.assertFalse(obs.finish_history(obs.begin_history(),LEDGER,complete=True))
        self.assertIsNone(obs.status()["booked"])


if __name__=="__main__":
    unittest.main()
