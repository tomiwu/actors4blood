# ADR 0001: Core runtime on worker tasks with moved messages

Date: 1 January 2027. Status: accepted.

## Context

Blood 0.0.30 has tasks, channels, `Shared<T>` and effect declarations. It has no actors. A task that waits on a channel holds an OS thread, and only about 253 tasks can wait at once (anomalyco/blood #1881). A trap ends the whole process (#3113).

## Decision

- Actors run on a fixed set of worker tasks in named execution contexts (default and blocking). Each actor is pinned to one worker.
- Each actor owns its state. Messages move into a bounded mailbox with default capacity 256.
- A handler receives the state and the message by move. An answer uses a linear `Reply<T>`.
- Supervision handles declared errors only. The documentation states that a trap ends the process.
- Zero-copy sharing uses move by default, `Shared<T>` for read-only data, and `Chunked<T>` for disjoint parts.

## Alternatives

- One task per actor: rejected, because of the limit of about 253 waiting tasks.
- Adopt pulse or atria: rejected, because both target Blood 0.0.25 and do not pass fully on 0.0.30.
- Embed bloom: rejected, because its runtime declares `caps: []` and is a runtime to drive, not a server library.

## Consequences

- Message order per actor is kept.
- A slow handler delays the other actors on its worker. Slow work goes to the blocking context.
- Many idle actors do not each hold a thread.
