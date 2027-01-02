#!/usr/bin/env python3
import json
import unittest
from pathlib import Path

import bench_compare
from bench_compare import table, versus_table

BASE = {
    "max_growth_percent": 20,
    "versus": {
        "max_growth_percent": 20,
        "yardstick_ns": 8000000,
        "gated": ["tell_inline/actors4blood", "many_inline/actors4blood"],
        "ns_per_op": {"tell_inline/actors4blood": 500, "tell_inline/channels": 50, "many_inline/actors4blood": 800, "ask/actors4blood": 10000},
    },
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


def run(ok=True, yardstick=8000000, **changes):
    """The values of the baseline for the comparison run, with changes such as tell_inline_actors4blood=600 (None: no run)."""
    values = {"tell_inline_actors4blood": 500, "tell_inline_channels": 50, "many_inline_actors4blood": 800, "ask_actors4blood": 10000, **changes}
    return {"ok": ok, "yardstick_ns": yardstick, "results": [
        {"scenario": k.rsplit("_", 1)[0], "library": k.rsplit("_", 1)[1], "ns_per_op": v} for k, v in values.items() if v is not None]}


def compare(baseline, rep, versus=None):
    return bench_compare.compare(baseline, rep, versus or run())


def updated(baseline, rep, versus=None):
    return bench_compare.updated(baseline, rep, versus or run())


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

    def test_equal_comparison_values_pass(self):
        self.assertEqual(compare(BASE, report(), run()), [])

    def test_a_slowdown_inside_the_limit_passes(self):
        self.assertEqual(compare(BASE, report(), run(tell_inline_actors4blood=599)), [])

    def test_a_slowdown_above_the_limit_fails(self):
        self.assertEqual(len(compare(BASE, report(), run(tell_inline_actors4blood=601))), 1)

    def test_a_slowdown_of_many_actors_fails(self):
        self.assertEqual(len(compare(BASE, report(), run(many_inline_actors4blood=961))), 1)

    def test_a_slower_machine_passes(self):
        self.assertEqual(compare(BASE, report(), run(yardstick=16000000, tell_inline_actors4blood=1200, many_inline_actors4blood=1920)), [])

    def test_a_slowdown_on_a_slower_machine_fails(self):
        self.assertEqual(len(compare(BASE, report(), run(yardstick=16000000, tell_inline_actors4blood=1201))), 1)

    def test_a_faster_machine_does_not_hide_a_slowdown(self):
        self.assertEqual(len(compare(BASE, report(), run(yardstick=4000000, tell_inline_actors4blood=301, many_inline_actors4blood=400))), 1)

    def test_a_threaded_time_is_information_only(self):
        self.assertEqual(compare(BASE, report(), run(ask_actors4blood=90000, tell_inline_channels=5000)), [])

    def test_a_comparison_result_without_baseline_fails(self):
        self.assertEqual(len(compare(BASE, report(), run(many_pulse=5))), 1)

    def test_a_comparison_result_that_did_not_run_fails(self):
        self.assertEqual(len(compare(BASE, report(), run(tell_inline_channels=None))), 1)

    def test_a_failed_comparison_run_fails(self):
        self.assertEqual(len(compare(BASE, report(), run(ok=False))), 1)

    def test_an_empty_comparison_run_fails(self):
        self.assertEqual(len(compare(BASE, report(), {"ok": True, "yardstick_ns": 1, "results": []})), 1)

    def test_an_update_stores_the_comparison_times_and_the_yardstick(self):
        now = run(yardstick=9000000, tell_inline_actors4blood=700, many_pulse=7)
        new = updated(BASE, report(), now)
        self.assertEqual(new["versus"]["ns_per_op"]["tell_inline/actors4blood"], 700)
        self.assertEqual(new["versus"]["yardstick_ns"], 9000000)
        self.assertEqual(new["versus"]["gated"], BASE["versus"]["gated"])
        self.assertEqual(compare(new, report(), now), [])

    def test_the_comparison_table_has_a_line_for_each_scenario(self):
        lines = versus_table(BASE, run(tell_inline_pulse=100)).splitlines()
        self.assertEqual(len(lines), 4)
        self.assertIn("5.0x", lines[3])

    def test_the_stored_baseline_gates_the_inline_runs_of_actors4blood(self):
        stored = json.loads((Path(__file__).resolve().parent.parent / "bench/baseline.json").read_text(encoding="utf-8"))["versus"]
        libraries = {key.split("/")[1] for key in stored["ns_per_op"]}
        self.assertEqual(libraries, {"actors4blood", "pulse", "channels"})
        self.assertEqual(set(stored["gated"]), {"tell_inline/actors4blood", "many_inline/actors4blood"})
        self.assertTrue(set(stored["gated"]) <= set(stored["ns_per_op"]))
        self.assertLessEqual(stored["max_growth_percent"], 20)
        self.assertGreater(stored["yardstick_ns"], 1)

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
