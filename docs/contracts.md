# Package contracts

Status: v0.1 contracts (issue #17), v0.2 contracts (issue #35), derive contracts (issue #57) and v0.3 contracts (issue #42). The Blood stubs in `packages/*/src` compile against these signatures. Each implementation issue makes the contract tests of its module pass.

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

pub fn Ref.id<M: ?Discard>(r: Ref<M>) -> ActorId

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

### 3.12 Derive support in `packages/actors4blood`

Issue #57 defines two derives before their code. `Actor` and `Persistent` are marker traits of the core, so a user writes `@derive(actors4blood.Actor)` and `@derive(actors4blood.Persistent)`. The core does not depend on a persistence package: both derives generate code from the core types and `std` only. The design is in section 12. The items below are the runtime side of the derives. The deriver of `Actor` is real since issue #58, and it makes JSON encode and decode since issue #59. The other deriver functions come with the slices #60 to #62.

```blood
pub trait Actor

pub trait Persistent

pub enum MessageError { Malformed { at: u64 }, UnknownTag { tag: str }, HoldsReply { tag: str } }

pub struct MessageWire { pub tag: str }

pub fn MessageWire.open(text: str) -> MessageWire fails { MessageError }

pub fn MessageWire.field<T: std.Json>(w: MessageWire, name: str) -> T fails { MessageError }

pub fn MessageWire.entry<T: std.Json>(name: str, value: T) -> str

pub fn MessageWire.encode(tag: str, entries: Vec<str>) -> str

pub fn MessageWire.unknown(w: MessageWire) -> MessageError

pub fn MessageWire.unit(w: MessageWire) -> () fails { MessageError }

pub struct MigrationError { reason: str }

pub enum RecordError {
    Malformed { at: u64 }
    UnknownVersion { found: u64, latest: u64 }
    Migration { from: u64, error: MigrationError }
}

pub enum OperationKind { Tell, Ask, Command }

pub struct OperationInfo { name: str, variant: str, kind: OperationKind }

pub struct ActorDescription { actor: str, operations: Vec<OperationInfo>, events: Vec<str>, schema: u64 }

pub enum RecordKind { Snapshot, Event }

pub enum DeriveKind { Actor, Persistent }

pub enum DeriveStage { Stub, Done }

pub enum Refusal {
    BadName { op: str }
    Reserved { op: str }
    Missing { op: str }
    SameVariant { first: str, second: str, variant: str }
    NoOps
    Signature { op: str, fault: Fault }
}

pub enum Fault { NoState, StateType, BadState, MutField, NotUnit, ReplyPlace }

pub fn Derive.variant(op: str) -> Result<str, Refusal>

pub fn Derive.variants(kind: DeriveKind, ops: Vec<str>) -> Result<Vec<str>, Refusal>

pub fn Derive.reason(refusal: Refusal) -> str

pub fn Derive.stage(kind: DeriveKind) -> DeriveStage
```

| Item | Purpose | Preconditions and postconditions | Ownership |
|---|---|---|---|
| `Actor`, `Persistent` | The names of the two derives. A service has at most one of them. | No operation. The deriver of each is added by its slice. | None. |
| `MessageError` | Why JSON of a message fails. `Malformed { at }`: invalid text. `UnknownTag`: no variant has the tag. `HoldsReply`: the variant holds a `Reply` (DRV-13). | None. | Owns its fields. |
| `MessageWire` | Helper of the generated `Msg.encode` and `Msg.decode` (ADR 0023). A program does not call it. `open` reads the externally tagged text: a JSON string, or an object with one key. `field` reads one field of the payload as `T`. `entry` writes one `"name":value` pair. `encode` joins the pairs under the tag. `unknown` is the `UnknownTag` error of a tag. `unit` checks that a variant without fields has no payload, or an empty object. | `open`, `field` and `unit` give `Malformed { at }` for invalid text, a missing field or a field of the wrong type. They never trap. | `open` moves the parsed value into the wire. The others borrow. |
| `MigrationError` | Why a user migration fails. | `reason` is text for people. | Owns its fields. |
| `RecordError` | Why a snapshot or an event record is refused (DRV-18). `UnknownVersion`: the record is newer than `latest`. `Migration`: the migration from version `from` failed. | None. | Owns its fields. |
| `RecordKind` | Tells `Account.migrate` what it migrates. | None. | Copy. |
| `OperationKind`, `OperationInfo`, `ActorDescription` | The description of an actor (DRV-19). `schema` is 0 for an `Actor`. | Names and counts only. | Owns its fields. |
| `DeriveKind`, `Refusal`, `Fault` | The two derives, the reasons for a refusal and the faults of a signature (DRV-6). | A `Refusal` names the operation. | Copy, and owns its fields. |
| `Derive.reason` | The compile error text of a `Refusal`. | The text names the operation and the reason. | Borrows the refusal. |
| `Derive.variant` | Turns an operation name into a variant name (DRV-2). | `Err(BadName)` for a name that is not lower snake case. | Borrows the name. |
| `Derive.variants` | Checks the operations of one service and gives the variant names (DRV-3). | The deriver calls it first, and turns each `Err` into a compile error. | Borrows the names. |
| `DeriveStage`, `Derive.stage` | `Stub` until the slices of a derive land. | `Done` for `Actor`, `Stub` for `Persistent`. | Copy. |

- **DRV-1** `Actor` and `Persistent` are traits of the core. The core has no dependency on a persistence package.
- **DRV-2** `Derive.variant` joins the segments of the name at `_` and writes the first letter of each segment in upper case: `add_many` gives `AddMany`. A name is lower snake case: letters and digits, a letter first, no empty segment. Any other name gives `Err(BadName)`.
- **DRV-3** `Derive.variants` returns the variant names in operation order. It returns `Err(SameVariant)` for two operations with the same variant (`a1b` and `a_1b` give `A1b`). It returns `Err(Reserved)` for an operation with a generated name (section 12). For `Persistent`, the operation `apply` is required (`Err(Missing)`), and it gives no variant.
- **DRV-4** An `ActorDescription` holds names, counts and kinds. It has no field for message content.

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

Each package depends on `actors4blood` and uses only its public items. The core package does not depend on them. A change of the core API that one of them needs goes through an ADR. The contracts of the v0.2 packages are in sections 9 to 11. The contracts of the v0.3 packages are in sections 13 and 14. The package of v0.4 gets its contracts before its code (PRD decision of 2027-01-01).

| Package | Version | Purpose | Boundary with the core |
|---|---|---|---|
| `actors4blood-streams` | v0.2 | Source, Stage and Sink with bounded buffers and cancellation (section 9). | Uses actors, `Ref.try_tell` for back-pressure and the move rule. The core has no stream type. |
| `actors4blood-net` | v0.2 | TCP and UDP adapters (section 10). | Turns bytes into messages with `Codec<M>`. Runs blocking I/O in pump tasks. The core has no socket. |
| `actors4blood-agents` | v0.2 | Agents that run and talk to each other (section 11). | Built from actors, ask and events. The core has no agent concept. |
| `actors4blood-persistence` | v0.3 | Event sourcing with a hash-chained journal, optional HMAC, restore after a failure and an audit log. | Uses `EventSink` and `Codec<M>`. Defines a backend plugin interface. |
| `actors4blood-persistence-sqlite` | v0.3 | A SQLite backend for the journal. | Implements the backend interface of `actors4blood-persistence`. |
| `actors4blood-telemetry` | v0.4 | Telemetry events, OpenTelemetry and OTLP export. | Is an `EventSink` layer. The core has no telemetry code. |

A protobuf codec (`pkg/proto`, `bproto`) is a later `impl Codec<M>` in its own package.

## 7. Contract tests and CI

- Each package has a file `src/*_contract_tests.blood`: `core_contract_tests.blood`, `testkit_contract_tests.blood`, `streams_contract_tests.blood`, `net_contract_tests.blood`, `agents_contract_tests.blood`, `derive_contract_tests.blood` (the derive reference), `persistence_contract_tests.blood`, `sqlite_contract_tests.blood` and `bench_contract_tests.blood`. Each test is named `contract <ID>: <rule>`.
- The tests run now in the CI job `test` with `blood test`, and in `bash scripts/precommit.sh`. No step skips them.
- A test whose name ends with `[pending]` checks that the stub still returns `NotImplemented`. When a rule has no stub, the test checks that the behavior is still missing. It passes today, and it fails when the implementation is there. The implementation issue of the module then replaces the body with the real check of the rule and removes `[pending]` from the name.
- A pending test of the testkit calls the testkit API of its rule. The test makes the call in the `body` of `System.run`.
- A pending test of a v0.2 or v0.3 package calls the stub of its rule. A unit test of `actors4blood-net` uses a fake handler. A loopback test of TCP or UDP binds 127.0.0.1 with port 0 (ADR 0016, ADR 0017).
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
| streams | #36 (STR-4 to STR-7), #37, #38 |
| net, agents | the v0.2 implementation issues of the epics #13 and #14 |
| persistence, audit, sqlite | #43 (chain, records and line format: JRN-1 to JRN-10, PER-1), #44 (store service, file store, memory store: PER-2 to PER-5, PER-16), #45 (SQLite: SQL-1 to SQL-7), #46 (writer, recovery, persistent actor: PER-6 to PER-15, PER-17), #47 (audit log: AUD-1 to AUD-7) |
| derives | #58 (`Actor`), #59 (JSON messages), #60 (`Persistent`), #61 (snapshots, migration), #62 (description). Section 12 maps each rule. |

## 8. Changes after this issue

A change to a public signature, or to a public struct or enum, needs an ADR in `docs/adr/` with the next number. The ADR has a line `Signature set: <sha256>`. Run `python3 scripts/check_contracts.py --print` to get the value. Then change this document and the source together. `scripts/check_contracts.py` fails when the newest ADR does not have the hash of the current signatures.

## 9. Package `packages/actors4blood-streams`

Streams. Namespace `actors4blood_streams`. Version 0.2.0. It depends on the core package and on `std` only. Tests provide `std.tasks.Tasks.Deterministic` and `EventSink.Discard`. The TLA+ model of one stream edge is `specs/Stream.tla`. Each invariant of the model is a rule below.

Decisions for Blood 0.0.30:

- A stream runs as two actors. The pump holds the source and the flow. The sink actor holds the sink. The mailbox of the sink actor is the bounded buffer. Fusing the source and the flow into one actor keeps the number of buffers at one.
- A stored `fn` cannot capture a value (section 2), and `std.Storable` refuses a `fn`. A stage and a sink are therefore values of types that implement the traits `Stage` and `Sink`, and a run has one stage. A chain of stages needs a later ADR (ADR 0014).
- A failed spawn drops the state of the actor. The two actors therefore start with an empty `Hold` state, and `Stream.run` moves the source, the stage and the sink in only after both spawns have worked (ADR 0015). A refused run still owns them and gives them back.
- A roster names roles with fixed types. `Stream.enlist<A, B, S, K>(roster, name)` adds the roles `<name>.pump` (types `A`, `B`, `S`) and `<name>.sink` (types `B`, `K`). A roster holds one type set for one name (ADR 0010 has the same limit for probes).
- An element type is `std.Portable + std.Storable` and is not linear. A linear element (for example a message with a `Reply`) needs an ADR.
- Demand moves upstream as `Upstream.Demand`. Elements move downstream as `Downstream.Element`. Both are plain enums, so a later stage, for example a socket source, can use the same protocol.
- A cancel token is a `std.hot` box (ADR 0010). `Running.cancel` sets it, and the sink actor reads it before each element. An unreadable token counts as set.
- The sink actor sends the end of the stream (`Ok(report)` or `Err(error)`) to the handle through a channel. The sending end is in a `std.hot` box, because an actor state cannot hold it. A message in the mailbox cannot overtake the elements that are already in the buffer, and the token can.

```blood
pub enum StreamError { ZeroCapacity, SpawnFailed, Timeout, StageFailed }

pub enum Upstream { Demand { n: u64 }, Cancel }

pub enum Downstream<T> {
    Element { value: T },
    Complete { filtered: u64 },
    Cancelled { filtered: u64 },
    Failed { error: StreamError, filtered: u64 },
}

pub const DEFAULT_STREAM_CAPACITY: u64 = 16

pub struct StreamConfig { capacity: u64 }

pub struct Source<T> { items: Vec<T> }

pub enum Step<B> { Emit { value: B }, Skip, Fail }

pub trait Stage<A, B> {
    fn apply(s: Self, move a: A) -> Step<B> from { a }
    fn release(s: Self, move a: A) -> ()
}

pub struct Identity { }

impl<T: std.Portable + std.Storable> Stage<T, T> for Identity

pub trait Sink<T> {
    fn each(s: Self, move t: T) -> Result<(), T> from { t }
    fn release(s: Self, move t: T) -> ()
}

pub struct Collected<T> { delivered: Vec<T>, released: Vec<T> }

pub struct Collect<T> { priv cell: u64, priv shape: Option<T> }

impl<T: std.Portable + std.Storable> Sink<T> for Collect<T>

pub trait Folder<T, Acc> {
    fn step(f: Self, move acc: Acc, move t: T) -> Acc from { acc }
}

pub struct Fold<Acc, F> { priv folder: F, priv cell: u64, priv shape: Option<Acc> }

impl<T: std.Portable + std.Storable, Acc: std.Storable, F: Folder<T, Acc> + std.Storable> Sink<T> for Fold<Acc, F>

pub struct ToRef<T> { target: actors4blood.Ref<T> }

impl<T: std.Portable + std.Storable> Sink<T> for ToRef<T>

pub struct StreamReport { total: u64, delivered: u64, filtered: u64, released: u64 }

pub struct NotStarted<A, S, K> { source: Source<A>, stage: S, sink: K, error: StreamError }

pub linear struct Running {
    priv pump: actors4blood.Ref<Upstream>,
    priv token: u64,
    priv tap: u64,
    priv report: std.sync.Channel<Result<StreamReport, StreamError>>,
}

pub enum Waited { Done { report: StreamReport }, Pending { running: Running } }

pub fn StreamConfig.standard() -> StreamConfig

pub fn Collect.new<T: std.Storable>() -> Collect<T>

pub fn Collect.close<T: std.Storable>(move c: Collect<T>) -> Collected<T>

pub fn Fold.new<Acc: std.Storable, F>(move folder: F, move init: Acc) -> Fold<Acc, F>

pub fn Fold.close<Acc: std.Storable, F>(move f: Fold<Acc, F>) -> Acc

pub fn Stream.enlist<
    A: std.Portable + std.Storable, B: std.Portable + std.Storable,
    S: Stage<A, B> + std.Portable + std.Storable, K: Sink<B> + std.Portable + std.Storable,
>(mut r: actors4blood.Roster, name: str) -> ()

pub fn Stream.run<
    A: std.Portable + std.Storable, B: std.Portable + std.Storable,
    S: Stage<A, B> + std.Portable + std.Storable, K: Sink<B> + std.Portable + std.Storable,
>(
    mut sys: actors4blood.System, name: str, move source: Source<A>, move stage: S, move sink: K, config: StreamConfig,
) -> Result<Running, NotStarted<A, S, K>> needs { actors4blood.EventSink }

pub fn Running.wait(move r: Running, timeout_ms: u64) -> Result<Waited, StreamError> needs { std.tasks.Tasks }

pub fn Running.cancel(move r: Running) -> Result<StreamReport, StreamError> needs { std.tasks.Tasks }

pub fn version() -> str
```

| Item | Purpose | Preconditions and postconditions | Ownership |
|---|---|---|---|
| `StreamError` | `ZeroCapacity`: the capacity is 0. `SpawnFailed`: the system refused a stage, for example because the roster has no `Stream.enlist` for the name. `Timeout`: a stage did not answer in time. `StageFailed`: a step of a `Stage` returned `Fail`. | None. | Copy. |
| `Upstream` | The messages that the pump gets. `Demand { n }` grants `n` more elements. `Cancel` tells the pump to release what it holds. | `n` is at least 1. | Copy. |
| `Downstream<T>` | The messages that the sink actor gets. `Complete`: the source has ended. `Cancelled`: the pump has released its elements after a cancel. `Failed`: a stage failed. Each of the last three ends the stream and has `filtered`, the count of the elements that the stage dropped. | Exactly one ending message comes, and it comes last. | Moves the element. |
| `DEFAULT_STREAM_CAPACITY` | The capacity of a buffer when the caller does not change it. | Value 16. | Constant. |
| `StreamConfig` | The settings of one run. `capacity` is the size of the buffer in elements. | `capacity` is at least 1 (**STR-2**). | Copy. |
| `Source<T>` | The owned elements that the pump sends, in order. | None. | Owns the elements. `Stream.run` takes it by move. |
| `Step<B>` | The result of one step of a stage. `Emit` gives the next element. `Skip` drops the element (a filter). `Fail` is the declared error of the step. | None. | Moves the element. |
| `Stage<A, B>` | One step between the source and the sink, as a trait. The pump holds a value of the implementing type. `apply` handles one element. `release` takes each element that the pump does not hand to `apply` after a `Fail`. | A stage is a map (`Emit` with a new element), a filter (`Emit` or `Skip`) or a map with a declared error (`Emit` or `Fail`). The implementing type is `std.Portable + std.Storable` and holds no `fn`. `apply` and `release` are pure and do not block. | Both consume the element. |
| `Identity` | The stage that passes each element unchanged. | None. | Moves each element through. |
| `Sink<T>` | The end of the stream, as a trait. The sink actor holds a value of the implementing type. `each` handles one element and gives it back in `Err` when the sink refuses it. `release` takes each element that the stream does not deliver: the elements after a cancel and the elements that `each` refused. | The implementing type is `std.Portable + std.Storable` and holds no `fn`. `each` and `release` do not block (coding standard 23). | Both consume the element. |
| `Collected<T>` | The result of a `Collect` sink. `delivered` holds the elements that `each` took. `released` holds the elements that `release` took. | Both keep the order of arrival. | Owns the elements. |
| `Collect<T>` | A sink that keeps the elements in a `std.hot` box. `clone` gives a second handle to the same box. | `Collect.close` reads the result after the stream has ended. | Copies only the handle. |
| `Folder<T, Acc>` | One step of a fold. `step` gives the next accumulator from the accumulator and one element. | `step` is pure and does not block. | Consumes the accumulator and the element. |
| `Fold<Acc, F>` | A sink that folds each delivered element with a `Folder`. It keeps the accumulator in a `std.hot` box. `release` drops the element, and the report counts it. | `Fold.close` reads the accumulator after the stream has ended. | Copies only the handle. |
| `ToRef<T>` | A sink that sends each element to an actor with `Ref.try_tell`. A refused element comes back from `each`. `release` drops the element, and the report counts it. | The mailbox of the target must hold the elements that it has not yet handled. | Moves each element to the target. |
| `Collect.new` | A collect sink with empty results. | It cannot fail. | Returns a new value. |
| `Collect.close` | Frees the box and returns the result. | Call it once, after `Running.wait` has given `Done`. | Consumes the handle. |
| `Fold.new` | A fold sink with the start accumulator `init`. | It cannot fail. | Moves the folder and `init`. |
| `Fold.close` | Frees the box and returns the accumulator. | Call it once, after `Running.wait` has given `Done`. | Consumes the handle. |
| `StreamReport` | The count of the elements at the end. `total` is the number of elements of the source. `delivered` counts the elements that `Sink.each` took. | `total = delivered + filtered + released` (**STR-8**). | Copy. |
| `NotStarted<A, S, K>` | A run that did not start. It returns the source, the stage and the sink with the reason. | The values are the ones that the caller gave. | Returns the ownership. |
| `Running` | A started stream. | Ends with `Running.cancel` or with `Waited.Done` from `Running.wait`. | Linear. |
| `Waited` | The result of a wait. `Done` has the report. `Pending` gives the handle back. | `Pending` means that the stream runs. | Holds a linear `Running` in `Pending`, so the compiler still tracks it. `Pending` moves the handle back. Not sealed: a user outside the package matches `Done` and `Pending` (ADR 0018). |
| `StreamConfig.standard` | A configuration with `DEFAULT_STREAM_CAPACITY`. | It cannot fail. | Returns a new value. |
| `Stream.enlist` | Adds the roles `<name>.pump` and `<name>.sink` for the element types `A` and `B`, the stage type `S` and the sink type `K` to a roster. | Call it in the roster function of each system that runs a stream with this name. | Borrows the roster. |
| `Stream.run` | Starts the pump and the sink actor, and grants the first demand. | Pre: the roster has `Stream.enlist<A, B, S, K>` for `name`, and `config.capacity` is at least 1. Post: `Ok(running)`: the stream runs. `Err(n)`: no actor runs, and `n` holds the source, the stage and the sink. | Moves the source, the stage and the sink. Borrows the system for the call. |
| `Running.wait` | Waits until the stream ends or the time ends. | `timeout_ms` is the longest wait. `Ok(Done)` has the report. `Err(StageFailed)` means that a stage failed (STR-16). With `Tasks.Deterministic` the messages run after `body`, or in `run_until_idle` of the testkit. Call `run_until_idle` first, then `wait` with a short time. | Consumes the handle. `Pending` returns it. |
| `Running.cancel` | Cancels the stream and waits for the report. | Post: both actors have stopped, and no element stays in a buffer (**STR-10**). The call waits at most 5000 ms and then gives `Err(Timeout)`. The stream still ends. | Consumes the handle. |
| `version` | The release of the package, `0.2.0`. | None. | None. |

- **STR-1** `StreamConfig.standard()` has `capacity` 16.
- **STR-2** `Stream.run` refuses `capacity` 0 with `Err(NotStarted { error: ZeroCapacity })`. The error holds the source, the stage and the sink.
- **STR-3** `Stream.run` refuses a name that `Stream.enlist` did not add, and a name with other types, with `SpawnFailed`. The error holds the source, the stage and the sink. No actor runs.
- **STR-4** Demand: the first demand is `capacity`. The sink actor grants one more unit for each element that it handled or released. The pump sends an element only when it holds demand, and each send uses one unit (`CreditFitsBuffer` in the model).
- **STR-5** The buffer: the mailbox of the sink actor has the capacity `capacity + 1`. Granted demand and buffered elements are together at most `capacity`, so a send of an element never finds the mailbox full. The one extra place is for the ending message (`BoundedBuffer` in the model). The mailbox of the pump has the same size: each unit of demand is one message at most, and one place is for `Cancel`.
- **STR-6** Back-pressure: when the mailbox refuses an element (`Rejected`), the element comes back to the pump and stays there, first in the source order. The pump sets its demand to 0. It does not retry at once. It sends the element again after the next `Demand`. A refused element is never dropped (ADR 0013).
- **STR-7** The sink handles the elements in source order (`DeliveredInOrder` in the model).
- **STR-8** Every element of the source is counted once: `total = delivered + filtered + released`. A stage that returns `Skip` counts the element as `filtered`. The report computes `released` as `total - delivered - filtered`, so it counts each element that the stream does not deliver (`NoLoss` in the model). When a system stops in the middle of a stream, the elements in the mailbox of an actor are dead letters, and the core event `DeadLetter` reports them (MBX-6).
- **STR-9** When the source has no more elements and the buffer is empty, the pump sends `Complete`. The sink actor then sends the report, and `Running.wait` returns `Done { report }` (`EndsEventually` in the model).
- **STR-10** Cancel: `Running.cancel` sets the cancel token and sends `Upstream.Cancel`. Each element that the sink actor takes after the token passes to `Sink.release`, not to `Sink.each` (`NoDeliveryAfterCancel`). The pump sends no more elements (`CancelStopsEmit`), sends a refused element again, and passes each unsent source element to `Stage.release` in source order. Then the pump sends `Cancelled`, and both actors stop. The report counts every released element. No element stays in a buffer or in the pump (`CancelDrains`, `EndedMeansEmpty`).
- **STR-11** `Running.cancel` after the stream has completed returns the report of the completion. It releases nothing.
- **STR-12** `Running.wait` returns `Pending { running }` when `timeout_ms` ends before the stream ends. The handle is never lost.
- **STR-13** `Identity` passes each element unchanged.
- **STR-14** A stage changes the elements and keeps the source order. `Emit` sends the new element to the sink actor in the place of the old one. `Skip` sends nothing, and the element counts as `filtered`.
- **STR-15** A stage keeps the demand protocol (`CreditFitsBuffer`). Each `Emit` uses one unit of demand. A `Skip` uses none. The pump handles an element only when it holds demand, so the elements that it has not handled stay in the source. Back-pressure of the sink actor therefore reaches the source through the stage. A refused `Emit` stays with the pump and goes out first at the next demand (STR-6).
- **STR-16** A `Fail` stops the stream and reports it (ADR 0014). The pump handles no more elements, passes each element that it has not handled to `Stage.release` in source order, sends `Failed { error: StageFailed }` as the ending message, and stops. The elements before the failing one reach the sink first. The step consumed the failing element, and the report counts it as released (STR-8). The pump never skips an element after a `Fail`. `Running.wait` then returns `Err(StageFailed)`.
- **STR-17** A `Collect` sink keeps each delivered element in `delivered` and each released element in `released`, both in order of arrival.
- **STR-18** A `Fold` sink gives each delivered element to `Folder.step` in order. A released element is not folded.
- **STR-19** A `ToRef` sink sends each element to its target in order, and delivers every element when the mailbox of the target has room. When the mailbox is full, `each` returns the element in `Err`, the sink actor passes it to `Sink.release`, and the report counts it as released (**STR-8**).
- A stage handler does not block. The pump and the sink actor send with `Ref.try_tell`, and they never wait (coding standard 23).
- The events of the core (`Enqueued`, `Rejected`, `DeadLetter`, `Stopped`) describe the two actors of a stream. Streams add no event type.
- Limits: a stream has one flow (see the decisions above), and the pump holds the whole `Source` in memory. A lazy source, for example a socket, is a later `Source` variant through the same `Upstream` and `Downstream` protocol.

## 10. Package `packages/actors4blood-net`

Network adapters. Namespace `actors4blood_net`. Version 0.2.0. It depends on the core package. It needs the capability `.Net`, so a user grants `.Net` in `Dep { caps }` (see `scripts/consumers.sh`). A function that opens a socket declares `needs { std.sys.Net, std.tasks.Tasks }`. Blood 0.0.30 `std.sys` has TCP (`listen`, `accept`, `connect`, `send`, `recv`) and UDP (`bind_udp`, `dial_udp`). A unit test uses a fake handler. A loopback test of TCP or UDP binds 127.0.0.1 with port 0 (ADR 0016, ADR 0017).

Decisions for Blood 0.0.30:

- **A socket reader is a pump task, not an actor.** A stored handler `fn` carries no `needs`, so an actor handler cannot call `Net.recv`. The library function (`Tcp.serve`, `Tcp.connect` or `Udp.bind`) holds `needs { std.sys.Net, std.tasks.Tasks }` and starts pump tasks. A reader pump reads bytes, cuts frames, decodes each frame with the `Codec<M>`, and sends the result to the target actor as a message: `Ref.tell(target, wrap(Inbound...), ...)`. `wrap` is a captureless function that turns `Inbound<M>` into the message type `A` of the target. The target actor only handles messages. A pump task is the only place that waits.
- **Blocking I/O stays out of the actor workers.** A pump task runs outside the workers of `System.run`, so a slow socket never delays an actor. A pump task that waits holds one OS thread (Q19, about 253 tasks). A connection has two pumps (reader and writer), and the accept loop has one. `TcpConfig.max_connections` (default 32) keeps the total below the limit. The core `blocking` context stays for actors that need long computation.
- **Scoped pumps (ADR 0016).** A pump task cannot outlive the call that starts it, because a task belongs to a `scope`. So `Tcp.serve` and `Tcp.connect` take the body of the program as a closure. The pumps run while the body runs, and stop when it returns. The pure items (`Framing`, `FrameDecoder`) do not change. `Udp.bind` takes the body in the same way (ADR 0017).
- **Write path.** `Connection.try_send` encodes the message on the caller, and puts the bytes in a bounded queue. A writer pump takes the bytes and calls `Net.send`. `try_send` never waits, so an actor handler can call it.
- **Read path and back-pressure.** The pump keeps a message that the target refuses, and reads no more bytes until the target accepts it. The TCP window then slows the sender. A UDP datagram cannot be slowed, so the pump counts a refused datagram in `NetReport.refused`.

```blood
pub enum NetError { Io, Closed, Timeout, Overloaded, InvalidConfig, FrameTooLarge, Malformed { at: u64 } }

pub struct ConnId { value: u64 }

pub enum Framing { LengthPrefixed { max_len: u64 }, Lines { max_len: u64 } }

pub enum CloseReason { Eof, Failed, Cancelled }

pub struct NetReport { frames_in: u64, frames_out: u64, refused: u64 }

pub struct Unsent<M> { msg: M, error: NetError }

pub struct Datagram<M> { peer: std.sys.SocketAddr, msg: M }

pub const DEFAULT_MAX_CONNECTIONS: u64 = 32

pub const DEFAULT_OUT_CAPACITY: u64 = 64

pub struct FrameDecoder { priv framing: Framing, priv pending: std.bytes.Bytes }

pub struct Decoded<M> { messages: Vec<M>, error: Option<NetError> }

pub fn FrameDecoder.new(framing: Framing) -> FrameDecoder

pub fn FrameDecoder.feed<M, C: actors4blood.Codec<M>>(mut d: FrameDecoder, codec: C, bytes: [u8]) -> Decoded<M>

pub fn Framing.encode<M, C: actors4blood.Codec<M>>(f: Framing, codec: C, msg: M) -> Result<std.bytes.Bytes, NetError>

pub struct TcpConfig { framing: Framing, max_connections: u64, out_capacity: u64 }

pub struct Connection { priv id: ConnId, priv tap: u64, priv framing: Framing }

pub enum Inbound<M> {
    Opened { conn: Connection }
    Message { conn: ConnId, msg: M }
    Closed { conn: ConnId, reason: CloseReason }
}

pub struct Listener { priv port: u16 }

pub fn TcpConfig.standard(framing: Framing) -> TcpConfig

pub fn Connection.id(c: Connection) -> ConnId

pub fn Tcp.serve<A: std.Portable + std.Storable + std.Shareable, M: std.Portable + std.Storable + std.Shareable, C: actors4blood.Codec<M> + std.Shareable, R: ?Discard>(
    addr: std.sys.SocketAddr, config: TcpConfig, move codec: C, target: actors4blood.Ref<A>, wrap: fn(move Inbound<M>) -> A,
    body: |Listener| -> R from {},
) -> Result<(R, NetReport), NetError> needs { std.sys.Net, std.tasks.Tasks }

pub fn Tcp.connect<A: std.Portable + std.Storable + std.Shareable, M: std.Portable + std.Storable + std.Shareable, C: actors4blood.Codec<M> + std.Shareable, R: ?Discard>(
    addr: std.sys.SocketAddr, config: TcpConfig, move codec: C, target: actors4blood.Ref<A>, wrap: fn(move Inbound<M>) -> A,
    body: |Connection| -> R from {},
) -> Result<(R, NetReport), NetError> needs { std.sys.Net, std.tasks.Tasks }

pub fn Connection.try_send<M, C: actors4blood.Codec<M>>(c: Connection, codec: C, move msg: M) -> Result<(), Unsent<M>>

pub fn Connection.close(move c: Connection) -> ()

pub fn Listener.port(l: Listener) -> u16

pub struct UdpSocket { priv tap: u64, priv port: u16 }

pub fn Udp.bind<A: std.Portable + std.Storable + std.Shareable, M: std.Portable + std.Storable + std.Shareable, C: actors4blood.Codec<M> + std.Shareable, R: ?Discard>(
    addr: std.sys.SocketAddr, move codec: C, target: actors4blood.Ref<A>, wrap: fn(move Datagram<M>) -> A,
    body: |UdpSocket| -> R from {},
) -> Result<(R, NetReport), NetError> needs { std.sys.Net, std.tasks.Tasks }

pub fn UdpSocket.try_send_to<M, C: actors4blood.Codec<M>>(
    s: UdpSocket, codec: C, peer: std.sys.SocketAddr, move msg: M,
) -> Result<(), Unsent<M>>

pub fn UdpSocket.port(s: UdpSocket) -> u16

pub fn version() -> str
```

| Item | Purpose | Preconditions and postconditions | Ownership |
|---|---|---|---|
| `NetError` | `Io`: the socket failed. `Closed`: the connection or the socket has closed. `Timeout`: a connect did not end in time. `Overloaded`: a queue is full. `InvalidConfig`: a setting is out of range (**NET-6**). `FrameTooLarge`: a frame is longer than `max_len`. `Malformed { at }`: the codec refused the frame, at byte `at` of the frame. | None. | Copy. |
| `ConnId` | The identity of a connection in one listener or client. | Unique while the connection is open. | Copy. |
| `Framing` | How a stream of bytes is cut into frames. `LengthPrefixed`: a 4-byte big-endian length, then the bytes of one encoded message. `Lines`: the bytes of one encoded message, then `\n`. | `max_len` is the longest frame body in bytes, and is at least 1. | Copy. |
| `CloseReason` | Why a connection closed. `Eof`: the peer closed. `Failed`: an I/O error or a bad frame. `Cancelled`: the end of `Tcp.serve` or `Connection.close`. | None. | Copy. |
| `NetReport` | The counts at the end of a listener or a socket. `refused` is the number of inbound messages that the target did not take before the end, and the number of connections that the accept loop refused. | None. | Copy. |
| `Unsent<M>` | A message that a send did not take, with the reason. | The message is the value that the caller gave. | Returns the ownership. |
| `Datagram<M>` | A decoded UDP datagram, or a message to send. `peer` is the sender or the receiver. | None. | Owns the message. |
| `DEFAULT_MAX_CONNECTIONS`, `DEFAULT_OUT_CAPACITY` | The defaults of `TcpConfig.standard`. | Values 32 and 64. | Constants. |
| `FrameDecoder` | The state of the cut of one byte stream. It keeps the bytes of an incomplete frame. | One decoder for each stream. It is pure: no effect. | Owns the pending bytes. |
| `Decoded<M>` | The result of `feed`: the messages of the complete frames, and the error that stopped the decoding. | `messages` keeps all messages that came before the error (**NET-3**). | Owns the messages. |
| `FrameDecoder.new` | Makes an empty decoder. | It cannot fail. | Returns a new value. |
| `FrameDecoder.feed` | Adds bytes, and returns every complete frame as a message. | Post: the same bytes in any split give the same messages (**NET-2**). After an error the decoder is not usable. | Borrows the bytes. Returns owned messages. |
| `Framing.encode` | Turns a message into one frame. | Decodes back with `FrameDecoder.feed` (**NET-1**). | Borrows the message (COD-3). Returns the bytes. |
| `TcpConfig` | The settings of a TCP listener or client. `max_connections` is the number of open connections. `out_capacity` is the number of frames in the write queue. | Both are at least 1. `max_connections` is at most 100. | Copy. |
| `Connection` | A handle to send on one connection. | Valid after the connection closes. A send then fails with `Closed`. | Copy. |
| `Inbound<M>` | The facts that the target actor gets from one connection. | **NET-7** gives the order. | Moves the message. |
| `Listener` | The handle of a running TCP server, for the body of `Tcp.serve`. | Valid only while the body runs. | Copy. |
| `TcpConfig.standard` | A configuration with the defaults. | It cannot fail. | Returns a new value. |
| `Connection.id` | Gives the connection id. | None. | Borrows the handle. |
| `Tcp.serve` | Listens on `addr`, starts the accept loop and a pool of `max_connections` connection tasks, and runs `body`. Each connection has a writer task. | Post: `Ok((result, report))` after `body` has returned and every task has ended. Each connection sends `Opened`, `Message` and `Closed` to `target` through `wrap` (**NET-6**, **NET-7**, **NET-11**). | Borrows the address. Moves the codec into the pumps. `target` is a copy of a ref. |
| `Tcp.connect` | Opens one client connection, starts its reader and writer tasks, and runs `body` with the handle. | Post: `Ok((result, report))` after `body` has returned, the writer has written the queued frames, and the tasks have ended. The target gets `Message` and `Closed`. | As `Tcp.serve`. |
| `Connection.try_send` | Encodes a message and queues the frame. Never waits. | `Err(Unsent)` returns the message with `Overloaded` (queue full), `Closed`, or `Malformed` (the codec refused it) (**NET-10**). | Borrows the codec. Moves the message. |
| `Connection.close` | Closes the connection after the writer has written the queued frames. | The target gets `Closed { reason: Cancelled }`. | Consumes the handle. |
| `Listener.port` | Gives the port that the listener uses. | Useful when the address has port 0. | Borrows the listener. |
| `UdpSocket` | The handle of a bound UDP socket with one reader pump and one writer pump, for the body of `Udp.bind`. | After the body returns, a send fails with `Closed`. | Copy. |
| `Udp.bind` | Binds `addr`, starts the reader and writer pumps, and runs `body` with the handle. Each datagram is one message, without framing. A datagram is at most 65507 bytes. | Post: `Ok((result, report))` after `body` has returned, the writer has written the queued datagrams, and the pumps have ended. Each datagram goes to `target` through `wrap` as `Datagram<M>` (**NET-12**, **NET-14**). A bind failure gives `Io`. | As `Tcp.serve`. |
| `UdpSocket.try_send_to` | Encodes a message, and queues a datagram for `peer`. Never waits. | As `Connection.try_send`, with `FrameTooLarge` for a datagram above 65507 bytes (**NET-13**). | Borrows the socket and the codec. Moves the message. |
| `UdpSocket.port` | Gives the bound port. | None. | Borrows the socket. |
| `version` | The release of the package, `0.2.0`. | None. | None. |

- **NET-1** `Framing.encode` with `LengthPrefixed` gives 4 bytes of big-endian length and then the codec bytes. With `Lines` it gives the codec bytes and `\n`. It borrows the message. A frame that is longer than `max_len` gives `FrameTooLarge`. A codec error gives `Malformed`.
- **NET-2** `FrameDecoder.feed` returns each complete frame as a message, in order, and keeps the bytes of an incomplete frame for the next call. The same bytes give the same messages in any split, also a split of one byte each.
- **NET-3** A frame that the codec refuses ends the decoding: `error` is `Some(Malformed { at })`, and `messages` holds every message that came before the frame. No message is lost and nothing traps.
- **NET-4** A frame that is longer than `max_len` gives `error: Some(FrameTooLarge)` when its length is known (`LengthPrefixed`) or when the pending bytes pass `max_len` (`Lines`). The decoder never holds more than `max_len` bytes of one frame plus the length field.
- **NET-5** `TcpConfig.standard(framing)` has `max_connections` 32 and `out_capacity` 64.
- **NET-6** `Tcp.serve` and `Tcp.connect` start pump tasks, and run the body while the pumps run. `Udp.bind` starts pump tasks, and runs the body while they run. No handler waits on a socket. `max_connections` 0 or above 100, and `out_capacity` 0, give `InvalidConfig` and start no task.
- **NET-7** For one connection the target gets `Opened` first, then each `Message` in the order of the bytes, then `Closed` exactly once. A client connection from `Tcp.connect` has no `Opened`.
- **NET-8** The pump sends each message with `Ref.tell`. A message that the target refuses stays in the pump. The pump reads no more bytes until the target takes the message. When the connection ends, the pump counts the held message in `NetReport.refused`. No message is dropped without a count.
- **NET-9** The accept loop closes each connection above `max_connections` before it sends `Opened`. The peer sees the close. The target sees nothing, and the report counts the connection in `NetReport.refused`.
- **NET-10** `Connection.try_send` does not wait. It returns `Err(Unsent { msg, error })` with the same message: `Overloaded` when the queue is full, `Closed` when the connection has closed, and `Malformed { at }` when the codec refuses the message. Each queued frame is written, or counted when the connection fails first.
- **NET-11** When the body of `Tcp.serve` or `Tcp.connect` returns, the accept loop stops. A client connection writes its queued frames first. Each open connection then closes, and the target gets `Closed { reason: Cancelled }`. The result has `frames_in`, `frames_out` and `refused` (the messages that the target refused, and the refused connections). No pump task runs after the call returns.
- **NET-12** `Udp.bind` gives each datagram to the target as one `Datagram { peer, msg }`, where `peer` is the sender. The pump sends with `Ref.try_tell`. A datagram that the target refuses, that the codec refuses (`Malformed`), or that is longer than 65507 bytes, is counted in `NetReport.refused`. The pump goes on with the next datagram, and nothing traps.
- **NET-13** `UdpSocket.try_send_to` does not wait. It returns the message in `Unsent` like **NET-10**: `Overloaded`, `Closed`, `Malformed`, or `FrameTooLarge` for a datagram above 65507 bytes.
- **NET-14** When the body of `Udp.bind` returns, the writer writes the queued datagrams, the reader stops, and the socket closes. The result has `frames_in`, `frames_out` and `refused`. No pump task runs after the call returns.
- The net package adds no event type. The core events of the target actor show each message that the pump sent.
- A later TLS or WebSocket adapter is a new package. It does not change these items.

## 11. Package `packages/actors4blood-agents`

Agents (Q12). Namespace `actors4blood_agents`. Version 0.2.0. It depends on the core package. An agent is an actor that runs turns. Each turn reads one input, and gives a new state, messages for other agents, and an answer for an asker. The agents talk through a directory of names. The package is built from actors, ask and events. It has no model API and no network. A model call is a message to an actor that the program writes.

Decisions for Blood 0.0.30:

- A turn is one handler call. The step function cannot capture or block, so it returns the messages that it wants to send in its `Outcome`. The runtime sends them after the turn, with `Ref.try_tell`. Only the runtime holds the directory.
- A message that the runtime cannot deliver comes back to the sender as `Input.Undelivered`, in its next turn. The agent then decides what to do. Nothing is dropped.
- A stored `fn` cannot hold a state, a box or a message, and it cannot reach a worker (ADR 0019). So the behavior of an agent is a type that implements the trait `Behavior<M>`. The state of the agent is a value of that type, and `lost` and `stopped` have no `self`, so the runtime calls them without a value.
- A `Reply` never reaches the step function. The runtime ends it after the turn with the `answer` of the outcome (`Reply.send`), or with `Reply.cancel` (section 3.5). The step function sees only `wants_answer`.
- A turn budget stops a loop of agents that talk to each other for ever. A turn after the budget fails with a declared error, and supervision decides (section 3.7).
- A directory is a shared handle in a `std.hot` box (ADR 0010). All copies see the same names. An agent can send to an agent that starts later.
- A watcher hears the stop of an agent through `actors4blood.Ref.watch(target, watcher)`. The runtime calls `Behavior.stopped` of the watcher with the `StopNotice` and sends the result as a message with an empty `from`.
- The events are the events of the core. Each turn is one activation of an actor, so `Enqueued`, `Handled`, `Failed` and `Stopped` describe it. `Directory.lookup` and `Ref.id` give the `ActorId` of an agent name. Agents add no event type.
- A roster names roles with fixed types. `Agent.enlist<S, M>(roster, role)` adds the role. `AgentSpec.role` names it. `AgentSpec.name` is the unique name of the agent.

```blood
pub enum AgentError { DuplicateName, ZeroBudget, Spawn { error: actors4blood.SystemError } }

pub struct Budget { max_turns: u64 }

pub enum AgentNext { Continue, Stop }

pub enum Input<M> {
    Message { from: str, body: M, wants_answer: bool }
    Undelivered { to: str, body: M, reason: actors4blood.RejectReason }
}

pub struct Outgoing<M> { to: str, body: M }

pub struct Outcome<S, M> { state: S, send: Vec<Outgoing<M>>, answer: Option<M>, next: AgentNext }

pub enum AgentFailure<M> {
    Unknown { body: M }
    Refused { body: M, reason: actors4blood.RejectReason }
    Unanswered { error: actors4blood.AskError }
}

pub linear enum Envelope<M> {
    Tell { from: str, body: M }
    Ask { from: str, body: M, reply: actors4blood.Reply<M> }
}

pub struct AgentSpec<S, M> { name: str, role: str, budget: Budget, state: S }

pub trait Behavior<M> {
    fn step(move s: Self, move input: Input<M>) -> Result<Outcome<Self, M>, actors4blood.ActorError>
    fn lost(move body: M) -> ()
    fn stopped(notice: actors4blood.StopNotice) -> Option<M>
}

pub const DEFAULT_MAX_TURNS: u64 = 1000

pub struct Directory<M> { priv tap: u64, priv last: Option<actors4blood.Ref<Envelope<M>>> }

pub fn Budget.standard() -> Budget

pub fn Directory.new<M>() -> Directory<M>

pub fn Directory.lookup<M>(d: Directory<M>, name: str) -> Option<actors4blood.Ref<Envelope<M>>>

pub fn Agent.enlist<S: Behavior<M> + std.Portable + std.Storable, M: std.Portable + std.Storable>(
    mut r: actors4blood.Roster, role: str,
) -> ()

pub fn Agent.spawn<S: Behavior<M> + std.Portable + std.Storable, M: std.Portable + std.Storable>(
    mut sys: actors4blood.System, d: Directory<M>, move spec: AgentSpec<S, M>,
) -> actors4blood.Ref<Envelope<M>> needs { actors4blood.EventSink } fails { AgentError }

pub fn Agent.tell<M: std.Portable + std.Storable>(
    d: Directory<M>, from: str, to: str, move body: M,
) -> Result<(), AgentFailure<M>>

pub fn Agent.ask<M: std.Portable + std.Storable>(
    d: Directory<M>, from: str, to: str, move body: M, timeout_ms: u64,
) -> Result<M, AgentFailure<M>> needs { std.tasks.Tasks }

pub fn version() -> str
```

| Item | Purpose | Preconditions and postconditions | Ownership |
|---|---|---|---|
| `AgentError` | The declared errors of `Agent.spawn`. `DuplicateName`: the directory has the name. `ZeroBudget`: `max_turns` is 0. `Spawn`: the system refused the actor. | None. | Owns its error. |
| `Budget` | The most turns that an agent may run. | `max_turns` is at least 1 (**AGT-3**). | Copy. |
| `AgentNext` | `Continue` waits for the next input. `Stop` ends the agent. | None. | Copy. |
| `Input<M>` | What a turn reads. `Message`: a message of an agent or of a caller. `wants_answer` is true for an ask. `Undelivered`: a message of this agent that the runtime could not deliver. | **AGT-8** gives the order. | Moves the body. |
| `Outgoing<M>` | A message that the agent wants to send, to the agent `to`. | None. | Moves the body. |
| `Outcome<S, M>` | The result of a turn: the new state, the messages to send, the answer and the next step. | `answer` is used only for an input with `wants_answer`. | Moves all fields. |
| `AgentFailure<M>` | Why `tell` or `ask` has no value. `Unknown`: no agent has the name. `Refused`: the mailbox refused the message. `Unanswered`: the ask got no answer. | `Unknown` and `Refused` return the body. | Moves the body back. |
| `Envelope<M>` | The mailbox message of an agent. `Ask` holds the `Reply`. | The runtime ends each `Reply` (**AGT-10**). | Linear. |
| `AgentSpec<S, M>` | Everything that `Agent.spawn` needs. `state` is the first state. | `name` is unique in the directory. `role` is the role of `Agent.enlist`. | Owns its fields. `spawn` takes it by move. |
| `Behavior<M>` | What an agent does. `step` runs one turn and takes the state. `lost` takes each message that the agent does not handle. `stopped` turns the stop of a watched agent into a message, or into `None`. | `lost` and `stopped` have no state: the runtime calls them by type. None of them blocks. | `step` moves the state and the input. |
| `DEFAULT_MAX_TURNS` | The budget of `Budget.standard`. | Value 1000. | Constant. |
| `Directory<M>` | The names of the agents and their refs. | All copies see the same names. | Copy. |
| `Budget.standard` | A budget with `DEFAULT_MAX_TURNS`. | It cannot fail. | Returns a new value. |
| `Directory.new` | An empty directory. | It cannot fail. | Returns a new value. |
| `Directory.lookup` | Gives the ref of an agent. | `None` for an unknown name. | Returns a copy of the ref. |
| `Agent.enlist` | Adds the role for the behavior type `S` and the message type `M` to a roster. | Call it in the roster function of each system that runs agents. | Borrows the roster. |
| `Agent.spawn` | Starts an agent and adds its name to the directory. | Post: the ref is valid, and `lookup` finds the name. It fails with `AgentError`, and creates no actor, in the cases of **AGT-2** and **AGT-3**. | Moves the spec. Borrows the system for the call. |
| `Agent.tell` | Sends a message to an agent, and never waits. | `from` is the name that the receiver sees. `Err` returns the body. | Moves the body. |
| `Agent.ask` | Sends a message with a `Reply`, and waits for the answer. | Do not call it in a handler. With `Tasks.Deterministic` in `body` it ends with `Timeout`. | Moves the body. The answer moves to the caller. |
| `version` | The release of the package, `0.2.0`. | None. | None. |

- **AGT-1** `Budget.standard()` has `max_turns` 1000. `Directory.new()` holds no agent.
- **AGT-2** `Agent.spawn` with a name that the directory already has fails with `DuplicateName`. It creates no actor and changes nothing.
- **AGT-3** `Agent.spawn` with `max_turns` 0 fails with `ZeroBudget`. A refusal of `System.spawn` becomes `Spawn { error }`. In both cases no actor runs.
- **AGT-4** `Agent.tell` and `Agent.ask` to a name that no agent has return `Err(Unknown { body })` with the same body. Nothing is sent.
- **AGT-5** `Agent.tell` never waits. A mailbox that is full or stopped gives `Err(Refused { body, reason })` with the same body (MBX-4).
- **AGT-6** An agent does one turn for each `Envelope`, in mailbox order (ACT-2). The turn calls `step` with `Input.Message`. The `state` of the outcome is the state of the next turn.
- **AGT-7** After a turn, the runtime sends each `Outgoing` in list order with `Ref.try_tell`. It never waits. The receiver sees `from` as the name of the sending agent.
- **AGT-8** A message that the runtime cannot deliver (unknown name, full mailbox, stopped agent) is kept in the state of the sender. An unknown name gives the reason `Stopped`. The next turn gets it as `Input.Undelivered { to, body, reason }` before any `Message`. An agent that stops with such messages passes each of them to `lost`. A stop of the whole system drops them, because Blood 0.0.30 gives a stopping state no hook (ADR 0019).
- **AGT-9** For an `Ask` the turn must set `answer`. The runtime then calls `Reply.send` with it. When `answer` is `None`, or when the step returns `Err`, the runtime calls `Reply.cancel`, and the asker gets `Unanswered { error: Abandoned }`. After `timeout_ms` the asker gets `Unanswered { error: Timeout }`.
- **AGT-10** Each `Reply` in an `Envelope` ends exactly once. This includes the envelopes that the agent does not handle because it stops: `dead_letter` cancels the reply and calls `lost` with the body (SUP-7).
- **AGT-11** After `max_turns` turns the next turn does not call `step`. It returns `Err(ActorError { reason: "turn budget" })`, so supervision decides (ACT-3). An agent has the stopping supervision, so it stops. A turn is one `Envelope` with the `Undelivered` inputs that came before it.
- **AGT-12** A turn with `next: Stop` stops the agent with `StopReason.Requested` (ACT-4).
- **AGT-13** `Directory.lookup` gives the ref of a started agent. `Ref.id` of that ref is the `ActorId` in the events of the core.
- **AGT-14** A watcher of an agent gets `Behavior.stopped` as a message when the agent stops. The reason is the reason of the stop.

## 12. Derives: package `packages/actors4blood-derive-reference`

Derive design (issue #57, PRD decision of 2 January 2027). Namespace `actors4blood_derive_reference`. Version 0.2.0. The package is a hand-written reference. It has the signatures that the two derives generate for the services `Counter` and `Account`, so CI compiles them and compares them with this document. The deriver cannot yet generate all outputs in Blood 0.0.30 without the slices #58 to #62. Each of these slices first makes the derive produce the reference code, and then removes the matching hand-written items. The typed clients of DRV-11 stay hand-written. A test of this package does not change.

Decisions for Blood 0.0.30:

- The user defines an actor as a service. The first parameter of each operation is the state. A derive sees only the operations of the service (upstream #6384) and not the whole package (upstream #4021).
- `@derive(...)` accepts only trait paths in Blood 0.0.30. The form `@derive(actors4blood.Persistent, schema: 1)` is refused (`derive_attr`). The options of a derive go in a header attribute of the same trait: `@derive(actors4blood.Persistent)` and `@actors4blood.Persistent(schema: 1, migrate: Account.migrate)`. The names `actors4blood.Actor` and `actors4blood.Persistent` are as in the issue. ADR 0020 records the attribute.
- `Actor` and `Persistent` both live in the core (DRV-1). `Persistent` generates only pure code with `std.Json`. The journal, the backends and the persistent actor are in `actors4blood-persistence` (v0.3) and use the generated `encode_event`, `decode_event`, `snapshot` and `restore`.
- All generated items are members of the service name: `Counter.Msg`, `Counter.dispatch`. Generated names are a fixed set. The deriver refuses an operation that has one of them (DRV-3). A user operation `apply` collided with a generated `Account.apply` in the prototype, so `apply` is now the operation that the user writes for `Persistent`, and the derive never generates it.
- A layer has no value, and a stored `fn` carries no `needs`. A deriver cannot name the layer `<Service>.Live` in Blood 0.0.30: the schema holds only the types of the signatures, a `uses` path is fixed in the trait, and an attribute holds no layer (ADR 0021). The generated `handle` therefore has `needs { <Service> }`. The user writes the stored handler: a plain `fn` whose body is `provide { <Service>.Live } { <Service>.handle(move s, move msg) }`. A test proved that this works on a worker with `ask` (`reference_tests.blood`). A layer that needs a host service is refused by the compiler (`service_wiring`). Slow work goes to a message (coding standard 23).
- The user handler and the layer `provide` stay in the program. `scripts/check_repo.py` allows `provide` in tests only, so the reference holds the handler in its tests.
- A `Msg` that has a variant with a `Reply` is a `linear enum`. `dispatch` and `dead_letter` take it by `move` and consume it once. A second use does not compile (DRV-10).
- The prefixes `tell_`, `try_tell_` and `ask_` stay reserved for operations of `Actor` (DRV-3). Consumers use these prefixes for hand-written clients, and a later derive (#89) can generate them.
- The prototype generated no `impl std.Json`. The JSON functions are members of the enum and use the text format of `std.Json` for an enum: `{"Add":{"n":4}}` and `"Reset"` for a variant without fields.

User-written items. The state with `@derive(Eq, Show, std.Json)`, the service with its operations, the layer and, for `Persistent`, the error type and `apply`:

```blood
pub struct CounterState { count: u64 }

pub service Counter {
    fn add(mut state: CounterState, n: u64) -> ()
    fn get(state: CounterState, move reply: actors4blood.Reply<u64>) -> ()
}

pub layer Counter.Live: Counter
```

```blood
pub struct AccountState { balance: u64 }

pub enum AccountError { Overdrawn { balance: u64, amount: u64 } }

pub service Account {
    fn deposit(state: AccountState, amount: u64) -> Vec<Account.Event>
    fn withdraw(state: AccountState, amount: u64) -> Vec<Account.Event> fails { AccountError }
    fn apply(move state: AccountState, move event: Account.Event) -> AccountState
}

pub layer Account.Live: Account

pub fn Account.migrate(
    kind: actors4blood.RecordKind, from: u64, move json: std.json.Value,
) -> Result<std.json.Value, actors4blood.MigrationError>
```

Generated for `@derive(actors4blood.Actor)` on `Counter`. An operation whose last parameter is a `Reply<R>` is an ask. The other operations are tells. The deriver writes the first block (issue #58). The contract tests compile and run it. The deriver writes the second block in slice #59. The consumers write the typed clients of the third block by hand (ADR 0022). In the fourth block, #62 generates `Counter.describe()`:

```text
pub linear enum Counter.Msg {
    Add { n: u64 }
    Get { reply: actors4blood.Reply<u64> }
}

pub fn Counter.dispatch(mut state: CounterState, move msg: Counter.Msg) -> () needs { Counter }

pub fn Counter.dead_letter(move msg: Counter.Msg) -> ()

pub fn Counter.handle(move s: CounterState, move msg: Counter.Msg) -> Result<actors4blood.Next<CounterState>, actors4blood.ActorError> needs { Counter }

pub fn Counter.spec(
    move name: str,
    init: fn() -> Result<CounterState, actors4blood.ActorError>,
    handle: fn(move CounterState, move Counter.Msg) -> Result<actors4blood.Next<CounterState>, actors4blood.ActorError>,
) -> actors4blood.ActorSpec<CounterState, Counter.Msg>
```

Typed clients that the consumer can write by hand (optional):

```blood
pub fn Counter.tell_add(
    r: actors4blood.Ref<Counter.Msg>, n: u64, timeout_ms: u64,
) -> Result<(), actors4blood.Rejected<Counter.Msg>>

pub fn Counter.try_tell_add(r: actors4blood.Ref<Counter.Msg>, n: u64) -> Result<(), actors4blood.Rejected<Counter.Msg>>

pub fn Counter.ask_get(
    r: actors4blood.Ref<Counter.Msg>, timeout_ms: u64,
) -> Result<u64, actors4blood.AskFailure<Counter.Msg>> needs { std.tasks.Tasks }
```

```blood
pub fn Counter.describe() -> actors4blood.ActorDescription
```

Generated for `@derive(actors4blood.Persistent)` with `@actors4blood.Persistent(schema: 1)` on `Account`. `Account.migrate` is written by the user, and is required when `schema` is above 1:

```blood
pub enum Account.Cmd { Deposit { amount: u64 }, Withdraw { amount: u64 } }

pub enum Account.Event { Deposit { amount: u64 }, Withdraw { amount: u64 } }

pub fn Account.dispatch(state: AccountState, move cmd: Account.Cmd) -> Vec<Account.Event> needs { Account } fails { AccountError }

pub fn Account.replay(move state: AccountState, move events: Vec<Account.Event>) -> AccountState needs { Account }

pub fn Account.encode_event(event: Account.Event) -> str

pub fn Account.decode_event(text: str) -> Result<Account.Event, actors4blood.RecordError>

pub fn Account.snapshot(state: AccountState) -> str

pub fn Account.restore(text: str) -> Result<AccountState, actors4blood.RecordError>

pub fn Account.describe() -> actors4blood.ActorDescription

pub fn version() -> str
```

| Item | Purpose | Preconditions and postconditions | Ownership |
|---|---|---|---|
| `Counter.Msg` | The protocol: one variant for each operation (DRV-5). | Linear when a variant holds a `Reply`. | Moves. |
| `Counter.dispatch` | Calls the operation of the variant. | Needs the layer. With a `fails` row, the row is the union of the rows of the operations. | Moves the message. The state is `mut`. |
| `Counter.dead_letter` | Ends each `Reply` with `Reply.cancel` (DRV-9). Other fields are dropped. | Does not fail. | Moves the message. |
| `Counter.handle` | The handler of the spec. It has `needs { Counter }`, so the user wraps it with `provide` (DRV-7). | `Ok(Continue)` after `dispatch`. A declared operation error becomes `ActorError` with the name of the error type as reason, and supervision decides (ACT-3). | Moves state and message. |
| `Counter.spec` | `ActorSpec.new` with the user handler and `dead_letter` (DRV-8). | The user writes the roster entry. | Moves the name. |
| `Counter.Msg.encode`, `decode` | JSON of a message (DRV-12, DRV-13). | `decode(encode(m))` equals `m`. `decode` never gives a `Reply`. | `encode` borrows the message. |
| `Counter.tell_add`, `try_tell_add`, `ask_get` | Optional hand-written typed clients of `Ref.tell`, `Ref.try_tell` and `Ref.ask` (DRV-11). The derive does not make them. | A name is `tell_`, `try_tell_` or `ask_` and the operation name. | Move the fields. A refused message returns. |
| `Account.Cmd` | One variant for each command: all operations except `apply` (DRV-14). | Fields are the parameters after the state. | Moves. |
| `Account.Event` | The events. The type of the second parameter of `apply` decides (DRV-14). | Generated only when that type is named `Account.Event`. | Moves. |
| `Account.dispatch` | Runs a command and gives the events (DRV-14, DRV-15). | Needs the layer. The `fails` row is the union of the command rows. | Moves the command. The state is read only. |
| `Account.replay` | Applies events with `apply` only (DRV-16). | Does not call a command. | Moves state and events. |
| `Account.snapshot`, `restore` | A JSON snapshot with a schema version (DRV-17). | `restore(snapshot(s))` equals `s`. | Borrow. |
| `Account.encode_event`, `decode_event` | A JSON event record with a schema version (DRV-18). | See DRV-18. | Borrow. |
| `Account.migrate` | The user step from version `from` to `from + 1`. | Required when `schema` is above 1. | Moves the JSON. |
| `describe` | The description for event data hooks (DRV-19). | Pure. | Returns a new value. |
| `version` | The release of the package, `0.2.0`. | None. | None. |

Rules of `Actor`:

- **DRV-5** `Msg` has one variant for each operation, in operation order. The first parameter is the state and is not a field. Each other parameter is a field with its name and type, in order. `dispatch(mut state, move msg)` calls the operation of the variant with the state and the fields. A field moves into the operation. The variant name is `Derive.variant` of the operation name.
- **DRV-6** The deriver refuses these signatures at compile time, with the operation and the reason in the message (`Derive.reason`): a target that is not a service; a service without operations; an operation without a state parameter; two operations with different state types; a `move` or `Reply` state; a `mut` parameter after the state; a return type other than `()`; a `Reply` that is not the last parameter, or a second `Reply`; a name of DRV-3. A state is read or `mut`. The compile-failure fixtures `scripts/fixtures/refuse_*.blood` check the reasons in the CI job `consumers`. The check that a parameter type is `std.Portable` and `std.Storable` is left to the compiler of the generated code. Both derives on one service are left to the compiler, which refuses the second set of generated names.
- **DRV-7** `handle` has `needs { <Service> }`, because Blood 0.0.30 does not let a deriver name the layer (ADR 0021). Its body calls `dispatch` and returns `Ok(Continue { state })`. Each error type of the `fails` rows becomes `Err(ActorError { reason })`, where `reason` is the name of the error type. The user writes the stored handler: `provide { <Service>.Live } { <Service>.handle(move s, move msg) }`. The test `a stored handler gets its layer from provide inside its body` runs it on a worker with `tell` and `ask`.
- **DRV-8** `spec(name, init, handle)` returns `ActorSpec.new(name, init, handle, dead_letter)`, so it has the defaults of ACT-1. `handle` is the stored handler of the user (DRV-7).
- **DRV-9** `dead_letter` ends each `Reply` in the message with `Reply.cancel`, so `ask` fails with `Abandoned` (RPL-4, SUP-7). It never sends a value.
- **DRV-10** A linear `Msg` is used once. A function that moves the same message into `dispatch` twice does not compile (`use_after_move`). The fixture `scripts/fixtures/reuse_message.blood` checks this in the CI job `consumers`. The slices #58 and #59 run the fixture against the generated code.
- **DRV-11** No derive makes typed client methods (ADR 0022). The consumer writes them by hand, or builds the message and calls `Ref.tell`, `Ref.try_tell` or `Ref.ask` directly. For an operation without a `Reply`, the consumer can write `tell_<op>` and `try_tell_<op>`. For an operation with a `Reply` as its last parameter, the consumer can write `ask_<op>`. The `Reply` is not a parameter of the client. A client builds the variant and calls `Ref.tell` (with `timeout_ms`), `Ref.try_tell` or `Ref.ask`. An error of the send (`Rejected`, `AskFailure`) returns the message, as in MBX-4 and RPL-5.
- **DRV-12** `Actor` generates `Msg.encode` and `Msg.decode`. `encode` writes the std.Json enum format and never fails for a variant without a `Reply`. Each field of such a variant is a `std.Json` type. A variant without fields is a JSON string. A variant with one or more fields is an object with one key, the variant name. `decode` reads that format. Invalid text, a missing required field or a field of the wrong type gives `Malformed { at }`. A tag that no variant has gives `UnknownTag { tag }`. Neither function panics (COD-2). `encode` borrows the message (COD-3).
- **DRV-13** A variant with a `Reply` has no JSON. `encode` returns `Err(HoldsReply { tag })` and the caller still owns the message. `decode` of such a tag returns `Err(HoldsReply { tag })`. A `Reply` is never serialized. Tests get a `Reply` through the public `Ref.ask`: the test starts an actor and waits until it stops. Then the test calls `Ref.ask` on the stopped actor, and the `make` closure puts the `Reply` into the variant. `Ref.ask` returns `NotSent { msg, reason: Stopped }`. The test encodes this message twice through a borrow and checks that both results are `Err(HoldsReply { tag })`. Then it ends the message with `dead_letter`. Alternatively, the handler of a running actor encodes the message that it receives. Tests need no new constructor of `Reply` and no new function of `actors4blood-testkit`.

Rules of `Persistent`:

- **DRV-14** `Cmd` has one variant for each operation except `apply`, with the fields of DRV-5. `apply(move state, move event)` returns the new state. The type of its second parameter is the event type. When it is named `<Service>.Event`, the deriver generates it: one variant for each command, with the same variant name and fields. Any other name is an enum that the user declares with `@derive(Eq, Show, std.Json)`. A command handler takes the state read only and returns `Vec<Event>`, with a `fails` row of declared errors. `dispatch(state, move cmd)` calls the handler of the command. A command has no `Reply`, and a command has no `mut` parameter. The deriver gives both `Cmd` and a generated `Event` the derives `Eq` and `Show`.
- **DRV-15** A command that fails gives a declared error and no events. The state does not change, because `dispatch` reads it only. The `fails` row of `dispatch` is the union of the rows of the commands.
- **DRV-16** `replay(state, events)` calls only `apply`, once for each event, in list order. It never calls a command handler and has no error. A command handler may reject a command that an event once accepted, so replay must not run it.
- **DRV-17** `snapshot(state)` is `{"v":<schema>,"state":<JSON of the state>}`. `restore(text)` reads it. `restore(snapshot(s))` equals `s`. Invalid text gives `Malformed { at }`. [pending]
- **DRV-18** `encode_event(event)` is `{"v":<schema>,"event":<JSON of the event>}`. `decode_event` and `restore` read a record with version `v`. Each field of the state and of the event type may have a default (`field: T = value`), and a missing field takes it. A record with a version below `schema` goes through `migrate(kind, from, json)` for `from` in `v .. schema - 1`. Each step gives the JSON of version `from + 1`. `migrate` is a pure function that moves the JSON. A step that fails gives `Migration { from, error }`. A record with a version above `schema` gives `UnknownVersion { found, latest }`. A record without a number `v` gives `Malformed`. The schema is at least 1. An `@actors4blood.Persistent` with `schema` above 1 and no `migrate` is a compile error. The journal of #43 keeps its own hash rules. It hashes the bytes of the text that `encode_event` gives. Migration happens in memory while reading, and never rewrites a stored record. [pending]
- **DRV-19** `describe()` gives the name of the service, the operations (name, variant and `Tell`, `Ask` or `Command`), the event variant names and the schema (0 for an `Actor`). It has names only and never message content. An event data hook uses it to label the events of the core, which carry no content (EVT-3).

Issue #42 (design of the v0.3 journal) builds on DRV-16 to DRV-18: the payload of a journal record is the text of `encode_event`, a snapshot is the text of `snapshot`, and the schema version is the `v` field.

What the user still writes: the state with `@derive(Eq, Show, std.Json)`; the service with its operations; the layer `<Service>.Live`; the stored handler that wraps `<Service>.handle` with `provide { <Service>.Live }`; optional typed client methods (DRV-11); for `Persistent`, the error types, `apply`, a custom event enum (optional), `migrate` and default values for new fields; the roster entry (`a.run(Counter.spec(...))`); and the `spawn` call.

Pending tests and the issues that enable them:

| Rules | Issue |
|---|---|
| DRV-5 to DRV-10 on generated code (done) | #58: the `Actor` deriver, the protocol enum, `dispatch`, `handle`, `dead_letter`, `spec` |
| DRV-11 (done, hand-written clients) | No slice: the consumer writes the clients (ADR 0022, later #89) |
| DRV-12, DRV-13 | #59: JSON encode and decode of messages |
| DRV-14 to DRV-16 | #60: the `Persistent` deriver, commands, events and `apply` |
| DRV-17, DRV-18 | #61: snapshots, schema version and migration |
| DRV-19 | #62: the description |

No TLA+ model is needed. The derives generate code and add no concurrency.


## 13. Package `packages/actors4blood-persistence`

Event sourcing, the hash-chained journal and the audit log (issue #42, PRD decisions Q13, Q14, Q15 and Q17). Namespace `actors4blood_persistence`. Version 0.3.0. The package depends on the core package. It needs the capability `.Fs` for the file store, so a user grants `.Fs` in `Dep { caps }`. The model `specs/Journal.tla` checks the rules of the journal, the ack and the replay. Section 13.9 maps each rule to the model.

Decisions for Blood 0.0.30:

- **A persistent actor is an actor, and the journal writer is a task.** A stored handler `fn` carries no `needs` (ADR 0012), so a handler cannot write a file. `Journal.run` holds `needs { JournalStore, std.tasks.Tasks }`. It starts one writer task for one persistence id, and it runs the body of the program while the writer runs. This is the scoped pattern of ADR 0016. The handler calls `Journal.try_append`. The call puts the payloads in a bounded queue and never waits. The writer stores them and sends the result to the actor as a `Persisted` message. `wrap` turns it into the message type of the actor.
- **A store is a service.** Blood 0.0.30 does not allow `needs` on a trait method or on a service operation. A service has one layer for each store, and `needs` is on the layer. `JournalStore` is this service. The package has the layers `Memory` and `File`. `actors4blood-persistence-sqlite` has the layer `Sqlite` (section 14). Any other package can write a layer, so a new database needs no change of this package. This is the plugin interface.
- **Commands and events follow the derive.** `Persistent` (DRV-14 to DRV-18) gives `dispatch` (command to events), `replay` (events to state), `encode_event`, `decode_event`, `snapshot` and `restore`. The payload of a journal record is the text of `encode_event`. A snapshot payload is the text of `snapshot`. The journal never parses a payload. It only reads the number `v`, for the audit (JRN-7).
- **The codec (Q15).** `Codec<M>` with `JsonCodec` is the first codec. The derive writes the same JSON as `JsonCodec` (COD-1), inside the envelope `{"v":N,...}`. Journal format 1 stores this text. A protobuf payload is a later format with a new `JOURNAL_FORMAT` and a new ADR. The functions `encode` and `decode` in `Hooks` and `Recovery.run` are the functions of the derive, so they do not change.
- **The first message is `Attach`.** A stored `fn` captures nothing, so the journal handle and the recovered state cannot be in `init`. The program recovers the state, starts `Journal.run`, and sends `Attach` to the actor as the first message. A command before `Attach` gets `NotAttached`.
- **`std.crypto` in Blood 0.0.30 is pure Blood and not audited.** The package uses `std.crypto.Sha256`, `std.crypto.HmacSha256` and `std.crypto.ct_eq` only through `Chain`. A later backend with `allow_ffi` can replace them behind the same items (JRN-1).

### 13.1 Durable, acknowledged and replayed

These words have one meaning in this document.

- An event is **durable** when `JournalStore.append` for the batch with its record has returned `Ok`. A file store has written the bytes and has flushed them to the disk. A SQLite store has committed with `synchronous = FULL`. No other state is durable. A record in a file cache is not durable.
- A command is **acknowledged** when the caller has received `Ok(Acked)`. The actor sends it after the events are durable and applied to the state. The order is: decide, store, apply, ack (**PER-9**).
- **Replay** reads the records of a persistence id in number order, and applies each event to the state with `replay` (DRV-16). A recovery replays every durable event after the snapshot. It does not run a command handler.

What a failure does at each point:

| Failure point | State of the journal | What the caller sees | What replay does |
|---|---|---|---|
| Before `append` returns | No record, or a torn record at the end (JRN-5, PER-4). | No ack. | A torn record is dropped. The event is lost. It was never acked. |
| After `append` returns, before apply | The record is durable. | No ack. | The event is replayed. |
| After apply, before the ack | The record is durable. | No ack. | The event is replayed. A retry of the command stores a second event. |
| After the ack | The record is durable. | `Ok(Acked)`. | The event is replayed. An acked event is never lost. |
| `append` fails with an error | Unknown: the batch is stored or not. | `Failed { error }`. | The actor ends. Recovery reads what is durable. |

- The library gives **at-least-once** delivery of durable events (Q17). Each durable event reaches the state at least once after each recovery. It can reach the state again after the next recovery, because each recovery builds the state again. A reader of the journal, for example the audit log or a later source of streams, sees an event again after its own restart. It uses `seq` to skip an event that it has handled.
- The library gives **no exactly-once** delivery. A caller that got no ack must assume that the command was stored. A retry can store a second event. The caller makes its commands idempotent, for example with a command id in the event.

### 13.2 Identity, errors and records (`types.blood`, `chain.blood`)

```blood
pub enum JournalError {
    Io
    Closed
    Overloaded
    InvalidConfig
    InvalidId
    InvalidKey
    Corrupt { seq: u64 }
    TooLarge { len: u64, max: u64 }
    Conflict { expected: u64, found: u64 }
    UnknownSchema { found: u64, latest: u64 }
    Record { seq: u64, error: actors4blood.RecordError }
    NotImplemented
}

pub struct PersistenceId { }

pub struct Digest { }

pub struct HmacKey { }

pub enum Integrity { Sha256, Hmac { key: HmacKey } }

pub struct JournalRecord { id: PersistenceId, seq: u64, prev: Digest, hash: Digest, payload: str }

pub struct SnapshotRecord { id: PersistenceId, seq: u64, head: Digest, hash: Digest, payload: str }

pub struct Position { last: u64, head: Digest }

pub const JOURNAL_FORMAT: u64 = 1

pub const MAX_ID_LEN: u64 = 128

pub const MIN_KEY_LEN: u64 = 16

pub const MAX_PAYLOAD_LEN: u64 = 1048576

pub fn PersistenceId.new(name: str) -> Result<PersistenceId, JournalError>

pub fn PersistenceId.name(id: PersistenceId) -> str

pub fn Digest.genesis() -> Digest

pub fn Digest.hex(d: Digest) -> str

pub fn Digest.parse(text: str) -> Result<Digest, JournalError>

pub fn HmacKey.new(key: [u8]) -> Result<HmacKey, JournalError>

pub fn Chain.link(
    integrity: Integrity, id: PersistenceId, seq: u64, prev: Digest, move payload: str,
) -> Result<JournalRecord, JournalError>

pub fn Chain.check(integrity: Integrity, prev: Digest, record: JournalRecord) -> Result<(), JournalError>

pub fn Chain.verify(
    integrity: Integrity, start: Position, records: Vec<JournalRecord>,
) -> Result<Position, JournalError>

pub fn Chain.snapshot(
    integrity: Integrity, id: PersistenceId, seq: u64, head: Digest, move payload: str,
) -> Result<SnapshotRecord, JournalError>

pub fn Chain.check_snapshot(integrity: Integrity, snapshot: SnapshotRecord) -> Result<(), JournalError>

pub fn JournalRecord.schema(record: JournalRecord) -> Result<u64, JournalError>

pub fn RecordLine.encode(record: JournalRecord) -> Result<str, JournalError>

pub fn RecordLine.decode(line: str) -> Result<JournalRecord, JournalError>
```

| Item | Purpose | Preconditions and postconditions | Ownership |
|---|---|---|---|
| `JournalError` | Why a journal call fails. `Io`: the store failed. `Closed`: the writer has ended. `Overloaded`: a queue is full. `InvalidConfig`: a setting is out of range. `InvalidId`: a bad persistence id (**PER-1**). `InvalidKey`: an HMAC key that is too short (**JRN-4**). `Corrupt { seq }`: the record with number `seq` fails its check, or its line is bad. `TooLarge`: a payload above `MAX_PAYLOAD_LEN` (**JRN-10**). `Conflict`: the number of the first record is not `expected` (**PER-2**). `UnknownSchema`: the format or the schema of a store is newer than this library. `Record { seq, error }`: the derive refused the payload of record `seq` (DRV-18). | None. | Owns its fields. |
| `PersistenceId` | The name of one journal, as the persistence id of Akka Persistence. One persistent actor owns one id. | Made only by `PersistenceId.new`. | Clone. |
| `Digest` | A 32-byte hash. | Made by `Chain`, by `Digest.genesis` or by `Digest.parse`. | Clone. |
| `HmacKey` | The secret key of an HMAC chain. | Made only by `HmacKey.new`. It has no `Show` and no `Eq`, so it is never printed or compared by accident (**JRN-4**). | Moves. |
| `Integrity` | The hash function of a chain: SHA-256, or HMAC-SHA-256 with a key. | One value for all records of one journal. A journal that was written with one value does not verify with the other (**JRN-3**). | `Hmac` owns the key. |
| `JournalRecord` | One stored event. `seq` is the number, from 1. `prev` is the hash of the record before it. `hash` is the hash of this record. `payload` is the text of `encode_event`. | The fields follow **JRN-1** and **JRN-2**. | Owns its fields. |
| `SnapshotRecord` | One stored snapshot. `seq` is the number of the last event in it. `head` is the hash of that event. `payload` is the text of `snapshot`. | The hash follows **JRN-9**. | Owns its fields. |
| `Position` | The end of a journal: the last number and its hash. | `Position { last: 0, head: Digest.genesis() }` is an empty journal. | Clone. |
| `JOURNAL_FORMAT` | The number of the record format, 1. | The line of a record holds it (**JRN-5**). | Constant. |
| `MAX_ID_LEN`, `MIN_KEY_LEN`, `MAX_PAYLOAD_LEN` | The limits of an id (128), of an HMAC key (16 bytes) and of a payload (1 MiB). | None. | Constants. |
| `PersistenceId.new` | Checks an id. | **PER-1**. | Borrows the name. |
| `PersistenceId.name` | Gives the text of the id. | None. | Borrows the id. |
| `Digest.genesis` | The hash before the first record: 32 zero bytes. | It cannot fail. | Returns a new value. |
| `Digest.hex`, `Digest.parse` | Write a digest as text and read it. | **JRN-6**. | Borrow. |
| `HmacKey.new` | Makes a key. | **JRN-4**. | Borrows the bytes. The key keeps its own copy. |
| `Chain.link` | Makes the record that follows `prev`. | **JRN-1**. Pure. | Moves the payload into the record. |
| `Chain.check` | Checks one record against the hash before it. | **JRN-3**. Pure. | Borrows. |
| `Chain.verify` | Checks a run of records from `start`, and gives the new end. | **JRN-2**, **JRN-3**, **JRN-8**. Pure. | Borrows. |
| `Chain.snapshot`, `Chain.check_snapshot` | Make a snapshot record and check it. | **JRN-9**. Pure. | As `link` and `check`. |
| `JournalRecord.schema` | Reads the number `v` of the payload. | **JRN-7**. | Borrows. |
| `RecordLine.encode`, `RecordLine.decode` | The text line of the file store. | **JRN-5**. | Borrow. `decode` gives an owned record. |

Rules of the chain and the records:

- **JRN-1** The hash of a record is `H(input)`. `H` is SHA-256 for `Integrity.Sha256`, and HMAC-SHA-256 with the key for `Integrity.Hmac`. `input` is these bytes in order: the ASCII text `actors4blood.journal.1`; the length of the id as 8 bytes, big-endian, and the bytes of the id; `seq` as 8 bytes, big-endian; the 32 bytes of `prev`; the UTF-8 bytes of `payload`, exactly as stored. `Chain.link` gives a record with this `hash`. A change of one input gives another hash. The payload bytes are never changed, trimmed or normalized, so a migration in memory (DRV-18) never changes a hash.
- **JRN-2** The first record of a journal has `seq` 1 and `prev` equal to `Digest.genesis()`. Each next record has `seq` one above the record before it, and `prev` equal to that record's `hash`. `Chain.verify` of an empty run gives `start`. Otherwise it gives the last number and the last hash.
- **JRN-3** `Chain.check` and `Chain.verify` return `Err(Corrupt { seq })` for the first record with a wrong `hash`, a wrong `prev`, a wrong `seq`, or a wrong id. A change of the payload, the id, the number or the order of any record, or a removed record inside the journal, gives `Corrupt` at that number. A chain that was made with `Integrity.Sha256` does not verify with `Integrity.Hmac`, and the other way round. With a key, a person who does not have the key cannot make a record with a valid hash, so the person cannot repair the chain after a change. Without a key, SHA-256 finds a change by accident or by a person who does not rewrite the later records. A person who rewrites all later records makes a valid chain. The hash compare uses `std.crypto.ct_eq`.
- **JRN-4** `HmacKey.new` gives `Err(InvalidKey)` for a key of less than 16 bytes. A key is never written in a journal, an event, a log or an error text. A journal that was written with a key is checked with the same key.
- **JRN-5** `RecordLine.encode` gives one line of JSON without a line break: `{"f":1,"id":"acct-1","n":7,"prev":"<hex>","h":"<hex>","p":"<payload as a JSON string>"}`. A line break in the payload is escaped. The file store writes the line and then `\n`. `decode` of a line gives the same record. A line that is not this JSON, or that has a field of the wrong type, gives `Corrupt`. A number `f` above `JOURNAL_FORMAT` gives `UnknownSchema { found, latest }`. Neither function panics.
- **JRN-6** `Digest.hex` writes 64 lower-case hex digits. `Digest.parse` reads exactly that form, and gives `Err(Corrupt { seq: 0 })` for any other text.
- **JRN-7** The payload of an event record is the text of `encode_event`, and it holds the schema version as `{"v":N,...}` (DRV-18). `JournalRecord.schema` reads `v` and gives `Err(Record { seq, error: Malformed })` when there is no number `v`. The journal stores a record with an old `v` as it is. Migration happens in memory when the record is read (DRV-18). The hash covers the stored text, so the chain holds after a migration. A snapshot payload has the same `v` (DRV-17).
- **JRN-8** The chain finds a change, but not the removal of the newest records. A journal with fewer records at the end is a valid chain. A caller that needs to find this keeps the `Position` that `Journal.verify` or `Persisted.Stored` gave, outside the journal, for example in the audit log (**AUD-7**). A later `Position` with a lower `last` shows a removed end.
- **JRN-9** The hash of a snapshot record is `H(input)` with the input: the ASCII text `actors4blood.snapshot.1`; the id as in **JRN-1**; `seq` as 8 bytes; the 32 bytes of `head`; the bytes of `payload`. `Chain.check_snapshot` gives `Err(Corrupt { seq })` for a wrong hash. With an HMAC key, a person without the key cannot change a snapshot to skip the checks of the journal.
- **JRN-10** `Chain.link` and `Chain.snapshot` give `Err(TooLarge { len, max })` for a payload above `MAX_PAYLOAD_LEN`. No record is made.

### 13.3 Stores (`store.blood`)

```blood
pub service JournalStore {
    fn append(records: Vec<JournalRecord>) -> () fails { JournalError }
    fn read(id: PersistenceId, from: u64, limit: u64) -> Vec<JournalRecord> fails { JournalError }
    fn repair(id: PersistenceId) -> u64 fails { JournalError }
    fn save_snapshot(snapshot: SnapshotRecord) -> () fails { JournalError }
    fn load_snapshot(id: PersistenceId) -> Option<SnapshotRecord> fails { JournalError }
}

pub layer JournalStore.Memory(): JournalStore

pub layer JournalStore.File(dir: str): JournalStore needs { std.sys.Fs }
```

| Item | Purpose | Preconditions and postconditions | Ownership |
|---|---|---|---|
| `JournalStore` | The interface of a backend. The store does not check hashes. `Chain` does. The store keeps the records as they are. | One writer for each id at one time (**PER-2**). | The store owns the records after `append`. `read` gives owned copies. |
| `JournalStore.append` | Stores a batch of records of one id. | **PER-2**. | Borrows the records. |
| `JournalStore.read` | Reads records. | **PER-3**. | Gives owned records. |
| `JournalStore.repair` | Drops a torn record at the end of a journal. | **PER-4**. | None. |
| `JournalStore.save_snapshot`, `load_snapshot` | Stores and reads the snapshot of an id. | **PER-5**. | As `append` and `read`. |
| `JournalStore.Memory` | A store in memory for tests of other packages. It has the same results as a real store (**PER-2** to **PER-5**). | It needs no handler. | Owns its records. |
| `JournalStore.File` | A store in the directory `dir`. | **PER-16**. Needs `std.sys.Fs`. | Owns its files. |

- **PER-1** `PersistenceId.new` accepts 1 to `MAX_ID_LEN` characters. Each character is an ASCII letter, a digit, `.`, `-`, `:` or `_`. The first character is not `.`. Any other name gives `Err(InvalidId)`. So an id is a safe file name, and it has no path separator, no `..` and no space.
- **PER-2** `append(records)` stores all records of the batch, or none. When it returns `Ok`, each record is durable (section 13.1). The records have the same id and consecutive numbers. The first number is one above the last stored number of the id, or 1 for a new id. Any other first number gives `Err(Conflict { expected, found })`, and nothing is stored. A crash during `append` leaves all of the batch, or none of it, after `repair`.
- **PER-3** `read(id, from, limit)` gives the records of the id with `seq >= from`, in order of `seq`, at most `limit`. An id without records gives an empty list. `read` never gives a torn record. A record in the middle that cannot be read gives `Err(Corrupt { seq })`. `limit` is at least 1.
- **PER-4** `repair(id)` drops a torn record at the end and gives the number of bytes that it dropped. A torn record is the last line of a file that does not end with `\n`, or that is not a record line (JRN-5). A file that ends with a complete record line is not torn, even when its hash is wrong. `repair` never drops such a line, and `read` or `Chain` then gives `Corrupt`. After `repair` the file ends with a complete line, and a later `append` continues after it. A store that cannot leave a torn record, as SQLite, gives 0.
- **PER-5** `save_snapshot` replaces the snapshot of the id as a whole. `load_snapshot` gives the last snapshot that was saved, or `None`. A crash while the snapshot is saved leaves the old snapshot, or no snapshot. It never leaves a half snapshot. A snapshot is a cache of the journal. The journal is the truth, and no store deletes events.
- **PER-16** The file store keeps the journal of the id in `<dir>/<id>.journal`, one record line for each record, and the snapshot in `<dir>/<id>.snapshot`. `append` opens the journal file with `std.sys.OpenHow.Append`, writes all lines of the batch with one write, flushes the data, and closes the file. The first `append` of an id also flushes the directory. The snapshot file is written with `std.sys.Fs.write_durable`, which writes a temporary file, flushes it, and renames it. `PER-1` keeps every path inside `dir`. A second process that writes the same id is not supported.

### 13.4 The journal writer (`journal.blood`)

```blood
pub const DEFAULT_QUEUE_CAPACITY: u64 = 256

pub const DEFAULT_BATCH_MAX: u64 = 64

pub struct JournalConfig { integrity: Integrity, queue_capacity: u64, batch_max: u64 }

pub struct Journal { }

pub enum Persisted {
    Stored { first: u64, last: u64, head: Digest }
    Failed { error: JournalError, payloads: Vec<str> }
}

pub struct Unstored { payloads: Vec<str>, error: JournalError }

pub struct JournalReport { batches: u64, events: u64, failed: u64, snapshots: u64, snapshots_failed: u64 }

pub fn JournalConfig.standard(move integrity: Integrity) -> JournalConfig

pub fn Journal.run<A: std.Portable + std.Storable + std.Shareable, R: ?Discard>(
    config: JournalConfig, id: PersistenceId, start: Position, target: actors4blood.Ref<A>, wrap: fn(move Persisted) -> A,
    body: |Journal| -> R from {},
) -> Result<(R, JournalReport), JournalError> needs { JournalStore, std.tasks.Tasks }

pub fn Journal.try_append(j: Journal, move payloads: Vec<str>) -> Result<(), Unstored>

pub fn Journal.try_snapshot(j: Journal, seq: u64, move payload: str) -> Result<(), Unstored>

pub fn Journal.verify(integrity: Integrity, id: PersistenceId) -> Result<Position, JournalError> needs { JournalStore }
```

| Item | Purpose | Preconditions and postconditions | Ownership |
|---|---|---|---|
| `JournalConfig` | The settings of a writer. `queue_capacity` is the number of requests in the queue. `batch_max` is the most events in one `append` call. | Both are at least 1. `Journal.run` gives `InvalidConfig` otherwise. | Owns the integrity value. |
| `DEFAULT_QUEUE_CAPACITY`, `DEFAULT_BATCH_MAX` | The defaults of `JournalConfig.standard`: 256 and 64. | None. | Constants. |
| `Journal` | The handle that a handler uses to store events. | Valid while the body of `Journal.run` runs. After it, a call gives `Closed`. | Copy. |
| `Persisted` | The message that the writer sends to the actor for one request. `Stored`: the records `first` to `last` are durable, and `head` is the hash of `last`. `Failed`: the records are not known to be durable. The payloads come back. | Exactly one for each accepted request (**PER-7**). | Moves the payloads. |
| `Unstored` | A request that the queue did not take, with the reason, and the payloads. | `Overloaded` or `Closed`. | Returns the ownership. |
| `JournalReport` | The counts at the end of a writer. | None. | Copy. |
| `JournalConfig.standard` | The configuration with the defaults. | It cannot fail. | Moves the integrity value. |
| `Journal.run` | Starts the writer of the id `id`, which continues after `start`, and runs `body` with the handle. | **PER-6**, **PER-7**. Post: `Ok((result, report))` after `body` has returned, the writer has stored every queued request, and the task has ended. | Borrows the configuration. `target` is a copy of a ref. |
| `Journal.try_append` | Puts a batch of event payloads in the queue. Never waits. | **PER-6**. | Moves the payloads. They come back in `Unstored`. |
| `Journal.try_snapshot` | Puts a snapshot in the queue. Never waits. | **PER-7**, **PER-13**. | Moves the payload. |
| `Journal.verify` | Reads the whole journal of the id, and checks the chain from the genesis hash. Checks the snapshot too. | **PER-15**. | Borrows. |

- **PER-6** `Journal.try_append` does not wait. It returns `Err(Unstored { payloads, error })` with the same payloads when the queue is full (`Overloaded`), or when the writer has ended (`Closed`). A batch of 0 payloads, or of more than `batch_max` payloads, gives `Err(Unstored)` with `InvalidConfig`. `JournalConfig` with a 0 value gives `InvalidConfig` from `Journal.run`, and starts no task. The call is safe in a handler (coding standard 23).
- **PER-7** The writer takes the requests in the order of the queue. For one request it makes the records with `Chain.link`, with the numbers from `last + 1`, and calls `JournalStore.append` once. It sends `Persisted.Stored { first, last, head }` only after `append` has returned `Ok`. It sends `Persisted.Failed` when `append` fails, with the payloads of that request. After a failure the writer stores nothing more. It sends `Failed` for each later request, and `Journal.run` ends with `Err`. So a number is never skipped, and a later request never becomes durable before an earlier one. The writer sends one `Persisted` for each accepted request, also at the end of the body. A snapshot request ends with a record for the journal (**PER-13**). The writer sends no message for it, and counts it in the report.
- **PER-15** `Journal.verify` reads the records with `JournalStore.read`, in batches of `REPLAY_BATCH`, and runs `Chain.verify` from the genesis hash. It gives the `Position` of the end, or the first `Corrupt`. When a snapshot exists, it checks `Chain.check_snapshot`, and that the record `snapshot.seq` has the hash `snapshot.head`. A snapshot that fails gives `Corrupt { seq: snapshot.seq }`.

### 13.5 Recovery (`recovery.blood`)

```blood
pub const REPLAY_BATCH: u64 = 256

pub struct Recovered<S> {
    state: S
    position: Position
    replayed: u64
    snapshot: Option<u64>
    snapshot_skipped: bool
    repaired: u64
}

pub fn Recovery.run<S, E>(
    integrity: Integrity, id: PersistenceId, move init: S,
    restore: fn(str) -> Result<S, actors4blood.RecordError>,
    decode: fn(str) -> Result<E, actors4blood.RecordError>,
    replay: fn(move S, move Vec<E>) -> S,
) -> Result<Recovered<S>, JournalError> needs { JournalStore }
```

| Item | Purpose | Preconditions and postconditions | Ownership |
|---|---|---|---|
| `REPLAY_BATCH` | The number of records that one `read` and one `replay` call take: 256. | None. | Constant. |
| `Recovered<S>` | The result of a recovery. `state` is the state. `position` is the end of the journal. `replayed` is the number of events that `replay` applied. `snapshot` is the number of the snapshot that was used. `snapshot_skipped` is true when a snapshot was refused. `repaired` is the number of bytes that `repair` dropped. | `position.last` is the number of the last event in `state`. | Moves the state. |
| `Recovery.run` | Rebuilds the state of one id. `init` is the state of an actor without events. `restore`, `decode` and `replay` are `Account.restore`, `Account.decode_event` and `Account.replay` of the derive, wrapped with `provide` (DRV-7). | **PER-8**. | Moves `init`. Moves each batch of events into `replay`. |

- **PER-8** `Recovery.run` does these steps in order. (1) `JournalStore.repair` drops a torn record. (2) `load_snapshot`. A snapshot is used only when `Chain.check_snapshot` passes, `restore` accepts it, and the record `seq` of the journal has the hash `head`. Otherwise the recovery ignores it, sets `snapshot_skipped`, and replays from the first event. The journal is the truth, so a bad snapshot never fails a recovery. (3) `read` the records after the snapshot in batches of `REPLAY_BATCH`. Before an event is applied, `Chain.check` passes for its record, and `decode` accepts its payload. (4) `replay` applies each batch in the order of the journal. It never runs a command handler (DRV-16). A record that fails gives `Err(Corrupt { seq })` or `Err(Record { seq, error })`. The recovery then stops, and `replay` has not seen that record or a later one. Events before it are already applied, but the recovery returns no state. The actor does not start on a journal that it cannot trust.
- The number of the next event is `position.last + 1`, and its `prev` is `position.head`. `Journal.run` starts from this `position`.

### 13.6 The persistent actor (`persisting.blood`)

```blood
pub const DEFAULT_STASH_CAPACITY: u64 = 64

pub struct PersistentConfig { snapshot_every: u64, stash_capacity: u64 }

pub struct Acked { first: u64, last: u64 }

pub enum CommandFailure<X> { Rejected { error: X }, NotAttached, Overloaded, Failed { error: JournalError } }

pub linear enum PersistentMsg<S, C, X> {
    Attach { journal: Journal, recovered: Recovered<S>, config: PersistentConfig }
    Command { cmd: C, ack: actors4blood.Reply<Result<Acked, CommandFailure<X>>> }
    Stored { outcome: Persisted }
}

pub struct Hooks<S, C, E, X> {
    decide: fn(S, move C) -> Result<Vec<E>, X>
    encode: fn(E) -> str
    replay: fn(move S, move Vec<E>) -> S
    snapshot: fn(S) -> str
}

pub linear struct Persisting<S, C, E, X> { }

pub fn PersistentConfig.standard() -> PersistentConfig

pub fn Persisting.detached<S, C, E, X>() -> Persisting<S, C, E, X>

pub fn Persistence.wrap<S, C, X>(move outcome: Persisted) -> PersistentMsg<S, C, X>

pub fn Persistence.handle<S, C, E, X>(
    move p: Persisting<S, C, E, X>, hooks: Hooks<S, C, E, X>, move msg: PersistentMsg<S, C, X>,
) -> Result<actors4blood.Next<Persisting<S, C, E, X>>, actors4blood.ActorError>

pub fn Persistence.dead_letter<S, C, X>(move msg: PersistentMsg<S, C, X>) -> ()
```

| Item | Purpose | Preconditions and postconditions | Ownership |
|---|---|---|---|
| `PersistentConfig` | The settings of one persistent actor. `snapshot_every` is the number of events between two snapshots, and 0 means no snapshot. `stash_capacity` is the number of commands that wait while events are stored. | `stash_capacity` is at least 1. | Copy. |
| `DEFAULT_STASH_CAPACITY` | The default stash: 64. | None. | Constant. |
| `Acked` | The answer to a command that succeeded. `first` to `last` are the numbers of its events. A command without events has `first = last + 1`. | The events are durable and applied. | Copy. |
| `CommandFailure<X>` | Why a command has no `Acked`. `Rejected`: `decide` gave the error `X`. `NotAttached`: no `Attach` yet. `Overloaded`: the stash is full. `Failed`: the store failed. | None. | Moves the error. |
| `PersistentMsg<S, C, X>` | The message of a persistent actor. `Attach` comes first. `Command` holds the command and its `Reply`. `Stored` holds the answer of the writer. | Linear, because it holds a `Reply`. | Moves. |
| `Hooks<S, C, E, X>` | The functions of the derive. `decide` is `Account.dispatch` (DRV-14, DRV-15), `encode` is `Account.encode_event`, `replay` is `Account.replay` and `snapshot` is `Account.snapshot`. The user wraps each one that has `needs` with `provide` (DRV-7). | A stored `fn` has no `needs`. | Copy of function values. |
| `Persisting<S, C, E, X>` | The state of the actor: the recovered state, the position, the command that waits for its events, and the stash. | Starts detached. | Linear. It moves through `handle`. |
| `PersistentConfig.standard` | No snapshot, and the default stash. | It cannot fail. | Returns a new value. |
| `Persisting.detached` | The first state of the actor, before `Attach`. It is the `init` of the spec. | Cannot fail. | Returns a new value. |
| `Persistence.wrap` | Turns `Persisted` into `PersistentMsg.Stored`. It is the `wrap` argument of `Journal.run`. | Captures nothing. | Moves the message. |
| `Persistence.handle` | The handler of the actor. The user wraps it in a stored `fn` that holds the `Hooks`. | **PER-9** to **PER-13**. | Moves the state and the message. |
| `Persistence.dead_letter` | The `dead_letter` function of the spec. | **PER-17**. | Moves the message. |

- **PER-9** `handle` keeps the order: decide, store, apply, ack. (1) For a `Command`, `decide(state, cmd)` gives events. (2) `encode` writes each event, and `Journal.try_append` queues the texts. The actor keeps the events and the `Reply`, and it takes no command until `Stored` arrives. (3) On `Stored { first, last, head }` the actor applies the events with `replay`, and updates its position. (4) It sends `Ok(Acked { first, last })` with `Reply.send`. So an ack means that the events are durable and applied. A crash between two steps has the effects of section 13.1. The model `specs/Journal.tla` checks the order and the recovery.
- **PER-10** The first message is `Attach`. It gives the journal handle, the `Recovered` value and the configuration. A `Command` before `Attach` gets `Err(NotAttached)`. While events wait for `Stored`, a `Command` goes to a stash of at most `stash_capacity` commands, in arrival order. A command above that gets `Err(Overloaded)`. After each `Stored` the actor handles the stash in order. No command is dropped and no `Reply` is left open.
- **PER-11** When `decide` gives `Err(error)`, the actor answers `Err(Rejected { error })`. It writes nothing, and the state does not change (DRV-15). When `decide` gives no events, the actor answers `Ok(Acked { first: last + 1, last })` without a write.
- **PER-12** When the writer sends `Persisted.Failed { error, payloads }`, the actor answers the waiting command with `Err(Failed { error })`. It answers each stashed command with `Err(Failed { error })` too. The state does not change, because the events were not applied. The handler returns `Err(ActorError)` with the reason `journal`, and supervision decides (ACT-3). A restart gives a detached actor. The program recovers again and sends a new `Attach`. The state of the store after a failure is unknown, so the actor never goes on with the old writer.
- **PER-13** After an ack, when `snapshot_every` is above 0 and the actor has applied `snapshot_every` or more events since the last snapshot, the actor calls `Journal.try_snapshot(journal, last, snapshot(state))`. The call does not wait. A snapshot that the queue refuses, or that the store fails to save, never fails a command. The report counts it (`snapshots_failed`). The next ack tries again.
- **PER-17** `Persistence.dead_letter` ends each `Reply` in the message with `Reply.cancel`, so `ask` fails with `Abandoned` (RPL-4). It never sends a value.
- The contract of `PersistentConfig.standard` and `JournalConfig.standard` is **PER-14**: no snapshot, stash 64, queue 256, batch 64.

### 13.7 Audit log (`audit.blood`)

```blood
pub const AUDIT_ID: str = "audit"

pub const AUDIT_FORMAT: u64 = 1

pub enum AuditFact {
    Core { record: actors4blood.EventRecord }
    Stored { id: PersistenceId, first: u64, last: u64, head: Digest }
    Recovered { id: PersistenceId, replayed: u64, snapshot: Option<u64>, head: Digest }
    Repaired { id: PersistenceId, dropped: u64 }
    SnapshotSkipped { id: PersistenceId, seq: u64 }
    Corrupt { id: PersistenceId, seq: u64 }
    Gap { dropped: u64 }
}

pub struct AuditEntry { seq: u64, fact: AuditFact }

pub struct AuditReport { entries: u64, gaps: u64, dropped: u64 }

pub struct Audit { }

pub layer EventSink.Audit: actors4blood.EventSink

pub fn AuditEntry.encode(entry: AuditEntry) -> Result<str, JournalError>

pub fn AuditEntry.decode(text: str) -> Result<AuditEntry, JournalError>

pub fn Audit.run<R: ?Discard>(
    config: JournalConfig, start: Position, body: |Audit| -> R from {},
) -> Result<(R, AuditReport), JournalError> needs { JournalStore, std.tasks.Tasks }

pub fn Audit.record(a: Audit, move fact: AuditFact) -> Result<(), JournalError>
```

| Item | Purpose | Preconditions and postconditions | Ownership |
|---|---|---|---|
| `AUDIT_ID`, `AUDIT_FORMAT` | The persistence id of the audit log, and the version of its entries. | The id is a valid `PersistenceId` (**PER-1**). | Constants. |
| `AuditFact` | One fact for the audit and the later visualization app (Q13). `Core`: an event of the core (EVT-1). `Stored`, `Recovered`, `Repaired`, `SnapshotSkipped` and `Corrupt`: facts of a persistent actor. `Gap`: `dropped` facts did not fit in the queue. | Names, ids, numbers and hashes only (**AUD-2**). | Owns its fields. |
| `AuditEntry` | A fact with its number in the audit log. | **AUD-4**. | Owns its fields. |
| `AuditReport` | The counts at the end of `Audit.run`. `entries`: the entries that were stored. `gaps`: the `Gap` entries. `dropped`: the facts that the queue refused. | None. | Copy. |
| `Audit` | The handle that puts facts in the audit queue. | Valid while the body of `Audit.run` runs. | Copy. |
| `EventSink.Audit` | An `EventSink` layer. It turns each core `EventRecord` into `AuditFact.Core`, and puts it in the queue of the running `Audit.run`. | **AUD-3**. | `record` borrows the record. |
| `AuditEntry.encode`, `AuditEntry.decode` | The payload text of an entry. | **AUD-1**, **AUD-2**, **AUD-6**. | Borrow. |
| `Audit.run` | Starts the writer of the audit log, which continues after `start`, and runs the body. | **AUD-5**. | As `Journal.run`. |
| `Audit.record` | Puts a fact in the queue. Never waits. | **AUD-3**. | Moves the fact. |

- **AUD-1** The audit log is a journal with the persistence id `audit`. It has the same records, the same hash chain (JRN-1 to JRN-3) and the same stores as the journal of an actor. `Audit.run` takes the `JournalStore` of its caller, so a program can keep the audit log in another store than the events. Its `Integrity` can be another value than the journal of the actors.
- **AUD-2** An entry holds names, ids, numbers, counts and hashes. It never holds the payload of a message or of an event, a snapshot, a key or a reply (EVT-3, DRV-19). `Stored` holds the numbers and the head hash of the events, and not the events.
- **AUD-3** `EventSink.record` and `Audit.record` never wait and never fail. When the queue is full, they count the fact in `dropped`. The writer then stores an entry `Gap { dropped }` before the next fact. No fact is lost without a count (Q17). `Audit.record` returns `Err(Closed)` after the end of `Audit.run`.
- **AUD-4** The writer numbers the entries 1, 2, 3 from `start.last + 1`, in the order in which the facts reached the queue. The core events of one system keep the order of their `seq` (EVT-1). A `Stored` fact of an actor comes after the `Persisted` message that the writer of the actor sent for it.
- **AUD-5** `Audit.run` returns after the body has returned and the writer has stored all queued entries. At most one `Audit.run` runs in one process. A second call gives `Err(Conflict { expected: 0, found: 1 })` and starts no task. The result has `entries`, `gaps` and `dropped`.
- **AUD-6** The text of an entry is `{"v":1,"n":<seq>,"fact":...}`. `decode` reads it. A number `v` above `AUDIT_FORMAT` gives `Err(UnknownSchema { found, latest })`. Invalid text gives `Err(Corrupt { seq: 0 })`. `decode(encode(e))` equals `e`.
- **AUD-7** A person checks the audit log with `Journal.verify(integrity, audit_id)`, and can keep the `Position` of the end outside the log (JRN-8). The later visualization and audit app reads the records with `JournalStore.read`. It decodes each payload with `AuditEntry.decode`.

### 13.8 Version (`version.blood`)

```blood
pub fn version() -> str
```

Gives the release of the package, `0.3.0`. The CI job `consumers` calls it from an external project. It does not fail.

### 13.9 What the model checks

The model `specs/Journal.tla` has one persistent actor and one journal. The steps of a command are `Write`, `Sync`, `Apply` and `Ack`. A crash loses the state and the file cache, and it can leave a torn record or a record that was written but not synced. `Recover` drops a torn record and loads the snapshot. `Replay` checks and applies the next record. `Tamper` changes or removes a record inside the journal. A hash is a tuple, so it stands for a perfect hash.

| Model property | Rule |
|---|---|
| `NoAckedLost`, `AckedSurviveRecovery`: an acked event is in the journal, and in the state after a recovery. | PER-2, PER-9 |
| `CaughtUp`, `AppliedIsPrefix`, `AppendOnly`: replay gives the events in journal order, and a durable record never changes. | PER-8, JRN-2 |
| `AtLeastOnce`: a durable event reaches the state at least once after each recovery. A crash sets the delivery count to 0. | PER-9 |
| `SnapshotIsDurablePrefix`: a snapshot holds only durable events. | PER-13, PER-5 |
| `TornOnlyAfterCrash`, `NoFalseAlarm`: recovery drops a torn record, and it does not stop on a journal that nobody changed. | PER-4, PER-8 |
| `ChangeBreaksChain`, `IntactKeepsChain`, `ChangedNeverReplayed`: a change breaks the chain, and a changed record is never replayed. | JRN-1, JRN-3 |

The model does not cover the removal of the newest records (**JRN-8**), a forger who knows the key, or two writers for one id.

## 14. Package `packages/actors4blood-persistence-sqlite`

A SQLite store for the journal (issue #42). Namespace `actors4blood_persistence_sqlite`. Version 0.3.0. It depends on the core package and on `actors4blood-persistence`. It implements the service `JournalStore` of section 13.3 as the layer `JournalStore.Sqlite`, and it changes no item of section 13.

The stub has no dependency on `pkg/bsqlite`. Blood 0.0.30 has `pkg/bsqlite` in the tag `v0.0.30` of `https://github.com/anomalyco/blood`, a SQLite 3 engine in pure Blood. A test project depended on it with `Dep { name: "bsqlite", source: .Git { url: "https://github.com/anomalyco/blood", tag: "v0.0.30", path: "pkg/bsqlite" } }`, and `blood check` passed. The implementation issue #45 adds this dependency, and `pkg/sql/sqlite` if it is useful. It needs no FFI (coding standard 15).

```blood
pub const SCHEMA_VERSION: u64 = 1

pub const DEFAULT_BUSY_TIMEOUT_MS: u64 = 5000

pub struct SqliteConfig { path: str, busy_timeout_ms: u64 }

pub fn SqliteConfig.standard(path: str) -> SqliteConfig

pub fn SqliteConfig.check(config: SqliteConfig) -> Result<(), actors4blood_persistence.JournalError>

pub fn Schema.sql() -> str

pub layer JournalStore.Sqlite(config: SqliteConfig): actors4blood_persistence.JournalStore needs { std.sys.Fs }

pub fn version() -> str
```

| Item | Purpose | Preconditions and postconditions | Ownership |
|---|---|---|---|
| `SCHEMA_VERSION` | The `user_version` of the database, 1. | **SQL-1**. | Constant. |
| `DEFAULT_BUSY_TIMEOUT_MS` | The default wait for a database lock: 5000 ms. | None. | Constant. |
| `SqliteConfig` | The path of the database file, and the wait for a lock. | **SQL-6**. | Owns the path. |
| `SqliteConfig.standard` | The configuration with the default wait. | It cannot fail. | Borrows the path. |
| `SqliteConfig.check` | Checks a configuration. | **SQL-6**. | Borrows. |
| `Schema.sql` | The SQL text that makes the tables. | **SQL-1**. Pure. | Returns a new value. |
| `JournalStore.Sqlite` | The store layer for one database file. | **SQL-2** to **SQL-5**. Needs `std.sys.Fs`. | Owns the connection. |
| `version` | The release of the package, `0.3.0`. | None. | None. |

- **SQL-1** `Schema.sql` makes the table `journal(id, seq, prev, hash, payload)` with the key `(id, seq)`, and the table `snapshot(id, seq, head, hash, payload)` with the key `id`. It sets `PRAGMA journal_mode = WAL`, `PRAGMA synchronous = FULL` and `PRAGMA user_version = 1`. The text uses `IF NOT EXISTS`, so it can run again.
- **SQL-2** `append` writes the whole batch in one transaction. It is durable when the commit returns, because `synchronous` is `FULL` (section 13.1). The store offers no mode with a weaker setting, because such a commit can be lost after a power failure.
- **SQL-3** A record whose `(id, seq)` exists, or whose `seq` is not one above the last stored number, gives `Err(Conflict { expected, found })`. The transaction is rolled back, and it stores nothing (PER-2).
- **SQL-4** `read` gives the rows in the order of `seq`. `repair` gives 0, because a transaction leaves no torn record (PER-4).
- **SQL-5** `save_snapshot` replaces the row of the id in one transaction. A crash leaves the old row (PER-5).
- **SQL-6** `SqliteConfig.check` gives `Err(InvalidConfig)` for an empty path, and for a `busy_timeout_ms` of 0. The layer waits at most `busy_timeout_ms` for a lock, and then gives `Err(Io)`. A database with a `user_version` above `SCHEMA_VERSION` gives `Err(UnknownSchema { found, latest })`. One process writes one database file. A second writer is not supported.
- **SQL-7** The layer passes the same store tests as `JournalStore.Memory` and `JournalStore.File` (PER-2 to PER-5). The implementation issue #45 runs one shared test suite on all three layers.
