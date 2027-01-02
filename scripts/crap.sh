#!/usr/bin/env bash
# CRAP gate. Every function of every package must have a CRAP score below 6.
# crap4blood analyzes one package at a time, so each package runs in a private copy that is its own workspace.
# Needs blood, Clang and bloodwork on PATH (see scripts/install-bloodwork.sh).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
THRESHOLD=6
MEMBERS=(packages/actors4blood packages/actors4blood-testkit packages/actors4blood-streams packages/actors4blood-net packages/actors4blood-agents packages/actors4blood-derive-reference packages/actors4blood-persistence packages/actors4blood-persistence-sqlite bench examples examples/hello-actors)
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

bash "$ROOT/scripts/fetch-crap4blood.sh" "$tmp/crap4blood-src"
(cd "$tmp/crap4blood-src" && blood build crap4blood.main --release -o "$tmp/crap4blood")

analyze() {
  local dir="$1" copy="$tmp/copy" other members='"."'
  rm -rf "$copy" && mkdir -p "$copy/deps"
  cp -r "$ROOT/$dir/." "$copy"
  for other in "${MEMBERS[@]}"; do
    [ "$other" = "$dir" ] && continue
    # bloodwork marks the derive code of the analyzed package, and a derive cannot run marked code: leave out a user of the derive.
    [ "$dir" = packages/actors4blood ] && grep -rqF '@derive(actors4blood.' "$ROOT/$other" --include='*.blood' && continue
    cp -r "$ROOT/$other" "$copy/deps/$(basename "$other")"
    members="$members, \"deps/$(basename "$other")\""
  done
  printf 'Workspace {\n    members: [%s]\n}\n' "$members" > "$copy/workspace.blood"
  cp "$ROOT/package.lock" "$copy/package.lock"
  "$tmp/crap4blood" "$copy" --threshold "$THRESHOLD" > "$tmp/report" || { cat "$tmp/report" >&2; exit 1; }
  cat "$tmp/report" >&2
  sed -n 's/^PASS \([0-9][0-9]*\) functions$/\1/p' "$tmp/report"
}

total=0
for dir in "${MEMBERS[@]}"; do
  echo "== $dir"
  count="$(analyze "$dir")"
  total=$((total + count))
done
[ "$total" -gt 0 ] || { echo "crap FAIL: no function was analyzed" >&2; exit 1; }
echo "crap: $total functions below CRAP $THRESHOLD"
