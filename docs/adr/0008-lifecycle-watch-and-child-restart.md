# ADR 0008: Stop, watch, child restart types and the inbox of a worker

Date: 1 January 2027. Status: accepted. Changes the signatures of ADR 0003 and ADR 0007 for `supervision`, `actor`, `system` and `roster`. Adds `lifecycle`.

## Context

Issue #6 adds `stop`, `watch`, a stopped notice for watchers, restart limits and the child restart types permanent, transient and temporary. The contracts had only the three strategies.

- There is no parent actor in v0.1 (ADR 0003). A restart type is therefore a field of the rule of one actor, and a watcher is an ordinary actor.
- A `Ref<N>` does not know the state type of its actor. The runtime must send a notice to a watcher of another message type `M` from the worker of the target.
- A worker inbox carried only an `Order`. A stop and a notice need more data than an `Order`.
- A function value that a spec stores cannot capture. A spec gets the conversion from a notice to a message as a function field.
- The compiler refuses to move a message `M` that a stored function made, unless `M: std.Storable`.

## Decision

- `Supervision` has a new field `child: ChildRestart`, and `Supervision.with_child` changes it. The constructors make `Transient`, so the behavior of existing specs does not change.
- The restart times of an actor stay in its seat. The pure functions `on_error` and `on_exit` in `supervision.blood` decide with a time that the caller passes in, so the tests need no clock.
- A limit that is used up gives `Escalate` with `StopReason.Directive` (SUP-5, SUP-6). `StopReason.RestartLimit` stays for the event issue (#8).
- `ActorSpec` has a new field `on_stopped: fn(move StopNotice) -> Option<M>`. `ActorSpec.new` sets it to a function that gives `None`.
- `Ref.stop` and `Ref.watch` are new. `Ref.stop` queues a stop in the inbox of the worker, behind the messages that were already delivered. `Ref.watch` keeps the watcher in the mail of the target. The watcher entry holds a share of the inbox of the watcher, and the runtime releases it when the target stops.
- The inbox of a worker carries an `Activation` (an order and a phase), not an `Order`. The phases `Halt` and `Notice` are new. A notice runs in the worker of the watcher, so the watcher gets the message in its own mailbox in the normal way.
- `Activation.run` and `System.spawn` need `M: std.Storable`. Every message type of the tests and of the examples meets this bound.
- The runtime emits no event yet. The contract tests `EVT-1` and `EVT-2` stay pending.

## Signature set

Signature set: 5c5a634d83fcaa573644562b5d34fdd64e9bb06e551c8ec6235bfb919bc080d2

## Consequences

- A user can stop an actor, watch an actor and choose a restart type.
- A stop is in order with the messages of the caller. A message that a second sender delivers after the stop request is a dead letter.
- The model `specs/Supervision.tla` covers the limit and the restart. The new parts (stop request, watch notice, restart types) have their own invariants in the model.
