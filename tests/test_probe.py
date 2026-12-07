"""Tests for endpoint parsing, statistics, and the sqlite store."""

import tempfile
import unittest
from pathlib import Path

from rpclat import store
from rpclat.probe import (
    Sample,
    load_endpoints,
    parse_endpoint_line,
    percentile,
    staleness,
)


class ParseEndpointLineTest(unittest.TestCase):
    def test_named_pair(self):
        endpoint = parse_endpoint_line("alpha https://rpc-a.test")
        self.assertEqual(endpoint.name, "alpha")
        self.assertEqual(endpoint.url, "https://rpc-a.test")

    def test_bare_url_uses_host(self):
        endpoint = parse_endpoint_line("https://rpc-b.test/v1")
        self.assertEqual(endpoint.name, "rpc-b.test")
        self.assertEqual(endpoint.url, "https://rpc-b.test/v1")

    def test_blank_and_comment(self):
        self.assertIsNone(parse_endpoint_line("   "))
        self.assertIsNone(parse_endpoint_line("# name url"))


class LoadEndpointsTest(unittest.TestCase):
    def test_order_and_duplicate_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "endpoints.txt"
            path.write_text(
                "# comment\nalpha https://a.test\nbeta https://b.test\nalpha https://c.test\n",
                encoding="utf-8",
            )
            endpoints = load_endpoints(path)
        self.assertEqual([item.name for item in endpoints], ["alpha", "beta"])
        self.assertEqual(endpoints[0].url, "https://a.test")


class PercentileTest(unittest.TestCase):
    def test_empty_input(self):
        self.assertEqual(percentile([], 50), 0.0)

    def test_single_value(self):
        self.assertEqual(percentile([12.0], 95), 12.0)

    def test_interpolation(self):
        self.assertAlmostEqual(percentile([10.0, 20.0], 50), 15.0)
        self.assertAlmostEqual(percentile([10.0, 20.0], 95), 19.5)


class SampleTest(unittest.TestCase):
    def test_ok_needs_latency_and_no_error(self):
        self.assertFalse(Sample(endpoint="a", url="https://a.test").ok)
        broken = Sample(endpoint="a", url="https://a.test", latencies=[1.0], error="boom")
        self.assertFalse(broken.ok)
        self.assertTrue(Sample(endpoint="a", url="https://a.test", latencies=[1.0]).ok)


class StalenessTest(unittest.TestCase):
    def test_lag_measured_from_newest_head(self):
        lags = staleness({"a": 100, "b": 98, "c": None})
        self.assertEqual(lags, {"a": 0, "b": 2})

    def test_all_missing(self):
        self.assertEqual(staleness({"a": None}), {})


class StoreTest(unittest.TestCase):
    def test_round_trip(self):
        sample = Sample(
            endpoint="alpha", url="https://a.test", latencies=[10.0, 30.0], block=100
        )
        with tempfile.TemporaryDirectory() as tmp:
            connection = store.connect(Path(tmp) / "runs.sqlite3")
            store.init_db(connection)
            store.record_sample(connection, "run-1", "2024-01-01T00:00:00+00:00", sample)
            history = store.endpoint_history(connection, "alpha")
            connection.close()
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["p50_ms"], 20.0)
        self.assertEqual(history[0]["block"], 100)

    def test_failed_sample_is_stored(self):
        sample = Sample(
            endpoint="beta", url="https://b.test", latencies=[], error="TimeoutError: timed out"
        )
        with tempfile.TemporaryDirectory() as tmp:
            connection = store.connect(Path(tmp) / "runs.sqlite3")
            store.init_db(connection)
            store.record_sample(connection, "run-2", "2024-01-02T00:00:00+00:00", sample)
            history = store.endpoint_history(connection, "beta")
            connection.close()
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["p50_ms"], 0.0)


if __name__ == "__main__":
    unittest.main()
