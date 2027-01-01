# ADR 0004: Scoped system and roster

Date: 1 January 2027. Status: accepted. Changes the signatures of ADR 0003 for `system`, `errors` and `ActorSpec.new`.

## Context

Issue #3 implements the actor system. ADR 0003 has `System.start() -> System` and `System.shutdown(System)`. These signatures cannot be implemented in Blood 0.0.30 with worker tasks. The compiler shows these limits:

- A `fork` must be inside a `scope` block, and the scope joins its tasks before it ends. The functions that open and close a scope are sealed to `std.tasks`. So no worker task can run after `System.start` returns.
- `std.sys.Thread.spawn` starts a thread without a scope. A dedicated thread cannot reach a stateful layer (`worker_violation`), so an `EventSink` such as `EventLog.Memory` does not work there.
- A value of type `fn` is not `Portable`, `Shareable` or `Storable`. It cannot go through a channel or a shared box to a worker. So a worker cannot get the handler of an `ActorSpec` that a program spawns later.

## Decision

- `System.run(config, roster, body)` replaces `start` and `shutdown`. It starts the workers in scopes, lends the system to `body`, and stops everything when `body` returns. A program cannot forget the shutdown.
- `body` declares no `fails` row. A body that can fail returns a `Result` as `R`.
- A roster function gives the roles of the program. Each role has a name and a `run` function that calls `Activation.run` with its spec. Each worker calls the roster function once and builds its own table. Only numbers go to the worker.
- `System.spawn` looks up the role by `ActorSpec.name`. It fails with `UnknownActor` when the role is missing or has other types.
- The mailbox and the state of an actor are in typed `std.hot` boxes. A box handle is a number with a generation check, so `Ref<M>` is a Copy value and needs no `std.Unsafe`. An actor uses two boxes. The process has 65,535 boxes. `spawn` fails with `TooManyActors` when no box is free.
- A state is `Portable + Storable`. A message is `Portable` and can be linear (`?Discard`), because a message can hold a `Reply`.
- An actor is pinned to one worker. The workers of a context get the new actors in turn.
- `SystemError` loses `WorkerFailed`, because a worker has no declared error. It gets `UnknownActor` and `TooManyActors`.
- With `Tasks.Deterministic` a fork runs at once on the caller, and a worker that waits for a message would wait forever. `System.run` finds this case and handles the messages on the caller after `body` returns, worker by worker, in a fixed order.

## Signature set

Signature set: 04ef57754de9941bb4e0125c2607130a32204ebf1aea5b94ae8ec0193a2d2fda

## Consequences

- The roster is one more step for a user. A later Blood version that can send a `fn` value to a task can remove it. That change needs a new ADR.
- The spec in the role and the spec in `System.spawn` must be the same. Write one function that returns the spec, and use it in both places.
- `spawn` and sends take a short exclusive lease of a box. A second user of the same box spins until the lease ends.
- With `Tasks.Deterministic`, `body` must not wait for a message of an actor. Issue #10 (`run_until_idle`) handles the messages during `body`.
