# ADR 0024: v0.3 contracts for persistence, the SQLite store and the audit log

Date: 2 January 2027. Status: accepted. Adds two packages. It changes no signature of the packages of ADR 0003 to ADR 0023.

## Context

Issue #42 defines the v0.3 contracts before the v0.3 code (PRD decision of 1 January 2027). The packages are `actors4blood-persistence` and `actors4blood-persistence-sqlite`. The derive design (ADR 0020) gives the event records, the snapshots and the schema version. Blood 0.0.30 limits the design:

- A stored `fn` carries no `needs` and captures nothing (ADR 0012). A handler cannot write a file, and `init` cannot hold a journal handle.
- A trait method and a service operation cannot have `needs`. Only a `layer` can (`blood guide effects`). A layer of an external package lives in the namespace of that package. So the layer of the SQLite package is `JournalStore.Sqlite` in `actors4blood_persistence_sqlite`.
- `std.sys.Fs.write_durable` replaces a whole file. It is right for a snapshot. A journal grows by appending with `OpenHow.Append` and a flush.
- `std.crypto` (SHA-256, HMAC-SHA-256, `ct_eq`) is pure Blood and not audited in 0.0.30.

## Decision

- Event sourcing as in Akka Persistence (Q14). A command gives events, the events are stored, then applied, then acked. Replay applies only events (DRV-16).
- The journal writer is a scoped task, as the pumps of ADR 0016. `Journal.run` holds `needs { JournalStore, std.tasks.Tasks }`. A handler calls `Journal.try_append`, which never waits. The writer sends a `Persisted` message back. The first message of a persistent actor is `Attach`, because a stored `fn` cannot capture the journal handle.
- A store is a service, `JournalStore`, with the layers `Memory`, `File` and (in the SQLite package) `Sqlite`. Another database is another layer in another package. This is the plugin interface.
- Each record holds the hash of the record before it. The hash is SHA-256, or HMAC-SHA-256 with a key, over the id, the number, the previous hash and the exact payload bytes (JRN-1). The payload is the text of `encode_event`, with the schema version `v` (JRN-7). The chain finds a change. It does not find a removed end, so the caller keeps the head (JRN-8).
- An event is durable when `append` has returned. A command is acked after its events are durable and applied. A durable event is replayed at least once after each recovery. No exactly-once is promised (section 13.1 of the contracts, Q17). `specs/Journal.tla` checks these rules, a torn record, a snapshot and a changed record. The seeded bugs are in `specs/mutations.txt`.
- A snapshot is a cache. The journal is the truth. A bad snapshot gives a full replay. No store deletes events (PER-5, PER-8).
- The audit log is a journal with the id `audit`. It holds names, ids, numbers and hashes, and never content (AUD-2). A full queue is counted and shown with a `Gap` fact (AUD-3).
- JSON is the first codec (Q15). The derive writes the JSON. A protobuf payload needs a new `JOURNAL_FORMAT` and a new ADR.
- The SQLite stub has no dependency on `pkg/bsqlite`. The implementation issue #45 adds the Git dependency that the issue checked on 2 January 2027.
- Each package has a stub that returns `NotImplemented` and a contract test skeleton. A test of a rule that is not implemented ends with `[pending]`. `PersistenceId.new`, `Digest.genesis`, `Digest.hex`, the standard configurations and `Schema.sql` are real code with real tests, because they cannot fail and have no effect.

## Alternatives

- A trait for the store. It cannot have `needs`, so a file store could not write.
- A write in the handler. A stored `fn` has no `needs`.
- A weaker SQLite setting (`synchronous = NORMAL`). A commit can then be lost after a power failure, and the rule PER-2 would not hold.

## Signature set

Signature set: de3700b02eabf06ae2adb488799d069f95994c0bffa4cccb2bd69f63bab0e489

## Consequences

- The issues #43 to #47 replace each pending test with the real check and remove `[pending]`.
- The issue #46 must prove that a writer task started by `Journal.run` can call the store layer, and that `wrap` can be a generic function with fixed type arguments. If it cannot, it writes an ADR that moves the writer into a closure of the program.
- The issue #47 must prove that a layer of `EventSink` can reach the queue of `Audit.run`. The design uses one process-wide queue, so at most one `Audit.run` runs (AUD-5).
- The issue #44 must show that one `write` in append mode, followed by a flush, leaves only a torn last line after a crash (PER-4). The file store tests use `std.sys.MemFs` and a fake that cuts a write.
