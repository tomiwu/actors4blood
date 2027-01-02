#!/usr/bin/env bash
# Run the benchmarks and the comparison with pulse and plain channels, print the results and compare them with
# bench/baseline.json (see scripts/bench_compare.py). `scripts/bench.sh --update` writes a new baseline.
# When a step fails, the script prints the name of the step and the output of the failed command.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cd "$ROOT"

# run <step name> <stdout file or -> <command...>: keep stdout and stderr, and print them when the command fails.
run() {
  local name="$1" out="$2" status=0
  shift 2
  if [ "$out" = "-" ]; then out="$tmp/step.out"; fi
  "$@" >"$out" 2>"$tmp/step.err" || status=$?
  if [ "$status" -ne 0 ]; then
    echo "bench: step '$name' failed with status $status" >&2
    cat "$tmp/step.err" "$out" >&2
    exit "$status"
  fi
  cat "$tmp/step.err" >&2
}

run "blood pkg fetch" - blood pkg fetch
run "blood bench" "$tmp/report.json" blood bench --json bench
run "blood build bench.main" - blood build bench.main --release -o "$tmp/versus"
# The inline times come from one short run and a busy machine can slow it. A real slowdown fails every attempt.
attempts="${BENCH_ATTEMPTS:-3}" status=1
for attempt in $(seq "$attempts"); do
  run "versus" "$tmp/versus.json" "$tmp/versus"
  status=0
  python3 scripts/bench_compare.py bench/baseline.json "$tmp/report.json" "$tmp/versus.json" "$@" || status=$?
  [ "$status" -eq 0 ] && break
  echo "bench: attempt $attempt of $attempts failed" >&2
done
exit "$status"
