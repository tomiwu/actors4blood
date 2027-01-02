#!/usr/bin/env python3
"""Print the output of `blood bench --json` and of `bench.main`, and compare them with bench/baseline.json. `--update` writes a new baseline.

The heap use of a benchmark does not depend on the machine, so it has a limit in percent. The time depends on the
machine, so the gate compares it only with another benchmark of the same run (`faster_than`). The comparison with pulse
and plain channels (`versus`) has two kinds of result. A threaded run depends on the wake-ups of the threads, and it varies
too much to gate: it is information only. An inline run (`*_inline`) runs on one thread and has a limit in percent, after
the baseline time is scaled by the speed of the yardstick, a fixed loop of the same run."""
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


def versus_measured(versus):
    return {f"{r['scenario']}/{r['library']}": r["ns_per_op"] for r in versus["results"]}


def versus_errors(base, versus):
    """The failure messages of the comparison run. A gated time is compared after the scale of the yardstick."""
    if not versus.get("ok") or not versus["results"]:
        return ["the comparison run failed or found no result"]
    now, ns = versus_measured(versus), base["ns_per_op"]
    lost = [f"{key}: {'is in the baseline but did not run' if key in ns else 'has no baseline value'}" for key in sorted({*now} ^ {*ns})]
    if lost:
        return lost
    scale, limit = versus["yardstick_ns"] / base["yardstick_ns"], 1 + base["max_growth_percent"] / 100
    return [f"{key}: {now[key]} ns per operation is more than {base['max_growth_percent']}% above {ns[key] * scale:.0f} ns "
            f"(baseline {ns[key]} ns, machine factor {scale:.2f})" for key in base["gated"] if now[key] > ns[key] * scale * limit]


def compare(baseline, report, versus):
    """The failure messages. A smoke benchmark only has to run. Any other benchmark needs a baseline value."""
    if not report.get("ok") or not report["benchmarks"]:
        return ["the benchmark run failed or found no benchmark"]
    base, now = baseline["benchmarks"], measured(report)
    pairs = baseline["faster_than"]
    missing = [f"{name}: has no baseline value" for name in now if name not in base and not name.startswith(SMOKE_PREFIX)]
    lost = [f"{name}: is in the baseline but did not run" for name in sorted({*base, *pairs, *pairs.values()} - set(now))]
    return missing + lost + grown(base, now, baseline["max_growth_percent"]) + slower(pairs, now) + versus_errors(baseline["versus"], versus)


def updated(baseline, report, versus):
    benchmarks = {name: v for name, v in sorted(measured(report).items()) if not name.startswith(SMOKE_PREFIX)}
    return {**baseline, "benchmarks": benchmarks, "versus": {**baseline["versus"], "yardstick_ns": versus["yardstick_ns"], "ns_per_op": dict(sorted(versus_measured(versus).items()))}}


def table(baseline, report):
    """One line for each benchmark. The baseline time is information only, because another machine can have measured it."""
    lines = [f"{'benchmark':<34}{'median ns':>12}{'baseline ns':>13}{'allocs':>9}{'heap bytes':>12}"]
    for name, v in measured(report).items():
        old = baseline["benchmarks"].get(name, {}).get("median_ns", "-")
        lines.append(f"{name:<34}{v['median_ns']:>12}{old:>13}{v['allocs']:>9.0f}{v['heap_bytes']:>12.0f}")
    return "\n".join(lines)


def ratio(a, b):
    return f"{a / b:.1f}x" if a and b else "-"


def versus_table(baseline, versus):
    """One line for each scenario: the time of each library, and actors4blood against the other two (above 1 is slower)."""
    now, old = versus_measured(versus), baseline["versus"]["ns_per_op"]
    lines = [f"{'ns per operation':<18}{'actors4blood':>14}{'baseline':>10}{'pulse':>9}{'channels':>10}{'vs pulse':>10}{'vs channels':>13}"]
    for scenario in sorted({key.split("/")[0] for key in now}):
        a, p, c = (now.get(f"{scenario}/{lib}") for lib in ("actors4blood", "pulse", "channels"))
        lines.append(f"{scenario:<18}{a or '-':>14}{old.get(f'{scenario}/actors4blood', '-'):>10}{p or '-':>9}{c or '-':>10}{ratio(a, p):>10}{ratio(a, c):>13}")
    return "\n".join(lines)


def main(baseline_path, report_path, versus_path, *options):
    with open(baseline_path, encoding="utf-8") as f, open(report_path, encoding="utf-8") as g, open(versus_path, encoding="utf-8") as h:
        baseline, report, versus = json.load(f), json.load(g), json.load(h)
    if "--update" in options and report.get("ok") and versus.get("ok"):
        baseline = updated(baseline, report, versus)
        with open(baseline_path, "w", encoding="utf-8") as f:
            f.write(json.dumps(baseline, indent=2) + "\n")
    errors = compare(baseline, report, versus)
    print(table(baseline, report))
    print(versus_table(baseline, versus))
    for e in errors:
        print(e, file=sys.stderr)
    print("bench: " + ("FAIL" if errors else "ok"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
