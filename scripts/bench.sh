#!/usr/bin/env bash
# Run the benchmarks and the comparison with pulse and plain channels, print the results and compare them with
# bench/baseline.json (see scripts/bench_compare.py). `scripts/bench.sh --update` writes a new baseline.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cd "$ROOT"
blood pkg fetch
blood bench --json bench > "$tmp/report.json"
blood build bench.main --release -o "$tmp/versus"
"$tmp/versus" > "$tmp/versus.json"
python3 scripts/bench_compare.py bench/baseline.json "$tmp/report.json" "$tmp/versus.json" "$@"
