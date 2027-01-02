# ADR 0011: Comparison with pulse and plain channels, and a time gate that uses one thread

Date: 2 January 2027. Status: accepted. Adds the public item `main` to the package `bench` (ADR 0003, ADR 0007).

## Context

Issue #11 (Q21) compares actors4blood with pulse and with plain channels, and fails CI on a regression above 20%.

- pulse (commit 38cfe56, release 0.6.0) builds on Blood 0.0.30 as a Git dependency with the grant `.Scheduler`. Its own tests do not build on 0.0.30 (`priv impl` in `lib_tests.blood`). The workspace does not run them.
- A function `bench_*` of `blood bench` cannot use `needs`. A real system needs `std.tasks.PoolTasks`, and only `main` provides real handlers. The comparison is thus a program, `bench.main`, and not a set of `bench_*` functions.
- ADR 0007 measured up to 66% change of one time on one machine. The threaded runs of the comparison vary like this too. Over 6 runs on one machine, the median of 9 repeats of `ask` for actors4blood went from 4,777 ns to 14,230 ns. The same measure of `tell` for plain channels went from 42 ns to 188 ns. The wake-up of a thread decides the time.
- A run on `std.tasks.Tasks.Deterministic` handles every message on the caller, with no thread. The best of 15 repeats changed by 5% for `tell_inline` (519 to 545 ns) and by 13% for `many_inline` (707 to 803 ns) over 5 runs. A fixed loop of the same run changed by 5%.

## Decision

- `bench` depends on pulse with `.Git { url, rev }`, pinned to commit 38cfe56e596004351f4e5617a311ed11f909d09c, and `package.lock` pins the content. `Dep` has `caps: [.Scheduler]`.
- `bench.main` is the only new public item. It runs `tell`, `ask` and `many` for actors4blood, pulse and plain channels on `PoolTasks`. It then runs `tell_inline` and `many_inline` for actors4blood, and `tell_inline` for plain channels, on `Tasks.Deterministic`. It prints one JSON report with `ok`, `yardstick_ns` and the results. A result is the best of its repeats, in nanoseconds for one message.
- The scenario functions are `priv`. pulse has no inline run, because its pool needs threads.
- The job `bench` gates only `tell_inline/actors4blood` and `many_inline/actors4blood`. Each must stay within 20% of the baseline time multiplied by `yardstick_ns` of this run divided by `yardstick_ns` of the baseline. The yardstick is a fixed loop of 5,000,000 xorshift steps, so a slower machine gets a larger limit. A slowdown above 20% fails the job.
- The threaded times, and the times of pulse and plain channels, are stored in `bench/baseline.json` and printed. They do not gate. The job still fails when a run loses a message, when a result has no baseline value, or when a baseline value did not run.
- The ask latency has no inline run: with `Tasks.Deterministic`, `Ref.ask` in `body` ends with `Timeout` (section 3.5 of `docs/contracts.md`). It is measured with real threads and does not gate.
- The existing gate of ADR 0007 (heap values, `faster_than`) stays.

## First measurement

The baseline was written on one machine with 8 cores, with `scripts/bench.sh --update`. Times are nanoseconds for one message. Targets come after this measurement (Q21).

| Scenario | actors4blood | pulse | plain channels |
|---|---|---|---|
| `tell` (1 sender, 1 actor, 2 workers) | 2,389 | 43 | 54 |
| `ask` (answers one after the other) | 10,223 | 643 | 842 |
| `many` (1,000 actors, 4 workers) | 3,913 | 181 | 528 |
| `tell_inline` (one thread) | 526 | none | 51 |
| `many_inline` (2,000 actors, one thread) | 839 | none | none |

actors4blood is 12 to 55 times slower than pulse and plain channels in these runs. The tell path costs about 500 ns on one thread. This is the reference for later work on speed.

## Signature set

Signature set: 6cd41e035a422d7e28526b31b196af9ba88de437f0bedb65908bea4c664f1031

## Consequences

- A change of the runtime that makes the tell path or the delivery to many actors more than 20% slower on one thread fails the job `bench`. A check with a slowdown of 150 ns for each message made `tell_inline` 761 ns against a limit of 518 ns, and the job failed.
- A regression that shows only with real threads, for example in `ask`, is not found by the gate. The log of the job shows the numbers.
- The baseline time comes from one machine. If the CI machine is much different in the ratio of a thread hand-over to plain speed, the inline times can need a new baseline from the CI log: run `scripts/bench.sh --update` there.
- `blood check`, `blood test` and `blood build` fetch pulse from GitHub once. The unit tests use no network.
