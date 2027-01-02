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

needs_persistence() {
  [ "$1" = actors4blood_persistence_sqlite ] || return 0
  printf ', Grant { via: ["%s", "actors4blood_persistence"], source: .Git { url: "file://%s", path: "packages/actors4blood-persistence" }, caps: [.Scheduler, .Fs] }' "$1" "$repo"
}

consume() {
  local dir="$1" name app grants="" caps
  name="$(sed -n 's/^ *name: "\([a-z0-9_]*\)".*/\1/p' "$ROOT/$dir/package.blood" | head -1)"
  caps="$(sed -n 's/^ *caps: \[\(.*\)\].*/\1/p' "$ROOT/$dir/package.blood" | head -1)"
  app="$tmp/consumer-$name"
  mkdir -p "$app/src"
  [ "$name" = "actors4blood" ] || grants="grants: [Grant { via: [\"$name\", \"actors4blood\"], source: .Git { url: \"file://$repo\", path: \"packages/actors4blood\" }, caps: [.Scheduler] }$(needs_persistence "$name")]"
  cat > "$app/package.blood" <<MANIFEST
Package {
    name: "consumer"
    src: "src"
    entry: "consumer.main"
    toolchain: "0.0.30"
    caps: [.Stdio, $caps]
    deps: [Dep { name: "$name", source: .Git { url: "file://$repo", rev: "$rev", path: "$dir" }, caps: [$caps] }]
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
  rm "$app/src/lost.blood"
  echo "consumer ok: a lost $type does not compile"
}

# TKT-1 to TKT-5: a project that uses the testkit and the core types spawns a probe and reads a message.
consume_probe() {
  local app="$tmp/consumer-probe" source="file://$repo"
  mkdir -p "$app/src"
  cat > "$app/package.blood" <<MANIFEST
Package {
    name: "consumer"
    src: "src"
    entry: "consumer.main"
    toolchain: "0.0.30"
    caps: [.Stdio, .Scheduler]
    deps: [
        Dep { name: "actors4blood", source: .Git { url: "$source", rev: "$rev", path: "packages/actors4blood" }, caps: [.Scheduler] }
        Dep { name: "actors4blood_testkit", source: .Git { url: "$source", rev: "$rev", path: "packages/actors4blood-testkit" }, caps: [.Scheduler] }
    ]
}
MANIFEST
  cat > "$app/src/main.blood" <<'SOURCE'
namespace consumer

priv fn probes(mut r: actors4blood.Roster) -> () { actors4blood_testkit.Probe.enlist<u64>(mut r) }

priv fn read_one(mut sys: actors4blood.System, mut p: actors4blood_testkit.Probe<u64>) -> u64
    needs { std.tasks.Tasks } fails { actors4blood_testkit.TestkitError } {
    let _ = actors4blood.Ref.try_tell(actors4blood_testkit.Probe.target(p), 42)
    let _ = actors4blood_testkit.run_until_idle(mut sys)?
    actors4blood_testkit.Probe.expect(mut p, 10)?
}

priv fn first_message(mut sys: actors4blood.System) -> Result<u64, actors4blood_testkit.TestkitError>
    needs { std.tasks.Tasks, actors4blood.EventSink } {
    match actors4blood_testkit.Probe.spawn<u64>(mut sys) {
        .Err(e) => .Err(e),
        .Ok(p) => {
            let got = try read_one(mut sys, mut p)
            let closed = actors4blood_testkit.Probe.close(move p)
            match (got, closed) {
                (.Ok(n), .Ok(_)) => .Ok(n),
                (.Err(e), _) | (_, .Err(e)) => .Err(e),
            }
        },
    }
}

pub fn main() fails { std.sys.IoError } {
    provide { std.sys.Host, std.tasks.Tasks.Deterministic, actors4blood.EventSink.Discard } {
        let (got, _) = actors4blood.System.run(actors4blood.SystemConfig.standard(1, 1), probes, first_message) ?? return
        match got {
            .Ok(n) => std.sys.Stdio.write_out("probe got ${n}\n")?,
            .Err(_) => { return },
        }
    }
}
SOURCE
  (cd "$app" && blood pkg lock >/dev/null && blood check && blood build consumer.main -o "$app/consumer")
  [ "$("$app/consumer")" = "probe got 42" ] || { echo "the probe consumer printed a wrong answer" >&2; exit 1; }
  echo "consumer ok: a probe reads a message"
}

# Issue #82: a project outside the streams package matches both variants of the result of Running.wait.
consume_wait() {
  local app="$tmp/consumer-wait" source="file://$repo"
  mkdir -p "$app/src"
  cat > "$app/package.blood" <<MANIFEST
Package {
    name: "consumer"
    src: "src"
    entry: "consumer.main"
    toolchain: "0.0.30"
    caps: [.Stdio, .Scheduler]
    deps: [
        Dep { name: "actors4blood", source: .Git { url: "$source", rev: "$rev", path: "packages/actors4blood" }, caps: [.Scheduler] }
        Dep { name: "actors4blood_streams", source: .Git { url: "$source", rev: "$rev", path: "packages/actors4blood-streams" }, caps: [.Scheduler] }
    ]
}
MANIFEST
  cat > "$app/src/main.blood" <<'SOURCE'
namespace consumer

priv fn numbers() -> Vec<u64> { [1, 2, 3] }

priv fn roster(mut r: actors4blood.Roster) -> () {
    actors4blood_streams.Stream.enlist<u64, u64, actors4blood_streams.Identity, actors4blood_streams.Collect<u64>>(mut r, "numbers")
}

priv fn finish(mut sys: actors4blood.System, move w: Result<actors4blood_streams.Waited, actors4blood_streams.StreamError>) -> str
    needs { std.tasks.Tasks } {
    match move w {
        .Ok(.Pending { running }) => {
            let _ = actors4blood.System.run_ready(mut sys)
            match actors4blood_streams.Running.wait(move running, 10) {
                .Ok(.Done { report }) => "pending then done ${report.delivered}",
                .Ok(.Pending { running: again }) => {
                    let _ = actors4blood_streams.Running.cancel(move again)
                    "pending twice"
                },
                .Err(_) => "failed",
            }
        },
        .Ok(.Done { report: _ }) => "done at once",
        .Err(_) => "failed",
    }
}

priv fn stream(mut sys: actors4blood.System) -> str needs { std.tasks.Tasks, actors4blood.EventSink } {
    let source = actors4blood_streams.Source { items: numbers() }
    let sink = actors4blood_streams.Collect.new<u64>()
    match actors4blood_streams.Stream.run<u64, u64, actors4blood_streams.Identity, actors4blood_streams.Collect<u64>>(
        mut sys, "numbers", source, actors4blood_streams.Identity { }, sink.clone(), actors4blood_streams.StreamConfig.standard(),
    ) {
        .Ok(r) => finish(mut sys, actors4blood_streams.Running.wait(move r, 1)),
        .Err(_) => "not started",
    }
}

pub fn main() fails { std.sys.IoError } {
    provide { std.sys.Host, std.tasks.Tasks.Deterministic, actors4blood.EventSink.Discard } {
        let (line, _) = actors4blood.System.run(actors4blood.SystemConfig.standard(1, 1), roster, stream) ?? return
        std.sys.Stdio.write_out("${line}\n")?
    }
}
SOURCE
  (cd "$app" && blood pkg lock >/dev/null && blood check && blood build consumer.main -o "$app/consumer")
  [ "$("$app/consumer")" = "pending then done 3" ] || { echo "the wait consumer printed a wrong answer" >&2; exit 1; }
  echo "consumer ok: a wait result matches Pending and Done"
}

# DRV-12 and DRV-13: a project outside the workspace uses the generated codec with Ref.tell and Ref.ask.
consume_codec() {
  local app="$tmp/consumer-codec" source="file://$repo"
  mkdir -p "$app/src"
  cat > "$app/package.blood" <<MANIFEST
Package {
    name: "consumer"
    src: "src"
    entry: "consumer.main"
    toolchain: "0.0.30"
    caps: [.Stdio, .Scheduler]
    deps: [Dep { name: "actors4blood", source: .Git { url: "$source", rev: "$rev", path: "packages/actors4blood" }, caps: [.Scheduler] }]
}
MANIFEST
  cat > "$app/src/main.blood" <<'SOURCE'
namespace consumer

pub struct Gauge { level: u64 }

@derive(actors4blood.Actor)
pub service Tank {
    fn fill(mut state: Gauge, by: u64) -> ()
    fn level(state: Gauge, move reply: actors4blood.Reply<u64>) -> ()
}

layer Tank.Live: Tank {
    fn fill(mut state: Gauge, by: u64) -> () { state.level = state.level + by }
    fn level(state: Gauge, move reply: actors4blood.Reply<u64>) -> () { let _ = actors4blood.Reply.send<u64>(move reply, state.level) }
}

priv fn init() -> Result<Gauge, actors4blood.ActorError> { .Ok(Gauge { level: 0 }) }

priv fn handle(move s: Gauge, move msg: Tank.Msg) -> Result<actors4blood.Next<Gauge>, actors4blood.ActorError> {
    provide { Tank.Live } { Tank.handle(move s, move msg) }
}

priv fn run_tank(a: actors4blood.Activation) -> actors4blood.Outcome { a.run(Tank.spec("tank", init, handle)) }

priv fn roster(mut r: actors4blood.Roster) -> () { r.add("tank", run_tank) }

priv fn filled(r: actors4blood.Ref<Tank.Msg>, text: str) -> bool {
    match move Tank.Msg.decode(text) {
        .Ok(msg) => match move actors4blood.Ref.tell<Tank.Msg>(r, move msg, 5000) {
            .Ok(_) => true,
            .Err(rejected) => {
                let actors4blood.Rejected { msg: lost, reason: _ } = move rejected
                Tank.dead_letter(move lost)
                false
            },
        },
        .Err(_) => false,
    }
}

priv fn holds_level(text: str) -> bool {
    match move Tank.Msg.decode(text) {
        .Ok(msg) => {
            Tank.dead_letter(move msg)
            false
        },
        .Err(error) => error == .HoldsReply { tag: "Level" },
    }
}

priv fn level(r: actors4blood.Ref<Tank.Msg>) -> Option<u64> needs { std.tasks.Tasks } {
    match move actors4blood.Ref.ask<Tank.Msg, u64>(r, { move reply => Tank.Msg.Level { reply } }, 5000) {
        .Ok(n) => .Some(n),
        .Err(.NotSent { msg, reason: _ }) => {
            Tank.dead_letter(move msg)
            .None
        },
        .Err(.Unanswered { error: _ }) => .None,
    }
}

priv fn line(r: actors4blood.Ref<Tank.Msg>) -> str needs { std.tasks.Tasks } {
    let fill = Tank.Msg.Fill { by: 4 }
    let text = Tank.Msg.encode(fill).ok() ?? "none"
    Tank.dead_letter(move fill)
    if !filled(r, text) || !filled(r, "{\"Fill\":{\"by\":3}}") || !holds_level("\"Level\"") { return "failed" }
    "${text} ${level(r) ?? 0}"
}

priv fn body(mut sys: actors4blood.System) -> str needs { std.tasks.Tasks, actors4blood.EventSink } {
    match try actors4blood.System.spawn(mut sys, Tank.spec("tank", init, handle)) {
        .Ok(r) => line(r),
        .Err(_) => "not started",
    }
}

pub fn main() fails { std.sys.IoError } {
    provide { std.sys.Host, std.tasks.PoolTasks, actors4blood.EventSink.Discard } {
        let (text, _) = actors4blood.System.run(actors4blood.SystemConfig.standard(1, 1), roster, body) ?? return
        std.sys.Stdio.write_out("${text}\n")?
    }
}
SOURCE
  (cd "$app" && blood pkg lock >/dev/null && blood check && blood build consumer.main -o "$app/consumer")
  [ "$("$app/consumer")" = '{"Fill":{"by":4}} 7' ] || { echo "the codec consumer printed a wrong answer" >&2; exit 1; }
  echo "consumer ok: the generated codec works with Ref.tell and Ref.ask"
}

# DRV-10: a function that moves a linear generated message twice must not compile. The control moves it once.
refuse_reuse() {
  local app="$tmp/consumer-actors4blood_derive_reference"
  cp "$ROOT/scripts/fixtures/move_message_once.blood" "$app/src/once.blood"
  (cd "$app" && blood check) > "$tmp/once" 2>&1 || { cat "$tmp/once" >&2; echo "the control fixture does not compile" >&2; exit 1; }
  rm "$app/src/once.blood"
  cp "$ROOT/scripts/fixtures/reuse_message.blood" "$app/src/reuse.blood"
  if (cd "$app" && blood check) > "$tmp/reuse" 2>&1; then echo "a reused linear message compiles" >&2; exit 1; fi
  grep -q use_after_move "$tmp/reuse" || { cat "$tmp/reuse" >&2; exit 1; }
  rm "$app/src/reuse.blood"
  echo "consumer ok: a reused linear message does not compile"
}

# DRV-6: a service that the derive accepts compiles. Each bad service gives a compile error with a clear reason.
refuse_derive() {
  local app="$tmp/consumer-actors4blood" fixture="$1" reason="$2"
  cp "$ROOT/scripts/fixtures/accept_service.blood" "$app/src/accept.blood"
  (cd "$app" && blood check) > "$tmp/accept" 2>&1 || { cat "$tmp/accept" >&2; echo "the control service does not compile" >&2; exit 1; }
  rm "$app/src/accept.blood"
  cp "$ROOT/scripts/fixtures/$fixture.blood" "$app/src/$fixture.blood"
  if (cd "$app" && blood check) > "$tmp/$fixture" 2>&1; then echo "$fixture compiles" >&2; exit 1; fi
  grep -q "$reason" "$tmp/$fixture" || { cat "$tmp/$fixture" >&2; echo "$fixture: the error does not say: $reason" >&2; exit 1; }
  rm "$app/src/$fixture.blood"
  echo "consumer ok: $fixture does not compile"
}

count=0
for pkg in "$ROOT"/packages/*/package.blood; do
  consume "packages/$(basename "$(dirname "$pkg")")"
  count=$((count + 1))
done
[ "$count" -gt 0 ] || { echo "no package found" >&2; exit 1; }
consume_probe
consume_wait
consume_codec
refuse_lost Reply "send(move h, 1u64)"
refuse_lost Shared "release(move h)"
refuse_lost Chunked "release(move h)"
refuse_reuse
refuse_derive refuse_not_service "Actor expects a service"
refuse_derive refuse_no_state "operation ping has no state parameter"
refuse_derive refuse_state_types "operation right has a state type that differs"
refuse_derive refuse_same_variant "operations a1b and a_1b give the same variant A1b"
refuse_derive refuse_name_collision "output .fn Clash.spec. collides with service operation"
