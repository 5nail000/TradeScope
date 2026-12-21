import unittest

from history_response import lesson


class ResponseTests(unittest.TestCase):
    def test_independent_evidence(self):
        model = lesson()
        lab = model["responseLab"]
        self.assertIs(model["synthetic"], True)
        self.assertEqual(set(lab["orders"]), {"1","2"})
        for key, history, response in [("1",1000,1020), ("2",5,1025)]:
            cases = lab["orders"][key]
            self.assertEqual(model["timing"][key]["first_ms"], history)
            self.assertEqual(cases["sync"]["call"]["ms"], response)
            self.assertEqual(cases["async_call"]["call"]["ms"], 2)
            self.assertEqual(cases["unrelated"]["response"]["state"], "unlinked")
            self.assertEqual(cases["conflict"]["response"]["state"], "conflict")
            for mode, case in cases.items():
                self.assertEqual(case["history"]["ms"], history)
                self.assertEqual(case["history"]["at_least_1000"], key=="1")
                self.assertEqual(case["response"]["ms"], response if mode in ("sync","async_call") else None)
                self.assertIsNone(case["before_registration_ms"])
                self.assertIsNone(case["broker_cause"])

    def test_reading_scopes(self):
        data = lesson()["responseLab"]["ping"]
        self.assertEqual(data["recent"]["last_read_ms"], 3.2)
        self.assertEqual(data["recent"]["reads"], 100)
        self.assertEqual(data["stale"]["read_age_us"], 2000000)
        self.assertEqual(data["other"]["reads"], 0)
        for name,item in data.items():
            self.assertIsNone(item["probe_count"])
            self.assertIsNone(item["probe_age_us"])
            if name!="recent":
                self.assertIsNone(item["last_read_ms"])
