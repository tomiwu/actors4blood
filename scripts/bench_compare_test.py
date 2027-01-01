#!/usr/bin/env python3
import unittest

from bench_compare import compare

BASE = {"max_slowdown_percent": 20, "benchmarks": {"bench.bench_send": 100.0}}


def report(**medians):
    return {"ok": True, "benchmarks": [{"name": f"bench.{n}", "stats": {"median_ns_per_iter": v}} for n, v in medians.items()]}


class CompareTest(unittest.TestCase):
    def test_equal_time_passes(self):
        self.assertEqual(compare(BASE, report(bench_send=100.0)), [])

    def test_a_slowdown_inside_the_limit_passes(self):
        self.assertEqual(compare(BASE, report(bench_send=119.9)), [])

    def test_a_slowdown_above_the_limit_fails(self):
        self.assertEqual(len(compare(BASE, report(bench_send=120.1))), 1)

    def test_a_faster_run_passes(self):
        self.assertEqual(compare(BASE, report(bench_send=10.0)), [])

    def test_a_benchmark_without_baseline_fails(self):
        self.assertEqual(len(compare(BASE, report(bench_send=100.0, bench_new=1.0))), 1)

    def test_a_smoke_benchmark_needs_no_baseline(self):
        self.assertEqual(compare({**BASE, "benchmarks": {}}, report(bench_harness_smoke=1.0)), [])

    def test_a_benchmark_that_did_not_run_fails(self):
        self.assertEqual(len(compare(BASE, report(bench_harness_smoke=1.0))), 1)

    def test_an_empty_run_fails(self):
        self.assertEqual(len(compare(BASE, {"ok": True, "benchmarks": []})), 1)

    def test_a_failed_run_fails(self):
        self.assertEqual(len(compare(BASE, {"ok": False, "benchmarks": []})), 1)


if __name__ == "__main__":
    unittest.main()
