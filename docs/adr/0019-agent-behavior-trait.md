# ADR 0019: An agent behavior is a trait, and Ref.id accepts a linear message

Date: 2 January 2027. Status: accepted. It changes public items of `actors4blood-agents` and one bound of the core (issue #41).

## Context

ADR 0012 gave `AgentSpec` three `fn` fields: `init`, `step` and `lost`. Blood 0.0.30 refuses to keep a `fn` in the state of an actor (`std.Storable`), in a `std.sync.Shared` box (`Portable`) and in the roster (a role has only a type). The handler of an agent therefore cannot reach the `step` of the user. The `dead_letter` function and the `on_stopped` function have no state at all. A `fn` is also not the place for an agent that restarts, because `ActorSpec.init` has no access to the spec. ADR 0014 met the same limit for streams.

`Ref.id` needs `Discard` on the message type. `Envelope<M>` is linear, so `Ref.id` did not compile for the ref of an agent, and AGT-13 was not possible.

## Decision

- The behavior is a trait `Behavior<M>` with three operations. `step(move s: Self, move input)` is one turn, and the state is the value of the implementing type. `lost(move body)` and `stopped(notice)` have no `self`, so the runtime calls them by type, also from `dead_letter` and `on_stopped`.
- `AgentSpec<S, M>` is `{ name, role, budget, state: S }`. `init`, `step` and `lost` go away. `Agent.enlist` and `Agent.spawn` need `S: Behavior<M>`.
- `AgentError.NotImplemented` goes away: the agents package has no stub left.
- A watcher of an agent uses `actors4blood.Ref.watch`. The runtime turns the `StopNotice` into a message with `Behavior.stopped` (rule AGT-14). The `from` of that message is empty, because a notice has the `ActorId` and no name.
- An unknown name, in a message that an agent sends, gives `Input.Undelivered` with the reason `Stopped`.
- `Ref.id` accepts `M: ?Discard`.
- The agent state `Hull` holds the turn count, the name, the directory and the `Undelivered` inputs. An agent has the stopping supervision, because `ActorSpec.init` cannot build the state again. A failed turn, an exhausted budget and `Stop` end the agent, and each message that stays goes to `lost`.
- The directory is a shared `std.hot` box (`try_box_new_shared`). A directory that Blood cannot allocate has the tap 0, and it finds no name.
- `Agent.ask` keeps the body in a `std.hot` box until the closure of `Ref.ask` takes it, because the closure cannot move a captured value and the body must not be copied.

## Signature set

Signature set: a5db4bf84ee61e79d5ee237472d06c3a4d29972ce97d6415778e32ea42110201

## Consequences

- A user writes one type for each kind of agent. The type holds the state and implements `Behavior<M>`.
- The `Undelivered` messages that an agent holds when the whole system stops are dropped, because Blood 0.0.30 gives the state of a stopping actor no hook. A message in the mailbox still goes to `lost`. A later change of the core can add such a hook.
- A restart of an agent is not possible. A later ADR can add `Behavior.fresh` and a restarting supervision.
