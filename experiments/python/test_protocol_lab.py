import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from protocol_lab import (Inbox, Principal, Reject, MAX_BODY, MAX_ACK, accepted, condition, encode,
                          example, parse)


class PacketTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "inbox.sqlite"
        self.box = Inbox(self.path)
        self.addCleanup(lambda: self.box.close())
        self.user = Principal("lab","observer-B")
        self.raw = encode(example())

    def counts(self):
        return tuple(self.box.db.execute("SELECT COUNT(*) FROM "+t).fetchone()[0]
                     for t in ("packets","observations","membership"))

    def test_exact_limit_in_bytes(self):
        body = self.raw.ljust(MAX_BODY, b" ")
        ack = self.box.commit(self.user, body)
        self.assertTrue(accepted(body, 200, ack))
        self.assertFalse(accepted(self.raw, 200, ack))
        with self.assertRaisesRegex(Reject, "size"):
            self.box.commit(self.user, body+b" ")

    def test_atomic_interruption_and_lost_ack(self):
        for fault, counts in [("before", (0,0,0)), ("after", (1,3,3))]:
            with self.assertRaises(InterruptedError):
                self.box.commit(self.user, self.raw, interrupt=fault)
            self.box.close()
            self.box = Inbox(self.path)
            self.assertEqual(self.counts(), counts)
        ack = self.box.commit(self.user, self.raw)
        self.assertTrue(accepted(self.raw,200,ack))
        self.assertEqual(self.counts(), (1,3,3))

    def test_scope_and_revocation(self):
        for user in [None, Principal("lab","observer-A"), Principal("other","observer-B"),
                     Principal("lab","observer-B",enabled=False)]:
            with self.assertRaisesRegex(Reject, "denied"):
                self.box.commit(user, self.raw)
        self.assertEqual(self.counts(), (0,0,0))

    def test_repack_and_session(self):
        self.box.commit(self.user, self.raw)
        doc = example()
        doc["packet"] = "repacked"
        doc["events"].reverse()
        self.box.commit(self.user, encode(doc))
        self.assertEqual(self.counts(), (2,3,6))
        doc["session"] = "next"
        self.box.commit(self.user, encode(doc))
        self.assertEqual(self.counts(), (3,6,9))

    def test_sequence_and_version_conflicts(self):
        self.box.commit(self.user, self.raw)
        doc = example()
        doc["events"][0]["id"] = "new"
        with self.assertRaisesRegex(Reject, "packet_conflict"):
            self.box.commit(self.user, encode(doc))
        doc["packet"] = "second"
        doc["events"].insert(0,dict(doc["events"][1],id="gap-a",seq="8"))
        with self.assertRaisesRegex(Reject, "observation_conflict"):
            self.box.commit(self.user, encode(doc))
        self.assertEqual(self.counts(), (1,3,3))

    def test_bad_event_last(self):
        for value in (0,-1,"1e-2","0","NaN","0.000000001"):
            doc = example()
            doc["events"].reverse()
            doc["events"][-1]["payload"]["lots"] = value
            with self.assertRaisesRegex(Reject, "volume"):
                self.box.commit(self.user,encode(doc))
        self.assertEqual(self.counts(),(0,0,0))
        self.box.commit(self.user,self.raw)
        self.assertEqual(self.counts(),(1,3,3))

    def test_bad_json_and_commands(self):
        for raw in [b'\xff',b'{}',b'[]',self.raw[:-1],self.raw.replace(b'"v":1',b'"v":1,"v":1'),
                    encode(example()|dict(command="pause")),encode(example()|dict(v=True)),
                    encode(example()|dict(v=2)),encode(example()|dict(events=[]))]:
            with self.assertRaises(Reject):
                self.box.commit(self.user, raw)
        self.assertEqual(self.counts(),(0,0,0))

    def test_large_numbers_and_invalid_gap(self):
        self.assertEqual(parse(self.raw)["events"][0]["payload"]["deal"],"9007199254740993")
        for bad in (9007199254740993, str(2**64), "0","09"):
            doc = example()
            doc["events"][0]["payload"]["deal"] = bad
            with self.assertRaises(Reject):
                self.box.commit(self.user,encode(doc))
        doc = example()
        doc["events"][1]["payload"]["until_us"] = "99"
        with self.assertRaises(Reject):
            parse(encode(doc))

    def test_ack_requires_exact_binding(self):
        ack = self.box.commit(self.user,self.raw)
        self.assertFalse(accepted(self.raw,201,ack))
        self.assertFalse(accepted(self.raw,200,ack.ljust(MAX_ACK+1)))
        self.assertFalse(accepted(self.raw,200,ack.replace(b'"v":1',b'"v":1,"v":1')))
        for mutation in [dict(session="other"),dict(command="reset"),dict(v=True),dict(count=3.0),
                         dict(count=1),dict(status="queued"),dict(account="other"),dict(agent="other"),
                         dict(packet="other"),dict(sha256="0"*64)]:
            self.assertFalse(accepted(self.raw,200,encode(json.loads(ack)|mutation)))


class HealthTests(unittest.TestCase):
    def test_saturday_and_disconnect(self):
        for stale, connected, activity, fresh, result in [
            (False,True,"closed",False,"closed_session"),(False,True,"closed",True,"schedule_conflict"),
            (True,True,"closed",False,"missing_heartbeat"),(False,False,"closed",False,"disconnected"),
            (False,True,"unknown",False,"no_recent_quotes"),(False,True,"active",True,"ticks_received")]:
            self.assertEqual(condition(stale=stale,connected=connected,activity=activity,fresh_tick=fresh),result)


if __name__ == "__main__":
    unittest.main()
