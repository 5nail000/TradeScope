import unittest

from history_sources import monitoring


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.data = monitoring("2024-01-02 12:00:00.000")
        self.cases = self.data["cases"]

    def test_separate_sources_and_markets(self):
        for key, expected in dict(quiet="ticks_fresh",closed="session_closed",quotes="no_recent_quotes",
                                  offline="broker_disconnected",lost="heartbeat_missing",stale="api_stale",
                                  queue="no_recent_quotes",restored="ticks_fresh",conflict="schedule_conflict").items():
            a,b = self.cases[key]["agents"]
            self.assertEqual(a["symbols"][0]["status"],expected)
            self.assertEqual(b["symbols"][0]["status"],"api_stale" if key=="stale" else "ticks_fresh")
            self.assertNotEqual(a["session"],b["session"])
            if key in ("closed","quotes","conflict"):
                self.assertEqual(a["symbols"][1]["status"],"ticks_fresh")
        self.assertEqual(self.cases["quiet"]["agents"][0]["trades"],0)
        self.assertIsNone(self.cases["lost"]["agents"][0]["trades"])
        self.assertEqual(self.cases["stale"]["asOf"],"2024-01-02 12:00:00")
        for agent in self.cases["stale"]["agents"]:
            self.assertLessEqual(agent["lastAck"],self.cases["stale"]["asOf"])

    def test_order_sync_does_not_reconstruct_ticks(self):
        a = self.cases["queue"]["agents"][0]
        self.assertEqual(a["pending"],8)
        self.assertIsNone(a["gaps"][0]["end"])
        r = self.cases["restored"]["agents"][0]
        self.assertTrue(r["reconciled"])
        self.assertEqual(r["pending"],0)
        self.assertEqual(r["gaps"][0]["start"],a["gaps"][0]["start"])
        self.assertEqual(r["gaps"][0]["end"],"2024-01-02 12:01:40")
