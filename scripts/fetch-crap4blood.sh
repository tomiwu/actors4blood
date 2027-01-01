#!/usr/bin/env bash
# Fetch the pinned crap4blood commit into a new directory. It is the first commit after 0c917cf that pins Blood 0.0.30.
set -euo pipefail
DEST="${1:?usage: fetch-crap4blood.sh DIRECTORY}"
COMMIT=264ec219c1fec0565beb373280c4ba7f86d77340
git init -q "$DEST"
git -C "$DEST" fetch -q --depth 1 https://github.com/tomiwu/crap4blood "$COMMIT"
git -C "$DEST" checkout -q --detach FETCH_HEAD
test "$(git -C "$DEST" rev-parse HEAD)" = "$COMMIT"
