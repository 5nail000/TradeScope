from dataclasses import replace
import unittest

from profile_gate import Chart, Profile, Evidence, inspect

BASE = Profile("demo","lab",tuple(Chart(f"id{i}","X","M5",f"EA{i}","1",f"cfg{i}","fixture")
               for i in range(10)),("https://lab.invalid",),True,False,True)
A = Chart("extra","X","H1","Observer","1","lab","observe")
URL = "https://observer.invalid"
PLUS = replace(BASE,charts=BASE.charts+(A,),urls=BASE.urls+(URL,))
REMOTE = replace(BASE,algo_enabled=True)
WITH = replace(PLUS,algo_enabled=True)


def fixture():
    rows = (("before",BASE,REMOTE),("staged",PLUS,REMOTE),("installed",PLUS,WITH),
            ("revoked",PLUS,WITH),("restaged",BASE,WITH),("restored",BASE,REMOTE))
    return [Evidence(stage,"trial",i,local,remote,11,("remote",),i>=3)
            for i,(stage,local,remote) in enumerate(rows)]


def check(frames):
    return inspect(BASE,A,URL,frames)


class ProfileTest(unittest.TestCase):
    def test_six_observations(self):
        self.assertEqual(check(fixture()),dict(status="verified_fixture",issues=[],missing=[]))

    def test_revocation_is_not_removal(self):
        frames = fixture()
        self.assertEqual(check(frames[:4])["missing"],["restaged","restored"])
        frames[-1] = replace(frames[-1],remote=WITH)
        self.assertIn("restored:remote:charts",check(frames)["issues"])

    def test_extra_missing_or_duplicate(self):
        for charts in (PLUS.charts[1:],PLUS.charts+(A,),PLUS.charts[:-2]+(A,A)):
            frames = fixture()[:2]
            frames[-1] = replace(frames[-1],local=replace(PLUS,charts=charts))
            self.assertEqual(check(frames)["status"],"blocked")

    def test_changed_chart(self):
        for field,value in (("config","other"),("version","2"),("mode","other"),("symbol","Y"),
                            ("timeframe","H4"),("needs_dll",True),("indicators",("extra",))):
            frames = fixture()
            edited = (replace(BASE.charts[0],**{field:value}),)+BASE.charts[1:]
            frames[-1] = replace(frames[-1],remote=replace(REMOTE,charts=edited))
            self.assertEqual(check(frames)["status"],"blocked")

    def test_capacity_known_before_preparation(self):
        for limit,status in ((10,"blocked"),(None,"incomplete")):
            frames = fixture()
            frames[0] = replace(frames[0],limit=limit)
            self.assertEqual(check(frames)["status"],status)

    def test_no_assumption_on_missing_manifest(self):
        for key in ("local","remote","limit","sources","access_revoked"):
            frames = fixture()
            frames[-1] = replace(frames[-1],**{key:None})
            self.assertEqual(check(frames)["status"],"incomplete")

    def test_wrong_local_permissions_and_host(self):
        for change in (dict(algo_enabled=True),dict(urls=PLUS.urls),dict(request_enabled=False),
                       dict(account="second"),dict(server="other"),dict(demo=False)):
            frames = fixture()
            frames[-1] = replace(frames[-1],local=replace(BASE,**change))
            self.assertEqual(check(frames)["status"],"blocked")

    def test_duplicate_source_or_no_revocation(self):
        for change in (dict(sources=("remote","local")),dict(sources=()),dict(access_revoked=False)):
            frames = fixture()
            frames[3] = replace(frames[3],**change)
            self.assertEqual(check(frames)["status"],"blocked")

    def test_stale_evidence(self):
        for change in (dict(run="previous"),dict(sequence=1),dict(stage="revoked")):
            frames = fixture()
            frames[-1] = replace(frames[-1],**change)
            with self.assertRaises(ValueError):
                check(frames)

    def test_reject_other_contexts(self):
        for reference in (replace(BASE,demo=False),replace(BASE,algo_enabled=True),
                          replace(BASE,charts=BASE.charts*2)):
            with self.assertRaises(ValueError):
                inspect(reference,A,URL,fixture())
