#!/usr/bin/env python3
"""Print the output of `blood bench --json` and compare it with bench/baseline.json. `--update` writes a new baseline.

The heap use of a benchmark does not depend on the machine, so it has a limit in percent. The time depends on the
machine, so the gate compares it only with another benchmark of the same run (`faster_than`)."""
import json
import sys

SMOKE_PREFIX = "bench.bench_harness_"
HEAP = {"allocs": "allocs_per_iter", "heap_bytes": "heap_bytes_per_iter"}


def measured(report):
    return {b["name"]: {"median_ns": round(b["stats"]["median_ns_per_iter"], 1), **{k: b["stats"][s] for k, s in HEAP.items()}}
            for b in report["benchmarks"]}


def grown(base, now, percent):
    """One message for each heap value above the limit. A benchmark without heap use in the baseline must stay without it."""
    return [f"{name}: {key} {now[name][key]:.1f} is more than {percent}% above {base[name][key]:.1f}"
            for name in base if name in now for key in HEAP if now[name][key] > base[name][key] * (1 + percent / 100)]


def slower(pairs, now):
    return [f"{fast}: {now[fast]['median_ns']} ns is not faster than {slow} with {now[slow]['median_ns']} ns"
            for fast, slow in pairs.items() if fast in now and slow in now and now[fast]["median_ns"] >= now[slow]["median_ns"]]


def compare(baseline, report):
    """The failure messages. A smoke benchmark only has to run. Any other benchmark needs a baseline value."""
    if not report.get("ok") or not report["benchmarks"]:
        return ["the benchmark run failed or found no benchmark"]
    base, now = baseline["benchmarks"], measured(report)
    pairs = baseline["faster_than"]
    missing = [f"{name}: has no baseline value" for name in now if name not in base and not name.startswith(SMOKE_PREFIX)]
    lost = [f"{name}: is in the baseline but did not run" for name in sorted({*base, *pairs, *pairs.values()} - set(now))]
    return missing + lost + grown(base, now, baseline["max_growth_percent"]) + slower(pairs, now)


def updated(baseline, report):
    return {**baseline, "benchmarks": {name: v for name, v in sorted(measured(report).items()) if not name.startswith(SMOKE_PREFIX)}}


def table(baseline, report):
    """One line for each benchmark. The baseline time is information only, because another machine can have measured it."""
    lines = [f"{'benchmark':<34}{'median ns':>12}{'baseline ns':>13}{'allocs':>9}{'heap bytes':>12}"]
    for name, v in measured(report).items():
        old = baseline["benchmarks"].get(name, {}).get("median_ns", "-")
        lines.append(f"{name:<34}{v['median_ns']:>12}{old:>13}{v['allocs']:>9.0f}{v['heap_bytes']:>12.0f}")
    return "\n".join(lines)


def main(baseline_path, report_path, *options):
    with open(baseline_path, encoding="utf-8") as f, open(report_path, encoding="utf-8") as g:
        baseline, report = json.load(f), json.load(g)
    if "--update" in options and report.get("ok"):
        baseline = updated(baseline, report)
        with open(baseline_path, "w", encoding="utf-8") as f:
            f.write(json.dumps(baseline, indent=2) + "\n")
    errors = compare(baseline, report)
    print(table(baseline, report))
    for e in errors:
        print(e, file=sys.stderr)
    print("bench: " + ("FAIL" if errors else "ok"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
