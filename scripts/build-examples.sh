#!/usr/bin/env bash
# Build each example in release mode and run it. An example is a file in examples/src with a main function.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cd "$ROOT"

count=0
while IFS= read -r file; do
  entry="$(sed -n 's/^namespace \([A-Za-z0-9_.]*\)$/\1/p' "$file" | head -1).main"
  blood build "$entry" --release -o "$tmp/example-$count"
  "$tmp/example-$count" >/dev/null
  echo "example ok: $entry"
  count=$((count + 1))
done < <(grep -rlE '^pub fn main\(' examples/src --include='*.blood' | sort)
[ "$count" -gt 0 ] || { echo "no example found" >&2; exit 1; }
