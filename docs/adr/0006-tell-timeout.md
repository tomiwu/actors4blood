# ADR 0006: `tell` has a timeout

Date: 1 January 2027. Status: accepted. Changes the signature of `Ref.tell` of ADR 0005.

## Context

Issue #5 requires that `tell` waits up to a timeout or fails with `Full`. The contract of ADR 0003 has no timeout: `tell` waits until there is space or until the actor stops. A sender can then wait forever for a slow actor.

`std.sync.Sink.send` of Blood 0.0.30 has no timeout. `std.sync.Semaphore.acquire_timeout` has one.

## Decision

- `Ref.tell(r, msg, timeout_ms)` has the timeout as a required parameter, as `Ref.ask` has. There is no default value, because the correct wait depends on the program.
- After the timeout, `tell` returns `Rejected { msg, reason: Full }` with the same message. A timeout of 0 does not wait. The reason is `Full` and not a new variant, because the cause is the same as in `try_tell`.
- A mailbox has a semaphore that counts the free places. A send takes a place before it puts the message in the channel. The worker frees the place when it takes the message. `try_tell` and `ask` take a place with a timeout of 0, so all sends use the same path.
- A stop closes the channel and then frees one place if no place is free. The sender that gets this place finds a closed channel, returns `Stopped` and frees the place again. So each waiting sender wakes, one after the other.

## Signature set

Signature set: 2ce7e9cd05f041018bbce58b17a5927504b667b5ff94816210f11f199b1e0bed

## Consequences

- A caller of `tell` must pass a timeout and handle `Full`. This is the back pressure signal.
- The semaphore is not fair. With many waiting senders, one sender can get `Full` after its timeout although other senders got a place. The order of the messages of one sender does not change.
- The model in `specs/Mailbox.tla` has the step `GiveUp` for the timeout. The timeout alone is sufficient to end each wait.
- With `Tasks.Deterministic`, a `tell` on a full mailbox in `body` ends with `Full` after the timeout. Before this change it waited forever.
