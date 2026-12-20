from dataclasses import replace
from fractions import Fraction as F
import unittest

from recovery_cases import TAG, fixtures, controls
from recovery_lab import Endpoint, classify, cohort, incidence, cluster_interval, historical_rank, alternative


class CompetingRiskTests(unittest.TestCase):
    def test_control(self):
        r=controls()["recovery"]
        s=r["summary"]
        self.assertEqual((s["n"],s["observed"],s["unknown"]),(5,2,1))
        self.assertEqual(s["empirical_bounds"],(F(2,5),F(3,5)))
        self.assertEqual((s["event"],s["competing"],s["still_at_risk"]),(F(1,2),F(1,5),F(3,10)))
        self.assertEqual([x["risk"] for x in s["curve"]],[5,4,2,1])
        self.assertEqual(r["bootstrap"]["reason"],"few_clusters")
        self.assertEqual(sum(r["excluded"].values()),3)

    def test_recovery_is_not_profit(self):
        first=fixtures()[0]
        self.assertEqual(classify(first,300,500,"recovery")[0].elapsed,10)
        self.assertEqual(classify(first,300,500,"profit")[0].outcome,"competing")
        self.assertEqual(classify(fixtures()[1],300,500,"deeper")[0].outcome,"event")
        closed=classify(fixtures()[2],300,500,"profit")[0]
        self.assertEqual((closed.elapsed,closed.outcome),(50,"event"))
        self.assertEqual(classify(fixtures()[2],300,500,"recovery")[0].elapsed,20)

    def test_no_extrapolation(self):
        group=cohort(fixtures(),TAG,300,500,"recovery")[0]
        self.assertIsNone(incidence(group,41)["event"])
        self.assertIsNone(incidence([],0)["event"])
        self.assertEqual(incidence(group,9)["event"],0)
        self.assertEqual(incidence(group[:1],99)["event"],1)

    def test_gap_and_repeats(self):
        case=fixtures()[0]
        self.assertEqual(len(cohort([case,case],TAG,300,500,"profit")[0]),1)
        with self.assertRaises(ValueError):
            cohort([case,replace(case,closed=False)],TAG,300,500,"profit")
        broken=replace(case,path=((0,None,None),)+case.path)
        self.assertEqual(classify(broken,300,500,"recovery"),(None,"gap_before_entry"))

    def test_rank_no_future_data(self):
        base=fixtures()
        ref=[(base[0],1),(base[1],5),(base[2],1),(base[4],1),(base[6],1)]
        self.assertEqual(historical_rank(300,ref,5,TAG),dict(n=1,percentile=1))
        self.assertEqual(historical_rank(300,ref,6,TAG)["percentile"],F(1,2))
        self.assertEqual(historical_rank(300,ref+ref[:1],6,TAG)["percentile"],F(1,2))
        self.assertIsNone(historical_rank(300,ref,0,TAG)["percentile"])

    def test_cluster_sampling(self):
        sample=[Endpoint(str(i),str(i//2),10,"event" if (i//2)%2 else "competing") for i in range(24)]
        a=cluster_interval(sample,40)
        self.assertEqual(a["clusters"],12)
        self.assertEqual(a,cluster_interval(sample[::-1],40))
        self.assertLess(a["interval"][0],F(1,2))
        self.assertGreater(a["interval"][1],F(1,2))
        self.assertIsNone(cluster_interval([replace(r,cluster="one") for r in sample],40)["interval"])

    def test_first_crossing_no_future_assumption(self):
        r=controls()["alternative"]
        self.assertEqual([r[k]["points"] for k in ("sl","tp","be","trailing","held")],[-50,300,-10,-10,120])
        self.assertTrue(r["sl"]["jump"])
        self.assertEqual(r["trailing"]["level"],220)
        self.assertEqual(r["held"]["ms"],10001)
        self.assertIsNone(alternative([(0,2),(1,None),(3,30)],tp=10)["points"])
        self.assertEqual(alternative([(0,2),(1,30),(3,None)],tp=10)["points"],30)
        self.assertIsNone(alternative([(0,2)],completed=False)["points"])


if __name__ == "__main__":
    unittest.main()
