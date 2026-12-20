"""Synthetic WARM-10 negative controls. No MT5 installation or archive required."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from recover_report import inspect, seal, verify


def fixture(mode=1):
    primary = [("grant",10,1,0,3,0), ("grant",10,1,1,8,0),
               ("fault" if mode else "retire",1200,1,-1,-1,0)]
    take = 5500 if mode==3 else 1300
    backup = [("denied",50,1,-1,-1,0), ("position",50,1,-1,0,0),
              ("acquired",take,1,-1,-1,0)]
    attempts = {}
    for s,r,t in [(0,3,4100),(1,8,7100)]:
        attempts[1,r] = dict(slot=s,enter=20,read=t-40,decision=t-20,leave=t,status="stale",ticks=2)
    if mode==2:
        return mode,primary,backup+[("blocked",take,1,-1,-1,0), ("halt",7200,1,-1,-1,0)],attempts
    backup += [("rotate",take+1,2,-1,-1,2 if mode==3 else 3),
               ("free",max(take+2,4200),2,0,3,0)]
    for i,(r,tier) in enumerate([(0,0),(3,0),(1,1),(6,1),(2,2),(4,2),(9,2),(5,3),(7,3),(8,0)]):
        if r==8:
            backup.append(("free",7110,2,1,8,0))
        start=5600+i*100 if r!=8 else 7200
        slot=int(r==8)
        backup.extend([("grant",start,2,slot,r,tier), ("accept",start+90,2,slot,r,2)])
        attempts[2,r]=dict(slot=slot,enter=start+10,read=start+20,decision=start+40,
                           leave=start+50,status="candidate",ticks=2)
    return mode,primary,backup+[("complete",7400,2,-1,-1,10)],attempts


def write_run(folder, mode):
    mode,primary,backup,attempts=fixture(mode)
    ref={f"S{i}":[["1",str(i)],["1",str(i+1)]] for i in range(10)}
    def marker(key,value):
        (folder/f"{key}.txt").write_text(seal(f"{'A'*64}:{key}:{value}"))
    for r in range(12):
        symbol=f"S{r if r<10 else 0}"
        log=[("start",r,mode,6414,symbol)]
        marker(f"ready_{r}",1)
        if r>=10:
            log.extend(primary if r==10 else backup)
        for (g,i),a in attempts.items():
            if i!=r:
                continue
            s=a["slot"]
            marker(f"entered_{g}_{s}_{r}",1)
            log.extend([("enter",a["enter"],g,s,r,0), ("read",a["read"],g,s,r,2)])
            log.extend(("tick",g,*tick) for tick in ref[symbol])
            log.extend([(a["status"],a["decision"],g,s,r,2 if g==2 else 0),
                        ("leave",a["leave"],g,s,r,0)])
            if g==2:
                marker(f"candidate_{g}_{s}_{r}",2)
        if r!=10 or not mode:
            marker(f"end_{r}",1)
            log.append(("stop",7500,0,-1,r,0))
        (folder/f"worker_{r}.tsv").write_text("".join("\t".join(map(str,row))+"\n" for row in log))
    marker("witnessed",1)
    if mode==2:
        (folder/"witness.txt").write_text("A"*12)
        marker("blocked",1)
        marker("queue","1:3:8")
        marker("epoch",1)
        marker("finish","blocked")
    else:
        marker("witness","1:3:8:urgent0")
        marker("queue","2:-1:-1")
        marker("gap","1:2")
        marker("epoch",2)
        marker("finish","verified")
    return ref


class RecoveryTests(unittest.TestCase):
    def test_control_fault_block_and_gap(self):
        for mode in range(4):
            with self.subTest(mode=mode), TemporaryDirectory() as tmp:
                folder=Path(tmp)
                result=inspect(folder,write_run(folder,mode))
                self.assertEqual(result["accepted"],0 if mode==2 else 10)
                self.assertEqual(result["discarded_ticks"],4)

    def test_stale_owner_and_early_release(self):
        for change in (dict(status="candidate"),dict(leave=4300),dict(slot=1),dict(read=200)):
            args=fixture()
            args[-1][1,3].update(change)
            with self.assertRaises(ValueError):
                verify(*args)

    def test_lost_generation_early_accept_and_wrong_priority(self):
        for idx,replacement in [(2,("acquired",100,1,-1,-1,0)),(3,("rotate",1301,2,-1,-1,1)),
                                (5,("grant",5600,2,1,0,0)),(5,("grant",5600,2,0,3,0)),
                                (6,("accept",5641,2,0,0,2)),(6,("accept",5690,1,0,0,2))]:
            args=fixture()
            args[2][idx]=replacement
            with self.assertRaises(ValueError):
                verify(*args)

    def test_no_grants_on_bad_witness(self):
        args=fixture(2)
        args[2].insert(-1,("grant",7000,2,0,0,0))
        with self.assertRaises(ValueError):
            verify(*args)

    def test_context_corruption_extra_publication_and_missing_gap(self):
        for key in ("queue","gap","epoch","candidate_1_0_3","witness","end_10","ready_1"):
            with self.subTest(key=key), TemporaryDirectory() as tmp:
                folder=Path(tmp)
                ref=write_run(folder,1)
                (folder/f"{key}.txt").write_text(seal(f"{'B'*64}:{key}:1"))
                with self.assertRaises(ValueError):
                    inspect(folder,ref)

    def test_same_size_wrong_tick_and_missing_reader(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            ref=write_run(folder,1)
            ref["S4"].reverse()
            with self.assertRaisesRegex(ValueError,"Archive mismatch"):
                inspect(folder,ref)
        args=fixture()
        del args[-1][2,3]
        with self.assertRaises(ValueError):
            verify(*args)

    def test_no_trading_network_or_market_watch_actions(self):
        src=(Path(__file__).parents[1]/"mql5"/"RecoverWarm.mq5").read_text(encoding="utf-8")
        self.assertNotRegex(src,r"OrderSend|OrderCheck|CTrade|WebRequest|SocketCreate|#import|SymbolSelect")
        self.assertIn("ACCOUNT_TRADE_MODE_DEMO",src)
        self.assertIn("!AccountInfoInteger(ACCOUNT_TRADE_ALLOWED)",src)
        self.assertIn("!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED)",src)
