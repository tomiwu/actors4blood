#!/usr/bin/env python3
import json
import unittest
from pathlib import Path

from bench_compare import compare, table, updated

BASE = {
    "max_growth_percent": 20,
    "faster_than": {"bench.bench_move": "bench.bench_copy"},
    "benchmarks": {
        "bench.bench_copy": {"median_ns": 100.0, "allocs": 1.0, "heap_bytes": 1000.0},
        "bench.bench_move": {"median_ns": 5.0, "allocs": 0.0, "heap_bytes": 0.0},
    },
}


def report(ok=True, **changes):
    """The values of the baseline with changes: name=(ns, allocs, heap bytes), or name=None for no run."""
    values = {"bench_copy": (100.0, 1.0, 1000.0), "bench_move": (5.0, 0.0, 0.0), **changes}
    return {"ok": ok, "benchmarks": [
        {"name": f"bench.{n}", "stats": {"median_ns_per_iter": v[0], "allocs_per_iter": v[1], "heap_bytes_per_iter": v[2]}}
        for n, v in values.items() if v]}


class CompareTest(unittest.TestCase):
    def test_equal_values_pass(self):
        self.assertEqual(compare(BASE, report()), [])

    def test_heap_growth_inside_the_limit_passes(self):
        self.assertEqual(compare(BASE, report(bench_copy=(100.0, 1.0, 1199.0))), [])

    def test_heap_growth_above_the_limit_fails(self):
        self.assertEqual(len(compare(BASE, report(bench_copy=(100.0, 1.0, 1201.0)))), 1)

    def test_more_allocations_fail(self):
        self.assertEqual(len(compare(BASE, report(bench_copy=(100.0, 2.0, 1000.0)))), 1)

    def test_a_hidden_copy_in_a_benchmark_without_heap_use_fails(self):
        self.assertEqual(len(compare(BASE, report(bench_move=(5.0, 1.0, 8.0)))), 2)

    def test_a_slower_machine_passes(self):
        self.assertEqual(compare(BASE, report(bench_copy=(900.0, 1.0, 1000.0), bench_move=(45.0, 0.0, 0.0))), [])

    def test_a_move_that_is_not_faster_than_the_copy_fails(self):
        self.assertEqual(len(compare(BASE, report(bench_move=(100.0, 0.0, 0.0)))), 1)

    def test_a_benchmark_without_baseline_fails(self):
        self.assertEqual(len(compare(BASE, report(bench_new=(1.0, 0.0, 0.0)))), 1)

    def test_a_smoke_benchmark_needs_no_baseline(self):
        self.assertEqual(compare(BASE, report(bench_harness_smoke=(1.0, 0.0, 0.0))), [])

    def test_a_benchmark_that_did_not_run_fails(self):
        self.assertEqual(len(compare(BASE, report(bench_move=None))), 1)

    def test_a_pair_with_an_unknown_name_fails(self):
        self.assertEqual(len(compare({**BASE, "faster_than": {"bench.bench_typo": "bench.bench_copy"}}, report())), 1)

    def test_an_empty_run_fails(self):
        self.assertEqual(len(compare(BASE, {"ok": True, "benchmarks": []})), 1)

    def test_a_failed_run_fails(self):
        self.assertEqual(len(compare(BASE, report(ok=False))), 1)

    def test_an_update_stores_the_new_values_without_the_smoke_benchmark(self):
        run = report(bench_copy=(90.04, 3.0, 5.0), bench_harness_smoke=(1.0, 0.0, 0.0))
        new = updated(BASE, run)
        self.assertEqual(new["benchmarks"]["bench.bench_copy"], {"median_ns": 90.0, "allocs": 3.0, "heap_bytes": 5.0})
        self.assertEqual(list(new["benchmarks"]), ["bench.bench_copy", "bench.bench_move"])
        self.assertEqual(compare(new, run), [])

    def test_the_table_has_a_line_for_each_benchmark(self):
        self.assertEqual(len(table(BASE, report(bench_new=(1.0, 0.0, 0.0))).splitlines()), 4)

    def test_the_stored_baseline_checks_the_zero_copy_benchmarks_against_copying(self):
        stored = json.loads((Path(__file__).resolve().parent.parent / "bench/baseline.json").read_text(encoding="utf-8"))
        zero_copy = {n for n in stored["benchmarks"] if n.startswith(("bench.bench_move_", "bench.bench_shared_"))}
        self.assertTrue(zero_copy)
        self.assertEqual({n for n in zero_copy if stored["benchmarks"][n]["allocs"]}, set())
        self.assertLessEqual({n for n in zero_copy if not n.endswith("_1k")}, set(stored["faster_than"]))


if __name__ == "__main__":
    unittest.main()
