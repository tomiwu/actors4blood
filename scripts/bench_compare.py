#!/usr/bin/env python3
"""Compare the output of `blood bench --json` with bench/baseline.json. A benchmark more than the limit slower fails."""
import json
import sys

SMOKE_PREFIX = "bench.bench_harness_"


def medians(report):
    return {b["name"]: b["stats"]["median_ns_per_iter"] for b in report["benchmarks"]}


def compare(baseline, report):
    """The failure messages. A smoke benchmark only has to run. Any other benchmark needs a baseline value."""
    if not report.get("ok") or not report["benchmarks"]:
        return ["the benchmark run failed or found no benchmark"]
    limit = 1 + baseline["max_slowdown_percent"] / 100
    base, now = baseline["benchmarks"], medians(report)
    missing = [f"{name}: has no baseline value" for name in now if name not in base and not name.startswith(SMOKE_PREFIX)]
    lost = [f"{name}: is in the baseline but did not run" for name in base if name not in now]
    slow = [f"{name}: {now[name]:.3f} ns is more than {baseline['max_slowdown_percent']}% slower than {base[name]:.3f} ns"
            for name in base if name in now and now[name] > base[name] * limit]
    return missing + lost + slow


def main(baseline_path, report_path):
    with open(baseline_path, encoding="utf-8") as f, open(report_path, encoding="utf-8") as g:
        errors = compare(json.load(f), json.load(g))
    for e in errors:
        print(e, file=sys.stderr)
    print("bench: " + ("FAIL" if errors else "ok"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
