"""Synthetic local files only. No MT5 or network."""
from contextlib import closing, redirect_stdout
from io import StringIO
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from test_tickmill_dashboard import snapshot
from test_order_timing import sample
from tickmill_dashboard import build, check, imported_snapshot, watch
import tickmill_store as store

PROFILE = "tickmill-demo-history-v1"


def source(second=0):
    return dict(snapshot(), captured=f"2024-01-02T00:00:{second:02d}+00:00", source_ref="a"*64)


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        directory = patch("tickmill_dashboard.PRIVATE", self.root)
        directory.start()
        self.addCleanup(directory.stop)
        self.input = self.root/"history.json"
        self.target = self.root/"TradeScope-Tickmill.html"
        self.path = self.root/"history.sqlite"

    def export(self, second=0):
        self.input.write_text(json.dumps(source(second)), encoding="utf-8")

    def test_bad_ticket_cannot_replace_a_valid_snapshot_even_if_balance_matches(self):
        self.export()
        build()
        page = self.target.read_bytes()
        for ticket in ("09", "0", "18446744073709551616", "1e1", 11, "+9"):
            data = source(1)
            data["deals"].append(dict(data["deals"][0], ticket=ticket))
            data.update(balance="211.55", equity="215.80")
            self.input.write_text(json.dumps(data), encoding="utf-8")
            with self.subTest(ticket=ticket), self.assertRaises(ValueError):
                build()
            self.assertEqual(self.target.read_bytes(), page)
        with closing(store.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM snapshots").fetchone()[0], 1)

    def test_full_range_v2_references_survive_sqlite_and_readback(self):
        data = dict(sample(), source_ref="a"*64)
        high = str(2**64-1)
        near = str(2**64-2)
        for d in data["deals"][1:]:
            d["position_id"] = high
            d["order"] = high if d["entry"] == 0 else near
        data["deals"][1]["ticket"] = high
        data["deals"][2]["ticket"] = near
        for o, ticket in zip(data["order_rows"], (high, near), strict=True):
            o.update(ticket=ticket, position_id=high)
        model = imported_snapshot(data, orders=True)
        with closing(store.connect(self.path)) as db:
            store.publish(db, data["profile"], model)
        with closing(store.connect(self.path)) as db:
            saved = store.read(db, store.identity(model))
            self.assertEqual(set(saved["timing"]), {near, high})
            self.assertEqual(saved["rows"][0][1:4], [high, high, high])
            self.assertEqual(saved["rows"][1][1:4], [near, near, high])
        for field in ("position_id", "position_by_id", "magic", "ticket"):
            order = dict(data["order_rows"][0], **{field: "01"})
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "uint64"):
                imported_snapshot(dict(data, order_rows=[order, data["order_rows"][1]]), orders=True)

    def test_reopen_retry_conflict_and_pin(self):
        one = imported_snapshot(source())
        two = imported_snapshot(source(1))
        with closing(store.connect(self.path)) as db:
            self.assertEqual(store.publish(db, PROFILE, one), one)
        with closing(store.connect(self.path)) as db:
            store.publish(db, PROFILE, one)
            first = store.latest(db, PROFILE)[0]
            self.assertEqual(db.execute("SELECT COUNT(*) FROM bookings").fetchone()[0], 3)
            with self.assertRaisesRegex(ValueError, "conflicting"):
                store.publish(db, PROFILE, dict(one, build=10))
            with self.assertRaisesRegex(ValueError, "profile"):
                store.latest(db, "tickmill-demo-history-v2")
            page = store.operations(db, first, "2023-12-31", limit=1)
            store.publish(db, PROFILE, two)
            self.assertNotEqual(first, store.latest(db, PROFILE)[0])
            self.assertEqual(store.read(db, first), one)
            rest = store.operations(db, first, "2023-12-31", after=page[0][0])
            self.assertEqual([kind for _, kind, _ in page+rest], ["trade", "cash"])
            with self.assertRaisesRegex(ValueError, "Older"):
                store.publish(db, PROFILE, one)
            with self.assertRaisesRegex(ValueError, "Unknown"):
                store.operations(db, "missing", "2023-12-31")

    def test_timing_block_reuse_correction_and_corruption(self):
        data = dict(sample(), source_ref="a"*64)
        profile = data["profile"]
        first = imported_snapshot(data, orders=True)
        second = dict(first, captured=source(1)["captured"])
        data["order_rows"][1]["time_done_msc"] += 5
        third = imported_snapshot(dict(data, captured=source(2)["captured"]), orders=True)
        with closing(store.connect(self.path)) as db, patch.object(store, "TIMING_BLOCK_SIZE", 1):
            for version, count in zip((first, second, third), (2, 2, 3), strict=True):
                self.assertEqual(store.publish(db, profile, version), version)
                self.assertEqual(db.execute("SELECT count(*) FROM timing_blocks").fetchone()[0], count)
            self.assertNotEqual(first["timing"], third["timing"])
            for version in (first, second, third):
                self.assertEqual(store.read(db, store.identity(version)), version)
            key = store.identity(third)
            header = json.loads(db.execute("SELECT header FROM snapshots WHERE id=?", (key,)).fetchone()[0])
            digest = header["timing"][-1]
            for statement in ("UPDATE timing_blocks SET body='[]'", "DELETE FROM timing_blocks"):
                db.execute(statement + " WHERE digest=?", (digest,))
                self.assertEqual(store.read(db, store.identity(first)), first)
                with self.assertRaisesRegex(ValueError, "timing block"):
                    store.read(db, key)
                db.rollback()
            header["timing"].reverse()
            db.execute("UPDATE snapshots SET header=? WHERE id=?", (store.encode(header), key))
            with self.assertRaisesRegex(ValueError, "Snapshot mismatch"):
                store.read(db, key)

    def test_inline_v2_remains_readable_without_migration(self):
        data = dict(sample(), source_ref="a"*64)
        first = imported_snapshot(data, orders=True)
        key = store.identity(first)
        with closing(store.connect(self.path)) as db, db:
            store.publish(db, data["profile"], first)
            db.execute("UPDATE snapshots SET header=?",
                       (store.encode(dict(first, rows=[], funds=[], importedDays={})),))
            db.execute("DROP TABLE timing_blocks")
        with closing(sqlite3.connect(self.path.as_uri()+"?mode=ro", uri=True)) as db:
            self.assertEqual(store.read(db, key), first)
        with closing(store.connect(self.path)) as db:
            second = dict(first, captured=source(1)["captured"])
            self.assertEqual(store.publish(db, data["profile"], second), second)
            self.assertEqual(store.read(db, key), first)
            self.assertEqual(db.execute("SELECT count(*) FROM timing_blocks").fetchone()[0], 1)

    def test_rollback_and_corruption_preserve_page(self):
        self.export()
        build()
        before = self.target.read_bytes()
        with closing(store.connect(self.path)) as db:
            invalid = imported_snapshot(source(1))
            invalid["importedDays"]["2023-12-31"]["booked"] += 1
            with self.assertRaisesRegex(ValueError, "Change totals mismatch"):
                store.publish(db, PROFILE, invalid)
            invalid = imported_snapshot(source(1))
            invalid["importedDays"]["2023-12-31"]["count"] += 1
            with self.assertRaisesRegex(ValueError, "Snapshot mismatch"):
                store.publish(db, PROFILE, invalid)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM day_refs").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM bookings").fetchone()[0], 3)
            db.execute("UPDATE bookings SET cents=cents+1 WHERE seq=1")
            db.commit()
        with self.assertRaisesRegex(ValueError, "Booking mismatch"):
            build(restore=True)
        self.assertEqual(before, self.target.read_bytes())

    def test_local_source_binding_and_legacy_export(self):
        from tickmill_capture import source_ref
        tag = source_ref(self.root, 23)
        self.assertEqual(tag, source_ref(self.root, 23))
        self.assertNotEqual(tag, source_ref(self.root, 24))
        self.export()
        build()
        before = self.target.read_bytes()
        self.assertNotIn(b"a"*64, before)
        for ref in (None, "b"*64, "invalid"):
            data = source(1)
            if ref:
                data["source_ref"] = ref
            else:
                del data["source_ref"]
            self.input.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "source"):
                build()
            self.assertEqual(before, self.target.read_bytes())
        with closing(store.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0], 1)

    def test_changed_day_written_once_and_old_pages_stay_pinned(self):
        with closing(store.connect(self.path)) as db:
            original = imported_snapshot(source())
            first = store.identity(store.publish(db, PROFILE, original))
            updated = source(1)
            updated["deals"].append(dict(updated["deals"][0], ticket="10", profit=5))
            updated.update(balance="116.55", equity="120.80")
            second = store.identity(store.publish(db, PROFILE, imported_snapshot(updated)))
            third = imported_snapshot(dict(updated, captured=source(2)["captured"]))
            last = store.identity(store.publish(db, PROFILE, third))
            self.assertEqual(dict(db.execute("SELECT snapshot,count(*) FROM bookings GROUP BY snapshot")),
                             {first: 3, second: 3})
            self.assertEqual(dict(db.execute("SELECT day,origin FROM day_refs WHERE snapshot=?", (last,))),
                             {"2023-12-31": second, "2024-01-01": first})
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        with closing(store.connect(self.path)) as db:
            self.assertEqual(store.read(db, first), original)
            self.assertEqual(store.read(db, last), third)
            self.assertEqual(len(store.operations(db, first, "2023-12-31")), 2)
            self.assertEqual(len(store.operations(db, last, "2023-12-31")), 3)
            self.assertEqual(store.operations(db, first, "2024-01-01"),
                             store.operations(db, last, "2024-01-01"))
            db.execute("DELETE FROM day_refs WHERE snapshot=?", (last,))
            with self.assertRaisesRegex(ValueError, "Snapshot mismatch"):
                store.read(db, last)
            db.rollback()
            db.execute("DELETE FROM comparisons WHERE snapshot=?", (last,))
            with self.assertRaisesRegex(ValueError, "Missing publication"):
                store.display(db, third)

    def test_rollover_partial_and_final_close_only_count_observed_swap_once(self):
        first = imported_snapshot(source())
        rolled = source(1)
        rolled["positions"][0]["swap"] = -0.45
        rolled["equity"] = "115.60"
        second = imported_snapshot(rolled)
        change = store.compare(first, second)
        self.assertEqual(change["days"], {})
        self.assertEqual(change["account"]["net"], -20)
        self.assertEqual(change["account"]["openSwap"], -20)
        partial = source(2)
        partial["deals"].append(dict(partial["deals"][2], ticket="14", profit=2.25,
                                     commission=0, fee=0, swap=-0.20))
        partial["positions"][0].update(volume=0.1, profit=2.25)
        partial.update(balance="113.60", equity="115.60")
        third = imported_snapshot(partial)
        delta = store.compare(second, third)["account"]
        self.assertEqual((delta["net"], delta["bookedSwap"], delta["openSwap"]), (0, -20, 20))
        partial["deals"].append(dict(partial["deals"][-1], ticket="15", swap=-0.25))
        partial.update(balance="115.60", equity="115.60", positions=[], captured=source(3)["captured"])
        last = imported_snapshot(partial)
        delta = store.compare(third, last)["account"]
        self.assertEqual((delta["net"], delta["bookedSwap"], delta["openSwap"]), (0, -25, 25))
        self.assertEqual(store.compare(first, last)["account"]["net"], -20)
        self.assertEqual(delta["positions"][0]["net"], 0)

    def test_equity_change_excludes_cash_and_checks_both_account_totals(self):
        base = imported_snapshot(source())
        updated = source(1)
        updated["deals"].append(dict(updated["deals"][0], ticket="19", profit=-10))
        updated["positions"][0].update(profit=5)
        updated.update(balance="101.55", equity="106.30")
        current = imported_snapshot(updated)
        delta = store.compare(base, current)["account"]
        self.assertEqual((delta["equity"], delta["external"], delta["net"]), (-950, -1000, 50))
        for key in ("balance", "equity"):
            with self.assertRaisesRegex(ValueError, "Account change mismatch"):
                store.compare(base, dict(current, **{key: current[key]+1}))

    def test_addition_cash_review_and_recovery(self):
        with closing(store.connect(self.path)) as db:
            def ingest(data):
                saved = store.publish(db, PROFILE, imported_snapshot(data))
                return store.display(db, saved)
            baseline, changes = ingest(source())
            self.assertIsNone(changes)
            data = source(1)
            data["deals"].append(dict(data["deals"][0], ticket="10", profit=5))
            data["deals"].append(dict(data["deals"][2], ticket="14", volume=0.1))
            data["positions"][0]["volume"] = 0.1
            data.update(balance="128.30", equity="132.55")
            published, changes = ingest(data)
            self.assertEqual(changes["added"], 2)
            self.assertFalse(changes["pending"])
            self.assertEqual(changes["days"]["2023-12-31"]["external"], 500)
            self.assertEqual(changes["days"]["2024-01-01"]["booked"], 1175)
            self.assertEqual(ingest(data), (published, changes))
            review = source(2)
            visible, pending = ingest(review)
            self.assertEqual(visible, published)
            self.assertTrue(pending["pending"])
            self.assertEqual(pending["missing"], 2)
            self.assertEqual(store.latest(db, PROFILE)[0], store.identity(published))
            self.assertEqual(store.newest(db, PROFILE)[0], store.identity(imported_snapshot(review)))
            self.assertEqual(ingest(review), (visible, pending))
            self.assertEqual(ingest(dict(data, captured=source(3)["captured"]))[1]["days"], {})

    def test_moved_and_repriced_trade_keeps_previous_totals(self):
        self.export()
        build()
        data = source(1)
        data["deals"][2]["time_msc"] += 86400000
        data["deals"][1]["price"] = 1.06
        self.input.write_text(json.dumps(data), encoding="utf-8")
        build()
        review = self.target.read_bytes()
        self.assertIn(b'"pending":true', review)
        check()
        build(restore=True)
        self.assertEqual(self.target.read_bytes(), review)
        with closing(store.connect(self.path)) as db:
            active, changes = store.display(db, store.read(db, store.newest(db, PROFILE)[0]))
            self.assertEqual(active, imported_snapshot(source()))
            self.assertEqual(changes["revised"], 2)
            self.assertNotIn("account", changes)
            self.assertEqual(changes["days"]["2023-12-31"]["booked"], 0)
            self.assertEqual(changes["days"]["2024-01-01"]["booked"], -1175)
            self.assertEqual(changes["days"]["2024-01-02"]["booked"], 1175)

    def test_restore_after_failed_html_replace_without_source(self):
        self.export()
        build()
        before = self.target.read_bytes()
        self.export(1)
        with patch.object(Path, "replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                build()
        self.assertEqual(before, self.target.read_bytes())
        self.input.unlink()
        build(restore=True)
        self.assertIn(b"2024-01-02T00:00:01+00:00", self.target.read_bytes())

    def test_read_only_check_both_profiles_and_stale_page(self):
        from test_order_timing import sample
        self.export()
        (self.root/"history-v2.json").write_text(json.dumps(sample()), encoding="utf-8")
        build()
        build(True)
        check()
        check(True)
        self.target.write_text("outdated", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Dashboard differs"):
            check()
        self.assertEqual(self.target.read_text(encoding="utf-8"), "outdated")
        check(True)

    def test_watch_missing_partial_unchanged_and_recovery(self):
        def changes():
            self.export()
            yield
            first = self.target.read_bytes()
            yield
            self.input.write_text('{"partial":', encoding="utf-8")
            yield
            self.assertEqual(first, self.target.read_bytes())
            self.export(1)
            yield
            self.assertNotEqual(first, self.target.read_bytes())
            raise KeyboardInterrupt

        steps = changes()
        log = StringIO()
        with redirect_stdout(log), patch("tickmill_dashboard.time.sleep", side_effect=lambda _: next(steps)):
            with self.assertRaises(KeyboardInterrupt):
                watch()
        self.assertEqual(log.getvalue().count("dashboard built"), 2)
        self.assertEqual(log.getvalue().count("not refreshed"), 2)
        self.assertNotIn("partial", log.getvalue())
