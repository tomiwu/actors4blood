# ADR 0007: Type bounds of `Shared<T>`, `Chunked.release`, and a benchmark gate that does not depend on the machine

Date: 1 January 2027. Status: accepted. Changes the signatures of ADR 0003 for `sharing` and `bench`.

## Context

Issue #7 implements `Shared<T>` and `Chunked<T>` and adds benchmarks against copying.

- `std.sync.Shared<T>` accepts only a `T` with `std.Portable + std.Shareable`. The signatures of ADR 0003 have no bounds.
- `Chunked<T>` is linear, and `finish` was the only function that consumed it. An actor that stops can lose a part. `finish` then always refuses, and the owner cannot end the value.
- Blood 0.0.30 cannot split the allocation of a `Vec` into owned parts without unsafe code. `std.tasks.par_for_chunks_mut` lends slices to tasks. A slice cannot go into a message.
- The benchmark gate compared the time with a stored time and had a limit of 20%. On one machine, the median time of the same benchmark changed by up to 66% between 8 runs. CI runs on other machines than the one that stores the baseline. The allocations and the heap bytes were equal in all 8 runs.

## Decision

- `Shared.new`, `share`, `with` and `release` have the bounds `T: std.Portable + std.Shareable`.
- `Shared.share` fails with `CountOverflow` at 2^61 handles. `std.sync.Shared` traps at 2^62.
- `Chunked.release` gives up a `Chunked` in every state.
- `Chunked.split` moves the elements of parts 1, 2 and so on to new allocations. Part 0 keeps the allocation of the buffer, and `finish` appends the other parts to it. No element is cloned.
- `bench` has 17 new benchmark functions: copy, move, `Shared<T>`, `Chunked<T>` and copied parts.
- The job `bench` fails when the allocations or the heap bytes of a benchmark are more than 20% above the baseline. A hidden copy of a buffer allocates, so the gate finds it on every machine.
- The job `bench` also fails when a benchmark of the list `faster_than` is not faster than its copying benchmark in the same run. The stored time is information only.

## Signature set

Signature set: 7e52f5229114293855f8c91b38b3c092fa56a1af15d3c891a420d5a6d0fa3f1e

## Consequences

- A move and a `Shared<T>` handle take the same time for each buffer size.
- For elements that own memory, `Chunked<T>` was 18 to 37 times faster than copied parts in 4 runs. For plain numbers it is usually slower than copied parts, because Blood moves the elements one by one and a copy uses a block copy. It then uses 57% of the heap bytes of copied parts for 1 KiB, and 38% for 64 KiB and 1 MiB.
- The gate does not find a time regression that keeps the allocations and stays faster than copying. A time limit needs a machine that only runs benchmarks.
