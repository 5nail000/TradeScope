from dataclasses import replace
from fractions import Fraction
import unittest

from load_gate import BODY, BUFFER, MEMORY, ORDER, Trial, inspect_trial, series

PROGRAMS = ("events","history","sender")
CLASSES = ("deal","order")
MANIFEST = {key:PROGRAMS for key in ("A","B","AB")}
BASE = Trial("base","control","normal",700_000_000,28_000_000,4,(100,)*100,
             {},(),(),(),(),(),0,0,0,0,0,0,False,True,True,True)
ROW = replace(BASE,ident="trial",mode="B",cpu_us=56_000_000,
              handlers={c:(100,)*100 for c in CLASSES},
              timer_us=(500,)*20,io_us=(50000,)*20,delivery_us=(10_000_000,)*20,
              heartbeat_us=(30_000_000,)*20,body_bytes=BODY,buffer_bytes=BUFFER,
              drain_us=60_000_000,memory=({"events":25_000_000,"history":25_000_000,"sender":15_000_000},))


def gate(**changes):
    return inspect_trial(replace(ROW,**changes),BASE,PROGRAMS,CLASSES)


def rounds():
    return [[replace(BASE if m=="control" else ROW,ident=f"{i}-{m}",mode=m)
             for m in block] for i,block in enumerate(ORDER)]


class LoadGate(unittest.TestCase):
    def test_exact_boundaries(self):
        r = gate()
        self.assertEqual((r["memory"],r["cpu_delta"],r["status"]),(65_000_000,Fraction(1),"within_profile"))
        self.assertIn("cpu",gate(cpu_us=84_000_000)["failures"])
        for k,bound in (("body_bytes",BODY),("buffer_bytes",BUFFER),("drain_us",60_000_000)):
            self.assertEqual(gate(**{k:bound+1})["status"],"fail")

    def test_four_second_pause_hidden_by_p99(self):
        r = gate(handlers=dict(ROW.handlers,order=(100,)*99+(4_000_000,)))
        self.assertEqual(r["distributions"]["handler:order"],(100,100,4_000_000))
        self.assertEqual(r["failures"],["handler:order:max"])

    def test_small_sample_and_known_failure(self):
        self.assertEqual(gate(timer_us=(0,)*19)["status"],"incomplete")
        r = gate(timer_us=(4_000_000,))
        self.assertEqual((r["status"],r["missing"]),("fail",["timer:n"]))

    def test_memory_is_simultaneous(self):
        low = {"events":1,"sender":1,"history":1}
        self.assertEqual(gate(memory=(dict(low,events=MEMORY-2),))["status"],"fail")
        r = gate(memory=(dict(low,events=50_000_000),dict(low,history=50_000_000)))
        self.assertEqual((r["memory"],r["status"]),(50_000_002,"within_profile"))
        self.assertEqual(gate(memory=({"sender":1},))["status"],"incomplete")

    def test_missing_evidence(self):
        for values in (dict(clock_verified=False),dict(control_changed=None),dict(memory=()),
                       dict(reconciled=False),dict(handlers={"deal":(100,)*200}),dict(cores=8),
                       dict(byte_budget_verified=False),dict(heartbeat_us=())):
            self.assertEqual(gate(**values)["status"],"incomplete")

    def test_impact_on_control(self):
        self.assertEqual(gate(probe_us=(5100,)*100)["status"],"within_profile")
        self.assertIn("probe:delta",gate(probe_us=(5101,)*100)["failures"])
        for k in ("loss","duplicate_money","pending"):
            self.assertEqual(gate(**{k:1})["status"],"fail")
        self.assertEqual(gate(control_changed=True)["status"],"fail")

    def test_delivery_timer_and_heartbeat(self):
        for field,value in (("delivery_us",10_000_001),("heartbeat_us",30_000_001),
                            ("io_us",2_000_001),("timer_us",5000)):
            self.assertEqual(gate(**{field:(value,)*20})["status"],"fail")
        self.assertEqual(gate(handlers=dict(ROW.handlers,deal=(1000,)*100))["status"],"fail")

    def test_invalid_counter(self):
        for changes in (dict(timer_us=(-1,)),dict(cores=0),dict(cpu_us=4_000_000_000),
                        dict(memory=({"x":-1},))):
            with self.assertRaises(ValueError):
                gate(**changes)

    def test_rotated_blocks(self):
        blocks = rounds()
        full = series(blocks,MANIFEST,CLASSES)
        self.assertEqual((full["status"],len(full["results"])),("within_profile",12))
        for bad in (blocks[:-1],blocks[::-1],[blocks[0]]*4):
            self.assertEqual(series(bad,MANIFEST,CLASSES)["status"],"incomplete")
        blocks[0][1] = replace(blocks[0][1],loss=1)
        self.assertEqual(series(blocks,MANIFEST,CLASSES)["status"],"fail")
        self.assertEqual(series(blocks[:1],MANIFEST,CLASSES)["status"],"fail")
