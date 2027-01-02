# Overview

actors4blood is a workspace of small Blood packages. v0.1 contains the core package, the testkit, benchmarks and examples. The contracts and the stubs of the v0.2 packages (streams, net, agents), the contracts of the two derives (`Actor` and `Persistent`, section 12), and the contracts and stubs of the v0.3 packages (persistence and SQLite, sections 13 and 14) are in [contracts.md](contracts.md), [ADR 0012](adr/0012-v0-2-contracts-streams-net-agents.md), [ADR 0020](adr/0020-derive-contracts.md) and [ADR 0024](adr/0024-v0-3-contracts-persistence-and-audit.md).

```text
sender --move message--> mailbox (bounded, 256) --> worker --> actor handler (move state, move message)
                                   |                                  |
                                   |                                  +--> linear Reply --> sender
                                   +--> full: tell waits up to a timeout, then fails
supervision: declared error --> restart | stop | escalate
event hooks --> event data (visualization, observability, audit; later versions)
```

Planned layout:

```text
workspace.blood
packages/
  actors4blood/              core: system, contexts, refs, mailbox, supervision, sharing, events, codec
  actors4blood-testkit/      probes and deterministic runs
  actors4blood-streams/      v0.2
  actors4blood-net/          v0.2
  actors4blood-agents/       v0.2
  actors4blood-derive-reference/ hand-written reference of the generated code of the derives (not published)
  actors4blood-persistence/  v0.3
  actors4blood-persistence-sqlite/ v0.3
  actors4blood-telemetry/    v0.4
bench/                       benchmarks against pulse, channels and copying
examples/
```

Design rules:

- `System.run` owns the workers. They stop before it returns.
- A roster names the actors that each worker can run ([ADR 0004](adr/0004-scoped-system-and-roster.md)).
- An actor is pinned to one worker. This keeps message order.
- Actors share a few worker tasks, because a waiting task holds an OS thread.
- Messages move. There is no copy by default.
- Only `main` in an example or a program provides real effect handlers. Library code declares `needs` and `fails`.
- A trap ends the process. Supervision covers declared errors only.

The TLA+ model in `specs/` covers the mailbox, ask and Reply, supervision, one stream edge (demand, bounded buffer and cancellation), and the journal (append, ack, crash and replay, hash chain).
The CI job `model` runs TLC on each spec.
Each seeded bug in `specs/mutations.txt` must make TLC fail.
A change to the mailbox, Reply, supervision, stream or journal rules changes the model first.

See [PRD.md](PRD.md), [contracts.md](contracts.md) and [adr/0001-core-runtime.md](adr/0001-core-runtime.md).
