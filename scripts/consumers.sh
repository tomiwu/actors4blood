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

# RPL-1 and SHR-3: a program that can lose a linear handle must not compile.
refuse_lost() {
  local type="$1" end="$2" app="$tmp/consumer-actors4blood"
  cat > "$app/src/lost.blood" <<SOURCE
namespace consumer

pub fn lose(move h: actors4blood.$type<u64>, ready: bool) -> () {
    if ready { let _ = actors4blood.$type.$end }
}
SOURCE
  if (cd "$app" && blood check) > "$tmp/lost" 2>&1; then echo "a lost $type compiles" >&2; exit 1; fi
  grep -q linear_not_consumed "$tmp/lost" || { cat "$tmp/lost" >&2; exit 1; }
  echo "consumer ok: a lost $type does not compile"
}

count=0
for pkg in "$ROOT"/packages/*/package.blood; do
  consume "packages/$(basename "$(dirname "$pkg")")"
  count=$((count + 1))
done
[ "$count" -gt 0 ] || { echo "no package found" >&2; exit 1; }
refuse_lost Reply "send(move h, 1u64)"
refuse_lost Shared "release(move h)"
refuse_lost Chunked "release(move h)"
