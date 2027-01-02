# Glossary

| Term | Meaning |
|---|---|
| Actor | A unit that owns its state and handles one message at a time. |
| Message | A value that a sender moves to an actor. A message is linear: the sender cannot use it after the send. |
| Ref | A typed handle that sends messages to an actor. |
| tell | Send a message and do not wait for an answer. |
| ask | Send a message and wait for an answer through a Reply. |
| Reply | A linear handle for one answer. The compiler refuses code that loses it. |
| Mailbox | The bounded queue of messages of one actor. Default capacity 256. |
| Execution context | A named group of worker tasks. The default context runs actors. The blocking context runs slow work. |
| Worker | A task that runs the actors that are pinned to it. |
| Roster | The table of roles that a worker can run. A role has a name and a run function. |
| Supervision | The rules that restart, stop or escalate an actor after a declared error. |
| Declared error | An error that a function names in `fails`. A trap is not a declared error. |
| Trap | A runtime fault, such as division by zero. A trap ends the process. |
| Shared<T> | A linear handle with an atomic reference count for read-only data that many actors read. |
| Chunked<T> | A buffer split into disjoint owned parts for worker actors. |
| Event data | Records of actor lifecycle and message flow for visualization, observability and audit. |
| Demand | The number of elements that a stream stage is ready to take. A producer sends only as many elements as the demand allows. |
| Pump | A stage that moves data between an actor and a source: the pump of a stream sends elements, and a pump task of the net package reads a socket. |
| Agent | An actor that runs turns: it reads an input and gives a new state, messages for other agents and an answer. |
| Derive | A compile-time generator. `Actor` makes the protocol enum, dispatch, spec and JSON of a service. The consumer writes optional typed clients by hand. `Persistent` makes commands, events, replay, snapshots and event records. |
| Journal | The append-only list of the events of one persistent actor. Each record holds the hash of the record before it (a hash chain). |
| Durable | An event is durable when the store has written it and flushed it to the disk, or committed it. Only a durable event survives a crash. |
| Torn record | A last record that a crash cut in the middle of a write. Recovery drops it. |
| Snapshot | A stored copy of the state at one event number. It shortens a replay. The journal stays the truth. |
| Replay | Applying the events of the journal to the state in order, to rebuild the state after a restart. |
| Codec | The interface that turns messages into bytes and back. JSON first, protobuf later. |
| CRAP | Change Risk Anti-Patterns score: cc² × (1 − cov)³ + cc. Every function must be below 6. |
| GATE=github | GitHub Actions and branch protection on main are the merge gate. |
