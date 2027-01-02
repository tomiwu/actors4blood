# ADR 0010: Probe spawn, state of the caller and ready run

Date: 2 January 2027. Status: accepted. Changes the signatures of ADR 0003 for the testkit, and adds two items to the core.

## Context

Issue #10 implements the testkit. A probe is an actor whose handler gives each message to the test. Blood 0.0.30 blocks the simple design:

- A stored `fn` cannot capture a value. The handler of a probe cannot hold the channel of the test, and `ActorSpec.init` cannot make it.
- A state must be `Discard`, so a state cannot be a `Sink`.
- With `Tasks.Deterministic` the messages wait until `body` returns (ADR 0004). A test cannot read a message in `body`.

## Decision

- Core: `System.spawn_with(sys, spec, state)` starts an actor with a state that the caller gives. `System.spawn` runs `init` and calls it.
- Core: `System.run_ready(sys)` handles the queued messages on the caller and gives `Some(count)`. It gives `None` when real workers run the messages. In the inline mode `System` holds the receiving ends of the worker inboxes. `System.run_ready` does not call the event sink. The events stay in their channel, and the next flush publishes them in the same order.
- Testkit: the state of a probe actor is the number of a `std.hot` box. The box holds the sending end of the probe channel. `Probe.close` retires the box and the actor stops when it gets the next message.
- Testkit: `Probe.enlist<M>(roster)` adds the role `probe`. A roster has one probe message type, because Blood 0.0.30 cannot name a type at run time.
- Testkit: the message of a probe is not linear (`M: std.Portable + std.Storable`), because a probe must be able to drop a message after `close`.
- Testkit: `TestkitError` loses `NotImplemented` and gets `SpawnFailed` and `NotDeterministic`. `Probe` gets private fields.
- Testkit: `run_until_idle` is `System.run_ready`. It fails with `NotDeterministic` with real workers.

## Signature set

Signature set: d6852943fb42a12ed7875eee771fe7b57b276f7af2d8d54796542c8adcfde858

## Consequences

- A test that uses a probe adds one line to its roster function.
- A linear message, for example a message with a `Reply`, cannot go to a probe. A test wraps the answer in a plain value.
- A later Blood version with capturing stored functions can remove `spawn_with` from the probe path. `spawn_with` stays useful for tests.
