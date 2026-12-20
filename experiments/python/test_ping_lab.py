"""LAT-02 synthetic controls. No terminal, credentials or real network calls."""
import csv
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from latency_lab import Boundary, Sample, execution, hidden_cases, interval, window, Cohort, detect
from ping_lab import Reading, Stream, capture, summarize


A=Stream("LAB","A","S1")


def readings():
    return [Reading(A,i+1,i*250000,i*250000+5,True,3200) for i in range(100)]


def stats(rows,now=24750005):
    return summarize(rows,A,now,cadence_us=250000,max_read_age_us=500000)


class PingTests(unittest.TestCase):
    def test_equal_values_are_not_replays_or_a_probe_count(self):
        r=stats(readings())
        self.assertEqual((r["valid"],r["distinct_values"],r["replays"]),(100,1,0))
        self.assertEqual((r["p50_read_ms"],r["p95_read_ms"],r["last_read_ms"]),(3.2,3.2,3.2))
        for field in ("probe_count","probe_time_us","probe_age_us","probe_p95_ms"):
            self.assertIsNone(r[field])

    def test_exact_replay_conflict_and_missing_sequence(self):
        rows=readings()
        del rows[39]
        r=stats(rows[::-1]+[rows[-1]])
        self.assertEqual((r["valid"],r["replays"],r["gaps"][0]["missing"]),(99,1,1))
        with self.assertRaisesRegex(ValueError,"Conflicting"):
            stats(rows+[replace(rows[-1],value_us=4200)])

    def test_no_session_or_terminal_leakage(self):
        last=readings()[-1]
        other=[replace(last,stream=replace(A,**{key:"other"})) for key in ("account","agent","session")]
        self.assertEqual(stats(other)["state"],"no_read")
        self.assertEqual(stats(other+[last])["reads"],1)
        self.assertEqual(stats([last],last.read_us)["state"],"no_read")
        self.assertIsNone(stats(other)["p50_read_ms"])

    def test_raw_history_retained_but_not_current(self):
        a,b=readings()[:2]
        for last,state in ((replace(b,connected=False),"disconnected"),
                           (replace(b,error=1),"read_error"),(replace(b,value_us=-1),"read_error")):
            r=stats([a,last],last.end_us)
            self.assertEqual((r["state"],r["valid"],r["last_read_ms"]),(state,1,None))
        r=stats([a,b])
        self.assertEqual(r["state"],"stale_read")
        self.assertIsNone(r["last_read_ms"])
        self.assertEqual(r["last_raw_us"],3200)
        self.assertIsNone(r["probe_age_us"])

    def test_percentiles_are_over_reads(self):
        rows=[replace(r,value_us=r.seq*1000) for r in readings()]
        r=stats(rows)
        self.assertEqual((r["p50_read_ms"],r["p95_read_ms"]),(50.5,95))
        self.assertEqual(stats([replace(rows[0],value_us=10000000)])["p50_read_ms"],10000)

    def test_timer_pause_and_invalid_clock(self):
        a,b=readings()[:2]
        r=stats([a,replace(b,read_us=2500000,end_us=2500005)])
        self.assertEqual(r["gaps"],[dict(after=1,before=2,interval_us=2500000,missing=0)])
        with self.assertRaises(ValueError):
            stats([replace(a,seq=3),b])

    def test_capture_requires_complete_series(self):
        with TemporaryDirectory() as root:
            path=Path(root)/"synthetic.tsv"
            records=[["start",path.stem,6414,250,100]]
            for r in readings():
                dt=2500000 if r.seq>50 else 0
                records.append(["read",r.seq,r.read_us+dt,r.end_us+dt,"true",r.value_us,0])
                if r.seq==50:
                    records.append(["pause",r.end_us,r.end_us+2500000])
            records.append(["stop",100,0])
            with path.open("w",newline="") as out:
                csv.writer(out,delimiter="\t").writerows(records)
            self.assertEqual(capture(path)["pause_interval_us"],2750000)
            path.write_text("start\n")
            with self.assertRaises(ValueError):
                capture(path)


class LatencyTests(unittest.TestCase):
    def setUp(self):
        self.t=Boundary("LAB","O","broker","C",123456000,uncertainty_us=0)
        self.s=Boundary("LAB","O","A","S",9000,"R",0)

    def evaluate(self,**changes):
        args=dict(sender="A",mode="async",request="R",before=self.s,
                  returned=replace(self.s,us=9100),reply=replace(self.s,us=1014000))
        return execution(self.t,replace(self.t,us=self.t.us+5000),**(args|changes))

    def test_hidden_second_is_not_identifiable_from_history(self):
        quick,delayed=hidden_cases()
        self.assertEqual(quick["passive"],delayed["passive"])
        for r,expected in ((quick,5),(delayed,1005)):
            self.assertEqual(r["passive"]["history"]["ms"],5)
            self.assertIsNone(r["passive"]["response"]["ms"])
            self.assertEqual(r["control"]["response"]["ms"],expected)
            self.assertEqual(r["control"]["response"]["at_least_1000"],expected>=1000)
            self.assertIsNone(r["control"]["before_registration_ms"])
            self.assertIsNone(r["control"]["broker_cause"])

    def test_same_context_read_does_not_change_interval(self):
        self.assertEqual(window([Sample(1,5,ping_us=3),Sample(1,5,ping_us=9999)],Cohort())["n"],1)
        self.assertIsNone(Sample(1,5).ping_us)

    def test_shift_hidden_from_history_only(self):
        examples=hidden_cases([0]*20+[1000]*40)
        for field,method,signal in (("history","registration_to_first",False),
                                    ("response","sender_reply_sync",True)):
            cohort=Cohort(method=method)
            samples=[Sample(i,r["control"][field]["ms"],cohort,3200,
                            r["control"][field]["limits_ms"]) for i,r in enumerate(examples)]
            blocks=[samples[i:i+20] for i in range(0,60,20)]
            stages=list(detect(blocks,cohort))
            self.assertEqual([x["first_signal"] for x in stages],[False,False,signal])
            self.assertEqual(sum(len(x["outliers"]) for x in stages),40 if signal else 0)

    def test_return_is_not_a_reply(self):
        r=self.evaluate()
        self.assertEqual((r["call"]["ms"],r["response"]["ms"]),(0.1,1005))
        self.assertIsNone(self.evaluate(reply=None)["response"]["ms"])
        self.assertIsNone(self.evaluate(mode=None)["call"]["ms"])
        self.assertIsNone(self.evaluate(before=None)["response"]["ms"])
        self.assertIsNone(self.evaluate(reply=self.s)["response"]["ms"])

    def test_rejects_mismatched_sender_linkage(self):
        for key in ("account","order","origin","session","request"):
            r=self.evaluate(reply=replace(self.s,us=1014000,**{key:"wrong"}))
            self.assertEqual(r["history"]["ms"],5)
            self.assertIsNone(r["response"]["ms"])
        self.assertIsNone(self.evaluate(sender="B")["response"]["ms"])
        self.assertIsNone(self.evaluate(request=None)["response"]["ms"])
        self.assertIsNone(self.evaluate(order_key=("LAB","another"))["response"]["ms"])

    def test_control_without_broker_history(self):
        opts=dict(sender="A",mode="sync",request="R",before=self.s,reply=replace(self.s,us=14000))
        self.assertIsNone(execution(None,None,**opts)["response"]["ms"])
        r=execution(None,None,order_key=("LAB","O"),**opts)
        self.assertEqual(r["response"]["ms"],5)
        self.assertIsNone(r["history"]["ms"])

    def test_uncertainty_at_threshold(self):
        for ms in (500,1000):
            end=replace(self.t,us=self.t.us+1000*ms)
            field="at_least_"+str(ms)
            self.assertTrue(interval(self.t,end,origin="broker")[field])
            r=interval(self.t,replace(end,uncertainty_us=1000),origin="broker")
            self.assertIsNone(r[field])
            self.assertEqual(r["limits_ms"],(ms-1,ms+1))
        self.assertIsNone(interval(self.t,replace(self.t,uncertainty_us=None),origin="broker")["ms"])
        self.assertEqual(interval(self.t,replace(self.t,us=0),origin="broker")["state"],"conflict")
        self.assertEqual(interval(self.t,self.t,origin="broker")["ms"],0)

    def test_threshold_uses_only_decidable_samples(self):
        unknown=Sample(1,1000,limits_ms=(999,1001))
        w=window([unknown,Sample(2,1005),Sample(3,5)],Cohort())
        self.assertEqual(w["at_least_1000"],dict(hits=[2],unknown=[1],denominator=2,fraction=.5))
        self.assertEqual(w["at_least_500"]["denominator"],3)
        self.assertIsNone(window([unknown],Cohort())["at_least_1000"]["fraction"])
        self.assertEqual(window([replace(unknown,limits_ms=(1,5))],Cohort())["n"],0)
