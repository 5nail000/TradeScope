"""BURST-04. Synthetic frame sizing, loss accounting and captured retry traces."""
from dataclasses import replace
import unittest

from burst_buffer import Frame
from burst_chunks import PAYLOAD, SIZES, accounting, chunks, numbers, pair
from burst_parallel import auxiliary, oracle
from delivery import DETAIL, HEADER, HEARTBEAT, SMALL, TRADE


def fixture():
    parts = chunks(16)
    sent = parts[:2]+[auxiliary(HEARTBEAT, n) for n in range(1, 4)]
    trace = dict(attempts=[(p, 32) for p in [parts[0], *sent[2:], *sent[:2]]],
                 sent=sent, overflow=[5, 6, 8], lost_sl=[3, 5], overflow_sl=[5])
    result = dict(held="D", lost_ack=True, evicted=6, overflow_gaps=3, missing_sl=2)
    return parts, trace, result


class ChunkTests(unittest.TestCase):
    def test_fixed_useful_bytes_and_header_cost(self):
        for size in SIZES:
            frames = chunks(size)
            self.assertEqual(len(frames), 128//size)
            self.assertEqual(sum(len(p.raw) for p in frames), 131072+9*len(frames))
            self.assertEqual(b"".join(p.raw[HEADER.size:] for p in frames), PAYLOAD)
            for i, p in enumerate(frames, 1):
                self.assertEqual(HEADER.unpack_from(p.raw), (i, DETAIL))
        for bad in (0, 3, 16.0, True):
            with self.assertRaises(ValueError):
                chunks(bad)

    def test_retry_and_generated_receipts_counted_separately(self):
        result = accounting(*fixture())
        self.assertEqual(result["detail_attempts"], 3)
        self.assertEqual(result["attempts"], 6)
        self.assertEqual(result["delivered_bytes"], 32768)
        self.assertEqual(result["evicted_bytes"], 98304)
        self.assertEqual(result["detail_retry_bytes"], 16384)
        self.assertEqual(result["retry_body_bytes"], 16393)
        self.assertEqual(result["detail_headers"], 27)
        self.assertEqual(result["detail_replies"], 96)
        self.assertEqual(result["overflow_ids"], [[5, 6], [8, 8]])
        self.assertEqual(result["overflow_sl_ids"], [[5, 5]])
        self.assertEqual(numbers([]), [])

    def test_changed_payload_or_header_is_rejected(self):
        for index in (0, -1):
            parts, trace, result = fixture()
            edited = bytearray(parts[-1].raw)
            edited[index] ^= 1
            parts[-1] = replace(parts[-1], raw=bytes(edited))
            with self.assertRaises(ValueError):
                accounting(parts, trace, result)

    def test_wrong_retry_or_missing_heartbeat_is_rejected(self):
        for index in (0, 2, 4):
            parts, trace, result = fixture()
            trace["attempts"][index] = (parts[3], 32)
            with self.assertRaises(ValueError):
                accounting(parts, trace, result)

    def test_missing_ack_cost_or_misattributed_stop_is_rejected(self):
        parts, trace, result = fixture()
        trace["overflow_sl"] = [3]
        with self.assertRaisesRegex(ValueError, "attribution"):
            accounting(parts, trace, result)
        parts, trace, result = fixture()
        trace["attempts"][0] = (parts[0], 31)
        with self.assertRaisesRegex(ValueError, "receipt"):
            accounting(parts, trace, result)

    def test_independent_byte_control_protects_only_busy_detail(self):
        frames = chunks(4)
        limit = SMALL-256-len(frames[0].raw)
        # Exact byte boundary split over two synthetic packets.
        data = [Frame(TRADE, 1, bytes(131072)), Frame(TRADE, 2, bytes(limit-131072))]
        self.assertEqual(oracle(data, SMALL, DETAIL, frames), (set(), [1]))
        data.append(Frame(TRADE, 3, b"A"))
        self.assertEqual(oracle(data, SMALL, DETAIL, frames), ({3}, [1]))
        self.assertEqual(oracle(data, SMALL, TRADE, frames), (set(), []))

    def test_no_pressure_control_and_repeat(self):
        base, retry = pair(1024, "clean", DETAIL, 16)
        self.assertLessEqual(base["peak"], SMALL)
        self.assertEqual(base["detail_attempts"], 8)
        self.assertEqual(base["attempts"], 16+8+3)
        self.assertEqual(retry["detail_attempts"], 9)
        self.assertEqual(retry["retry_body_bytes"], 16393)
        self.assertEqual(retry["unique"], 1024)
        self.assertEqual(retry["net_cents"], 21120)
