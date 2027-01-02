# ADR 0012: v0.2 contracts for streams, network adapters and agents

Date: 2 January 2027. Status: accepted. Adds three packages. It changes no signature of the packages of ADR 0003 to ADR 0011.

## Context

Issue #35 defines the v0.2 contracts before the v0.2 code (PRD decision of 1 January 2027). The packages are `actors4blood-streams`, `actors4blood-net` and `actors4blood-agents`. Blood 0.0.30 limits the design:

- A stored `fn` carries no `needs` and captures nothing. An actor handler cannot read a socket. A flow cannot capture the function of the flow before it.
- A roster names roles with fixed types (ADR 0010). A generic stage needs one `enlist` call for each type.
- A `std.sync.Sink` is not `Discard`, so a state cannot hold it. A `std.hot` box holds it (ADR 0010).
- A task that waits holds an OS thread, and about 253 tasks can wait (Q19).

## Decision

- Streams: a stream is two actors. The pump holds the source and one flow. The sink actor holds the sink, and its mailbox is the bounded buffer of `capacity + 1` places. The sink grants demand. The pump sends with `Ref.try_tell` only when it holds demand. Cancel sets a token in a `std.hot` box. Every element that a cancel stops goes to `Sink.release`. `StreamReport` counts each element once. The model `specs/Stream.tla` checks this.
- Net: a socket reader is a pump task, not an actor. The library function that holds `needs { std.sys.Net, std.tasks.Tasks }` starts it. The pump decodes frames with `Codec<M>` and sends messages to the target actor with `Ref.tell` and a captureless `wrap` function. A message that the target refuses stays in the pump, and the pump stops reading. A UDP datagram that the target refuses is counted. The write path is a bounded queue and a writer pump. `try_send` never waits. `TcpConfig.max_connections` (at most 100) bounds the pump tasks. The package needs the capability `.Net`.
- Agents: an agent is an actor with a `step` function. A turn returns the new state, the messages to send and the answer. The runtime sends the messages with `Ref.try_tell` after the turn, and keeps each refused message for the next turn as `Input.Undelivered`. A `Reply` never reaches the step function. A turn budget ends a loop of agents. A directory of names is a shared handle. The events are the events of the core.
- No silent loss (Q17): each stream element and each inbound message has one owner at each step. An element or a message that a stage cannot deliver goes back to its owner (`NotStarted`, `Unsent`, `AgentFailure`, `Input.Undelivered`, `Sink.release`) or is counted in a report (`StreamReport`, `NetReport`).
- Each package has a stub that returns `NotImplemented` and a contract test skeleton. A test of a rule that is not implemented ends with `[pending]`.

## Signature set

Signature set: c4bae622104fc756eb9ed0e6820066aab416b1b4e7939d1b99897e8c5e4bf100

## Consequences

- The implementation issues of the epics #12, #13 and #14 replace each pending test with the real check and remove `[pending]`.
- A linear stream element, a chain of flows and a lazy source need a later ADR.
- The net implementation issue must prove that a pump task can outlive its start call and keep `std.sys.Net`. If it cannot, it writes an ADR that moves the pumps into a closure of the program.
