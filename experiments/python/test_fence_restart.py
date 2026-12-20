"""Destructive events are confined to child processes in a fresh temporary fixture."""
from contextlib import contextmanager
from dataclasses import replace
from multiprocessing import get_context
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from fence_restart import Scope, acquire, busy, generation, initialize, locked, recover, submit


LAB = Scope("lab","demo","assignment-1")


def actor(folder,role,pipe):
    if role=="supervisor":
        with locked(folder,"leader",LAB):
            pipe.send(True)
            if pipe.recv()=="exit":
                os._exit(25)
    elif role=="torn":
        with recover(folder,LAB,1,crash=lambda:os._exit(26)):
            raise AssertionError("Unexpected commit")
    else:
        with acquire(folder,LAB,1,role) as grant:
            pipe.send(grant)
            action=pipe.recv()
            if action=="exit":
                os._exit(27)
            pipe.send(submit(folder,grant))


@contextmanager
def child(folder,role):
    ctx=get_context("spawn")
    parent,other=ctx.Pipe()
    proc=ctx.Process(target=actor,args=(folder,role,other))
    proc.start()
    other.close()
    try:
        if role!="torn" and not parent.poll(15):
            raise TimeoutError("Child startup")
        yield proc,parent
    finally:
        parent.close()
        proc.join(5)
        if proc.is_alive():
            proc.terminate()
            proc.join(5)
        proc.close()


class FenceRestart(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        initialize(self.root,LAB)

    def test_loss_of_leader_and_two_late_workers(self):
        with child(self.root,"supervisor") as (p,lead):
            self.assertTrue(lead.recv())
            with child(self.root,"X") as (first,left):
                x=left.recv()
                with child(self.root,"Y") as (second,right):
                    y=right.recv()
                    self.assertEqual((x.slot,y.slot),(0,1))
                    with self.assertRaisesRegex(RuntimeError,"alive"),recover(self.root,LAB,1):
                        self.fail()
                    lead.send("exit")
                    p.join(10)
                    self.assertEqual(p.exitcode,25)
                    with recover(self.root,LAB,1) as new:
                        self.assertEqual(new.epoch,2)
                        self.assertEqual(busy(self.root,LAB),(True,True))
                        with acquire(self.root,LAB,2,"urgent") as none:
                            self.assertIsNone(none)
                        left.send("return")
                        self.assertTrue(left.poll(10))
                        self.assertFalse(left.recv())
                        first.join(10)
                        self.assertEqual(first.exitcode,0)
                        with self.assertRaisesRegex(ValueError,"still in use"),acquire(self.root,LAB,2,"Y"):
                            self.fail()
                        with acquire(self.root,LAB,2,"urgent") as urgent:
                            self.assertEqual(urgent.slot,0)
                            self.assertTrue(submit(self.root,urgent))
                            self.assertFalse(submit(self.root,x))
                            self.assertFalse(new.accept(0,"urgent"))
                        self.assertTrue(new.accept(0,"urgent"))
                        right.send("return")
                        self.assertTrue(right.poll(10))
                        self.assertFalse(right.recv())
                        second.join(10)
                        self.assertEqual(second.exitcode,0)
                        self.assertEqual(busy(self.root,LAB),(False,False))
                        for key in ("X","Y"):
                            with acquire(self.root,LAB,2,key) as fresh:
                                self.assertTrue(submit(self.root,fresh))
                            self.assertTrue(new.accept(fresh.slot,key))
                        with locked(self.root,"state",LAB) as db:
                            self.assertEqual(db.execute("SELECT COUNT(*) FROM ready WHERE g=2").fetchone(),(3,))
                            self.assertEqual(db.execute("SELECT gap FROM epoch WHERE g=2").fetchone(),(1,))

    def test_leader_dies_during_rotation(self):
        with child(self.root,"torn") as (p,_):
            p.join(15)
            self.assertEqual(p.exitcode,26)
        with locked(self.root,"state",LAB) as db:
            self.assertEqual(generation(db),1)
        with recover(self.root,LAB,1) as new:
            self.assertEqual(new.epoch,2)

    def test_worker_dies_without_completion(self):
        with child(self.root,"X") as (p,pipe):
            old=pipe.recv()
            pipe.send("exit")
            p.join(10)
            self.assertEqual(p.exitcode,27)
        with recover(self.root,LAB,1) as new:
            self.assertFalse(new.accept(old.slot,"X"))
            with acquire(self.root,LAB,new.epoch,"X") as fresh:
                self.assertTrue(submit(self.root,fresh))
            self.assertTrue(new.accept(fresh.slot,"X"))

    def test_before_rotation_staged_result_is_not_readiness(self):
        with acquire(self.root,LAB,1,"X") as old:
            self.assertTrue(submit(self.root,old))
        with recover(self.root,LAB,1) as new:
            self.assertFalse(new.accept(0,"X"))
            with acquire(self.root,LAB,2,"X") as fresh:
                self.assertFalse(submit(self.root,replace(fresh,symbol="Y")))
                self.assertTrue(submit(self.root,fresh))
            self.assertTrue(new.accept(fresh.slot,"X"))
            self.assertFalse(new.accept(fresh.slot,"X"))
            with self.assertRaises(ValueError),acquire(self.root,LAB,2,"X"):
                self.fail()
        with self.assertRaises(sqlite3.ProgrammingError):
            new.accept(0,"X")

    def test_wrong_assignment_or_stale_witness(self):
        for attr in ("terminal","account","assignment"):
            with self.assertRaises(ValueError),recover(self.root,replace(LAB,**{attr:"other"}),1):
                self.fail()
        with self.assertRaises(ValueError),recover(self.root,LAB,2):
            self.fail()
        with locked(self.root,"state",LAB) as db:
            self.assertEqual(generation(db),1)

    def test_missing_lock_file_not_recreated(self):
        path=self.root/"slot0.sqlite"
        path.rename(self.root/"unavailable.sqlite")
        with self.assertRaises(sqlite3.OperationalError),recover(self.root,LAB,1):
            self.fail()
        self.assertFalse(path.exists())
        with self.assertRaises(ValueError):
            initialize(self.root,LAB)
