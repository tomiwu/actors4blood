#!/usr/bin/env bash
# Confirm that crap4blood and bloodwork run on the pinned Blood: the tests and the self CRAP check of crap4blood.
# Needs blood, Clang and bloodwork on PATH (see scripts/install-bloodwork.sh).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

blood --version
bash "$ROOT/scripts/fetch-crap4blood.sh" "$tmp/crap4blood"
cd "$tmp/crap4blood"
blood test | tail -1
bash scripts/self-crap.sh | tail -1
