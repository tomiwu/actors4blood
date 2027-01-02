#!/usr/bin/env bash
# Run every local check in the same order as CI. Stop at the first failure.
# Blood has no formatter.
set -euo pipefail
cd "$(dirname "$0")/.."

step() {
  printf '\n==> %s\n' "$1"
}

tools="$(mktemp -d)"
trap 'rm -rf "$tools"' EXIT
command -v bloodwork >/dev/null || bash scripts/install-bloodwork.sh "$tools/bin"
export PATH="$tools/bin:$PATH"

step "check"
bash scripts/require-clang.sh >/dev/null
blood check

step "lint"
blood lint
python3 scripts/check_repo.py

step "test"
blood test
scripts/repeat-tests.sh
python3 scripts/check_repo_test.py
python3 scripts/bench_compare_test.py
python3 scripts/bench_sh_test.py
[ -x .sandcastle/node_modules/.bin/tsx ] || npm ci --no-audit --no-fund --prefix .sandcastle
npm --prefix .sandcastle run test:loop
.sandcastle/node_modules/.bin/tsx scripts/secret-log-test.mts

step "build"
scripts/build-examples.sh

step "crap"
scripts/verify-crap-tools.sh
scripts/crap.sh

step "bench"
scripts/bench.sh

step "consumers"
scripts/consumers.sh

step "model"
export MODEL_TOOLS="${MODEL_TOOLS:-$tools/model}"
[ -f "$MODEL_TOOLS/tla2tools.jar" ] || bash scripts/install-model-tools.sh "$MODEL_TOOLS"
export PATH="$MODEL_TOOLS/bin:$PATH"
bash scripts/model.sh

printf '\nprecommit: all checks passed\n'
