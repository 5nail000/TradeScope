"""Synthetic WARM-12 evidence, independent of the private MT5 archive."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from integrity_report import FIRST, LAST, TIERS, digest, inspect, mutation, serialize
from recover_report import seal


def fake_run(folder, mode=0, split=False):
    def marker(key,value):
        (folder/f"{key}.txt").write_text(seal(f"{'A'*64}:{key}:{value}"))
    def log(role,items):
        rows=[["start",role,mode,6414,f"S{role%10}"],*items,["stop",200,0,-1,role,0]]
        (folder/f"worker_{role}.tsv").write_text("".join("\t".join(map(str,row))+"\n" for row in rows))
        marker(f"ready_{role}",1)
        marker(f"end_{role}",1)
    ref={f"S{i}":[[str(FIRST+i),"10","11","0","6","0","0"]]*2 for i in range(10)}
    events=[["round",0,1,-1,-1,0]]
    tiers=(0,*TIERS[1:])
    for i,r in enumerate(sorted(range(10),key=lambda k:(tiers[k],k))):
        t=i*10+1
        key=f"1_0_{r}"
        symbol=f"S{r}"
        body=serialize(ref[symbol])
        binding=f"{key}:{symbol}:{FIRST}:{LAST}:2:{digest(body)}"
        (folder/f"data_{key}.tsv").write_bytes(body)
        for prefix,value in (("offer",binding),("verified","0:"+binding),("entered",1),("candidate",2)):
            marker(f"{prefix}_{key}",value)
        log(r,[["enter",t+1,1,0,r,0],["read",t+2,1,0,r,2],
               *[["tick",1,*row] for row in ref[symbol]],
               ["candidate",t+3,1,0,r,2],["leave",t+4,1,0,r,0]])
        events.extend([["grant",t,1,0,r,tiers[r]],["verify",t+5,1,0,r,100],["accept",t+6,1,0,r,2]])
        if split:
            events.extend([[op,t+6,1,0,r,us] for op,us in
                           (("before",140),("payload",50),("wait",5),("after",110))])
    events.extend([["summary",150,1,-1,-1,10],["complete",151,1,-1,-1,10]])
    log(10,events)
    marker("epoch",1)
    marker("queue","1:-1:-1")
    marker("finish","verified")
    return ref


class IntegrityTests(unittest.TestCase):
    def test_exact_duplicate_ticks_are_preserved(self):
        with TemporaryDirectory() as tmp:
            ref=fake_run(Path(tmp))
            result=inspect(Path(tmp),ref)
            self.assertEqual((result["accepted"],result["rows"]),([10],20))

    def test_pre_admission_required(self):
        for old,new in (("verify","accept"),("verify\t6","verify\t3"),
                        ("accept\t7","reject\t7"),("complete","incomplete")):
            with self.subTest(old=old),TemporaryDirectory() as tmp:
                folder=Path(tmp)
                ref=fake_run(folder)
                p=folder/"worker_10.tsv"
                p.write_text(p.read_text().replace(old,new,1))
                with self.assertRaises(ValueError):
                    inspect(folder,ref)

    def test_stale_offer_wrong_binding_and_competing_verdict(self):
        for key in ("offer_1_0_0","verified_1_0_0","rejected_1_0_0"):
            with self.subTest(key=key),TemporaryDirectory() as tmp:
                folder=Path(tmp)
                ref=fake_run(folder)
                (folder/(key+".txt")).write_text(seal(f"{'A'*64}:{key}:2_0_0:other"))
                with self.assertRaises(ValueError):
                    inspect(folder,ref)

    def test_payload_substitution_even_with_correct_offer(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            ref=fake_run(folder)
            p=folder/"data_1_0_0.tsv"
            payload=p.read_bytes().replace(b"\t10\t",b"\t09\t",1)
            p.write_bytes(payload)
            body=f"{'A'*64}:offer_1_0_0:1_0_0:S0:{FIRST}:{LAST}:2:{digest(payload)}"
            (folder/"offer_1_0_0.txt").write_text(seal(body))
            with self.assertRaisesRegex(ValueError,"Unexpected change"):
                inspect(folder,ref)

    def test_same_millisecond_changes_are_detected(self):
        rows=[["100","10","11","0",str(i),"0","0"] for i in range(300)]
        for role in (1,7):
            changed=rows.copy()
            if role==1:
                changed[111],changed[112]=changed[112],changed[111]
            else:
                changed[279]=changed[278]
            mutation(1,1,role,rows,serialize(changed))
            with self.assertRaisesRegex(ValueError,"Unexpected change"):
                mutation(1,2,role,rows,serialize(changed))
            with self.assertRaisesRegex(ValueError,"Incorrect injected fault"):
                mutation(1,1,role,rows,serialize(rows))

    def test_no_trading_network_or_market_watch_actions(self):
        for name in ("RecoverWarm.mq5","IntegrityWarm.mq5","IntegrityGate.mqh","RecordDigest.mqh",
                     "SplitWarm.mq5","SplitGate.mqh"):
            code=(Path(__file__).parents[1]/"mql5"/name).read_text(encoding="utf-8")
            self.assertNotRegex(code,r"OrderSend|OrderCheck|CTrade|WebRequest|SocketCreate|#import|SymbolSelect")
