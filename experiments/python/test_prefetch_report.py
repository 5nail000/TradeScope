"""Synthetic WARM-15 evidence. No terminal or private archive required."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from integrity_report import FIRST, LAST, digest, serialize
from prefetch_report import check_changes, decision_times, operations
from recover_report import seal

LIMITS = {"before":100, "outside":200, "after":120}


def sample(key="2_0_4", change=0, probe=()):
    gen, slot, _ = key.split("_")
    start = ["guards","read_epoch","read_queue"]
    owner = ["guards","leader","missing_blocked","read_epoch","read_queue"]
    if gen == "2":
        start.append("read_gap")
        owner.append("read_gap")
    before = start + list(probe) + ["slot_"+slot,"exists_"+key] + owner
    outside = ["read_candidate_"+key, "read_offer_"+key]
    after = [outside[1]] + start + ["slot_"+slot] + owner + [outside[0]]
    if gen == "2":
        after.extend(["write_verified_"+key,"log_verify","log_accept","write_queue"])
    elif not change:
        after = [outside[1],"guards","read_epoch",outside[0]] + start + [
            "read_gap","slot_0","slot_1","read_rotated","log_discard"] + start + ["read_gap","log_round"]
    label = key+(f"_change{change}" if change else "")
    return [[label,phase,op,str(i*5),"3","0"]
            for phase,ops in (("before",before),("outside",outside),("after",after))
            for i,op in enumerate(ops)]


class PrefetchTests(unittest.TestCase):
    def test_decision_time_includes_outside_reads_and_wait_once(self):
        events = [("discard",0,1,0,0,5),("payload",0,1,0,0,500000)]
        for r in range(10):
            events.extend((op,0,2,0,r,us) for op,us in (
                ("verify",5),("accept",42),("before",7),("payload",100+r),("wait",3),("after",10)))
        self.assertEqual(decision_times(events),dict(decision_median_us=124.5,decision_max_us=129))
        with self.assertRaises(ValueError):
            decision_times(events[:-1])

    def test_scopes_and_timing(self):
        stats = operations(sample(),"2_0_4",bounds=LIMITS,verify_us=69)
        self.assertEqual(stats["outside"],6)
        self.assertEqual(stats["after_candidate"]+stats["after_offer"],6)
        self.assertEqual(stats["gap"],12)

    def test_must_read_both_outside_and_revalidate_both_inside(self):
        for index in (12,13,14,26):
            for field,value in ((1,"before"),(2,"read_epoch"),(0,"1_0_4")):
                with self.subTest(index=index,field=field):
                    rows = sample()
                    rows[index][field] = value
                    with self.assertRaises(ValueError):
                        operations(rows,"2_0_4",bounds=LIMITS,verify_us=69)

    def test_accounting_excludes_overlaps_and_wrong_bounds(self):
        for index,field,value in ((13,3,"2"),(12,4,"201"),(5,5,"2"),(28,3,"68")):
            rows = sample()
            rows[index][field] = value
            with self.assertRaises(ValueError):
                operations(rows,"2_0_4",bounds=LIMITS,verify_us=69)

    def test_second_slot_proof_must_name_current_generation(self):
        tag = "2_1_6"
        rows = sample(tag,probe=("slot_0","absent_2_0_8"))
        operations(rows,tag,other=8,bounds=LIMITS,verify_us=69)
        rows[5][2] = "absent_1_0_8"
        with self.assertRaises(ValueError):
            operations(rows,tag,other=8,bounds=LIMITS,verify_us=69)

    def test_no_publication_in_discarded_attempts(self):
        key = "1_0_0"
        for change in (0,1,2):
            rows = sample(key,change)
            bounds = None if change else LIMITS
            operations(rows,key,change=change,bounds=bounds)
            rows[-1][2] = "write_verified_"+key
            with self.assertRaises(ValueError):
                operations(rows,key,change=change,bounds=bounds)

    def test_independently_resealed_wrong_evidence_is_rejected(self):
        ref = {"S0":[[str(FIRST),"1","2","0","6","0","0"]]}
        h = digest(serialize(ref["S0"]))
        binding = f"1_0_0:S0:{FIRST}:{LAST}:1:"
        original = binding+h
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            for i, count, new in ((1,2,original),(2,1,binding+h[1:]+h[0])):
                values = {"challenge":"1_0_0", "replaced":"1_0_0:denied:3",
                          "refused":f"1_0_0:1:{original}:{count}:{new}"}
                for key,body in values.items():
                    tag = f"{key}_{i}"
                    (path/f"{tag}.txt").write_text(seal(f"{'A'*64}:{tag}:{body}"))
            (path/"ready_0.txt").write_text(seal("A"*64+":ready_0:1"))
            check_changes(path,ref)
            for tag in ("challenge_1","replaced_2","refused_1","refused_2"):
                file = path/f"{tag}.txt"
                old = file.read_text()
                file.write_text(seal(f"{'A'*64}:{tag}:wrong"))
                with self.assertRaises(ValueError):
                    check_changes(path,ref)
                file.write_text(old)

    def test_program_is_passive(self):
        for file in ("PrefetchWarm.mq5","PrefetchProbe.mqh"):
            code = (Path(__file__).parents[1]/"mql5"/file).read_text(encoding="utf-8")
            self.assertNotRegex(code,r"OrderSend|OrderCheck|CTrade|WebRequest|SocketCreate|#import|SymbolSelect")
