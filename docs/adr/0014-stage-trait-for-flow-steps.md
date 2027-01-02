# ADR 0014: The pump holds a Stage value, and a failing stage stops the stream

Date: 2 January 2027. Status: accepted. It adds public items to `actors4blood-streams` and one variant to `StreamError`.

## Context

Issue #37 adds the flow operators map, filter and map with a declared error. ADR 0013 found that `std.Storable` refuses a `fn`, so the state of the pump cannot hold a `Flow`. The contract had no rule for a declared error of a stage.

## Decision

- A stage is a value of a type that implements the trait `Stage<A, B>`. The trait has `apply` (one element to a `Step<B>`) and `release` (an element that the pump does not hand to `apply`). The pump state holds the stage value. A type without a `fn` field is `std.Storable`. `Identity` is the stage that passes each element unchanged.
- `Step<B>` has three cases: `Emit` (map, or filter that keeps), `Skip` (filter that drops) and `Fail` (the declared error of a map).
- Each `Emit` uses one unit of demand. A `Skip` uses none. The stage keeps the demand protocol of #36, and back-pressure reaches the source through the stage.
- A refused `Emit` goes back to the pump as `held`, and goes out first at the next demand. A refused element is now an output element, so it cannot return to the source list (STR-6 and ADR 0013 stay true).
- A `Fail` stops the stream and reports it (the choice "stop and report", not "skip"). The pump passes each element that it has not handled to `Stage.release` in source order, and sends `Downstream.Failed { error: StageFailed }` as the ending message. The step consumed the failing element, and the report counts it as released by the difference in STR-8. Skipping an element after an error would hide it.
- `StreamError` gets the variant `StageFailed`.
- `Flow` and `Sink` do not change. `Stream.run` (#38) must take a `Stage` in the place of the `Flow` and needs an ADR for that signature change.

## Signature set

Signature set: a65d2f24958139265be4e94a9a4985a620f43e05caf28ba3265159dc20ada861

## Consequences

- New rules STR-14 to STR-16 in `docs/contracts.md` have real contract tests.
- A chain of stages needs a later ADR. A stage type can call another stage type in its `apply`.
