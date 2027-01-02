# ADR 0015: Sink is a trait, Stream.run takes a Stage, and the actors start empty

Date: 2 January 2027. Status: accepted. It changes public items of `actors4blood-streams` (issue #38).

## Context

ADR 0013 and ADR 0014 found that `std.Storable` refuses a `fn`, so an actor state cannot hold a `Flow` or a `Sink` with `fn` fields. ADR 0014 left one open item: `Stream.run` must take a `Stage`. A second limit shows when `Stream.run` starts the actors. `System.spawn_with` drops the state of the actor when the spawn fails, for example when the roster has no role of that name. A refused run must still give the source, the stage and the sink back (STR-2, STR-3).

## Decision

- `Sink<T>` is a trait with `each` and `release`, like `Stage`. `each` returns `Result<(), T>`: the sink gives a refused element back, and the sink actor passes it to `release`. The sinks `Collect`, `Fold` (with the trait `Folder`) and `ToRef` implement it. `Collected` is the result of `Collect`.
- `Flow` and `Flow.identity` go away. `Identity` is the stage that passes each element unchanged (STR-13).
- `Stream.run` takes `stage: S` and `sink: K`. `NotStarted<A, S, K>` returns the source, the stage and the sink. `Stream.enlist<A, B, S, K>` adds the typed roles `<name>.pump` and `<name>.sink`.
- Both actors start with a `Hold` state: the number of a `std.hot` box that is empty. The role type, and so the roster check of STR-3, still depends on the payload type. `Stream.run` fills the boxes with the pump and the sink state only after both spawns have worked. A refused run frees the boxes and gives the values back. A pump spawn that fails after the sink spawn has worked stops the sink actor with `Cancelled`.
- `Downstream.Complete`, `Cancelled` and `Failed` get the field `filtered`. The sink actor then computes the report: `released = total - delivered - filtered` (STR-8).
- The end of a stream (`Ok(report)` or `Err(StageFailed)`) reaches `Running` through a channel. The sending end is in a `std.hot` box, because an actor state cannot hold a `std.sync.Sink`.
- `Running.cancel` sets the token, sends `Upstream.Cancel` and waits at most 5000 ms for the end. It gives `Err(Timeout)` when no end comes. The actors still finish the stream.
- The TLA+ model `specs/Stream.tla` needs no change. The code keeps its rules: no send after a cancel, each buffered or unsent element goes to a release function, and the last message ends the stream.

## Signature set

Signature set: 9d2f3c581aebac460b3501ad4847531f6471ec5ea770caf5afd10e6f4a6d4d3c

## Consequences

- A user adds the type of the stage and of the sink to `Stream.enlist`.
- A `Fold` or a `ToRef` sink drops a released element. The report counts it.
- A chain of stages still needs a later ADR.
