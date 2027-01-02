# ADR 0022: Consumers write the typed clients of derived actors

Date: 2 January 2027. Status: accepted. Changes DRV-11. Adds to ADR 0020 (issues #59 and #89).

## Context

The earlier DRV-11 required `@derive(actors4blood.Actor)` to generate `tell_<op>` and `try_tell_<op>` for tell operations and `ask_<op>` for ask operations. Two attempts to implement #59 on Blood 0.0.30 stopped with no commit, because Blood 0.0.30 has these limits:

- A `@deriver` must declare all outputs. The only per-operation placeholder is `{op}`. The compiler expands each pattern with `{op}` for every operation. A deriver cannot filter the outputs by the kind of operation.
- Every declared output must exist. Compiler error: `missing declared @deriver output 'fn Limit.ask_bounded'`.
- Every emitted output must be declared. Compiler error: `undeclared emitted output 'fn Counter.tell_add' not listed in @deriver outputs`.
- The placeholder `{attr:...}` is not yet supported.
- A deriver plan cannot hold a closure. `Ref.ask` needs a closure that makes the message with the `Reply`. Compiler error: `not yet: plan expression Closure`.
- JSON encode and decode are feasible. `Msg.encode` and `Msg.decode` have static names. A deriver with the draft helper `MessageWire` compiled with `blood check`.
- The DRV-13 test needs a `Reply`, and the core has no public constructor for `Reply`. `Ref.ask` on a stopped actor returns the message with its `Reply` as `NotSent`. A test on Blood 0.0.30 got a `Reply` in this way and encoded the message through a borrow.

## Decision

- `@derive(actors4blood.Actor)` makes the protocol enum `Msg`, dispatch with `dead_letter`, `handle` and `spec`, and JSON encode and decode. #62 adds the description for both derives.
- The derives make no typed client methods. The consumer writes optional clients by hand, or uses `Ref.tell`, `Ref.try_tell` and `Ref.ask` directly.
- #59 makes only JSON encode and decode of messages (DRV-12, DRV-13).
- The clients in `packages/actors4blood-derive-reference` stay there as examples of hand-written clients. The DRV-11 contract test keeps checking them.
- The prefixes `tell_`, `try_tell_` and `ask_` stay reserved for operations of `Actor`, so that later generated clients do not collide with operations.
- `scripts/check_contracts.py` refuses a `@deriver` output whose name is a typed client. It also refuses a finished DRV-13 contract test that does not get a `Reply` through `Ref.ask`.

## Alternatives

- Generate all three methods for every operation. Some of these methods have no valid meaning and need a defined error.
- Wait for a new Blood release before any further work. This also stops #42 and #60 and their later issues.

## Revisit condition

Revisit this decision in #89 when a Blood release supports per-operation conditional outputs or closures in a deriver plan. A probe must first show that Blood can generate valid clients for tell and ask operations. One feature alone may not remove both limits. A new ADR then changes DRV-11 before the deriver generates clients.

## Signature set

Signature set: 2a8921c4a09229c737b1d0f16fa33d6acb85260190c5e68cd7d2cc3863c103cd
