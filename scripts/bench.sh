#!/usr/bin/env bash
# Run the benchmarks, print the results and compare them with bench/baseline.json (see scripts/bench_compare.py).
# `scripts/bench.sh --update` writes a new baseline.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cd "$ROOT"
blood bench --json bench > "$tmp/report.json"
python3 scripts/bench_compare.py bench/baseline.json "$tmp/report.json" "$@"
