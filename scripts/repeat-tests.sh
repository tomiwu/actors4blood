#!/usr/bin/env bash
# Run the core tests many times without the verdict cache. One run does not find a test that depends on the timing.
set -euo pipefail
cd "$(dirname "$0")/.."
runs="${1:-20}"
log="$(mktemp)"
trap 'rm -f "$log"' EXIT
for ((run = 1; run <= runs; run++)); do
  BLOOD_NO_VERDICT_CACHE=1 blood test actors4blood > "$log" 2>&1 || { cat "$log" >&2; echo "repeat: run $run of $runs failed" >&2; exit 1; }
done
echo "repeat: $runs runs passed"
