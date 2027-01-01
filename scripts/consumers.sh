#!/usr/bin/env bash
# Build a small external project for each package. The project depends on that package alone through Dep .Git.
# The repository is a local file:// copy of the working tree, so the script checks uncommitted changes too.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export BLOOD_PKG_ALLOW_LOCAL=1

repo="$tmp/repo"
mkdir -p "$repo"
(cd "$ROOT" && git ls-files -z --cached --others --exclude-standard -- workspace.blood packages bench examples | xargs -0 cp --parents -t "$repo")
git -C "$repo" init -q
git -C "$repo" add -A
git -C "$repo" -c user.name=ci -c user.email=ci@example.invalid commit -q -m "consumers"
rev="$(git -C "$repo" rev-parse HEAD)"

consume() {
  local dir="$1" name app grants=""
  name="$(sed -n 's/^ *name: "\([a-z0-9_]*\)".*/\1/p' "$ROOT/$dir/package.blood" | head -1)"
  app="$tmp/consumer-$name"
  mkdir -p "$app/src"
  [ "$name" = "actors4blood" ] || grants="grants: [Grant { via: [\"$name\", \"actors4blood\"], source: .Git { url: \"file://$repo\", path: \"packages/actors4blood\" }, caps: [.Scheduler] }]"
  cat > "$app/package.blood" <<MANIFEST
Package {
    name: "consumer"
    src: "src"
    entry: "consumer.main"
    toolchain: "0.0.30"
    caps: [.Stdio, .Scheduler]
    deps: [Dep { name: "$name", source: .Git { url: "file://$repo", rev: "$rev", path: "$dir" }, caps: [.Scheduler] }]
    $grants
}
MANIFEST
  cat > "$app/src/main.blood" <<SOURCE
namespace consumer

pub fn main() fails { std.sys.IoError } {
    provide { std.sys.Host } {
        std.sys.Stdio.write_out("\${$name.version()}\n")?
    }
}
SOURCE
  (cd "$app" && blood pkg lock >/dev/null && blood check && blood build consumer.main -o "$app/consumer")
  test -n "$("$app/consumer")" || { echo "consumer of $name printed nothing" >&2; exit 1; }
  echo "consumer ok: $dir"
}

count=0
for pkg in "$ROOT"/packages/*/package.blood; do
  consume "packages/$(basename "$(dirname "$pkg")")"
  count=$((count + 1))
done
[ "$count" -gt 0 ] || { echo "no package found" >&2; exit 1; }
