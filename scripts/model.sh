#!/usr/bin/env bash
# Run TLC on every spec in specs/, then on every seeded bug in specs/mutations.txt.
# A spec must pass. A seeded bug must fail with the expected message. A missing tool or spec is an error.
# MODEL_TOOLS is the directory of scripts/install-model-tools.sh. Java must be on PATH.
set -euo pipefail
cd "$(dirname "$0")/.."

die() {
  echo "model: $*" >&2
  exit 1
}

jar="${MODEL_TOOLS:?set MODEL_TOOLS to the directory of install-model-tools.sh}/tla2tools.jar"
[ -f "$jar" ] || die "$jar is missing"
command -v java >/dev/null || die "java is missing"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
out="$work/tlc.out"

tlc() {
  java -XX:+UseParallelGC -cp "$jar" tlc2.TLC -metadir "$work/meta" -workers auto -config "$1" "$2" >"$out" 2>&1
}

shopt -s nullglob
cfgs=(specs/*.cfg)
[ ${#cfgs[@]} -gt 0 ] || die "no spec found in specs/"
for cfg in "${cfgs[@]}"; do
  module="$(basename "$cfg")"
  module="${module%%.*}"
  [ -f "specs/$module.tla" ] || die "$cfg has no specs/$module.tla"
  echo "==> TLC passes: $cfg"
  tlc "$cfg" "specs/$module.tla" || { cat "$out" >&2; die "TLC found an error in $cfg"; }
  grep -q "Model checking completed. No error has been found." "$out" || { cat "$out" >&2; die "TLC did not finish $cfg"; }
  grep -E "states generated" "$out"
done

[ -s specs/mutations.txt ] || die "specs/mutations.txt is missing or empty"
while IFS= read -r line; do
  case "$line" in '' | '#'*) continue ;; esac
  [[ "$line" == *" :: "*" :: "*" :: "* ]] || die "bad line in specs/mutations.txt: $line"
  module="${line%% :: *}"
  rest="${line#* :: }"
  cfg="${rest%% :: *}"
  rest="${rest#* :: }"
  expr="${rest%% :: *}"
  expect="${rest#* :: }"
  mutant="$work/mutant"
  rm -rf "$mutant"
  mkdir "$mutant"
  cp "specs/$module.tla" "specs/$cfg" "$mutant/"
  sed -E -i "$expr" "$mutant/$module.tla"
  ! cmp -s "specs/$module.tla" "$mutant/$module.tla" || die "the seeded bug does not change $module: $expr"
  echo "==> TLC fails on the seeded bug in $module ($cfg): $expr"
  if tlc "$mutant/$cfg" "$mutant/$module.tla"; then
    cat "$out" >&2
    die "TLC passed on the seeded bug in $module: $expr"
  fi
  grep -Eq "$expect" "$out" || { cat "$out" >&2; die "TLC failed for another reason than '$expect'"; }
  grep -E "$expect" "$out" | head -1
done <specs/mutations.txt

echo "model: all specs pass and all seeded bugs fail"
