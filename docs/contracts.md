# Package contracts

Status: v0.1 contracts, issue #17. The Blood stubs in `packages/*/src` compile against these signatures. Each implementation issue (#3 to #11) makes the contract tests of its module pass.

## 1. How to read this document

- Each public item has a purpose, a signature, preconditions, postconditions and ownership rules.
- A signature block is a fenced `blood` block. `scripts/check_contracts.py` compares these blocks with the `pub` items in the source. The check fails when an item is missing, or when an item differs.
- Each rule has an ID, for example **MBX-4**. The contract test of a rule is named `contract MBX-4: ...` in a `*_contract_tests.blood` file of the same package. The check fails when a rule has no test, or when a test names no rule.
- A struct or an enum is shown with its public fields and variants. A `priv` field is an implementation detail and is not part of the contract.
- The variant `NotImplemented` of an error enum is a stub marker. Each stub returns it. The implementation issue of the module removes it. It is not part of the contract.
- Every public function has an explicit result type (coding standard 18).
- Declared errors are values of the `fails` row or of a `Result`. A trap is not a declared error. A trap ends the process.
- A signature change after this issue needs an ADR (section 8).

## 2. Conventions for all packages

- A message moves from the sender to the actor. The sender cannot use it after the send. The library does not copy a message or a buffer. It copies only when a function name or a contract says so.
- A message that the library cannot deliver returns to the caller inside the error (`Rejected<M>`, `Refused<V>`, `AskFailure<M>`). A value is never dropped silently.
- A library function declares its effects with `needs`. Only `main` of a program or an example provides real handlers. A test provides only fake handlers (`std.tasks.Tasks.Deterministic`, `EventSink.Discard`, `EventLog.Memory`).
- A handler does not block. Slow work goes to the blocking context and comes back as a message (coding standard 23).
- In v0.1 a handler is a function value (`fn`). A stored `fn` carries no `needs`. An actor that needs a service gets the result through a message. Open item: an ADR can add a handler with services before v0.2.
- `std.tasks.Tasks` needs the capability `.Scheduler`. Both v0.1 packages declare `caps: [.Scheduler]`. A user grants `.Scheduler` in `Dep { caps }`. A user of the testkit also adds a `Grant` for the core package (see `scripts/consumers.sh`).
- Blood 0.0.30 limits: a trap ends the process (upstream #3113); about 253 waiting tasks exist (upstream #1881); there is no typed select (#1884); the type depth limit is 64 (#10050).

## 3. Package `packages/actors4blood`

Core package. Namespace `actors4blood`. Version 0.1.0.

### 3.1 Errors (`errors.blood`)

```blood
pub enum ConfigFault { NoDefaultContext, DuplicateContext, ZeroWorkers, TooManyWorkers, ZeroCapacity }

pub enum SystemError {
    InvalidConfig { fault: ConfigFault }
    UnknownContext
    InitFailed { reason: str }
    UnknownActor
    TooManyActors
}

pub struct ActorError { reason: str }

pub enum AskError { Timeout, Abandoned }
```

| Item | Purpose | Conditions | Ownership |
|---|---|---|---|
| `ConfigFault` | Names why a configuration or a spec is refused. | `ZeroCapacity` is for a mailbox capacity of 0. | Copy. |
| `SystemError` | The declared errors of `System`. | `UnknownActor`: the roster has no role with the name of the spec, or the role has other types. `TooManyActors`: the process has no free mailbox slot (about 32,000 actors). | Owns its `str`. |
| `ActorError` | The declared error of a handler or an `init`. | `reason` is text for people and events. It holds no message content. | Owns its `str`. |
| `AskError` | Why an ask that the actor accepted has no answer. | `Timeout`: no reply in time. `Abandoned`: the reply was cancelled. | Copy. |

### 3.2 Execution contexts (`context.blood`)

```blood
pub const DEFAULT_CONTEXT: str = "default"
pub const BLOCKING_CONTEXT: str = "blocking"
pub const MAX_WORKERS: u64 = 253

pub enum ContextKind { Default, Blocking }

pub struct ContextSpec { name: str, kind: ContextKind, workers: u64 }
```

| Item | Purpose | Conditions | Ownership |
|---|---|---|---|
| `DEFAULT_CONTEXT`, `BLOCKING_CONTEXT` | Names of the two standard contexts. | None. | Static text. |
| `MAX_WORKERS` | Maximum of all workers of a system. The value is 253, the known limit of waiting tasks. | None. | Constant. |
| `ContextKind` | `Default` runs actors. `Blocking` runs slow work. | None. | Copy. |
| `ContextSpec` | One named group of worker tasks. | `workers` is at least 1. The name is unique in a system. | Owns its name. |

- **CTX-1** `SystemConfig.standard(w, b)` returns two contexts: `default` of kind `Default` with `w` workers, and `blocking` of kind `Blocking` with `b` workers, in this order.
- **CTX-2** `System.run` refuses an invalid configuration with `InvalidConfig { fault }`: no `Default` context (`NoDefaultContext`), two contexts with one name (`DuplicateContext`), a context with 0 workers (`ZeroWorkers`), or more than `MAX_WORKERS` workers in total (`TooManyWorkers`).
- **CTX-3** `System.spawn` with a context name that the configuration does not have fails with `UnknownContext`.

### 3.3 Actors (`actor.blood`)

```blood
pub struct ActorId { value: u64 }

pub enum Next<S> { Continue { state: S }, Stop }

pub struct ActorSpec<S, M> {
    name: str
    context: str
    capacity: u64
    supervision: Supervision
    init: fn() -> Result<S, ActorError>
    handle: fn(move S, move M) -> Result<Next<S>, ActorError>
    dead_letter: fn(move M) -> ()
    on_stopped: fn(move StopNotice) -> Option<M>
}

pub fn ActorSpec.new<S, M: ?Discard>(
    move name: str,
    init: fn() -> Result<S, ActorError>,
    handle: fn(move S, move M) -> Result<Next<S>, ActorError>,
    dead_letter: fn(move M) -> (),
) -> ActorSpec<S, M>
```

| Item | Purpose | Conditions | Ownership |
|---|---|---|---|
| `ActorId` | The identity of an actor in one system. | Unique in its system. | Copy. |
| `Next<S>` | The result of a handler call: keep running with the new state, or stop. | `Stop` gives up the state. The handler must consume the state first. | Moves the state. |
| `ActorSpec<S, M>` | Everything that `System.spawn` needs. | `name` is the name of a role in the roster. `capacity` is at least 1. `context` names a context of the system. | Owns its fields. `spawn` takes it by move. |
| `ActorSpec.new` | Builds a spec with the default context, capacity 256, `Supervision.stopping()` and an `on_stopped` that gives no message. | `M` can be a linear type. It cannot fail. | Moves `name`. |

- `init` builds the first state and the state after a restart. `handle(state, msg)` takes both by move and returns the next state. `dead_letter(msg)` takes each message that the actor cannot handle. It must end every `Reply` inside the message with `Reply.cancel` (**SUP-7**).
- `on_stopped(notice)` turns the `StopNotice` of a watched actor into a message of this actor, or into `None` (section 3.7a).
- **ACT-1** `ActorSpec.new` sets `context` to `default`, `capacity` to 256 and `supervision` to `Supervision.stopping()`. Its `on_stopped` returns `None`.
- **ACT-2** An actor handles one message at a time, in mailbox order. An actor is pinned to one worker, so two handlers of one actor never run together.
- **ACT-3** A handler that returns `Err(ActorError)` is a declared error. `Supervision.decide` picks the `Directive` (section 3.7).
- **ACT-4** A handler that returns `Next.Stop` stops the actor with `StopReason.Requested`. The actor then follows **SUP-7**. A permanent child restarts instead (**SUP-10**).

### 3.4 Mailbox (`mailbox.blood`)

```blood
pub const DEFAULT_MAILBOX_CAPACITY: u64 = 256

pub enum RejectReason { Full, Stopped, Gone }

pub struct Rejected<M> { msg: M, reason: RejectReason }
```

| Item | Purpose | Conditions | Ownership |
|---|---|---|---|
| `DEFAULT_MAILBOX_CAPACITY` | The capacity of a mailbox when the spec does not change it. | Value 256. | Constant. |
| `RejectReason` | Why a value did not go in. `Full`: no space. `Stopped`: the actor has stopped. `Gone`: the asker no longer waits. | None. | Copy. |
| `Rejected<M>` | A value that was not delivered, with the reason. | The value is the same value that the caller gave. | Returns the ownership of `msg` to the caller. |

- **MBX-1** The default capacity is 256. `ActorSpec.capacity` sets another capacity for one actor. A mailbox holds at most `capacity` messages.
- **MBX-2** `System.spawn` refuses a spec with `capacity` 0: `InvalidConfig { fault: ZeroCapacity }`.
- **MBX-3** Messages of one sender to one actor are handled in send order.
- **MBX-4** `try_tell` on a full mailbox does not wait. It returns `Err(Rejected { msg, reason: Full })` with the same message. It emits `Event.Rejected`.
- **MBX-5** `tell` on a full mailbox waits for space, but not longer than `timeout_ms`. After the timeout it returns `Err(Rejected { msg, reason: Full })` with the same message. It returns `Err(Rejected { msg, reason: Stopped })` when the actor stops before it has space. Do not call `tell` in a handler, because the wait blocks the worker.
- **MBX-6** A message that a send accepted is handled exactly once, or passed to `dead_letter` exactly once. No message is lost silently.

### 3.5 Refs and replies (`refs.blood`)

```blood
pub struct Ref<M> { priv id: ActorId, priv order: Order }

pub linear struct Reply<R> { priv sink: std.sync.Sink<R> }

pub enum AskFailure<M> { NotSent { msg: M, reason: RejectReason }, Unanswered { error: AskError } }

pub fn Ref.id<M>(r: Ref<M>) -> ActorId

pub fn Ref.tell<M: ?Discard + std.Portable>(r: Ref<M>, move msg: M, timeout_ms: u64) -> Result<(), Rejected<M>>

pub fn Ref.try_tell<M: ?Discard + std.Portable>(r: Ref<M>, move msg: M) -> Result<(), Rejected<M>>

pub fn Ref.ask<M: ?Discard + std.Portable, R: std.Portable>(
    r: Ref<M>, make: (move Reply<R>) -> M, timeout_ms: u64,
) -> Result<R, AskFailure<M>> needs { std.tasks.Tasks }

pub fn Reply.send<R: std.Portable>(move r: Reply<R>, move value: R) -> Result<(), Rejected<R>>

pub fn Reply.cancel<R: std.Portable>(move r: Reply<R>) -> ()
```

| Item | Purpose | Preconditions and postconditions | Ownership |
|---|---|---|---|
| `Ref<M>` | A typed handle that sends messages to one actor. | Valid after the actor stops. A send then returns `Stopped`. | Copy. A copy is cheap and has the same target. |
| `Reply<R>` | The one answer of an ask. | Ends with `Reply.send` or `Reply.cancel`, exactly once. | Linear. |
| `AskFailure<M>` | Why an ask has no value. `NotSent`: the message did not go in. `Unanswered`: it went in and no answer came. | `NotSent` returns the message, with its `Reply` inside. The caller must end that `Reply` with `Reply.cancel`. | Moves the message back. |
| `Ref.id` | Gives the actor id. | None. | Borrows the ref. |
| `Ref.tell` | Sends a message and waits for space. | `timeout_ms` is the longest wait for space. With 0 it does not wait. `Ok(())`: the mailbox holds the message. `Err`: the message comes back. With `Tasks.Deterministic`, `tell` on a full mailbox in `body` ends with `Full` after the timeout, because no actor makes space. | Moves `msg`. |
| `Ref.try_tell` | Sends a message and never waits. | As `tell`, with `Full` when there is no space. | Moves `msg`. |
| `Ref.ask` | Sends a message that holds a `Reply` and waits for the answer. | `make` gets the `Reply` and returns the message. `timeout_ms` is the wait for the answer. The send never waits for space. Do not call `ask` in a handler, because the wait blocks the worker. With `Tasks.Deterministic`, `ask` in `body` ends with `Timeout`, because the messages are handled after `body`. | Moves the message and the reply. The answer `R` moves to the caller. |
| `Reply.send` | Gives the answer. | `Ok(())`: the asker has the value. `Err`: the asker has stopped waiting, and the value comes back with `Gone`. | Moves the reply and the value. |
| `Reply.cancel` | Ends the reply without a value. | The asker gets `Abandoned`. | Moves the reply. |

- **REF-1** A copy of a `Ref` has the same `ActorId` and the same target.
- **REF-2** Each spawned actor has its own `ActorId` in its system.
- **SYS-4** After `System.run` returns, every `Ref` of that system returns `Stopped`.
- **RPL-1** The compiler accepts a `Reply` only when every path ends with `Reply.send` or `Reply.cancel` exactly once, also on an error path.
- **RPL-2** `ask` returns the value that the actor gives to `Reply.send`.
- **RPL-3** `ask` fails with `Unanswered { error: Timeout }` after `timeout_ms`. A late `Reply.send` then returns `Err(Rejected { msg: value, reason: Gone })`.
- **RPL-4** `Reply.cancel`, and the cancel of the `dead_letter` function, make `ask` fail with `Unanswered { error: Abandoned }`.
- **RPL-5** `ask` on a full mailbox does not wait. It returns `NotSent { msg, reason: Full }`.

### 3.6 Systems (`system.blood`)

```blood
pub struct SystemConfig { contexts: Vec<ContextSpec> }

pub linear struct System {
    priv inboxes: Vec<std.sync.Sink<Order>>
    priv pools: Vec<Pool>
    priv roster: Roster
    priv actors: Vec<Order>
}

pub struct ShutdownReport { stopped: u64, dead_letters: u64 }

pub fn SystemConfig.standard(workers: u64, blocking_workers: u64) -> SystemConfig

pub fn System.run<R: ?Discard>(
    move config: SystemConfig, roster: (mut Roster) -> (), body: (mut System) -> R,
) -> (R, ShutdownReport) needs { std.tasks.Tasks, EventSink } fails { SystemError }

pub fn System.spawn<S: std.Portable + std.Storable, M: ?Discard + std.Portable + std.Storable>(
    mut sys: System, move spec: ActorSpec<S, M>,
) -> Ref<M> needs { EventSink } fails { SystemError }

pub fn System.spawn_with<S: std.Portable + std.Storable, M: ?Discard + std.Portable + std.Storable>(
    mut sys: System, move spec: ActorSpec<S, M>, move state: S,
) -> Ref<M> needs { EventSink } fails { SystemError }

pub fn System.run_ready(mut sys: System) -> Option<u64>
```

The roster (`roster.blood`, `seat.blood`) tells each worker which actors it can run:

```blood
pub struct Roster { priv roles: Vec<Role> }

pub struct Activation { priv order: Order, priv phase: Phase }

pub enum Outcome { Done, Stopped { dead_letters: u64 }, NoActor }

pub fn Roster.add(mut r: Roster, name: str, run: fn(Activation) -> Outcome) -> ()

pub fn Activation.run<S: std.Portable + std.Storable, M: ?Discard + std.Portable + std.Storable>(a: Activation, spec: ActorSpec<S, M>) -> Outcome
```

A program writes one `run` function for each kind of actor, and one roster function:

```text
fn counter() -> ActorSpec<u64, u64> { ActorSpec.new("counter", zero, add, drop_it) }
fn run_counter(a: Activation) -> Outcome { a.run(counter()) }
fn roster(mut r: Roster) -> () { r.add("counter", run_counter) }

System.run(SystemConfig.standard(4, 2), roster) { mut sys => ... System.spawn(mut sys, counter()) ... }
```

| Item | Purpose | Preconditions and postconditions | Ownership |
|---|---|---|---|
| `SystemConfig` | The contexts of a system. | See CTX-2. | Owns the contexts. |
| `System` | A running set of workers and actors. | Lives for one `System.run`. | Linear. `System.run` owns it and lends it to `body`. |
| `ShutdownReport` | The result of a shutdown. | `stopped`: actors that the shutdown stopped. `dead_letters`: messages of these actors that went to a `dead_letter` function. | Copy. |
| `SystemConfig.standard` | A valid configuration with the contexts `default` and `blocking`. | Pass at least 1 worker for each context. It cannot fail. | Returns a new value. |
| `System.run` | Starts the workers of all contexts, runs `body`, and then stops all actors and all workers. | Each worker calls `roster` once. Post: no worker runs. With `Tasks.Deterministic` the messages are handled after `body` returns. | Consumes the config. Moves the result of `body` to the caller. |
| `System.spawn` | Starts an actor. | Pre: the roster has a role `spec.name` with the same types, `spec.context` exists and `spec.capacity` is at least 1. Post: the actor has state from `init`. The returned `Ref` is valid. | Moves the spec. Borrows the system for the call. |
| `System.spawn_with` | Starts an actor with a state that the caller gives. | As `System.spawn`, but `init` does not run. `init` runs only when a restart needs a new state. | Moves the spec and the state. Borrows the system for the call. |
| `System.run_ready` | Handles the queued messages now, on the caller, until no message waits. | Gives `Some(n)`, with `n` the number of activations that ran, when `System.run` runs its tasks inline (`Tasks.Deterministic`). Gives `None` when real workers run the messages. It emits events that the next activation or the end of `System.run` publishes. | Borrows the system. |
| `Roster`, `Roster.add` | The roles that the workers can run. | A name is used once. The first role with a name wins. | Copies the name. |
| `Activation` | One step of one actor. Only the library makes it. | Pass it to `Activation.run` in the `run` function of the role. | Borrowed. |
| `Activation.run` | Does the step with the handler of `spec`. | `spec` has the same `handle` and `dead_letter` as the spec of `System.spawn`. | Borrows the spec. |
| `Outcome` | The result of a step. `NoActor`: the order names no actor of these types. | Return the value of `Activation.run`. | Copy. |

`M` needs `std.Storable` (owned data), because the runtime moves the message that `on_stopped` makes (ADR 0008).

- **SYS-1** `System.run` gives `body` a running system for a valid configuration, and returns the result of `body` with the `ShutdownReport`.
- **SYS-2** `System.spawn` runs `init` once on the caller, before it returns. When `init` returns `Err(e)`, `spawn` fails with `InitFailed { reason }`, creates no actor and emits no event.
- **SYS-3** When `body` returns, `System.run` closes every mailbox, stops every actor with `StopReason.Shutdown`, passes every pending message to its `dead_letter` function, waits for the workers and returns the counts.
- **SYS-5** `System.spawn_with` gives the actor the state of the caller and does not run `init`. It fails like `System.spawn` for the other faults.
- **SYS-6** With `Tasks.Deterministic`, `System.run_ready` handles every queued message, also the messages that handlers send, and returns `Some(count)`. A second call returns `Some(0)`. With real workers it returns `None`.

### 3.7 Supervision (`supervision.blood`)

```blood
pub enum Directive { Restart, Stop, Escalate }

pub enum ChildRestart { Permanent, Transient, Temporary }

pub struct RestartLimit { max: u64, window_ms: u64 }

pub struct Supervision { decide: fn(ActorError) -> Directive, limit: RestartLimit, child: ChildRestart }

pub fn Supervision.stopping() -> Supervision

pub fn Supervision.restarting(limit: RestartLimit) -> Supervision

pub fn Supervision.escalating() -> Supervision

pub fn Supervision.with_child(s: Supervision, child: ChildRestart) -> Supervision
```

| Item | Purpose | Conditions | Ownership |
|---|---|---|---|
| `Directive` | What happens to an actor after a declared error. | None. | Copy. |
| `ChildRestart` | When the runtime restarts the actor. `Permanent`: after a declared error that `decide` turns into `Restart`, and after `Next.Stop`. `Transient`: after such a declared error only. `Temporary`: never. | A restart always follows the limit (**SUP-5**). | Copy. |
| `RestartLimit` | At most `max` restarts in `window_ms` milliseconds. | Used only with `Restart`. | Copy. |
| `Supervision` | The rule of one actor: `decide` picks the directive for an error. | `decide` is pure. | Owns its limit. |
| `Supervision.stopping` | Always `Stop`. | The limit is not used. | New value. |
| `Supervision.restarting` | Always `Restart`, within the limit. | See SUP-5. | New value. |
| `Supervision.escalating` | Always `Escalate`. | The limit is not used. | New value. |
| `Supervision.with_child` | The same rule with another `ChildRestart`. | The three constructors make `Transient`. | New value. |

Rules for supervision:

- Supervision handles declared errors only: an `Err(ActorError)` of `handle`. A trap ends the process (anomalyco/blood #3113). No code catches a trap, and no directive applies to it. A watcher gets no notice of a trap, because the process ends.
- **SUP-1** `Supervision.stopping().decide` returns `Stop` for every error.
- **SUP-2** `Supervision.restarting(limit).decide` returns `Restart` for every error, and the supervision keeps `limit`.
- **SUP-3** `Supervision.escalating().decide` returns `Escalate` for every error.
- **SUP-4** Restart: the runtime runs `init` again and the actor continues with the new state. The mailbox keeps its pending messages. The message that failed was moved into the handler, and the runtime does not see it again. The runtime emits `Failed` and then `Restarted { count }`. When `init` fails at a restart, the actor stops with `StopReason.InitFailed`.
- **SUP-5** When an actor has more than `limit.max` restarts in `limit.window_ms`, the directive becomes `Escalate` and the actor follows **SUP-6**.
- **SUP-6** Escalate: the actor stops like in **SUP-7** with `StopReason.Directive`, and the runtime emits `Escalated { actor, error }`. An observer of the event sink handles the escalation. There is no parent actor in v0.1.
- **SUP-8** `Supervision.stopping`, `restarting` and `escalating` make a `Transient` child. `with_child` changes only `child`.
- **SUP-9** A `Temporary` child is never restarted: a `Restart` directive of a declared error becomes `Stop`, and the actor stops with `StopReason.Directive`.
- **SUP-10** A `Permanent` child restarts after `Next.Stop`, inside the limit (**SUP-5**). A `Transient` or `Temporary` child stops with `StopReason.Requested`.
- The restart times and the limit use the monotonic clock of the worker (`std.perf.now_ns`). The time of a restart falls out of the window when it is `window_ms` old.
- The runtime emits the events that **SUP-4**, **SUP-6** and **SUP-7** name (section 3.9).
- **SUP-7** Stop: the runtime closes the mailbox, passes each pending message to `dead_letter` in mailbox order exactly once, and emits `DeadLetter` for each. The `dead_letter` function ends each `Reply` in its message with `Reply.cancel`, so each asker gets `Abandoned`. Then the runtime emits `Stopped { reason }`. Later sends return `Stopped`.

### 3.7a Lifecycle and watch (`lifecycle.blood`)

```blood
pub struct StopNotice { actor: ActorId, reason: StopReason }

pub enum WatchError { TargetStopped, WatcherStopped }

pub fn Ref.stop<M: ?Discard + std.Portable>(r: Ref<M>) -> ()

pub fn Ref.watch<N: ?Discard + std.Portable, M: ?Discard + std.Portable>(target: Ref<N>, watcher: Ref<M>) -> Result<(), WatchError>
```

| Item | Purpose | Conditions | Ownership |
|---|---|---|---|
| `StopNotice` | What a watcher learns: which actor stopped and why. | `reason` is the `StopReason` of the stop. | Copy. |
| `WatchError` | Why a watch was not set. `TargetStopped`: the target has stopped. `WatcherStopped`: the watcher has stopped. | The check of the watcher comes first. | Copy. |
| `Ref.stop` | Asks the actor to stop. | It returns at once, and it does nothing for an actor that has stopped. | Borrows the ref. |
| `Ref.watch` | Makes `watcher` get a notice when `target` stops. | The watcher needs `on_stopped` in its spec. Each call adds one watch. | Borrows both refs. |

- **LIF-1** `Ref.stop` is like a message from the caller: the actor handles the messages that were in its mailbox before the call, and then stops with `StopReason.Requested` and follows **SUP-7**. A message that arrives later goes to `dead_letter`. Each later `Ref.stop` does nothing.
- **LIF-2** When a watched actor stops, the runtime gives each watcher one notice `StopNotice { actor: target id, reason }` after the actor has closed its mailbox and has passed its pending messages to `dead_letter`. The watcher gets the message that its `on_stopped` makes, in its own mailbox. The notice of a watch that the watcher set twice comes twice.
- **LIF-3** `Ref.watch` returns `Err(WatcherStopped)` when the watcher has stopped, and then `Err(TargetStopped)` when the target has stopped. The watch is not set.
- **LIF-4** The runtime puts the notice message into the mailbox of the watcher like `Ref.try_tell`. When it does not fit, or when the watcher has stopped, the runtime passes it to the `dead_letter` of the watcher. `Activation.run` of the notice then returns `Stopped { dead_letters: 1 }`, and otherwise `Done`. When `on_stopped` gives `None`, the notice is not sent.
- **LIF-5** A restart sends no notice, because the actor continues. `System.run` sends no notice when it stops the actors at the end.
- **LIF-6** `Ref.stop` stops a `Permanent` child too. The restart types do not apply to it.

### 3.8 Zero-copy sharing (`sharing.blood`)

```blood
pub enum SharingError { CountOverflow }

pub enum ChunkError { InvalidParts, AllIssued, ForeignPart, Outstanding }

pub linear struct Shared<T> { priv inner: std.sync.Shared<T> }

pub linear struct Chunked<T> {
    priv id: u64,
    priv taken_parts: u64,
    priv taken_items: u64,
    priv waiting: Vec<Vec<T>>,
    priv issued: Vec<Place>,
    priv joined: Vec<Chunk<T>>,
}

pub struct Chunk<T> { priv owner: u64, index: u64, offset: u64, items: Vec<T> }

pub struct Refused<V> { value: V, error: ChunkError }

pub fn Shared.new<T: std.Portable + std.Shareable>(move value: T) -> Shared<T>

pub fn Shared.share<T: std.Portable + std.Shareable>(s: Shared<T>) -> Result<Shared<T>, SharingError>

pub fn Shared.with<T: std.Portable + std.Shareable, R>(s: Shared<T>, f: T -> R) -> R

pub fn Shared.release<T: std.Portable + std.Shareable>(move s: Shared<T>) -> ()

pub fn Chunked.split<T>(move buf: Vec<T>, parts: u64) -> Result<Chunked<T>, Refused<Vec<T>>>

pub fn Chunked.take<T>(mut c: Chunked<T>) -> Result<Chunk<T>, ChunkError>

pub fn Chunked.join<T>(mut c: Chunked<T>, move part: Chunk<T>) -> Result<(), Refused<Chunk<T>>>

pub fn Chunked.finish<T>(move c: Chunked<T>) -> Result<Vec<T>, Refused<Chunked<T>>>

pub fn Chunked.release<T>(move c: Chunked<T>) -> ()
```

| Item | Purpose | Preconditions and postconditions | Ownership |
|---|---|---|---|
| `SharingError` | `CountOverflow`: the reference count cannot grow. | None. | Copy. |
| `ChunkError` | Why a chunk operation is refused. | `InvalidParts`, `AllIssued`, `ForeignPart`, `Outstanding`. | Copy. |
| `Shared<T>` | Read-only data for many readers. An atomic reference count lives in the handle. | Each handle ends with `Shared.release`. The value is freed with the last handle. | Linear. The value moves in and is never copied. |
| `Chunked<T>` | A buffer that is split into disjoint owned parts. | Ends with `Chunked.finish` or `Chunked.release`. | Linear. Owns the parts that are not issued. |
| `Chunk<T>` | One owned part. It moves to a worker actor as a message. | `offset` is the position of `items[0]` in the buffer. `items` can change, but its length cannot. | Owned by one actor at a time. |
| `Refused<V>` | A refused operation gives the value back, with the error. | None. | Moves `value` back. |
| `Shared.new` | Puts a value under a reference count. | Post: one handle. | Moves `value`. |
| `Shared.share` | Makes one more handle of the same value. | Post: the count is one higher. | Borrows the handle. The new handle is owned. |
| `Shared.with` | Lets `f` read the value. | `f` gets a read borrow. The value cannot change. | Borrows. |
| `Shared.release` | Gives up one handle. | Post: the last release frees the value. | Consumes the handle. |
| `Chunked.split` | Splits a buffer into `parts` parts. | Pre: `1 <= parts <= buf.len()`. Part 0 keeps the allocation of the buffer. Each element of the other parts moves to a new allocation and is never cloned. | Moves the buffer. A refusal returns it. |
| `Chunked.take` | Gives the next part that is not issued. | Order: part 0, 1, 2, and so on. | Moves the part out. |
| `Chunked.join` | Puts a part back. | The part is from this `Chunked` and has its length. | Moves the part in. A refusal returns it. |
| `Chunked.finish` | Gives back the joined buffer. | Pre: every issued part is joined. A part that was not issued is still in the buffer. | Consumes the value. A refusal returns it. |
| `Chunked.release` | Gives up the buffer, for example when an actor lost a part. | None. | Consumes the value and frees the parts that it holds. |

- **SHR-1** `Shared.with` gives `f` a read borrow of the value. The value is not copied.
- **SHR-2** `Shared.share` returns another handle of the same value and adds 1 to the count. It fails with `CountOverflow` when the count cannot grow.
- **SHR-3** `Shared.release` consumes a handle. The compiler refuses a handle that no code releases.
- **CHK-1** `Chunked.split` makes parts that do not overlap and that together cover every element once, in buffer order. The part sizes differ by at most 1. The first `len % parts` parts have the larger size.
- **CHK-2** `Chunked.take` gives the parts in order. After the last part it fails with `AllIssued`.
- **CHK-3** `Chunked.join` puts the part back at its offset. A part from another `Chunked`, a part that is joined already or a part with another length returns `Refused { value: part, error: ForeignPart }`.
- **CHK-4** `Chunked.finish` returns the buffer in the original order when every issued part is joined. Otherwise it returns `Refused { value: chunked, error: Outstanding }`.
- **CHK-5** `Chunked.split` with `parts` 0, or more parts than elements, returns `Refused { value: buf, error: InvalidParts }`. An empty buffer thus has no valid number of parts.
- **CHK-6** `Chunked.release` consumes a `Chunked` in every state, also when a part is lost.
- Choose by the use. Move a message when one actor needs it. Use `Shared<T>` when many actors read it. Use `Chunked<T>` when actors change parts of it. For elements that own memory, `Chunked<T>` is much faster than copying. For plain numbers, a copy of the parts takes less time than `Chunked<T>` and more memory (ADR 0007).

### 3.9 Event data hook (`events.blood`)

```blood
pub enum StopReason { Requested, Directive, RestartLimit, InitFailed, Shutdown }

pub enum Event {
    Spawned { actor: ActorId, name: str, context: str }
    Enqueued { actor: ActorId, depth: u64 }
    Rejected { actor: ActorId, reason: RejectReason }
    Handled { actor: ActorId }
    Failed { actor: ActorId, error: ActorError, directive: Directive }
    Restarted { actor: ActorId, count: u64 }
    Escalated { actor: ActorId, error: ActorError }
    DeadLetter { actor: ActorId }
    Stopped { actor: ActorId, reason: StopReason }
}

pub struct EventRecord { seq: u64, event: Event }

pub shareable service EventSink default EventSink.Discard {
    fn record(record: EventRecord);
}

pub layer EventSink.Discard: EventSink
```

| Item | Purpose | Conditions | Ownership |
|---|---|---|---|
| `StopReason` | Why an actor stopped. `RestartLimit` is not used in v0.1: a `Restart` that the limit ended stops the actor with `Directive` (**SUP-5**). | None. | Copy. |
| `Event` | One fact about the life of an actor or the flow of messages. It has ids, names, counts and reasons. It has no message content. | `Enqueued.depth` is the mailbox length after the enqueue. | Owns its text. |
| `EventRecord` | An event with its sequence number. | `seq` starts at 1. | Owns the event. |
| `EventSink` | The hook for event data. A layer turns records into a visualization, a log or an audit trail. | `record` does not fail and does not block. It runs on a worker, and only shareable services can be used in it. | `record` borrows the record. |
| `EventSink.Discard` | The default layer. It drops every record. | None. | None. |

- **EVT-1** The records of a system have `seq` 1, 2, 3 and so on, in the order of the events.
- **EVT-2** The events of one actor start with `Spawned` and end with `Stopped`. The events between them are in the order in which they happened. `Spawned` is emitted by `spawn` after `init`.
- **EVT-3** The default layer `EventSink.Discard` drops every record. This is the only place where data leaves the system silently, and it holds events, not messages.
- `Spawned` is emitted when the actor is in place. `Enqueued` is emitted before the message can be handled, so `Enqueued` comes before `Handled` or `DeadLetter` of the same message. `Rejected` is emitted for each send that a live mailbox refuses, with `Full` or `Stopped`. A send to an actor that has stopped has no mailbox and emits nothing.
- `Handled` follows a handler that returns `Ok`. `Failed` follows a handler that returns `Err`, with the `Directive` that supervision picked. `Restarted.count` is the number of restarts in the restart window, including this one. `Escalated` comes between `Failed` and `Stopped`. An escalation that the limit of a `Permanent` child caused after `Next.Stop` has the error reason `restart limit`.
- Senders and workers queue events in one channel. `EventSink.record` runs on a worker after each activation and at the end of `System.run`, one record at a time. A mutex gives the numbers of `seq`. A layer can rely on the order of `seq`, but not on when a record arrives.
- Events are off by default: `EventSink.Discard` drops the records. Without a sink the runtime still queues an event, which costs one channel send and no copy of a message. A `Spawned` event copies the name and the context. A `Failed` event copies the error text.
- The event hook is the input of the later visualization app, and of the observability and audit features of v0.3 and v0.4. Event data never holds a message, so the hook costs no copy of a message.

### 3.10 Codec interface (`codec.blood`)

```blood
pub enum CodecError { Malformed { at: u64 } }

pub trait Codec<M> {
    fn encode(c: Self, msg: M) -> Result<std.bytes.Bytes, CodecError>
    fn decode(c: Self, bytes: [u8]) -> Result<M, CodecError>
}

pub struct JsonCodec { pretty: bool }

impl<M: std.Json> Codec<M> for JsonCodec
```

| Item | Purpose | Preconditions and postconditions | Ownership |
|---|---|---|---|
| `CodecError` | `Malformed { at }`: the input is not valid, at byte `at`. | None. | Copy. |
| `Codec<M>` | Turns a message into bytes and back. A second codec, for example protobuf, is another type with an `impl`, and the trait does not change. | `decode(encode(m))` equals `m`. | `encode` borrows the message. `decode` borrows the bytes and returns an owned message. |
| `JsonCodec` | The JSON codec, for every `M` with `std.Json`. `pretty` chooses indented output. | As `Codec<M>`. | As `Codec<M>`. |

- **COD-1** `JsonCodec` decodes what it encodes. The new value is equal to the old value.
- **COD-2** `decode` of invalid bytes returns `Malformed { at }`. It never traps.
- **COD-3** `encode` borrows the message, so the caller still owns it after the call. `decode` returns an owned value and keeps no borrow of the bytes.

A protobuf codec is later work. It lives in its own package. `bproto` generates the message types from `.proto` files. A type `ProtoCodec` then has `impl<M: proto.Message> Codec<M> for ProtoCodec`, and `encode` and `decode` call `pkg/proto`. Its decode error maps to `Malformed { at }` with the byte offset. The trait and `CodecError` do not change. The core depends on neither `pkg/proto` nor `bproto`.

### 3.11 Version (`version.blood`)

```blood
pub fn version() -> str
```

Gives the release of the package, `0.1.0`. The CI job `consumers` calls it from an external project. It does not fail.

## 4. Package `packages/actors4blood-testkit`

Testkit. Namespace `actors4blood_testkit`. It depends on the core package. It has probes, a deterministic run and an event log. Tests provide `std.tasks.Tasks.Deterministic` and `EventSink.Discard` or `EventLog.Memory`.

```blood
pub enum TestkitError { Timeout, Unexpected, SpawnFailed, NotDeterministic }

pub linear struct Probe<M: std.Portable + std.Storable> {
    priv target: actors4blood.Ref<M>, priv tap: u64, priv inbox: std.sync.Channel<M>, priv held: Option<M>,
}

pub struct IdleReport { handled: u64 }

pub fn Probe.enlist<M: std.Portable + std.Storable>(mut r: actors4blood.Roster) -> ()

pub fn Probe.spawn<M: std.Portable + std.Storable>(mut sys: actors4blood.System) -> Result<Probe<M>, TestkitError>
    needs { actors4blood.EventSink }

pub fn Probe.target<M: std.Portable + std.Storable>(p: Probe<M>) -> actors4blood.Ref<M>

pub fn Probe.expect<M: std.Portable + std.Storable>(mut p: Probe<M>, timeout_ms: u64) -> Result<M, TestkitError> needs { std.tasks.Tasks }

pub fn Probe.expect_silence<M: std.Portable + std.Storable>(mut p: Probe<M>, within_ms: u64) -> Result<(), TestkitError> needs { std.tasks.Tasks }

pub fn Probe.close<M: std.Portable + std.Storable>(move p: Probe<M>) -> Result<Vec<M>, TestkitError>

pub fn run_until_idle(mut sys: actors4blood.System) -> Result<IdleReport, TestkitError> needs { std.tasks.Tasks }

pub service EventLog {
    fn take() -> Result<Vec<actors4blood.EventRecord>, TestkitError>;
}

pub layer EventLog.Memory: actors4blood.EventSink, EventLog

pub fn version() -> str
```

| Item | Purpose | Preconditions and postconditions | Ownership |
|---|---|---|---|
| `TestkitError` | `Timeout`: no message in time. `Unexpected`: a message arrived when none should. `SpawnFailed`: the system refused the probe (no `Probe.enlist` in the roster, or no free slot). `NotDeterministic`: `run_until_idle` needs `Tasks.Deterministic`. | None. | Copy. |
| `Probe<M>` | An actor that keeps the messages that it gets, for a test to read. | Ends with `Probe.close`. | Linear. |
| `IdleReport` | The result of `run_until_idle`. `handled` is the number of messages handled. | None. | Copy. |
| `Probe.enlist` | Adds the role `probe` for the message type `M` to a roster. | Call it in the roster function of each system that spawns a probe. A roster holds one probe type. `M` is not linear. | Borrows the roster. |
| `Probe.spawn` | Starts a probe actor on a system. | Pre: the roster has `Probe.enlist<M>`. Post: `target` is a valid ref. | Borrows the system. |
| `Probe.target` | The ref that senders use. | None. | Returns a copy of the ref. |
| `Probe.expect` | Waits for the next message. | Gives the messages in arrival order. | Moves the message to the caller. |
| `Probe.expect_silence` | Checks that no message arrives in the time. | `Unexpected` when a message arrives. | Keeps the message in the probe. The next `expect` returns it. |
| `Probe.close` | Ends the probe. | Returns the messages that the probe actor handled and the test did not read. A message that the actor did not handle yet goes to the dead letters of `System.run`: call `run_until_idle` first. The actor stops when it gets the next message. | Consumes the probe. |
| `run_until_idle` | Runs the system until every mailbox is empty and no handler runs. | Deterministic with `Tasks.Deterministic`. With real workers it fails with `NotDeterministic`. Uses `System.run_ready`. | Borrows the system. |
| `EventLog` | Reads the events that `EventLog.Memory` recorded. | None. | Moves the records to the caller. |
| `EventLog.Memory` | A fake `EventSink` that keeps the records in memory. | For tests only. | Owns the records. |
| `version` | The release of the package, `0.1.0`. | None. | None. |

- **TKT-1** `Probe.spawn` starts a probe actor on the system. `Probe.target` returns the ref of that actor.
- **TKT-2** `Probe.expect` returns the messages in arrival order.
- **TKT-3** `Probe.expect` fails with `Timeout` when no message arrives in `timeout_ms`.
- **TKT-4** `Probe.close` returns every message that the test did not read. No message is lost.
- **TKT-5** `run_until_idle` returns when no mailbox holds a message and no handler runs. With `Tasks.Deterministic` the same input gives the same `IdleReport`.
- **TKT-6** `EventLog.Memory` records the events in `seq` order. `EventLog.take` returns them and empties the log.
- **TKT-7** `Probe.expect_silence` returns `Ok` when no message arrives in `within_ms`. It fails with `Unexpected` when one arrives. The next `Probe.expect` returns that message first.

## 5. Package `bench`

Not published. Namespace `bench`. The public API is the set of benchmark functions. A benchmark is `pub fn bench_<name>(mut b: std.perf.Bencher) -> u64`. It runs the loop `while b.step()` and returns a value that passed through `black_box`. `scripts/bench.sh` runs all of them, prints the results and compares them with `bench/baseline.json`. `scripts/bench.sh --update` writes a new baseline.

```blood
pub fn bench_harness_smoke(mut b: std.perf.Bencher) -> u64

pub fn bench_copy_1k(mut b: std.perf.Bencher) -> u64

pub fn bench_move_1k(mut b: std.perf.Bencher) -> u64

pub fn bench_shared_1k(mut b: std.perf.Bencher) -> u64

pub fn bench_chunked_1k(mut b: std.perf.Bencher) -> u64

pub fn bench_copy_parts_1k(mut b: std.perf.Bencher) -> u64

pub fn bench_copy_64k(mut b: std.perf.Bencher) -> u64

pub fn bench_move_64k(mut b: std.perf.Bencher) -> u64

pub fn bench_shared_64k(mut b: std.perf.Bencher) -> u64

pub fn bench_chunked_64k(mut b: std.perf.Bencher) -> u64

pub fn bench_copy_parts_64k(mut b: std.perf.Bencher) -> u64

pub fn bench_copy_1m(mut b: std.perf.Bencher) -> u64

pub fn bench_move_1m(mut b: std.perf.Bencher) -> u64

pub fn bench_shared_1m(mut b: std.perf.Bencher) -> u64

pub fn bench_chunked_1m(mut b: std.perf.Bencher) -> u64

pub fn bench_copy_parts_1m(mut b: std.perf.Bencher) -> u64

pub fn bench_chunked_rows(mut b: std.perf.Bencher) -> u64

pub fn bench_copy_parts_rows(mut b: std.perf.Bencher) -> u64

pub fn main() fails { std.sys.IoError }
```

- **BCH-1** A public benchmark takes a `Bencher` and returns a `u64` that the optimizer keeps. It uses no network and no real clock outside `Bencher`.
- The sharing benchmarks (Q22) send a buffer of 1 KiB, 64 KiB or 1 MiB through a channel with one place: as a copy, by move, as a `Shared<T>` handle, and in 4 parts with `Chunked<T>` or with copied parts. The `rows` benchmarks send 1024 elements that own 1 KiB each.
- The job `bench` fails when the allocations or the heap bytes of a benchmark are more than 20% above the baseline, or when a benchmark of `faster_than` is not faster than its copying benchmark in the same run. The baseline time is information only (ADR 0007).
- **BCH-2** `main` is the program `bench.main`. It provides the real handlers (`std.tasks.PoolTasks`) and runs three scenarios for actors4blood, for pulse and for plain channels: `tell` (one sender, one actor, a bounded mailbox), `ask` (one asker, one actor, answers one after the other) and `many` (1,000 actors on 4 workers). Each run checks that every message arrived. It prints one JSON report, with `"ok": false` when a run lost a message. It uses no network.
- **BCH-3** `main` also runs the inline scenarios on `std.tasks.Tasks.Deterministic`, on one thread: `tell_inline` and `many_inline` for actors4blood, and `tell_inline` for plain channels. The report holds `yardstick_ns`, the time of a fixed loop of the same run. A result is the fastest of its repeats, in nanoseconds for one message.
- **BCH-4** The job `bench` fails when an inline time of actors4blood is more than 20% above the baseline, after the baseline is scaled by the `yardstick_ns` of the same run. The threaded times and the times of pulse and plain channels are in the baseline and in the log. They are information only, because the wake-up of a thread changes them by more than 20% on one machine (ADR 0011).
- pulse is a Git dependency of `bench`, pinned to a commit. It builds on Blood 0.0.30 as a dependency. Its own tests do not build on 0.0.30, and the workspace does not run them.
- The public item `main` is the only public item of the comparison. The scenario functions are `priv`.

## 6. Later packages (v0.2 to v0.4)

Each package depends on `actors4blood` and uses only its public items. The core package does not depend on them. A change of the core API that one of them needs goes through an ADR.

| Package | Version | Purpose | Boundary with the core |
|---|---|---|---|
| `actors4blood-streams` | v0.2 | Source, Flow and Sink with bounded buffers and cancellation. | Uses actors, `Ref.try_tell` for back-pressure and the move rule. The core has no stream type. |
| `actors4blood-net` | v0.2 | TCP and UDP adapters. | Turns bytes into messages with `Codec<M>`. Runs blocking I/O on the blocking context. The core has no socket. |
| `actors4blood-agents` | v0.2 | Agents that run and talk to each other. | Built from actors, ask and events. The core has no agent concept. |
| `actors4blood-persistence` | v0.3 | Event sourcing with a hash-chained journal, optional HMAC, restore after a failure and an audit log. | Uses `EventSink` and `Codec<M>`. Defines a backend plugin interface. |
| `actors4blood-persistence-sqlite` | v0.3 | A SQLite backend for the journal. | Implements the backend interface of `actors4blood-persistence`. |
| `actors4blood-telemetry` | v0.4 | Telemetry events, OpenTelemetry and OTLP export. | Is an `EventSink` layer. The core has no telemetry code. |

A protobuf codec (`pkg/proto`, `bproto`) is a later `impl Codec<M>` in its own package.

## 7. Contract tests and CI

- Each package has a file `src/*_contract_tests.blood`: `core_contract_tests.blood`, `testkit_contract_tests.blood` and `bench_contract_tests.blood`. Each test is named `contract <ID>: <rule>`.
- The tests run now in the CI job `test` with `blood test`, and in `bash scripts/precommit.sh`. No step skips them.
- A test whose name ends with `[pending]` checks that the stub still returns `NotImplemented`. When a rule has no stub, the test checks that the behavior is still missing. It passes today, and it fails when the implementation is there. The implementation issue of the module then replaces the body with the real check of the rule and removes `[pending]` from the name.
- A pending test of the testkit calls the testkit API of its rule. The test makes the call in the `body` of `System.run`.
- A test without `[pending]` checks the real behavior now.
- `scripts/check_contracts.py` runs in the CI job `lint` (through `scripts/check_repo.py`). It fails when a rule of this document has no test, when a test names no rule, when a `pub` item and this document differ, or when the public signatures changed without a new ADR.

| Module | Issue that enables its tests |
|---|---|
| `context`, `system` | #3 |
| `refs`, `actor` (Reply, ask) | #4 |
| `mailbox` | #4 (MBX-3 to MBX-6, with `tell` and `try_tell`), #5 |
| `supervision` | #6 |
| `sharing` | #7 |
| `events` | #8 |
| `codec` | #9 |
| testkit | #10 |
| `bench` | #11 |

## 8. Changes after this issue

A change to a public signature, or to a public struct or enum, needs an ADR in `docs/adr/` with the next number. The ADR has a line `Signature set: <sha256>`. Run `python3 scripts/check_contracts.py --print` to get the value. Then change this document and the source together. `scripts/check_contracts.py` fails when the newest ADR does not have the hash of the current signatures.
