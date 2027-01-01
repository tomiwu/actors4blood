#!/usr/bin/env bash
# Run every local check in the same order as CI. Stop at the first failure.
# Before the CI issue is merged, this script checks only the repository documents.
# The CI issue replaces this block with check, lint, test, build, crap, bench and consumers.
set -euo pipefail
cd "$(dirname "$0")/.."

for f in README.md LICENSE docs/PRD.md docs/overview.md docs/CODING_STANDARDS.md GLOSSARY.md CLAUDE.md; do
  [ -s "$f" ] || { echo "missing: $f" >&2; exit 1; }
done
if git ls-files --error-unmatch .sandcastle/.env >/dev/null 2>&1; then
  echo ".sandcastle/.env must not be tracked" >&2
  exit 1
fi
echo "precommit: document checks passed (CI checks come with the CI issue)"
