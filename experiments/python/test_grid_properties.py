"""Seeded invariants against independent, closed-form cashflow and drawdown oracles."""
from decimal import Decimal as D
from itertools import combinations
import random
import unittest

from basket_cases import run, trade
from basket_lab import Frame, Quote, selected, ordered_points


def make_case(seed):
    rng = random.Random(seed)
    size = rng.randint(8,30)
    split = rng.randint(2,size-4)
    turn = rng.randint(split+1,size-3)
    v = D(rng.randint(2,12))/10
    reduce_by = D(rng.randint(1,int(v*10)-1))/10
    extra = D(rng.randint(1,12))/10
    sell = D(rng.randint(1,12))/10
    base = D(100)
    frames=[]
    oracle=[]
    for i in range(size):
        bid=base+D(rng.randint(-250,250))/100
        ask=bid+D(rng.randint(0,30))/100
        quote=Quote(i,bid,ask)
        events=[]
        if i==0:
            buy_open,sell_open=ask,bid
            events=[trade("a","long","BUY",v,ask,fee="-1"),
                    trade("b","short","SELL",sell,bid,actor="Hedge",magic=42)]
        if i==1:
            second_open=ask
            events=[trade("c","second","BUY",extra,ask)]
        if i==split:
            cut=bid
            events=[trade("d","long","SELL",reduce_by,bid,profit=(bid-buy_open)*100*reduce_by,
                          actor="Manager",magic=77,fee="-0.5")]
        if i==turn:
            sold=bid
            events=[trade("e","long","SELL",v-reduce_by,bid,profit=(bid-buy_open)*100*(v-reduce_by))]
        if i==size-2:
            end_bid=bid
            events=[trade("f","second","SELL",extra,bid,profit=(bid-second_open)*100*extra)]
        if i==size-1:
            events=[trade("g","short","BUY",sell,ask,profit=(sell_open-ask)*100*sell,
                          actor="Hedge",magic=42)]
        rng.shuffle(events)
        frames.append(Frame(i,{"X":quote},tuple(events+events)))
        # Revalue each original lot fraction at its own exit price from that point onward.
        first_price=cut if i>=split else bid
        rest_price=sold if i>=turn else bid
        a=((first_price-buy_open)*reduce_by+(rest_price-buy_open)*(v-reduce_by))*100-D(1)
        if i>=1:
            a+=((end_bid if i>=size-2 else bid)-second_open)*100*extra
        if i>=split:
            a-=D(".5")
        b=(sell_open-ask)*100*sell
        oracle.append((a,b))
    return frames,oracle


class GridPropertyTests(unittest.TestCase):
    def test_seeded_paths(self):
        for seed in range(250):
            with self.subTest(seed=seed):
                frames,oracle=make_case(seed)
                result=run(frames)
                values=[sum(row) for row in oracle]
                # Independent pre-fill oracle. Rewind charges and spread on new
                # lots. All exits here execute at the current close-side price.
                all_values=[]
                for frame,final in zip(frames,values):
                    q=frame.quotes["X"]
                    unique={f.ticket:f for f in frame.fills}
                    increments=[f.charges-((q.ask-q.bid)*100*f.lots if f.entry=="in" else 0)
                                for f in unique.values()]
                    value=final-sum(increments)
                    if frame.ms and increments:
                        all_values.append(value)
                    for delta in increments[:-1]:
                        value+=delta
                        all_values.append(value)
                    all_values.append(final)
                expected=max([D(0)]+[p-q for p,q in combinations([D(0)]+all_values,2)])
                rows=result["timeline"]
                self.assertEqual([r["total"] for r in ordered_points(rows)],all_values)
                self.assertEqual([r["total"] for r in rows],values)
                self.assertEqual([r["owners"]["Grid"]["total"] for r in rows],[r[0] for r in oracle])
                self.assertEqual(result["portfolio"]["drawdown"],expected)
                self.assertEqual(sum((result["portfolio"]["contributions"] or {}).values()),expected)
                self.assertEqual(selected(rows,[{"Hedge","Grid"},{"Grid"}]),result["portfolio"])
                self.assertEqual(rows[-1]["gross"]["X"],0)
                self.assertEqual(rows[-1]["net"]["X"],0)
                self.assertEqual(sum(c["metrics"]["final_usd"] for c in result["cycles"]),values[-1])
                for c in result["cycles"]:
                    p=c["metrics"]
                    self.assertEqual(p["loss_ms"]+p["profit_ms"]+p["flat_ms"],p["duration_ms"])


if __name__=="__main__":
    unittest.main()
