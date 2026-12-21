"""Synthetic investor API, local temporary folders. Does not import MetaTrader5."""
from contextlib import closing
from datetime import datetime, timedelta
import json
from io import StringIO
import sqlite3
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from test_order_timing import sample
from tickmill_capture import capture_pair, collector_lock, main, observe, open_viewer, save_snapshot, SERVER, UnstableCapture
from tickmill_secret import load_investor, save_investor
import tickmill_store as store
import tickmill_dashboard as app
from tickmill_session import Viewer


class Clock(datetime):
    tick = 0

    @classmethod
    def now(cls, zone):
        return datetime(2024, 1, 3, tzinfo=zone)+timedelta(minutes=cls.tick)


class Demo:
    ACCOUNT_TRADE_MODE_DEMO = 0
    ACCOUNT_MARGIN_MODE_RETAIL_HEDGING = 2
    DEAL_TYPE_BUY, DEAL_TYPE_SELL, DEAL_TYPE_CREDIT = 0, 1, 3

    def __init__(self, root):
        self.data = sample()
        self.terminal = SimpleNamespace(path=root, data_path=root, build=0, connected=True, trade_allowed=False)
        self.account = SimpleNamespace(login=17, server=SERVER, trade_mode=0, margin_mode=2, currency="USD",
                                       currency_digits=2, balance=111.55, equity=111.55, credit=0, trade_allowed=False)
        self.reads = 0

    def deposit(self, ticket="15"):
        self.data["deals"].append(dict(self.data["deals"][0], ticket=ticket, profit=10, time_msc=1704153600000))
        self.account.balance = self.account.equity = round(self.account.balance+10, 2)

    def booking(self, stage):
        """Synthetic history through an overnight carry. No order requests."""
        if stage == "rollover":
            self.data["positions"][0]["swap"] = -0.35
            self.account.equity = round(self.account.balance+4.5-0.35, 2)
            return
        closing = stage == "exit"
        ticket, order, ms = ("54", "53", 1704240010000) if closing else ("52", "51", 1704239999500)
        deal = dict(self.data["deals"][1], ticket=ticket, order=order, position_id="51",
                    time_msc=ms, type=int(closing), entry=int(closing))
        if closing:
            deal.update(price=1.2, commission=-0.1, profit=4.5, swap=-0.35)
            self.data["positions"] = []
        else:
            self.data["positions"] = [dict(ticket="51", identifier="51", time_msc=ms, type=0, magic="101",
                                           reason=3, volume=0.3, price_open=1.1, price_current=1.2,
                                           swap=0, profit=4.5, symbol="T")]
        self.data["deals"].append(deal)
        self.data["order_rows"].append(dict(self.data["order_rows"][0], ticket=order, position_id="51",
                                             time_setup_msc=ms-1, time_done_msc=ms, type=int(closing)))
        self.account.balance = round(self.account.balance+deal["commission"]+deal["swap"]+deal["profit"], 2)
        self.account.equity = round(self.account.balance+(0 if closing else 4.5), 2)

    def terminal_info(self):
        return self.terminal

    def account_info(self):
        return self.account

    @staticmethod
    def rows(rows):
        return tuple(SimpleNamespace(**{k:int(v) if k in ("ticket", "order", "position_id", "position_by_id", "magic")
                                        else v for k, v in row.items()}) for row in rows)

    def history_deals_get(self, *_):
        self.reads += 1
        return self.rows(self.data["deals"])

    def history_orders_get(self, *_):
        return self.rows(self.data["order_rows"])

    def positions_get(self):
        return self.rows(self.data["positions"])


class ObserverTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root/"history-v2.json"
        self.signal = self.root/"history-v2.status.json"
        self.demo = Demo(self.root)
        Clock.tick = 0

    def run_demo(self, pause, interval=60):
        with patch("tickmill_capture.datetime", Clock), patch("tickmill_capture.time.sleep", side_effect=pause):
            observe(self.demo, self.root, 17, self.root, interval)

    def pair(self, between):
        def pause(seconds):
            if seconds == 10:
                Clock.tick += 1
                between()
        with patch("tickmill_capture.datetime", Clock), patch("tickmill_capture.time.sleep", side_effect=pause):
            capture_pair(self.demo, self.root, 17, self.root)

    def test_pair_retains_two_versions_even_without_market_changes(self):
        self.pair(lambda: None)
        with closing(store.connect(self.path.with_suffix(".sqlite"))) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM snapshots").fetchone()[0], 2)
            self.assertEqual(db.execute("SELECT pending FROM comparisons").fetchall(), [(0,)])
        self.assertEqual(self.demo.reads, 4)
        self.assertFalse(self.signal.exists())

    def test_pair_cash_flow_and_dashboard(self):
        self.pair(self.demo.deposit)
        with patch.object(app, "PRIVATE", self.root):
            latest, _, pending = app.build(orders=True)
            self.assertFalse(pending)
            app.check(orders=True)
            with closing(store.connect(self.path.with_suffix(".sqlite"))) as db:
                _, change = store.display(db, store.read(db, latest))
            self.assertEqual(change["account"]["equity"], 1000)
            self.assertEqual(change["account"]["net"], 0)

    def test_pair_stops_when_investor_permission_changes(self):
        with self.assertRaisesRegex(SystemExit, "investor-only"):
            self.pair(lambda: setattr(self.demo.account, "trade_allowed", True))
        self.assertEqual(self.demo.reads, 2)
        self.assertTrue(self.path.exists())
        with closing(store.connect(self.path.with_suffix(".sqlite"))) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM snapshots").fetchone()[0], 1)

    def test_pair_disconnect_preserves_first_read(self):
        with self.assertRaisesRegex(SystemExit, "connectivity"):
            self.pair(lambda: setattr(self.demo.terminal, "connected", False))
        self.assertEqual(self.demo.reads, 2)
        self.assertTrue(self.path.exists())

    def test_netting_is_rejected_before_history(self):
        self.demo.account.margin_mode = 0
        with self.assertRaisesRegex(SystemExit, "mode"):
            self.pair(lambda: None)
        self.assertEqual(self.demo.reads, 0)
        self.assertFalse(self.path.exists())

    def test_pair_refuses_corrected_booking(self):
        with self.assertRaisesRegex(SystemExit, "comparable pair"):
            self.pair(lambda: self.demo.data["deals"][1].update(price=2.11))
        with closing(store.connect(self.path.with_suffix(".sqlite"))) as db:
            self.assertEqual(db.execute("SELECT pending FROM comparisons").fetchall(), [(1,)])
        with patch.object(app, "PRIVATE", self.root):
            change, = app.recent_updates(3)
            self.assertTrue(change["review"])
            self.assertEqual(change["revised"], 1)
            self.assertNotIn("fills", change)

    def make_terminal(self):
        terminal = self.root/"TradeScopeLab_Test"/"H"
        (terminal/"config").mkdir(parents=True)
        (terminal/"bases"/SERVER/"trades"/"17").mkdir(parents=True)
        (terminal/"terminal64.exe").touch()
        (terminal/"config/common.ini").write_text(
            f"Login=17\nServer={SERVER}\nKeepPrivate=0\n[Experts]\nEnabled=0\nAllowLiveTrading=0\nAllowDllImport=0\n",
            encoding="utf-16")
        return terminal

    @unittest.skipUnless(sys.platform == "win32" and sys.version_info >= (3,13), "Windows ACL")
    def test_saved_credential_bound_to_account_terminal_and_binary(self):
        terminal = self.make_terminal()
        text = "synthetic-local-only"
        save_investor(self.root, terminal, 17, SERVER, text)
        path = self.root/"credentials/investor.json"
        self.assertEqual(json.loads(path.read_text(encoding="utf8"))["password"], text)
        self.assertEqual(load_investor(self.root, terminal, 17, SERVER), text)
        with self.assertRaises(SystemExit):
            load_investor(self.root, terminal, 18, SERVER)
        with self.assertRaises(SystemExit):
            load_investor(self.root, terminal, 17, "other")
        (terminal/"terminal64.exe").write_bytes(b"other synthetic version")
        with self.assertRaises(SystemExit):
            load_investor(self.root, terminal, 17, SERVER)
        path.write_text("{", encoding="utf8")
        with self.assertRaisesRegex(SystemExit, "invalid local investor"):
            load_investor(self.root, terminal, 17, SERVER)

    @unittest.skipUnless(sys.platform == "win32" and sys.version_info >= (3,13), "Windows ACL")
    def test_saved_credential_rejects_inherited_permissions(self):
        terminal = self.make_terminal()
        (self.root/"credentials").mkdir()
        with self.assertRaisesRegex(SystemExit, "permissions"):
            save_investor(self.root, terminal, 17, SERVER, "synthetic")
        self.assertFalse((self.root/"credentials/investor.json").exists())

    @unittest.skipUnless(sys.platform == "win32", "Windows console")
    def test_continuous_viewer_checks_access_and_stops_cleanly(self):
        terminal = self.make_terminal()
        self.demo.terminal.path = self.demo.terminal.data_path = terminal
        self.demo.initialize = Mock(return_value=True)
        self.demo.shutdown = Mock()
        args = ["collector", str(terminal), "--saved-investor", "--interval", "60", "--resume", "--viewer"]
        with (patch.dict(sys.modules, MetaTrader5=self.demo), patch("tickmill_capture.PRIVATE", self.root),
              patch("tickmill_secret.load_investor", return_value="synthetic"), patch("sys.argv", args),
              patch("tickmill_capture.open_viewer") as viewer,
              patch("tickmill_capture.observe", side_effect=KeyboardInterrupt) as collect):
            self.demo.account.trade_allowed = True
            with self.assertRaisesRegex(SystemExit, "investor-only"):
                main()
            viewer.assert_not_called()
            collect.assert_not_called()
            self.demo.account.trade_allowed = False
            main()
            viewer.assert_called_once_with()
            collect.assert_called_once_with(self.demo, terminal.resolve(), 17, self.root, 60, cycles=None, resume=True)
            self.assertEqual(self.demo.shutdown.call_count, 2)

    @unittest.skipUnless(sys.platform == "win32", "Windows console")
    def test_viewer_gets_only_orders_flag(self):
        with patch("tickmill_capture.subprocess.Popen") as launch:
            open_viewer()
        script = Path(__file__).resolve().with_name("tickmill_session.py")
        launch.assert_called_once_with([sys.executable, str(script), "--orders"],
                                       creationflags=subprocess.CREATE_NEW_CONSOLE)

    def test_saved_periodic_session_carries_swap_once(self):
        terminal = self.make_terminal()
        self.demo.terminal.path = self.demo.terminal.data_path = terminal
        self.demo.initialize = Mock(return_value=True)
        self.demo.shutdown = Mock()
        stages = iter(["entry","rollover","exit"])
        def pause(seconds):
            if seconds == 20:
                Clock.tick += 1
                self.demo.booking(next(stages))
        args = ["collector", str(terminal), "--interval", "20", "--cycles", "4", "--saved-investor"]
        with patch.dict(sys.modules, MetaTrader5=self.demo), patch.object(app, "PRIVATE", self.root), \
                patch("tickmill_capture.PRIVATE", self.root), patch("sys.stdin.isatty", return_value=False), \
                patch("tickmill_capture.getpass") as prompt, patch("tickmill_secret.load_investor", return_value="synthetic") as read, \
                patch("tickmill_capture.datetime", Clock), patch("tickmill_capture.time.sleep", side_effect=pause), \
                patch("sys.argv", args):
            main()
        read.assert_called_once_with(self.root, terminal.resolve(), 17, SERVER)
        prompt.assert_not_called()
        self.demo.initialize.assert_called_once()
        self.demo.shutdown.assert_called_once()
        self.assertEqual(self.demo.reads, 8)
        self.assertEqual(json.loads(self.signal.read_text("utf8"))["state"], "stopped")
        versions = self.snapshots()
        self.assertEqual([len(v["positions"]) for v in versions], [0,1,1,0])
        changes = [store.compare(a,b) for a,b in zip(versions, versions[1:])]
        self.assertEqual([c["added"] for c in changes], [1,0,1])
        self.assertEqual([c["account"]["net"] for c in changes], [430,-35,-10])
        self.assertEqual([c["account"]["openSwap"] for c in changes], [0,-35,35])
        self.assertEqual([c["account"]["bookedSwap"] for c in changes], [0,0,-35])
        with patch.object(app, "PRIVATE", self.root):
            recent = app.recent_updates(3)
            self.assertEqual([c["fills"] for c in recent], [1,0,1])
            self.assertEqual([c["openPositions"] for c in recent], [1,1,0])
            self.assertEqual([c["swapChanged"] for c in recent], [False,True,False])
            self.assertEqual(app.recent_updates(1), recent[-1:])
        for item in self.root.glob("history-v2*"):
            self.assertNotIn(b"synthetic", item.read_bytes())

    def test_since_first_retains_fill_after_three_revaluations_and_cash_flow(self):
        def pause(seconds):
            if seconds == 2:
                return
            Clock.tick += 1
            if Clock.tick == 1:
                self.demo.booking("entry")
            elif Clock.tick == 2:
                self.demo.deposit()
                self.demo.account.equity += 4.5
            else:
                self.demo.data["positions"][0]["profit"] += 1
                self.demo.account.equity += 1
        with patch("tickmill_capture.datetime", Clock), patch("tickmill_capture.time.sleep", side_effect=pause):
            observe(self.demo, self.root, 17, self.root, 60, cycles=6)
        first, *_, latest = self.snapshots()
        with closing(store.connect(self.path.with_suffix(".sqlite"))) as db:
            _, changes = app.archive_view(db, latest)
            self.assertEqual([u["fills"] for u in changes["recent"]], [0,0,0])
            self.assertEqual(changes["account"]["net"], 100)
            self.assertEqual(changes["sinceFirst"], dict(start=first["captured"], end=latest["captured"],
                             tickets=["52"], net=730, external=1000, booked=-20, profit=750,
                             openSwap=0, bookedSwap=0, equity=1730))
            revised = dict(latest, captured="2024-01-04T00:00:00+00:00")
            revised["rows"][0][11] = "9"
            candidate = store.publish(db, app.PROFILE, revised)
            _, held = app.archive_view(db, candidate)
            self.assertTrue(held["pending"])
            self.assertNotIn("sinceFirst", held)

    def test_since_first_includes_late_fills_and_excludes_held_candidate(self):
        self.pair(lambda: self.demo.deposit())
        first, _ = self.snapshots()
        with closing(store.connect(self.path.with_suffix(".sqlite"))) as db:
            Clock.tick = 1500
            opening = self.demo.data["deals"][1]
            original = opening["price"]
            opening["price"] = 9
            self.run_demo(lambda seconds: None, None)
            opening["price"] = original
            self.demo.booking("entry")
            self.demo.booking("exit")
            Clock.tick = 3000
            self.run_demo(lambda seconds: None, None)
            current = self.snapshots()[-1]
            _, changes = app.archive_view(db, current)
            self.assertTrue(changes["recent"][1]["review"])
            cumulative = changes["sinceFirst"]
            self.assertEqual(cumulative["tickets"], ["52","54"])
            self.assertEqual(cumulative["start"], first["captured"])
            self.assertEqual((cumulative["bookedSwap"], cumulative["openSwap"]), (-35,0))
            self.assertEqual((cumulative["net"], cumulative["external"]), (385,1000))

    def test_recent_updates_rejects_missing_comparison_link(self):
        self.pair(self.demo.deposit)
        with closing(store.connect(self.path.with_suffix(".sqlite"))) as db, db:
            db.execute("DELETE FROM comparisons")
        with patch.object(app, "PRIVATE", self.root), self.assertRaisesRegex(ValueError, "chain"):
            app.recent_updates(1)

    def test_bounded_observer_does_not_report_success_on_unstable_last_read(self):
        def pause(seconds):
            if seconds == 20:
                self.demo.account.equity = 500
                Clock.tick += 1
        with patch("tickmill_capture.datetime", Clock), patch("tickmill_capture.time.sleep", side_effect=pause), \
                self.assertRaises(UnstableCapture):
            observe(self.demo,self.root,17,self.root,20,cycles=2)
        self.assertEqual(len(self.snapshots()), 1)
        self.assertEqual(json.loads(self.signal.read_text("utf8"))["state"], "stopped")

    def test_pair_cli_uses_one_session_and_builds_only_if_successful(self):
        terminal = self.make_terminal()
        self.demo.terminal.path = self.demo.terminal.data_path = terminal
        self.demo.initialize = Mock(return_value=True)
        self.demo.shutdown = Mock()
        def pause(seconds):
            if seconds == 10:
                Clock.tick += 1
        with patch.dict(sys.modules, MetaTrader5=self.demo), patch.object(app, "PRIVATE", self.root), \
                patch("tickmill_capture.PRIVATE", self.root), patch("sys.stdin.isatty", return_value=True), \
                patch("tickmill_capture.getpass", return_value="synthetic") as prompt, \
                patch("tickmill_capture.datetime", Clock), patch("tickmill_capture.time.sleep", side_effect=pause), \
                patch("sys.argv", ["collector", str(terminal), "--pair"]):
            main()
            prompt.assert_called_once()
            self.demo.initialize.assert_called_once()
            self.demo.shutdown.assert_called_once()
            self.assertEqual(self.demo.reads, 4)
            page = self.root/"TradeScope-Tickmill-v2.html"
            previous = page.read_bytes()
            self.demo.initialize.side_effect = KeyboardInterrupt
            with self.assertRaisesRegex(SystemExit, "stopped"), patch.object(app, "build") as build:
                main()
            build.assert_not_called()
            self.assertEqual(self.demo.shutdown.call_count, 2)
            self.assertEqual(page.read_bytes(), previous)

    def test_competing_cli_stops_before_investor_setup_and_viewer_does_not_block(self):
        terminal = self.make_terminal()
        self.run_demo(lambda seconds: None, None)
        export = self.path.read_bytes()
        with patch("tickmill_capture.PRIVATE", self.root), patch("sys.stdin.isatty", return_value=True), \
                patch("tickmill_capture.run_investor") as run, patch.object(app, "PRIVATE", self.root):
            with collector_lock(self.root):
                for options in ([], ["--interval", "60"], ["--pair"]):
                    with patch("sys.argv", ["collector", str(terminal), *options]), self.assertRaisesRegex(SystemExit, "locked"):
                        main()
                run.assert_not_called()
                app.build(orders=True)
                app.check(orders=True)
                self.assertEqual(self.path.read_bytes(), export)
            with patch("sys.argv", ["collector", str(terminal)]):
                main()
            run.assert_called_once_with(terminal.resolve(), 17, None, saved=False, cycles=None, pair=False,
                                        resume=False, viewer=False)

    def test_os_releases_writer_after_process_exit(self):
        child = """
import os, sys
from pathlib import Path
from tickmill_capture import collector_lock
with collector_lock(Path(sys.argv[1])):
    print("ready", flush=True)
    sys.stdin.readline()
    os._exit(7)
"""
        with subprocess.Popen([sys.executable, "-c", child, str(self.root)], cwd=Path(__file__).parent,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as process:
            try:
                self.assertEqual(process.stdout.readline().strip(), "ready")
                with self.assertRaisesRegex(SystemExit, "locked"), collector_lock(self.root):
                    self.fail("Second writer admitted")
                with collector_lock(self.root/"separate"):
                    pass
            finally:
                process.stdin.close()
                process.wait(timeout=10)
            self.assertEqual(process.returncode, 7)
        with collector_lock(self.root):
            self.assertTrue((self.root/"history-v2.lock").is_file())

    def test_repeat_does_not_replace_export_and_unstable_read_recovers(self):
        signals, files = [], []
        def pause(seconds):
            if seconds == 2:
                return
            self.assertEqual(seconds, 60)
            signals.append(json.loads(self.signal.read_text("utf8")))
            files.append(self.path.read_bytes())
            Clock.tick += 1
            if Clock.tick == 2:
                self.demo.account.equity = 900
            elif Clock.tick == 3:
                self.demo.deposit()
            elif Clock.tick == 4:
                raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.run_demo(pause)
        self.assertEqual(self.demo.reads, 8)
        self.assertEqual([s["state"] for s in signals], ["updated", "unchanged", "unstable", "updated"])
        self.assertEqual(files[:3], [files[0]]*3)
        self.assertNotEqual(files[0], files[-1])
        self.assertEqual(json.loads(self.signal.read_text("utf8"))["state"], "stopped")
        self.assertEqual(signals[0]["snapshot"], signals[1]["snapshot"])
        self.assertNotIn("source_ref", signals[0])
        with Viewer(status_file=self.signal) as viewer:
            self.assertIsNone(viewer.observer(signals[0]["snapshot"]))
            self.assertTrue(viewer.observer(signals[-1]["snapshot"]).startswith("stopped "))
            self.signal.write_text("{", encoding="utf8")
            self.assertIsNone(viewer.observer(signals[-1]["snapshot"]))

    def snapshots(self):
        with closing(sqlite3.connect(self.path.with_suffix(".sqlite").as_uri()+"?mode=ro", uri=True)) as db:
            return [store.read(db, key) for key, in db.execute("SELECT id FROM snapshots ORDER BY captured")]

    def test_viewer_absent_three_versions_and_restart(self):
        def pause(seconds):
            if seconds == 2:
                return
            Clock.tick += 1
            if Clock.tick == 3:
                raise KeyboardInterrupt
            self.demo.deposit(str(14 + Clock.tick))
        with self.assertRaises(KeyboardInterrupt):
            self.run_demo(pause)
        self.assertFalse(list(self.root.glob("*.html")))
        saved = self.snapshots()
        self.assertEqual([s["balance"] for s in saved], [11155, 12155, 13155])
        with patch.object(app, "PRIVATE", self.root):
            self.assertEqual(app.build(orders=True, restore=True)[0], store.identity(saved[-1]))
            app.check(orders=True)
            app.build(orders=True)
        self.assertEqual(self.snapshots(), saved)

    def test_interrupted_archive_replays_export_before_next_read(self):
        def interrupt(seconds):
            if seconds == 2:
                return
            Clock.tick += 1
            self.demo.deposit()
        original = store.publish
        def fail_second(db, profile, model):
            if model["balance"] == 12155:
                raise sqlite3.OperationalError("synthetic unavailable storage")
            return original(db, profile, model)
        with patch.object(store, "publish", side_effect=fail_second), self.assertRaises(sqlite3.OperationalError):
            self.run_demo(interrupt)
        self.assertEqual(len(self.snapshots()), 1)
        self.assertEqual(self.demo.reads, 4)
        export = self.path.read_bytes()
        with patch.object(store, "publish", side_effect=sqlite3.OperationalError), self.assertRaises(sqlite3.OperationalError):
            self.run_demo(interrupt)
        self.assertEqual(self.demo.reads, 4)
        self.assertEqual(self.path.read_bytes(), export)
        self.demo.deposit("16")
        Clock.tick += 1
        def finish(seconds):
            if seconds != 2:
                raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.run_demo(finish)
        self.assertEqual([s["balance"] for s in self.snapshots()], [11155, 12155, 13155])

    def test_single_run_recovers_interrupted_first_periodic_export(self):
        with patch("tickmill_store.connect", side_effect=sqlite3.OperationalError), self.assertRaises(sqlite3.OperationalError):
            self.run_demo(lambda seconds: None)
        self.assertTrue(self.path.exists())
        self.assertFalse(self.path.with_suffix(".sqlite").exists())
        self.demo.deposit()
        Clock.tick += 1
        self.run_demo(lambda seconds: None, None)
        self.assertEqual([s["balance"] for s in self.snapshots()], [11155, 12155])
        self.assertFalse(self.signal.exists())

    def test_elapsed_interval_does_not_imply_disconnect(self):
        def signal(interval, state="unchanged"):
            self.signal.write_text(json.dumps(dict(snapshot="demo", checked="2024-01-03T00:00:00+00:00",
                                                   interval=interval, state=state)), encoding="utf8")
        with Viewer(status_file=self.signal) as viewer, patch("tickmill_session.datetime", Clock):
            for interval in (None, True, "60", -1, 0):
                signal(interval)
                self.assertIsNone(viewer.observer("demo"))
            signal(60)
            for tick, timing in ((-1, "clock"), (0, "current"), (1, "due"), (1440, "due")):
                Clock.tick = tick
                self.assertEqual(viewer.observer("demo"), f"unchanged {timing} 2024-01-03 00:00:00")
            signal(60, "stopped")
            self.assertEqual(viewer.observer("demo"), "stopped current 2024-01-03 00:00:00")

    def test_disconnect_identity_or_permission_stops_before_next_read(self):
        for field, value in (("connected", False), ("login", 18), ("trade_allowed", True)):
            self.demo = Demo(self.root)
            def pause(seconds):
                if seconds == 60:
                    setattr(self.demo.terminal if field == "connected" else self.demo.account, field, value)
            with self.subTest(field=field), self.assertRaises(SystemExit):
                self.run_demo(pause)
            self.assertEqual(self.demo.reads, 2)
            self.assertEqual(json.loads(self.signal.read_text("utf8"))["state"], "stopped")

    def test_long_session_waits_and_reconciles_missed_fills_once(self):
        signals = []
        def pause(seconds):
            if seconds == 2:
                return
            self.assertEqual(seconds, 60)
            signals.append(json.loads(self.signal.read_text("utf8")))
            Clock.tick += 1
            if Clock.tick == 2:
                self.demo.terminal.connected = False
            if Clock.tick == 3:
                self.demo.booking("entry")
            if Clock.tick == 4:
                self.demo.booking("rollover")
            if Clock.tick == 5:
                self.demo.booking("exit")
            if Clock.tick == 6:
                self.assertEqual(self.demo.reads, 4)
                self.assertEqual(len(self.snapshots()), 1)
                self.demo.terminal.connected = True
        with patch("tickmill_capture.datetime", Clock), patch("tickmill_capture.time.sleep", side_effect=pause), \
                patch("sys.stdout", new_callable=StringIO):
            observe(self.demo, self.root, 17, self.root, 60, cycles=720, resume=True)
        self.assertEqual(Clock.tick, 719)
        self.assertEqual([s["state"] for s in signals[:8]],
                         ["updated","unchanged"]+["disconnected"]*4+["resumed","unchanged"])
        self.assertEqual(len({s["snapshot"] for s in signals[:6]}), 1)
        self.assertEqual(len({s["snapshot"] for s in signals[6:]}), 1)
        before, after = self.snapshots()
        change = store.compare(before, after)
        self.assertEqual((change["added"],change["missing"],change["revised"]), (2,0,0))
        self.assertEqual(change["account"]["bookedSwap"], -35)
        self.assertEqual(change["account"]["net"], 385)
        self.assertFalse(after["positions"])
        self.assertEqual(json.loads(self.signal.read_text("utf8"))["state"], "stopped")

    def test_disconnect_during_read_discards_partial_response(self):
        states = []
        def pause(seconds):
            if seconds == 2:
                if self.demo.reads == 3:
                    self.demo.terminal.connected = False
                return
            states.append(json.loads(self.signal.read_text("utf8"))["state"])
            Clock.tick += 1
            if len(states) == 2:
                self.demo.terminal.connected = True
                self.demo.deposit()
        with patch("tickmill_capture.datetime", Clock), patch("tickmill_capture.time.sleep", side_effect=pause):
            observe(self.demo, self.root, 17, self.root, 60, cycles=4, resume=True)
        self.assertEqual(states, ["updated", "disconnected", "resumed"])
        self.assertEqual(self.demo.reads, 7)
        self.assertEqual([v["balance"] for v in self.snapshots()], [11155,12155])

    def test_recovery_never_uses_unverified_or_changed_session(self):
        self.demo.terminal.connected = False
        with self.assertRaises(SystemExit), patch("tickmill_capture.time.sleep") as wait:
            observe(self.demo, self.root, 17, self.root, 60, cycles=2, resume=True)
        wait.assert_not_called()
        self.assertEqual(self.demo.reads, 0)
        for field, value in (("login",18),("server","Other"),("trade_allowed",True),
                             ("margin_mode",0),("currency","EUR"),("trade_mode",2)):
            self.demo = Demo(self.root)
            Clock.tick = 0
            def pause(seconds):
                if seconds == 2:
                    return
                Clock.tick += 1
                self.demo.terminal.connected = Clock.tick != 1
                if Clock.tick == 2:
                    setattr(self.demo.account, field, value)
            with self.subTest(field=field), patch("tickmill_capture.datetime", Clock), \
                    patch("tickmill_capture.time.sleep", side_effect=pause), self.assertRaises(SystemExit):
                observe(self.demo, self.root, 17, self.root, 60, cycles=4, resume=True)
            self.assertEqual(self.demo.reads, 2)
            self.assertEqual(Clock.tick, 2)
            self.assertEqual(json.loads(self.signal.read_text("utf8"))["state"], "stopped")

    def test_single_capture_and_clock_guard(self):
        self.run_demo(lambda seconds: None, None)
        self.assertEqual(self.demo.reads, 2)
        self.assertFalse(self.signal.exists())
        data = json.loads(self.path.read_text("utf8"))
        previous = self.path.read_bytes()
        with self.assertRaisesRegex(SystemExit, "backwards"):
            save_snapshot(sample(), self.root, data["source_ref"], periodic=True)
        with self.assertRaisesRegex(SystemExit, "Different"):
            save_snapshot(sample(), self.root, "a"*64, periodic=True)
        self.assertEqual(previous, self.path.read_bytes())
        self.assertEqual(list(self.root.glob("*.tmp")), [])
