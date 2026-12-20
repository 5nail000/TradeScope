"""Synthetic WARM-14 traces only, no terminal or files from the actual bench."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cost_report import inspect, measure
from recover_report import seal
from test_integrity_report import fake_run

PROGRAM = "TS"+"a"*20


def intervals(tag, slot, skip=()):
    pre = ["guards","read_epoch","read_queue",*skip,f"slot_{slot}","read_candidate_"+tag,
           "guards","leader","missing_blocked","read_epoch","read_queue"]
    post = ["read_offer_"+tag,"guards","read_epoch","read_queue",f"slot_{slot}",
            "guards","leader","missing_blocked","read_epoch","read_queue",
            "read_candidate_"+tag,"write_verified_"+tag,"log_verify","log_accept","write_queue"]
    rows = []
    for phase, names in (("before",pre),("after",post)):
        for i, name in enumerate(names):
            start = 101+3*(i-12) if phase=="after" and i>=12 else i*3
            rows.append([tag,phase,name,str(start),"2","1" if name.startswith("read_") else "0"])
    return rows


def fixture(path):
    ref = fake_run(path, split=True)
    stats = dict(session=path.name,program=PROGRAM,binary="C"*64,profiles=1,charts=11,experts=1,
                 prior=40,changed=0,unexpected=0,archivedCharts=11,exitCode=0)
    (path/"isolation.json").write_text(json.dumps(stats))
    for role in range(11):
        for stage in ("attached", "detached"):
            name = f"{stage}_{role}"
            body = f"{'A'*64}:{name}:{path.name}:{PROGRAM}:{'B'*64}"
            (path/f"{name}.txt").write_text(seal(body))
        if role < 10:
            key = f"1_0_{role}"
            (path/f"cost_{key}.tsv").write_text("".join(
                "\t".join(row)+"\n" for row in intervals(key,0)))
    return ref


class CostTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"Warm20000101000000"
        self.path.mkdir()
        self.ref = fixture(self.path)

    def test_digest_is_included_and_totals_balance(self):
        stats = inspect(self.path,self.ref)
        self.assertEqual(stats["locked_us"], 2500)
        self.assertEqual(stats["first_reads_pct"], 1.6)
        self.assertEqual(stats["digest_subset_us"], 110)
        self.assertEqual(stats["operation_total_us"]["unattributed"], 2000)

    def test_mixed_or_modified_bench_stops_verification(self):
        report = self.path/"isolation.json"
        original = json.loads(report.read_text())
        for key,value in (("changed",1),("unexpected",1),("exitCode",1),("archivedCharts",10),
                          ("prior",0),("session","Warm20000101000001"),("program","TS"+"b"*20)):
            with self.subTest(key=key):
                report.write_text(json.dumps(dict(original,**{key:value})))
                with self.assertRaises(ValueError):
                    inspect(self.path,self.ref)

    def test_renamed_program_or_watch_drift_even_with_new_seal(self):
        path = self.path/"detached_3.txt"
        body = path.read_text().split("|")[0]
        for old,new in ((PROGRAM,"TS"+"c"*20),("B"*64,"D"*64)):
            path.write_text(seal(body.replace(old,new)))
            with self.assertRaises(ValueError):
                inspect(self.path,self.ref)

    def test_wrong_role_overlapping_time_or_inflated_digest(self):
        tag = "1_0_2"
        for index,field,value in ((0,0,"1_0_1"),(0,1,"after"),(1,2,"read_queue"),
                                  (1,3,"1"),(1,5,"3"),(2,4,"-1"),(0,5,"1"),
                                  (-1,4,"4"),(-3,3,"98")):
            with self.subTest(index=index,field=field):
                rows = intervals(tag,0)
                rows[index][field] = value
                with self.assertRaises(ValueError):
                    measure(rows,tag,0,2,{"before":140,"after":110},100)

    def test_slot_zero_probe_requires_real_assignment(self):
        tag = "1_1_3"
        for skip in (["slot_0"], ["slot_0","missing_candidate_1_0_8"]):
            rows = intervals(tag,1,skip)
            measure(rows,tag,1,8,{"before":140,"after":110},100)
            with self.assertRaises(ValueError):
                measure(rows,tag,1,None,{"before":140,"after":110},100)

    def test_passive_code(self):
        for name in ("CostWarm.mq5","CostTrace.mqh"):
            code = (Path(__file__).parents[1]/"mql5"/name).read_text(encoding="utf-8")
            self.assertNotRegex(code,r"OrderSend|OrderCheck|CTrade|WebRequest|SocketCreate|#import|SymbolSelect")
