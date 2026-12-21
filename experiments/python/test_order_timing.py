"""HISTORY-07. Synthetic input only. Same order times with different sources of delay."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from order_timing import PROFILE, coverage, verify_intervals
from test_tickmill_dashboard import snapshot
from tickmill_capture import capture
from tickmill_dashboard import project


def sample():
    data = snapshot()
    opening, exit1 = data["deals"][1:]
    start = exit1["time_msc"]
    exit1["time_msc"] = start + 20
    exit2 = dict(exit1, ticket="13", time_msc=start+1020, volume=0.2,
                 profit=0, commission=0, swap=0, fee=0)
    data["deals"].append(exit2)
    order = dict(ticket="10", position_id="17", position_by_id="0", magic="101", reason=3,
                 type=0, state=4, time_setup_msc=opening["time_msc"], time_done_msc=opening["time_msc"],
                 volume_initial=0.3, volume_current=0, symbol="T")
    closing = dict(order, ticket="21", type=1, magic="0", reason=0,
                   time_setup_msc=start, time_done_msc=start+1021)
    data.update(profile=PROFILE, order_rows=[order, closing], positions=[], equity=data["balance"],
                captured="2024-01-02T00:00:00+00:00")
    return data


def distribution_sample():
    """Synthetic v2. The first exit is registered before midnight and filled after it."""
    data = sample()
    opening, closing = data["order_rows"]
    midnight = closing["time_setup_msc"]
    data["deals"][1]["time_msc"] = midnight-10
    opening.update(time_setup_msc=midnight-1030, time_done_msc=midnight-10)
    closing.update(time_setup_msc=midnight-5, time_done_msc=midnight+1016)
    for d in data["deals"][2:]:
        d["time_msc"] -= 5
    delays = [0, 20, 30, 40, 45, 49, 49, 50, 60, 75, 99, 100, 150, 249, 250, 499, 500, 1000,
              10, 11, 12, 999]
    for i, delay in enumerate(delays):
        pid, ticket = str(100+i//2), str(200+i)
        start = midnight + (i+1)*60000
        order = dict(opening, ticket=ticket, position_id=pid, type=i%2,
                     time_setup_msc=start, time_done_msc=start+delay+1)
        if i == 18:
            order.update(type=4)
        elif i == 19:
            order.update(reason=5)
        elif i == 20:
            order.update(volume_initial=0.4)
        elif i == 21:
            order.update(state=2, volume_initial=0.4, volume_current=0.1)
        data["order_rows"].append(order)
        data["deals"].append(dict(data["deals"][1], ticket=str(300+i), order=ticket,
                                  position_id=pid, type=i%2, entry=i%2, reason=order["reason"],
                                  time_msc=start+delay, commission=0))
    data["order_rows"].extend([
        dict(opening, ticket="400", position_id="0", state=2, volume_current=0.3,
             time_setup_msc=midnight+2000, time_done_msc=midnight+2025),
        dict(opening, ticket="401", position_id="0", state=5, time_setup_msc=0)])
    data["orders"] = len(data["order_rows"])
    data["order_rows"].append(deepcopy(closing))
    data["deals"].append(deepcopy(data["deals"][2]))
    return data


def close(data):
    return project(data)["timing"]["21"]


def values(row):
    return tuple(row[k] for k in ("first_ms","full_ms","span_ms","done_ms"))


class OrderTimingTests(unittest.TestCase):
    def test_order_coverage_uses_distinct_references_and_observed_endpoints(self):
        v1 = snapshot()
        v1["orders"] = 5
        v1["deals"].append(v1["deals"][1].copy())
        self.assertEqual(coverage(project(v1)), dict(orders=5, linked=2, multiple=0, unlinkedFills=0,
                                                     difference=3, measured=None))
        v1["deals"][2]["order"] = "0"
        self.assertEqual(coverage(project(v1))["unlinkedFills"], 1)
        model = project(distribution_sample())
        self.assertEqual(coverage(model), dict(orders=26, linked=24, multiple=1, unlinkedFills=0,
            difference=2, undated=1, measured=dict(first_ms=21, full_ms=20, span_ms=1, done_ms=23),
            withoutFills=dict(cancelled=1, filled=0, rejected=1, expired=0, other=0)))
        model["timing"]["21"]["fills"] += 1
        with self.assertRaisesRegex(ValueError, "coverage"):
            coverage(model)

    def test_no_fill_status_is_not_proof_of_cancellation(self):
        data = distribution_sample()
        for ticket, state in (("402", 4), ("403", 6), ("404", 99)):
            data["order_rows"].append(dict(data["order_rows"][0], ticket=ticket, state=state))
            data["orders"] += 1
        result = coverage(project(data))
        self.assertEqual(result["difference"], 5)
        self.assertEqual(result["withoutFills"], dict(cancelled=1, filled=1, rejected=1, expired=1, other=1))

    def test_independent_endpoint_check_rejects_shift_and_missing_zero(self):
        data = sample()
        orders = project(data)["timing"]
        for row in data["order_rows"]:
            ticket = row["ticket"]
            fills = [d for d in data["deals"] if d["order"] == ticket and d["type"] in (0, 1)]
            for key in ("first_ms", "full_ms", "span_ms", "done_ms"):
                changed = dict(orders[ticket])
                changed[key] = 1 if changed[key] is None else None
                with self.assertRaisesRegex(ValueError, "interval mismatch"):
                    verify_intervals(row, fills, changed)

    def test_equal_totals_different_pause_and_real_zero(self):
        data = sample()
        self.assertEqual(values(project(data)["timing"]["10"]), (0,0,None,0))
        self.assertEqual(values(close(data)), (20,1020,1000,1021))
        data["deals"][2]["time_msc"] += 1000
        self.assertEqual(values(close(data)), (1020,1020,0,1021))
        self.assertNotIn("reply_ms", close(data))
        self.assertNotIn("ping", close(data))

    def test_missing_volume_and_cancelled_remainder(self):
        data = sample()
        order = data["order_rows"][1]
        order.update(volume_initial=0.4)
        self.assertEqual(close(data)["quality"], "missing_volume")
        self.assertEqual(values(close(data)), (None,None,None,1021))
        order.update(volume_current=0.1, state=2)
        self.assertEqual(values(close(data)), (20,None,1000,1021))
        self.assertEqual(close(data)["status"], "cancelled")

    def test_conflicts_pending_and_protective(self):
        for change,quality in ((dict(type=5),"pending"), (dict(type=8),"close_by"),
                               (dict(reason=4),"protective"), (dict(reason=5),"protective"),
                               (dict(type=0),"conflict"), (dict(symbol="OTHER"),"conflict"),
                               (dict(position_id="18"),"conflict"), (dict(volume_initial=0.1),"conflict"),
                               (dict(time_setup_msc=1704067200100),"conflict"),
                               (dict(time_done_msc=0),"conflict"), (dict(state=3),"other_state")):
            data = sample()
            data["order_rows"][1].update(change)
            row = close(data)
            self.assertEqual(row["quality"],quality)
            self.assertEqual(values(row), (None,)*4)
            self.assertEqual(project(data)["balance"], 11155)

    def test_duplicates_missing_and_conflicting_links(self):
        data = sample()
        original = project(data)
        data["order_rows"].append(deepcopy(data["order_rows"][1]))
        data["deals"].append(deepcopy(data["deals"][2]))
        data["deals"].reverse()
        self.assertEqual(project(data),original)
        data["order_rows"][-1]["state"] = 2
        with self.assertRaisesRegex(ValueError,"Conflicting order"):
            project(data)
        data = sample()
        data["order_rows"][1]["ticket"] = "33"
        with self.assertRaisesRegex(ValueError,"Missing linked"):
            project(data)
        with self.assertRaisesRegex(ValueError,"Expected order rows"):
            project(dict(snapshot(),profile=PROFILE))

    def test_old_profile_does_not_invent_orders(self):
        self.assertNotIn("timing",project(snapshot()))

    def test_registration_for_exclusions_and_orders_without_fills(self):
        data = sample()
        closing = data["order_rows"][1]
        closing.update(reason=5)
        data["order_rows"].append(dict(closing, ticket="22", state=2, reason=3,
                                        position_id="0", volume_current=0.3))
        data["orders"] = 3
        rows = project(data)["timing"]
        self.assertEqual(rows["21"]["quality"], "protective")
        self.assertEqual(rows["21"]["setup"], "2024-01-01 00:00:00.000")
        self.assertEqual(values(rows["22"]), (None, None, None, 1021))
        self.assertEqual(rows["22"]["side"], "SELL")
        for invalid in (0, -1, None, 10**20):
            closing.update(time_setup_msc=invalid)
            self.assertIsNone(close(data)["setup"])

    def test_reader_allowlist_without_terminal(self):
        data = sample()
        def broker_row(row):
            record = {k:int(v) if k in ("order","ticket","position_id","position_by_id","magic") else v
                      for k,v in row.items()}
            return SimpleNamespace(**record, comment="ignored")
        orders = tuple(map(broker_row,data["order_rows"]))
        deals = tuple(map(broker_row,data["deals"]))
        mt = SimpleNamespace(history_deals_get=lambda *_:deals, history_orders_get=lambda *_:orders,
                             positions_get=lambda:(), DEAL_TYPE_BUY=0, DEAL_TYPE_SELL=1, DEAL_TYPE_CREDIT=3)
        terminal = SimpleNamespace(build=0)
        account = SimpleNamespace(balance=111.55, equity=111.55, credit=0)
        with patch("tickmill_capture.checked",return_value=(terminal,account)), patch("tickmill_capture.time.sleep"):
            result = capture(mt,None,None)
        self.assertEqual(result["profile"],PROFILE)
        self.assertEqual(result["order_rows"],data["order_rows"])
        self.assertEqual(values(close(result)),(20,1020,1000,1021))
