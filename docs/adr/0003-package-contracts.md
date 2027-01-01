# ADR 0003: Package contracts before the implementation

Date: 1 January 2027. Status: accepted.

## Context

The owner decided on 1 January 2027: contracts and logic first, then code module by module. Issue #17 writes `docs/contracts.md` and Blood stubs that compile. Issues #3 to #11 then implement each module against the contracts.

## Decision

- `docs/contracts.md` is the contract of the public items of `packages/actors4blood`, `packages/actors4blood-testkit` and `bench`.
- The stubs return a typed `NotImplemented` error or an equivalent typed result. They do not panic and do not trap. `scripts/check_repo.py` refuses `assert`, `panic`, `todo`, `unimplemented`, `unreachable`, `abort` and `unwrap` in library code.
- `Ref<M>` is a copy handle. `Reply<R>` and `System` are linear. `Shared<T>` and `Chunked<T>` are linear.
- A message that the library cannot deliver returns to the caller inside the error. `tell` waits for space. `try_tell` does not wait.
- Supervision has the directives restart, stop and escalate. An escalation is an event in v0.1. There is no parent actor.
- A handler is a stored function value. It has no `needs`. This is a known limit of Blood 0.0.30 for stored functions.
- `scripts/check_contracts.py` compares the `pub` items of the source with `docs/contracts.md`, checks that every rule has a contract test, and checks the signature-set hash below.

## Signature set

The hash covers every public signature and the public fields and variants of public structs and enums. It does not cover `priv` fields or the stub marker variant `NotImplemented`.

A change of a public signature changes the hash. The change then needs a new ADR that records the new hash. The check looks at the newest ADR that has a `Signature set:` line.

Signature set: 725f93909c45ea79bcd36b35af89e0a07c6836b91e079caaf20aa512e3387ce5

## Consequences

- An implementation issue keeps the signatures. It changes bodies, private fields and tests.
- The implementation issue removes the marker variant `NotImplemented` and the tag `[pending]` of its contract tests.
- If an implementation needs another signature, the issue adds an ADR first.
