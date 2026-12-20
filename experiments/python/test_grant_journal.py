"""WARM-17. Independent synthetic evidence, process exits only in temporary fixtures."""
from contextlib import ExitStack
from dataclasses import replace
from multiprocessing import get_context
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from fence_restart import locked
from grant_journal import Catalog, Ticket, create, dispatch, encode, read_state, reading
from grant_report import stream
from recover_report import seal
from scale_report import FIRST, LAST
from verdict_recovery import digest

BODY = b"100\t1\t2\t0\t6\t0\t0\r\n"
CAT = Catalog("A"*64,tuple(f"S{i}" for i in range(10)),(1,)*10,(digest(BODY),)*10)


def evidence(ticket, reject=False):
    key = f"{ticket.epoch}_{ticket.slot}_{ticket.role}"
    payload = BODY.replace(b"1\t",b"9\t") if reject else BODY
    proof = f"{key}:S{ticket.role}:{FIRST}:{LAST}:1:{digest(payload)}"
    status = "rejected" if reject else "verified"
    fields = {"entered":1,"candidate":1,"offer":proof,status:("4:" if reject else "0:")+proof}
    files = {"data_"+key:payload}
    for op,value in fields.items():
        name = f"{op}_{key}"
        files[name] = (seal(f"{CAT.context}:{name}:{value}")+"\r\n").encode()
    return files


def enter(root, ticket):
    with reading(root,CAT,ticket):
        pass


def crash(root, action, point):
    def cut(stage):
        if stage == point:
            os._exit(51)
    if action=="retire":
        with dispatch(root,CAT,1) as first:
            owner = read_state(root,CAT).owners[0]
            first.release(owner,fault=cut)
    elif action=="reserve":
        with dispatch(root,CAT,1,fault=cut):
            pass
    else:
        with dispatch(root,CAT,0) as leader:
            ticket = leader.grant(0,fault=cut if action=="grant" else None)
            with reading(root,CAT,ticket,fault=cut if action=="enter" else None):
                pass
            leader.decide(ticket,evidence(ticket),fault=cut if action=="verdict" else None)
            leader.release(ticket,fault=cut if action=="release" else None)
    raise AssertionError("Missing crash boundary")


class GrantTests(unittest.TestCase):
    def fixture(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        create(root,CAT)
        return root

    def interrupt(self,root,action,point):
        proc = get_context("spawn").Process(target=crash,args=(root,action,point))
        proc.start()
        try:
            proc.join(15)
            self.assertEqual(proc.exitcode,51)
        finally:
            if proc.is_alive():
                proc.terminate()
                proc.join(5)
            proc.close()

    def test_primary_failure_followed_by_reserve_failure(self):
        for stage in ("event","head","committed"):
            with self.subTest(stage=stage):
                root = self.fixture()
                self.interrupt(root,"verdict","committed")
                before = read_state(root,CAT)
                self.assertEqual((before.epoch,len(before.receipts),len(before.ready)),(1,1,0))
                old = before.owners[0]
                self.interrupt(root,"reserve",stage)
                middle = read_state(root,CAT)
                self.assertEqual(middle.epoch,2 if stage=="committed" else 1)
                if stage != "committed":
                    self.assertEqual(middle,before)
                with dispatch(root,CAT,middle.epoch) as second:
                    second.release(old)
                    fresh = second.grant(0)
                    self.assertEqual((old.slot,old.role),(fresh.slot,fresh.role))
                    enter(root,fresh)
                    with self.assertRaisesRegex(ValueError,"Stale verdict"):
                        second.decide(old,evidence(old))
                    with self.assertRaises(ValueError):
                        second.release(old)
                    self.assertEqual(read_state(root,CAT).owners[0],fresh)
                    second.decide(fresh,evidence(fresh))
                    second.release(fresh)
                final = read_state(root,CAT)
                self.assertEqual((len(final.receipts),final.ready,final.owners),(2,{0},{}))

    def test_truncated_grant_verdict_and_release(self):
        for action in ("grant","enter","verdict","release"):
            for cut in ("event","head","committed"):
                with self.subTest(action=action,cut=cut):
                    root = self.fixture()
                    self.interrupt(root,action,cut)
                    state = read_state(root,CAT)
                    committed = cut=="committed"
                    self.assertEqual(len(state.entered),int(action in ("verdict","release")
                                     or (action=="enter" and committed)))
                    self.assertEqual(len(state.owners),int(
                        (action!="grant" or committed) and (action!="release" or not committed)))
                    self.assertEqual(len(state.receipts),int(action=="release" or (action=="verdict" and committed)))
                    self.assertEqual(state.ready,{0} if action=="release" and committed else set())
                    with dispatch(root,CAT,1) as new:
                        for owner in state.owners.values():
                            new.release(owner)
                    recovered = read_state(root,CAT)
                    self.assertEqual(recovered.receipts,state.receipts)
                    self.assertFalse(recovered.owners or recovered.ready)

    def test_reserve_interrupted_while_retiring_previous_owner(self):
        for stage in ("event","head","committed"):
            with self.subTest(stage=stage):
                root = self.fixture()
                with dispatch(root,CAT,0) as leader:
                    old = leader.grant(0)
                    enter(root,old)
                    leader.decide(old,evidence(old))
                self.interrupt(root,"retire",stage)
                state = read_state(root,CAT)
                self.assertEqual(state.epoch,2)
                self.assertEqual(state.owners,{} if stage=="committed" else {0:old})
                with dispatch(root,CAT,2) as second:
                    if state.owners:
                        second.release(old)
                    fresh = second.grant(0)
                    with self.assertRaises(ValueError):
                        second.release(old)
                    latest = read_state(root,CAT)
                    self.assertEqual(latest.owners,{0:fresh})
                    self.assertEqual(latest.receipts,state.receipts)
                    self.assertFalse(latest.ready)

    def test_no_reuse_of_two_busy_slots_after_two_takeovers(self):
        root = self.fixture()
        with ExitStack() as readers:
            with dispatch(root,CAT,0) as leader:
                left, right = leader.grant(0), leader.grant(1)
                readers.enter_context(reading(root,CAT,left))
                readers.enter_context(reading(root,CAT,right))
            for generation in (1,2):
                with dispatch(root,CAT,generation) as new:
                    for ticket in (left,right):
                        with self.assertRaises(RuntimeError):
                            new.release(ticket)
                        with self.assertRaises(RuntimeError):
                            new.grant(ticket.slot)
                    self.assertEqual(read_state(root,CAT).owners,{0:left,1:right})
        with dispatch(root,CAT,3) as final:
            final.release(left)
            self.assertEqual(final.grant(0).role,0)
            self.assertEqual(read_state(root,CAT).owners[1],right)

    def test_same_slot_new_owner_rejects_late_verdict_without_rotation(self):
        root = self.fixture()
        with dispatch(root,CAT,0) as leader:
            old = leader.grant(0)
            enter(root,old)
            self.assertTrue(leader.decide(old,evidence(old)))
            self.assertFalse(leader.decide(old,evidence(old)))
            with self.assertRaisesRegex(ValueError,"Conflicting verdict"):
                leader.decide(old,evidence(old,True))
            leader.release(old)
            fresh = leader.grant(0)
            enter(root,fresh)
            before = read_state(root,CAT)
            for stale in (old,replace(fresh,ordinal=old.ordinal),replace(fresh,role=old.role)):
                with self.assertRaises(ValueError):
                    leader.decide(stale,evidence(stale))
            self.assertEqual(read_state(root,CAT),before)
            leader.decide(fresh,evidence(fresh,True))
            leader.release(fresh)
            state = read_state(root,CAT)
            self.assertEqual((state.done,state.ready,len(state.receipts)),({0,3},{0},2))

    def test_uncommitted_or_forged_grant_cannot_begin(self):
        root = self.fixture()
        with dispatch(root,CAT,0) as leader:
            with self.assertRaises(ValueError):
                enter(root,Ticket(CAT.scope,1,0,0,2))
            ticket = leader.grant(0)
            with self.assertRaises(ValueError):
                leader.decide(ticket,evidence(ticket))
            with self.assertRaises(ValueError):
                leader.release(ticket)
            with self.assertRaises(RuntimeError), dispatch(root,CAT,1):
                self.fail("Concurrent dispatcher")
            enter(root,ticket)
            with self.assertRaises(ValueError):
                enter(root,ticket)
            with self.assertRaises(ValueError):
                leader.decide(ticket,{})

    def test_mixed_context_missing_tail_or_gap_fail_closed(self):
        for statement in ("DELETE FROM journal WHERE seq=2",
                          "UPDATE journal SET hash='bad' WHERE seq=1",
                          "UPDATE journal SET body='[]' WHERE seq=2",
                          "UPDATE head SET n=42", "DELETE FROM head",
                          "UPDATE epoch SET gap=1 WHERE g=1"):
            with self.subTest(statement=statement):
                root = self.fixture()
                with dispatch(root,CAT,0) as leader:
                    leader.grant(0)
                with locked(root,"state",CAT.scope) as db:
                    db.execute(statement)
                with self.assertRaises(ValueError), dispatch(root,CAT,1):
                    self.fail("Broken history was accepted")
        with self.assertRaisesRegex(ValueError,"Unverified authority"):
            read_state(root,replace(CAT,context="B"*64))

    def test_valid_hash_is_insufficient_for_wrong_priority(self):
        root = self.fixture()
        with dispatch(root,CAT,0) as leader:
            parent = read_state(root,CAT)
            leader.grant(0)
        action = ["grant",0,9]
        h = digest(encode([parent.head,2,action]).encode())
        with locked(root,"state",CAT.scope) as db:
            db.execute("UPDATE journal SET body=?,hash=? WHERE seq=2",(encode(action),h))
            db.execute("UPDATE head SET hash=?",(h,))
        with self.assertRaisesRegex(ValueError,"priority"):
            read_state(root,CAT)

    def test_missing_journal_is_not_recreated(self):
        root = self.fixture()
        db = root/"state.sqlite"
        db.rename(root/"offline.sqlite")
        with self.assertRaises(sqlite3.OperationalError):
            read_state(root,CAT)
        self.assertFalse(db.exists())

    def test_source_can_end_before_first_reader(self):
        root = self.fixture()
        def trace():
            yield ("round",0,1,-1,-1,0)
            yield ("grant",1,1,0,0,0)
            self.fail("Looked at the future")
        def stop(folder,catalog,state):
            if state.seq == 2:
                raise InterruptedError()
        with self.assertRaises(InterruptedError):
            stream(root,CAT,trace(),lambda _:self.fail("Read a future result"),audit=stop)
        prefix = read_state(root,CAT)
        self.assertEqual((prefix.seq,len(prefix.owners),len(prefix.entered)),(2,1,0))
        with dispatch(root,CAT,1) as first:
            first.release(prefix.owners[0])
            self.assertFalse(read_state(root,CAT).ready)
