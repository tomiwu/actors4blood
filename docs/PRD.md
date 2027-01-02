# actors4blood PRD

Status: approved plan after the grill (1 January 2027). Issue #1 holds this document.

## 1. Purpose

actors4blood is an open source actor library for the Blood programming language (https://blood-lang.org). It gives typed actors, bounded mailboxes, supervision and, in later versions, streams, network adapters, agents, persistence and telemetry.

The library is the base for a later rewrite of a streaming server from Scala with Akka 2.6 classic into Blood.

## 2. Versions

| Version | Scope |
|---|---|
| v0.1 | Core: execution contexts, actors, moved messages, linear Reply, bounded mailboxes, supervision of declared errors, zero-copy sharing, event data hooks, codec interface with JSON |
| v0.2 | Streams, network adapters (TCP, UDP), agents, Actor derive |
| v0.3 | Persistent derive, persistence (event sourcing, file and SQLite backends), snapshots, audit |
| v0.4 | Telemetry (OpenTelemetry, OTLP export) |
| v0.5 | Streams graphs: chains of fused stages, async boundaries, lazy sources, actor sources and sinks with back pressure, kill switch, overflow with counted drops, graph junctions with fan-in and fan-out |

## 3. Packages (Q20)

One workspace with small packages. A user imports only the packages that the user needs. A user depends on one package with a Git source and `path`:

```blood
Dep { name: "actors4blood", source: .Git { url: "https://github.com/tomiwu/actors4blood", tag: "v0.1.0", path: "packages/actors4blood" } }
```

A local test on Blood 0.0.30 proved this form with a `file://` repository.

| Package | Version |
|---|---|
| packages/actors4blood (core) | v0.1 |
| packages/actors4blood-testkit | v0.1 |
| packages/actors4blood-streams | v0.2, extended in v0.5 |
| packages/actors4blood-net | v0.2 |
| packages/actors4blood-agents | v0.2 |
| packages/actors4blood-persistence | v0.3 |
| packages/actors4blood-persistence-sqlite | v0.3 |
| packages/actors4blood-telemetry | v0.4 |
| bench | v0.1 (not published) |
| examples | v0.1 (not published) |

## 3a. Issue order

1. #1: PRD (done).
2. #2: CI and workspace scaffold.
3. #17: package contracts and compiling stubs.
4. #18: TLA+ model, checked by TLC in the required CI job `model`.
5. #3 to #11: implementation module by module, against `docs/contracts.md`.
6. #12 to #16: tracking epics for v0.2 to v0.4. The loop does not take them.
7. #35 to #41: v0.2 slices. #42 to #47: v0.3 slices. #48 to #50: v0.4 slices. Each version starts with a design issue that extends `docs/contracts.md` (contracts first).
8. Derive issues (2027-01-02): #57 to #59 come after #41 and before #42. #60 to #62 come after #42 and before #43.

| Issue | Blocked by |
|---|---|
| #2 CI | #1 |
| #17 Contracts | #2 |
| #18 TLA+ model | #2 |
| #3 Execution contexts | #2, #17 |
| #4 Moved messages and Reply | #3, #17, #18 |
| #5 Bounded mailbox | #4, #17, #18 |
| #6 Lifecycle and supervision | #5, #17, #18 |
| #7 Zero-copy sharing | #4, #17 |
| #8 Event data hooks | #6, #17 |
| #9 Codec interface | #4, #17 |
| #10 Testkit | #6, #17 |
| #11 Benchmarks | #7, #17 |
| #35 Design: v0.2 contracts and TLA+ model of streams | v0.1 done |
| #36 Streams: Source and bounded buffer | #35 |
| #37 Streams: Flow operators | #36 |
| #38 Streams: Sink, run and cancellation | #37 |
| #39 Net: TCP adapters | #38 |
| #40 Net: UDP adapter | #39 |
| #41 Agents | #40 |
| #57 Design: derive contracts | #41 |
| #58 Derive: Actor protocol enum and dispatch | #57 |
| #59 Derive: JSON encode and decode of messages | #58 |
| #89 Derive: typed client methods when Blood supports per-operation outputs (backlog, blocks no issue) | — |
| #42 Design: v0.3 contracts and TLA+ model of journal replay | #41, #59 |
| #60 Derive: Persistent events, command dispatch and pure apply | #42, #59 |
| #61 Derive: snapshot JSON, schema version and migration | #60 |
| #62 Derive: actor description for event data hooks | #61 |
| #43 Persistence: hash-chained journal records | #42, #62 |
| #44 Persistence: backend interface and file backend | #43 |
| #45 Persistence: SQLite backend | #44 |
| #46 Persistence: persistent actors and at-least-once | #45 |
| #47 Audit log | #46 |
| #48 Design: v0.4 contracts for telemetry | #47 |
| #49 Telemetry: EventSink layer | #48 |
| #50 Telemetry: OTLP export | #49 |

## 3b. v0.5 streams (decisions of 2 January 2027)

v0.5 extends `packages/actors4blood-streams`. It comes after v0.4. The first v0.5 issue is blocked by #50.

Scope:

- Fused chains of stages (`Then`). Stages fuse by default. An async boundary (`Async`) is explicit and adds one stage actor and one bounded buffer.
- Lazy sources (`Pull`) that produce elements only on demand.
- An actor sink and an actor source with back pressure (`AckRef`). This replaces the drop of `ToRef` when the target mailbox is full (STR-19).
- A kill switch with `shutdown` (complete normally) and `abort` (cancel).
- Overflow: back pressure, `dropNew` and `dropHead`. The report counts each dropped element. No drop is silent.
- Graphs with fan-in and fan-out: `Broadcast`, `Balance`, `Merge`, `MergePreferred`, `Concat`, `Zip`/`ZipWith` and `Partition`. A graph builder with typed ports checks that every port is connected. v0.5 refuses cycles, because a cycle with bounded buffers can deadlock.
- Benchmarks, including throughput against buffer size.
- Later in v0.5: a replayable source from the journal. It depends on the v0.3 journal issues.

| Decision | Choice |
|---|---|
| Scope | Full graphs with fan-in and fan-out. |
| Fusing | Fuse by default. An async boundary is explicit. |
| Overflow | Back pressure, plus `dropNew` and `dropHead`, with a count of dropped elements in the report. |
| Persistence | A replayable source from the journal after v0.3. |
| Milestone | A new v0.5 after v0.4. |
| Module | Extend `actors4blood-streams`. |

The order is contracts first, then the TLA+ model, then the modules. The v0.5 issues are listed in the v0.5 epic.

## 4. Decisions (veto allowed)

### Development order

- Contracts first, then code module by module (2027-01-01). First write the package contracts and the TLA+ model. Then implement each module against `docs/contracts.md`. A change to a public signature needs an ADR. The contract tests for the package must pass.

### Derives

- Two derives, `@derive(actors4blood.Actor)` and `@derive(actors4blood.Persistent)` (2027-01-02). The user defines an actor as a service, as in the Golem Blood SDK. The derives generate the typed protocol or commands, dispatch and JSON. Keep event sourcing: a command returns events, the user writes a pure `apply`, and replay applies only events. Snapshots and events have a schema version. The generated actor description for event data hooks holds names only.
- `@derive(actors4blood.Actor)` makes the protocol enum, dispatch (with `dead_letter`, `handle` and `spec`), and JSON encode and decode (2027-01-02, [ADR 0022](adr/0022-handwritten-derive-clients.md)). #62 adds the separate actor description. The consumer writes typed client methods by hand. Blood 0.0.30 cannot generate them. #89 brings back derived clients when Blood supports per-operation conditional outputs or closures in a plan.
- The derive design (#57) comes before the derive code. It needs no TLA+ model, because the derives add no new concurrency.

### Product decisions Q1-Q22

| # | Decision |
|---|---|
| Q1 | Build new. Use ideas from pulse (rbobillot/pulse) and atria (dylbradley/atria). Neither works fully on Blood 0.0.30. |
| Q2 | Repo tomiwu/actors4blood, public, MIT, no personal data. |
| Q3 | Blood 0.0.30, with automatic dependency updates. |
| Q4 | Code style as crap4blood: functional, minimum comments, small pure functions, only `main` provides real effect handlers, minimum lines. See docs/CODING_STANDARDS.md. |
| Q5 | CRAP gate below 6 with crap4blood. |
| Q6 | Sandcastle loop on the box. Plan in GitHub issues. Repo-only PAT through a masked field after the repo exists. |
| Q7 | Claude Code writes the code. Cursor CLI with Grok reviews and checks style. No Cursor cloud agents. |
| Q8 | Named execution contexts (default plus blocking). Actors run in parallel. |
| Q9 | Handler model with move and a linear Reply. |
| Q10 | Bounded mailboxes, default capacity 256. |
| Q11 | Supervision of declared errors only. A trap ends the process (upstream #3113). |
| Q12 | AI-agent features in core: agents that run and talk to each other. |
| Q13 | Event data for a later visualization app of the running graph. The app is also the observability and audit place. Library side first. |
| Q14 | Event sourcing like Akka Persistence. File and SQLite backends first, plugins for other databases. SHA-256 hash-chained journal, optional HMAC. Restore state after a failure. |
| Q15 | JSON codec first. Protobuf later behind a codec interface. Blood has `pkg/proto` and the generator `apps/bproto`. |
| Q16 | Typed contracts: protocol enums plus `pkg/verify` model checks. |
| Q17 | No silent message loss. Linear messages. At-least-once for persistent actors. Ownership is a must. |
| Q18 | Four versions: v0.1 core, v0.2 streams/net/agents, v0.3 persistence/audit, v0.4 telemetry. |
| Q19 | Actors share a few worker tasks. One waiting task holds one OS thread, and only about 253 tasks can wait (upstream #1881). |
| Q20 | Workspace of small packages: actors4blood (core), -testkit, -streams, -net, -agents, -persistence, -persistence-sqlite, -telemetry. |
| Q21 | Benchmark package against pulse and plain channels. CI fails on a regression above 20%. Set targets after the first measurement. Focus on performance. |
| Q22 | Zero-copy work sharing. Move is the default. `Shared<T>` (linear atomic reference count) holds read-only data for many readers. `Chunked<T>` splits a buffer into disjoint owned parts, moves each part to a worker actor, and joins the parts again. Benchmark against copying. |

### Project setup PS1-PS6

| # | Decision |
|---|---|
| PS1 | Repo name: actors4blood under tomiwu. |
| PS2 | Public, MIT. |
| PS3 | Fine-grained PAT for tomiwu/actors4blood only: Contents, Issues, Pull requests, Workflows, Administration, Actions, all read/write. Requested after the repo exists. Name in the loop: `GH_PAT_ACTORS4BLOOD`. |
| PS4 | `CURSOR_API_KEY` for the Grok reviewer, in `.sandcastle/.env`. `LOOP_WEBHOOK_URL` and `LOOP_WEBHOOK_KEY`, in `/workspace/actors4blood-state/webhook.env`. `CLAUDE_CODE_OAUTH_TOKEN` is available on the box. |
| PS5 | Blood 0.0.30, Clang 16 or later, workspace of packages, tests in `*_tests.blood`, crap4blood with bloodwork 0.2.1. |
| PS6 | CI checks: `check`, `lint`, `test`, `build`, `crap`, `bench`, `consumers`, `model`. Issue #2 sets up the first seven jobs. Issue #18 adds `model` and updates branch protection to require it. No `format` job, because Blood has no formatter. CI calls the shared workflow `tomiwu/actions/.github/workflows/blood-ci.yml@v1` for `check`, `lint`, `test` and `build`. The local jobs are `test-loop` (loop tests and the secret-log test), `crap`, `bench`, `consumers` and `model`. The job `gate` needs all of them and succeeds only when every one succeeds. Branch protection on main: only `gate` is required, force-push off. |

GATE=github. GitHub Actions runs the jobs, and branch protection on main requires only the check `gate`. The loop squash-merges with `--match-head-commit` when every required check on the head SHA has conclusion "success".

### Model use

- Claude Code writes the code (`CLAUDE_CODE_OAUTH_TOKEN`).
- The reviewer is the Cursor CLI with `grok-4.7-high`. This is an owner decision for this repo. It overrides the blueprint line that does not recommend Grok for review. `grok-5` replaces it when it is available.
- When Claude Code reaches its limit, the loop waits for the Claude reset (owner rule 2027-01-01). This avoids extra cost. The Cursor weekly usage for the fallback author models is used up.
- Claude limit fallback for the author is disabled by default (`CURSOR_FALLBACK=0`). Set `CURSOR_FALLBACK=1` to enable the local Cursor CLI with `claude-opus-5-6-high`, then `gpt-6.3-astra-high`. The loop goes back to Claude Code after the limit resets. This switch does not disable the Cursor CLI Grok reviewer.
- `ActionRequiredError` with "not included in your weekly usage" from any Cursor model is a Cursor usage limit. It is not a Claude limit and not a code failure. The loop does not count it as an issue failure.
- Reviewer order: `grok-5-high` when available, else `grok-4.7-high`.
- No agent uses Composer (any version) or a `-fast` model variant. The fallback author chain does not use Grok models.

### Network errors and branch resume
- Git network commands (fetch, push, ls-remote, pull) and GitHub API calls have up to 5 tries for transient errors. The waits are 10, 30, 90 and 180 seconds. Authentication errors and merge conflicts are not retried.
- After a restart, the loop resumes an open PR. If no PR is open, it resumes the newest local or pushed branch of the same issue that has commits ahead of main. It starts with the reviewer and runs all checks before it opens the PR.

- The required loop tests start the real loop entry point in dry-run mode with fake commands. If the loop crashes at startup, it sends the event `loop_crashed`.

- If a required check fails on the current head of an open PR, the loop removes the PR from the waiting set and runs the CI fixer, up to 3 tries. After the third try, the issue gets the `loop-failed` label. The loop skips that issue until the owner removes the label.

## 5. Limits

- Blood 0.0.x is pre-alpha. The API can change between releases.
- A trap (division by zero, bad index, overflow) ends the whole process (anomalyco/blood #3113, #9085). Supervision covers declared errors only.
- A task that waits on a channel holds an OS thread. About 253 tasks can wait at once (#1881). Actors share worker tasks.
- There is no typed select (#1884). Actor handles inside message types can pass the type depth limit of 64 (#10050).
- GitHub Actions on a public repo. Branch protection needs the Administration permission on the PAT.
- Agent idle timeout in the loop: 600 s is the known trap value. The loop sets 1800 s per agent run. No web search in the loop. Put versions in the issue text.
- Only one loop worker (`LOOP_WORKERS=1`).
- The box `GH_TOKEN` is invalid. The start script unsets it and loads the project PAT.

## 6. Tool versions

| Tool | Version |
|---|---|
| Blood | 0.0.30 (linux-x86_64 SHA-256 634709a5df3dcea0b6922ad6d48c426cfe92987f1457c4a13e678ab4915cf1ab) |
| Clang | 16 or later (image: Debian Clang 19) |
| crap4blood | tomiwu/crap4blood, main at the time of the CI issue; record the commit in the CI issue |
| bloodwork | 0.2.1, commit adcd21cf619d320fc47c67036efe8799420bae54 |
| Node | 22 (loop host and image) |
| @ai-hero/sandcastle | 0.12.0 |
| tsx | 4.23.15 |
| Claude Code | 2.1.358 (image) |
| Cursor CLI | 2026.12.29 or later |
| TLA+ tools (tla2tools.jar) | 1.8.0 (SHA-256 31fe0a81bb10c68f42b1a3fbfb9b3134122e866bfe6191869291b4d41a55191c) |
| Java | Eclipse Temurin 25 JRE, 25.0.5.1+2 |

## 7. Test decisions

- Unit tests are in `*_tests.blood` beside each module. Tests use `Tasks.Deterministic` where order matters.
- Tests provide only in-memory or fake handlers. No network and no real clock in unit tests.
- The testkit package gives probes and deterministic runs.
- Model checks of protocol enums use `pkg/verify`.
- Every function has CRAP below 6.
- Benchmarks compare actors4blood with pulse and with plain channels, and compare move, `Shared<T>` and `Chunked<T>` with copying. CI fails on a regression above 20% against the stored baseline.
- The `consumers` job builds a small external project that depends on each package alone through a Git `path`.
- A deterministic test fails when a sample log contains a fake PAT value.
- Concurrency design: before the scheduler code, write the package contracts in `docs/contracts.md` and a TLA+ model of the mailbox, ask/Reply and supervision in `specs/`. The CI job `model` runs TLC. Each implementation issue makes the contract tests for its package pass.

## 8. Later versions (milestone list)

- v0.2: streams (Source, Flow, Sink, bounded buffers, cancellation), TCP and UDP adapters, agents that run and talk to each other, derive design, `@derive(actors4blood.Actor)`.
- v0.3: `@derive(actors4blood.Persistent)`, JSON snapshots and schema migration, actor description for event data hooks, event-sourced persistence, file and SQLite backends, plugin interface, hash-chained journal, optional HMAC, restore after failure, audit log.
- v0.4: telemetry events, OpenTelemetry and OTLP export.
- v0.5: streams graphs, as section 3b describes.
- Later: protobuf codec with `pkg/proto` and `bproto`.

## 9. Open items

- The local clone on the owner workstation is not made yet. That computer was offline on 1 January 2027.
- The repo PAT, `CURSOR_API_KEY` and the webhook values are not yet stored.
- Confirm that crap4blood and bloodwork run on Blood 0.0.30 (CI issue).
- Benchmark targets are set after the first measurement (Q21).
