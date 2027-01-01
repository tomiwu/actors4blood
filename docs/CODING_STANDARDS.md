# actors4blood coding standards

Scope: all Blood code in this repository. Use Blood 0.0.30 and the standard `package.blood` manifest. These standards follow the standards of crap4blood.

## 1. Design

1. **Keep each concern in its own file.** For example: `system`, `context`, `refs`, `mailbox`, `supervision`, `sharing`, `events` and `codec`. Reason: a change then touches a small part of the code.
2. **Keep each package small.** A package holds one concern group. A user imports only the packages that the user needs. Reason: Q20.
3. **Model the domain with structs and enums.** Use `Option` for a value that can be absent. Reason: the compiler finds mix-ups.
4. **Use a trait or a service only when there are two or more real implementations, or when a test needs a replacement.** The codec interface and the event sink are such cases. Reason: an abstraction has a cost.
5. **Keep side effects at the edge.** Only `main` in an example or a program provides real handlers (`provide`). All library code is pure or declares its effects with `needs` and `fails`. Use Blood services and effect declarations. Do not pass effect wrappers. `scripts/check_repo.py` checks these rules. Reason: pure code is predictable.
6. **Write a unit test for each rule.** Put tests for `src/x.blood` in `src/x_tests.blood`. A test can provide in-memory or fake handlers. A test never provides a real host handler (`std.sys.Host`, `std.sys.SystemFs`). Reason: small tests find the exact failure.
7. **Add a dependency only when the PRD names it.** First-party Blood packages are allowed, for example `std.json` or `pkg/verify`. Reason: the packages stay simple to build.

## 2. Blood code

8. **Start each file with the namespace of its package**, for example `namespace actors4blood`. Mark public items `pub` and internal items `priv`. Reason: the visibility is explicit, and a fetched package must declare its namespace.
9. **Use the least access for parameters.** A bare parameter reads. `mut` changes. `move` takes ownership. Messages and replies move. Reason: the caller sees what the function does.
10. **Clone or copy only when necessary.** Use a borrow when a borrow is sufficient. Use `Shared<T>` for read-only data that many actors read. Reason: unnecessary copies cost time and memory.
11. **Report errors with typed `fails` values.** Use an enum or a struct for errors. Propagate errors with `?`. Reason: errors stay visible in types, and supervision can handle declared errors.
12. **Do not hide an error with a default value.** Use `??` only when the default is correct for the domain. Do not drop a message silently. Reason: a lost message breaks the delivery guarantee.
13. **Write functional code.** Use small pure functions with names that explain what they do. Use comprehensions, `map`, `filter`, `fold`, `count`, `match` and `?` where they make the code shorter and clear. Do not build a collection with a mutable accumulator and a loop when one of these forms is shorter. A loop is acceptable for a scanner or another algorithm when the functional form is longer or less clear. Reason: the code is short and has fewer states.
14. **Use `defer` to remove temporary resources.** Reason: cleanup also occurs after an error.
15. **Do not use unsafe code or FFI.** Reason: the library does not need them.
16. **Keep the CRAP score of every function below 6.** Write small functions with few branches and good test coverage. Reason: the CI job `crap` enforces this.
17. **Do not disable a lint rule to pass a check.** Fix the code. Reason: the rules protect the code.
18. **Give an explicit result type to every public function.** Reason: the interface is clear.
19. **Run external commands with argument lists.** Do not use a shell. Reason: paths and arguments cannot become shell commands.
20. **Keep comments to a minimum.** Write a comment only when the reason is not obvious from the code. `scripts/check_repo.py` stores the maximum number of comment lines for each file. Reason: code that is clear does not need a comment, and an old comment misleads.
21. **Use as few lines as possible.** Do not add a wrapper that only passes its arguments to another function. Do not join unrelated statements onto one line only to reduce the line count. Reason: short code is easier to read.
22. **Model choices with enums and structs.** Do not use flags, magic numbers or strings for a choice. Reason: the compiler finds a missing case.
23. **Do not block in a handler.** Slow work goes to the blocking execution context and sends a message back. Reason: a slow handler delays the other actors on its worker.

## 3. Layout of text

Blood has no formatter. Use four spaces for indentation and LF line endings. Keep lines at or below 120 characters when this is practical. Write all code, comments and documents in English.

## 4. Checks

| Check | Command |
|---|---|
| Types and ownership | `blood check` |
| Lint | `blood lint` |
| Tests | `blood test` |
| Repeated core tests | `scripts/repeat-tests.sh` (finds a test that depends on the timing) |
| Contracts | `python3 scripts/check_contracts.py` (also run by `scripts/check_repo.py`) |
| Build | `blood build <example>.main --release` |
| CRAP | `scripts/crap.sh` (crap4blood, threshold 6) |
| Benchmarks | `scripts/bench.sh` |
| Consumers | `scripts/consumers.sh` |
| Model | `bash scripts/model.sh` (TLC on `specs/*.tla`, and on each seeded bug in `specs/mutations.txt`) |
| All checks | `bash scripts/precommit.sh` |

## 5. Errors in the process

When you find an agent error, fix the error. Then add a check at the earliest point that catches the same class of error. Show that the check fails without the fix and passes with the fix. Record the check in the pull request description.
