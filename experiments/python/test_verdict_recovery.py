"""WARM-16. Synthetic assignments and crash injection only in fresh local fixtures."""
from collections import Counter
from dataclasses import replace
from multiprocessing import get_context
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from fence_restart import Coordinator, Grant, acquire, locked, recover, submit
from verdict_recovery import Assignment, digest, prepare, reconcile
from verdict_report import snapshot_state, trial

DATA = b"100\t1\t2\t0\t6\t0\t0\r\n"
SYMBOLS = tuple(f"S{i}" for i in range(10))
PLAN = Assignment("A"*64,2,0,(0,3),SYMBOLS,1,digest(DATA))


def evidence(a, *, body=DATA, reason=0, released=False):
    key = a.tag
    actual = digest(body)
    verdict = "rejected_" if reason else "verified_"
    fields = {"queue":a.queue(released), "epoch":a.epoch, "entered_"+key:1,
              "candidate_"+key:a.count, "offer_"+key:a.binding+actual,
              verdict+key:f"{reason}:{a.binding}{actual}"}
    if a.epoch == 2:
        fields["gap"] = "1:2"
    return {**{k:a.marker(k,v) for k,v in fields.items()}, "data_"+key:body}


def interrupt(folder, assignment, cut):
    def checkpoint(stage):
        if stage == cut:
            os._exit(47)
    reconcile(folder,assignment,evidence(assignment),checkpoint=checkpoint)
    raise AssertionError("Checkpoint not reached")


def await_ack(folder, committed, resume):
    def checkpoint(stage):
        if stage == "committed":
            committed.set()
            if not resume.wait(20):
                raise TimeoutError("Missing test acknowledgement")
    reconcile(folder,PLAN,evidence(PLAN),checkpoint=checkpoint)


class VerdictRecoveryTests(unittest.TestCase):
    def fixture(self, a=PLAN):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        prepare(root,a)
        return root

    def test_interruption_rolls_back_until_commit_and_retry_is_safe(self):
        for cut in ("receipt","release","epoch","committed"):
            with self.subTest(cut=cut):
                folder = self.fixture()
                prior = snapshot_state(folder,PLAN)
                child = get_context("spawn").Process(target=interrupt,args=(folder,PLAN,cut))
                child.start()
                try:
                    child.join(20)
                    self.assertEqual(child.exitcode,47)
                finally:
                    if child.is_alive():
                        child.terminate()
                        child.join(5)
                    child.close()
                reopened = snapshot_state(folder,PLAN)
                if cut == "committed":
                    self.assertEqual((reopened[0],len(reopened[-1])),(3,1))
                else:
                    self.assertEqual(reopened,prior)
                self.assertEqual(reconcile(folder,PLAN,evidence(PLAN)),
                                 "already_recorded" if cut=="committed" else "recorded_verification")
                final = snapshot_state(folder,PLAN)
                self.assertEqual(final[:4],(3,((1,0),(2,1),(3,1)),((2,1,"S3",0),),()))
                self.assertEqual(len(final[-1]),1)
                self.assertEqual(reconcile(folder,PLAN,evidence(PLAN)),"already_recorded")
                self.assertEqual(snapshot_state(folder,PLAN),final)

    def test_two_slots_both_epochs_both_outcomes(self):
        counts = Counter()
        for a in (PLAN, replace(PLAN,slot=1,owners=(-1,0),epoch=1)):
            trial(a,evidence(a),counts)
            trial(a,evidence(a,body=DATA.replace(b"1\t",b"9\t"),reason=4),counts)
        self.assertEqual(counts["duplicate_unchanged"],8)
        self.assertEqual(counts["with_peer"],2)
        self.assertEqual(sum(v for k,v in counts.items() if k.endswith("_blocked")),20)

    def test_conflicting_record_after_commit(self):
        folder = self.fixture()
        reconcile(folder,PLAN,evidence(PLAN))
        prior = snapshot_state(folder,PLAN)
        conflict = evidence(PLAN,body=DATA.replace(b"1\t",b"9\t"),reason=4)
        with self.assertRaisesRegex(ValueError,"Conflicting replay"):
            reconcile(folder,PLAN,conflict)
        self.assertEqual(snapshot_state(folder,PLAN),prior)

    def test_second_reserve_waits_for_first_then_replays_once(self):
        folder = self.fixture()
        ctx = get_context("spawn")
        committed, resume = ctx.Event(), ctx.Event()
        child = ctx.Process(target=await_ack,args=(folder,committed,resume))
        child.start()
        try:
            self.assertTrue(committed.wait(15))
            state = snapshot_state(folder,PLAN)
            self.assertEqual((state[0],len(state[-1])),(3,1))
            with self.assertRaisesRegex(RuntimeError,"Dispatcher still active"):
                reconcile(folder,PLAN,evidence(PLAN))
        finally:
            resume.set()
            child.join(5)
            if child.is_alive():
                child.terminate()
                child.join(5)
            code = child.exitcode
            child.close()
        self.assertEqual(code,0)
        self.assertEqual(reconcile(folder,PLAN,evidence(PLAN)),"already_recorded")
        self.assertEqual(snapshot_state(folder,PLAN),state)

    def test_missing_peer_witness_is_never_recreated(self):
        folder = self.fixture()
        before = snapshot_state(folder,PLAN)
        witness = folder/"slot1.sqlite"
        witness.rename(folder/"offline.sqlite")
        with self.assertRaises(sqlite3.OperationalError):
            reconcile(folder,PLAN,evidence(PLAN))
        self.assertFalse(witness.exists())
        self.assertEqual(snapshot_state(folder,PLAN),before)

    def test_never_release_a_live_owner_or_displace_a_dispatcher(self):
        folder = self.fixture()
        prior = snapshot_state(folder,PLAN)
        for name in ("slot0","leader","state"):
            with locked(folder,name,PLAN.scope), self.assertRaises(RuntimeError):
                reconcile(folder,PLAN,evidence(PLAN))
            self.assertEqual(snapshot_state(folder,PLAN),prior)

    def test_only_fresh_observation_is_ready_after_rotation(self):
        folder = self.fixture()
        stale = Grant(PLAN.scope,2,0,"S0")
        with locked(folder,"slot1",PLAN.scope):
            reconcile(folder,PLAN,evidence(PLAN))
            with self.assertRaisesRegex(ValueError,"Old symbol"):
                with acquire(folder,PLAN.scope,3,"S3"):
                    self.fail("Peer was displaced")
            with acquire(folder,PLAN.scope,3,"S0") as fresh:
                before = snapshot_state(folder,PLAN)
                self.assertFalse(submit(folder,stale))
                self.assertEqual(reconcile(folder,PLAN,evidence(PLAN)),"already_recorded")
                self.assertEqual(snapshot_state(folder,PLAN),before)
                self.assertEqual(fresh.slot,0)
                self.assertTrue(submit(folder,fresh))
            with locked(folder,"leader",PLAN.scope) as leader:
                current = Coordinator(folder,PLAN.scope,3,leader)
                self.assertTrue(current.accept(0,"S0"))
                self.assertFalse(current.accept(0,"S0"))
            self.assertEqual(snapshot_state(folder,PLAN)[3],((3,"S0"),))

    def test_stale_witness_after_independent_takeover(self):
        folder = self.fixture()
        with recover(folder,PLAN.scope,2):
            pass
        prior = snapshot_state(folder,PLAN)
        with self.assertRaisesRegex(ValueError,"Stale generation"):
            reconcile(folder,PLAN,evidence(PLAN))
        self.assertEqual(snapshot_state(folder,PLAN),prior)

    def test_assignment_scope_is_independent_of_resealed_files(self):
        folder = self.fixture()
        for changed in (replace(PLAN,context="B"*64),replace(PLAN,epoch=1),
                        replace(PLAN,slot=1,owners=(3,0)),replace(PLAN,owners=(0,5))):
            with self.assertRaisesRegex(ValueError,"Unverified authority"):
                reconcile(folder,changed,evidence(changed))
        self.assertEqual(snapshot_state(folder,PLAN)[0],2)

    def test_incomplete_corrupt_or_contradictory_evidence(self):
        folder = self.fixture()
        before = snapshot_state(folder,PLAN)
        raw = evidence(PLAN)
        wrong = {
            "gap":PLAN.marker("gap","1:3"), "queue":PLAN.marker("queue","2:-1:-1"),
            "candidate_2_0_0":PLAN.marker("candidate_2_0_0",2),
            "offer_2_0_0":PLAN.marker("offer_2_0_0","old"),
            "verified_2_0_0":raw["verified_2_0_0"]+b"second\r\n",
            "data_2_0_0":DATA.replace(b"1\t",b"9\t"), "blocked":b"1",
        }
        for key in raw:
            with self.subTest(missing=key), self.assertRaises(ValueError):
                reconcile(folder,PLAN,{k:v for k,v in raw.items() if k!=key})
        for key,body in wrong.items():
            with self.subTest(corrupt=key), self.assertRaises(ValueError):
                reconcile(folder,PLAN,{**raw,key:body})
        self.assertEqual(snapshot_state(folder,PLAN),before)

    def test_no_reseed_or_repair_of_broken_authority(self):
        for sql in ("UPDATE epoch SET gap=0 WHERE g=2", "UPDATE work SET done=0",
                    "UPDATE work SET symbol='S5' WHERE slot=1", "INSERT INTO ready VALUES(2,'S0')"):
            folder = self.fixture()
            with locked(folder,"state",PLAN.scope) as db:
                db.execute(sql)
            before = snapshot_state(folder,PLAN)
            with self.assertRaises(ValueError):
                reconcile(folder,PLAN,evidence(PLAN))
            self.assertEqual(snapshot_state(folder,PLAN),before)

    def test_unassigned_busy_slot_requires_reconciliation(self):
        a = replace(PLAN,owners=(0,-1))
        folder = self.fixture(a)
        with locked(folder,"slot1",a.scope), self.assertRaisesRegex(ValueError,"Busy unassigned"):
            reconcile(folder,a,evidence(a))
        self.assertEqual(snapshot_state(folder,a)[-1],())
