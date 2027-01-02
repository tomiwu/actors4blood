# ADR 0013: The pump keeps a refused element, and an actor state cannot hold a fn

Date: 2 January 2027. Status: accepted. It changes no public signature (ADR 0012 has the signature set).

## Context

Issue #36 builds the pump of a stream: a source, demand and a bounded buffer. `STR-6` of ADR 0012 says that the pump passes a refused element to `Sink.release`.

- `std.Storable` refuses a `fn` (its code pointer belongs to the image that built it). `System.spawn_with` needs `std.Storable` for the state. A `Flow` and a `Sink` hold `fn` values, so the compiler refuses a pump state that holds them (`type_argument: field Map.step: a closure`).
- A handler and a roster function capture nothing, so they cannot get the `fn` values of `Stream.run` in another way.

## Decision

- The pump of #36 holds the remaining elements, the `Ref` of the subscriber and the credit. It has no flow and no release function.
- A refused element (`Rejected`) returns to the pump through `Ref.try_tell`. The pump puts it back first in the source order and sets the credit to 0. The next `Demand` sends it again. The core event `Rejected` reports the refusal. No element is dropped.
- `Upstream.Cancel` has no effect until #38, because the pump has no way to hand the unsent elements to an owner.
- `Stream.enlist` stays a stub. The pump role is `priv` in `pump.blood`. #38 wires the roles and `Stream.run`.

## Consequences

- #37 and #38 must store the step functions of `Flow` and `Sink` in a way that `std.Storable` accepts, for example a type parameter with a trait, and they need an ADR for the signature change.
- The STR-6 rule in `docs/contracts.md` now describes the retry. The release of an unsent element stays a duty of the cancel path (STR-10).

Signature set: c4bae622104fc756eb9ed0e6820066aab416b1b4e7939d1b99897e8c5e4bf100
