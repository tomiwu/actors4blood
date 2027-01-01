# ADR 0005: Type bounds of the sends, and a Reply that is a channel

Date: 1 January 2027. Status: accepted. Changes the signatures of ADR 0003 for `refs`.

## Context

Issue #4 implements `Ref.tell`, `Ref.try_tell`, `Ref.ask`, `Reply.send` and `Reply.cancel`. The signatures of ADR 0003 have no bounds on `M` and `R`. In Blood 0.0.30 this does not compile with a real body:

- A plain type parameter needs `Discard`. A message that holds a `Reply` is linear, so it has no `Discard`.
- A value that goes through a `std.sync.Channel` to a worker must be `std.Portable`.

## Decision

- `M` is `?Discard + std.Portable` in `tell`, `try_tell` and `ask`. These are the bounds of `System.spawn` and `Activation.run` (ADR 0004).
- `R` is `std.Portable` in `ask`, `Reply.send` and `Reply.cancel`. An answer is not linear.
- A `Reply<R>` holds the only sink of a channel with one place. `Reply.cancel` releases the sink, which closes the channel, and the asker gets `Abandoned`.
- At a timeout, `ask` closes the channel and looks in it one last time. An answer that arrived before the close is the result of `ask`. A later `Reply.send` gets its value back with `Gone`. So `Ok(())` from `Reply.send` always means that the asker has the value.
- `tell` takes its own handles of the mailbox and waits without a lease. Other senders and the worker can use the mailbox during the wait.

## Signature set

Signature set: ecd7ee99bffbabca204cb99ab7ac9ad85b8ed0888bf1711c57ccca9a8e371799

## Consequences

- The handler stays `fn(move S, move M) -> Result<Next<S>, ActorError>` (ADR 0003). The form `(mut state, mut ctx, move msg)` in the text of issue #4 is older than the contracts.
- A message that an actor cannot take has two decline paths. A send returns it in `Rejected` or `NotSent`. An accepted message goes to `dead_letter` when the actor stops.
- The sends have no `needs { EventSink }`, so they emit no `Enqueued` or `Rejected` event. Issue #8 decides how these events get out. This can need an ADR.
