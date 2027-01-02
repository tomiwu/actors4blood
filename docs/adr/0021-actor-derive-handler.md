# ADR 0021: The Actor derive and its handler

Date: 2 January 2027. Status: accepted. Changes public items of the core (issue #58).

## Context

Issue #58 makes the `Actor` derive real. ADR 0020 decided that the generated `handle` is a plain `fn` with the body `provide { <Service>.Live } { dispatch }`. Blood 0.0.30 does not let a deriver write that body:

- The schema of a deriver holds the types of the signatures of the service. It does not hold the layer (upstream #6384 and #4021).
- A path in `uses: [...]` of `@deriver` is fixed in the trait. `"{T}.Live"` gives `derive_attr`.
- An attribute value is a literal or a function of the trait. It cannot hold a layer. `service S default L` does not help, because `provide { S }` is refused (`service_wiring`).

## Decision

- `<Service>.handle` is generated with `needs { <Service> }`. It calls `dispatch` and returns `Ok(Continue { state })`. An error type of a `fails` row becomes `Err(ActorError { reason })`, and the reason is the name of the error type. The supervision rules of the core decide, as for a hand-written actor.
- The user writes the stored handler, a plain `fn` with `provide { <Service>.Live } { <Service>.handle(move s, move msg) }`. A stored `fn` keeps no `needs`.
- `<Service>.spec(name, init, handle)` takes this handler as its third argument. It calls `ActorSpec.new(name, init, handle, dead_letter)`.
- `Refusal` gets `NoOps` and `Signature { op, fault }`. `Fault` lists the bad signatures. `Derive.reason` gives the text of the compile error. `Derive.stage(.Actor)` is `Done`.
- The shape check (`actor_shapes`) is a pure function on plain data, so a unit test covers each fault. The compiler does the checks of the name (`Reserved`, `SameVariant`) through `Derive.variants`.
- Compile-failure fixtures `scripts/fixtures/refuse_*.blood` run in the CI job `consumers`, with a control that compiles. `scripts/check_contracts.py` checks that each fixture exists, that the script runs it and that the script names the reason.
- A field of a message that is linear, and is not a `Reply`, is not ended by `dead_letter`. The generated code then fails with `linear_not_consumed`. A later slice can add more end functions.

## Signature set

Signature set: 2a8921c4a09229c737b1d0f16fa33d6acb85260190c5e68cd7d2cc3863c103cd
