"""Synthetic WARM-08 evidence. No terminal files or account needed."""
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from fence_report import inspect, verify


def fixture():
    rows = [
        ["session",1,1000], ["grant",1,1000,0,3,0], ["grant",1,1000,1,8,0],
        ["both",1010], ["position",1510,0], ["alarm",2010,0], ["torn",2510],
        ["rotate",2,2560,3,8], ["free",2,5050,0,3],
    ]
    attempts = {}
    for slot,role,end in ((0,3,5040),(1,8,8040)):
        attempts[1,role] = dict(slot=slot,enter=1010,read=end-5,decision=end,
                                leave=end,status="stale",ticks=2)
    for i,(role,tier) in enumerate(((0,0),(3,0),(1,1),(6,1),(2,2),(4,2),(9,2),(5,3),(7,3),(8,0))):
        slot = int(role==8)
        start = 8050 if slot else 5050+i*100
        if slot:
            rows.append(["free",2,start,1,8])
        rows.extend([["grant",2,start,slot,role,tier],["accept",2,start+50,slot,role,2]])
        attempts[2,role] = dict(slot=slot,enter=start,read=start+10,decision=start+40,
                                leave=start+40,status="publish",ticks=2)
    rows.append(["complete",2,8150,10])
    return [list(map(str,row)) for row in rows], attempts


def write_run(path):
    rows, attempts = fixture()
    ref = {f"S{i}":[["1",str(i)],["1",str(i+1)]] for i in range(10)}
    for r in range(11):
        log = [["start",r,2,6414,f"S{r%10}"]]
        for (g,role),a in attempts.items():
            if role!=r:
                continue
            s = a["slot"]
            log.extend([["enter",g,a["enter"],s,r],["read",g,a["read"],s,r,2,0,10]])
            log.extend(["tick",g,*tick] for tick in ref[f"S{r}"])
            result = [a["status"],g,a["decision"],s,r]
            if a["status"]=="publish":
                result.append(2)
                (path/f"done_{g}_{s}_{r}.txt").write_text("2")
            log.extend([result,["leave",g,a["leave"],s,r]])
        if r==10:
            log.extend(rows)
        log.append(["stop",0])
        (path/f"worker_{r}.tsv").write_text("".join("\t".join(map(str,row))+"\n" for row in log))
    (path/"finish.txt").write_text("2")
    (path/"queue.bin").write_bytes(struct.pack("<6i",2,-1,-1,-3,0,0))
    return ref


class FenceTests(unittest.TestCase):
    def setUp(self):
        self.rows,self.workers = fixture()

    def reject(self,reason):
        with self.assertRaisesRegex(ValueError,reason):
            verify(self.rows,self.workers,2)

    def test_late_pair_retried(self):
        result = verify(self.rows,self.workers,2)
        self.assertEqual((result["ticks"],result["discarded_ticks"]),(20,4))
        self.assertEqual(result["free_after_rotation_ms"],[2490,5490])

    def test_timeout_cannot_release(self):
        self.rows[8][2] = "2561"
        self.reject("Live holder")

    def test_no_third_lease(self):
        self.rows.insert(8,["grant","2","2600","2","0","0"])
        self.reject("Bad identity")

    def test_occupied_across_generations(self):
        del self.rows[8]
        self.reject("Occupied")

    def test_old_publication(self):
        self.workers[1,8]["status"] = "publish"
        self.reject("Retired")

    def test_stale_acceptance(self):
        self.rows[10][1] = "1"
        self.reject("Stale generation")

    def test_priority(self):
        self.rows[9][4] = "3"
        self.reject("Priority")

    def test_early_alarm(self):
        self.rows[5][1] = "2000"
        self.reject("Alarm timing")

    def test_no_alarm(self):
        del self.rows[5]
        self.reject("Fault timing")

    def test_no_automatic_completion_if_both_stay(self):
        self.rows[8:] = [["complete","2","99999","10"]]
        self.reject("False completion")

    def test_invalid_assignment(self):
        self.rows[7][3:] = ["8","3"]
        self.reject("Invalid rotation")

    def test_duplicate_accept(self):
        self.rows.insert(11,self.rows[10][:])
        self.reject("Release mismatch")

    def test_synthetic_files(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            ref = write_run(path)
            self.assertEqual(inspect(path,ref)["accepted"],10)
            for name,data in (("done_1_0_3.txt",b"2"),("done_2_0_3.txt",b"1"),
                              ("queue.bin",b"short"),("finish.txt",b"1")):
                with self.subTest(name=name):
                    item = path/name
                    previous = item.read_bytes() if item.exists() else None
                    item.write_bytes(data)
                    with self.assertRaises(ValueError):
                        inspect(path,ref)
                    if previous is None:
                        item.unlink()
                    else:
                        item.write_bytes(previous)

    def test_changed_tick_in_retired_worker(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            ref = write_run(path)
            log = path/"worker_8.tsv"
            log.write_text(log.read_text().replace("tick\t1\t1\t8","tick\t1\t1\t9",1))
            with self.assertRaisesRegex(ValueError,"Archive mismatch"):
                inspect(path,ref)
