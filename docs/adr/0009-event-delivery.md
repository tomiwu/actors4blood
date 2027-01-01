# ADR 0009: Delivery of event data

Date: 1 January 2027. Status: accepted. No public signature changes.

## Context

Issue #8 adds event data hooks. A roster function is a stored `fn`, and a stored `fn` cannot call a service (`service_wiring`). So `Activation.run`, `Ref.tell` and `Ref.try_tell` cannot call `EventSink.record`. `Ref.tell` and `Ref.try_tell` also have no `needs` row, and a change of their signatures needs an ADR.

## Decision

- Code that cannot call the sink sends an `Event` value into one unbounded channel of the system. The mailbox and the mail of each actor hold a share of the sending end. `Order` holds the `ActorId`.
- `System.run` owns the receiving end and a counter behind a mutex. A worker calls `EventSink.record` after each activation. `System.run` does it again after the actors have stopped. The mutex keeps the numbers of `seq` in the order of the channel.
- `Enqueued` is sent after the mailbox accepts a place and before the message is put in. A worker then cannot handle a message before its `Enqueued` event exists. In the rare case that the mailbox closes between the two steps, `Rejected` follows `Enqueued`.
- `Enqueued.depth` is the capacity minus the free places at the time of the enqueue.
- A used-up restart limit keeps `StopReason.Directive` (SUP-5, SUP-6). `StopReason.RestartLimit` stays unused.
- `EventLog.Memory` keeps a copy of each record behind a mutex. `EventLog.take` moves the copies out.

## Consequences

- The events are off when the default layer `EventSink.Discard` is in use: the channel is emptied and each record is dropped. The cost of an event is one channel send and one receive. A message is never copied.
- A layer sees a record after the next activation of a worker, not at the moment of the event.
