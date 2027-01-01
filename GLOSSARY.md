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
| Codec | The interface that turns messages into bytes and back. JSON first, protobuf later. |
| CRAP | Change Risk Anti-Patterns score: cc² × (1 − cov)³ + cc. Every function must be below 6. |
| GATE=github | GitHub Actions and branch protection on main are the merge gate. |
