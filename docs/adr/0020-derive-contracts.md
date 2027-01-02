# ADR 0020: Contracts of the Actor and Persistent derives

Date: 2 January 2027. Status: accepted. Adds public items to the core and one package (issue #57).

## Context

Issue #57 defines both derives before the derive code (PRD decision of 2 January 2027). Blood 0.0.30 limits the design:

- `@derive(...)` accepts only trait paths. The form `@derive(actors4blood.Persistent, schema: 1)` gives `derive_attr`. A header attribute that a trait owns (`@Persistent(schema: 1)`) parses.
- A stored `fn` has no `needs`. An actor handler cannot call a service operation.
- A deriver sees the operations of one service. It cannot see separate methods of a type (upstream #6384) or the whole package (upstream #4021). A generated item cannot have the name of a user operation.
- The compiler accepts a `provide` inside a plain `fn`, and a worker can run that `fn` as an actor handler. A test proved it with `tell` and `ask` on a pool.

## Decision

- `Actor` and `Persistent` are marker traits in the core package (`packages/actors4blood`). The core has no persistence dependency, because `Persistent` generates only pure code with `std.Json`. The user writes `@derive(actors4blood.Actor)` and `@derive(actors4blood.Persistent)` as in the issue.
- The options of `Persistent` move to a header attribute: `@actors4blood.Persistent(schema: 1, migrate: Account.migrate)`. This is the one change of the written API.
- The generated `handle` is a plain `fn`. Its body is `provide { <Service>.Live } { dispatch }`. The layer must have no `needs`.
- Generated items are members of the service name. `Derive.variants` refuses a user operation that has a generated name, a name that is not lower snake case, and two operations with one variant name. `apply` is the user operation of `Persistent`.
- An event type is the type of the second parameter of `apply`. The deriver generates `<Service>.Event` only when that type has this name.
- `encode` borrows a message. A variant with a `Reply` has no JSON: `encode` and `decode` return `HoldsReply`.
- Snapshots and event records are `{"v":N,...}`. Migration is one user function `migrate(kind, from, json)` that runs from the version of the record to the schema. The journal hashes the text of the record, and migration never rewrites it.
- A new package `packages/actors4blood-derive-reference` (not for use by programs) holds the hand-written reference: the signatures that the deriver generates for `Counter` and `Account`. `scripts/check_contracts.py` compares them with `docs/contracts.md`. Each slice #58 to #62 makes the deriver produce the reference code, and removes the hand-written item.
- The fixtures `scripts/fixtures/reuse_message.blood` and `move_message_once.blood` run in the CI job `consumers`. The first must fail with `use_after_move`.
- No TLA+ model: the derives add no concurrency.

## Signature set

Signature set: 3e441513560f7f4a2c73e2420e052f0dfc58a267d0587cba7b1963f8db6bdcca

## Consequences

- The slices #58 to #62 implement the pending contract tests of section 12 in `docs/contracts.md`. The stubs of the reference return an error with the text `NotImplemented`.
- A `Persistent` actor (#46) uses the generated `dispatch`, `replay`, `snapshot` and `restore`, and needs no change of the core.
- If a deriver cannot emit `@derive(Eq, Show)` on a generated enum, the slice #60 writes a new ADR.
