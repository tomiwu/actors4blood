#!/usr/bin/env bash
# Build each example in release mode and run it. An example is a file in examples/src or examples/<name>/src
# with a main function. A separate example package must document its output in its README.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cd "$ROOT"

count=0
while IFS= read -r file; do
  entry="$(sed -n 's/^namespace \([A-Za-z0-9_.]*\)$/\1/p' "$file" | head -1).main"
  blood build "$entry" --release -o "$tmp/example-$count"
  "$tmp/example-$count" > "$tmp/output-$count"
  pkg="$(dirname "$(dirname "$file")")"
  if [ "$pkg" != "examples" ]; then
    python3 - "$pkg/README.md" "$tmp/output-$count" <<'PY'
import sys
from pathlib import Path

readme, output = (Path(p).read_text() for p in sys.argv[1:])
nl = "\n"
section = readme.partition(nl + "## Expected output" + nl)[2].partition(nl + "## ")[0]
parts = section.split(chr(96) * 3)
if len(parts) < 3:
    sys.exit(f"{sys.argv[1]}: the expected output is missing")
expected = parts[1].partition(nl)[2]
if output != expected:
    sys.stderr.write(f"{sys.argv[1]}: the output differs from the README" + nl)
    sys.stderr.write("Expected:" + nl + expected + "Actual:" + nl + output)
    sys.exit(1)
PY
  fi
  echo "example ok: $entry"
  count=$((count + 1))
done < <(for d in examples/src examples/*/src; do
  if [ -d "$d" ]; then
    grep -rlE '^pub fn main\(' "$d" --include='*.blood' || [ "$?" -eq 1 ]
  fi
done | sort)
[ "$count" -gt 0 ] || { echo "no example found" >&2; exit 1; }
