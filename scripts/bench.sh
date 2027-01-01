#!/usr/bin/env bash
# Run the benchmarks. Fail when one is more than 20% slower than bench/baseline.json.
# The benchmark package always has a smoke benchmark, so the harness runs before the real benchmarks exist.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cd "$ROOT"
blood bench --json bench > "$tmp/report.json"
python3 scripts/bench_compare.py bench/baseline.json "$tmp/report.json"
