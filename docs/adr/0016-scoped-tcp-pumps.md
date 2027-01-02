# ADR 0016: Tcp.serve and Tcp.connect take the body of the program as a closure

Date: 2 January 2027. Status: accepted. It changes public items of `actors4blood-net` (issue #39).

## Context

The contract of section 10 left one open item. A pump task must outlive the call that starts it, and it must keep the handler of `std.sys.Net`. In Blood 0.0.30 a `fork` belongs to a `scope` and the scope joins on exit. A task cannot outlive its scope. So `Tcp.serve` cannot return a `Listener` and leave the accept loop running. The contract said that the implementation issue then writes this ADR.

The compiler also refuses some shapes. Each refusal was found with a small test.

- A `fork` inside a `fork` cannot capture a `fn` parameter such as `wrap` (`worker_violation`).
- A closure parameter that a function uses after a `fork` in a loop is "already moved" (`UseUninit`).

## Decision

- `Tcp.serve` and `Tcp.connect` take `body: |Listener| -> R from {}` and `body: |Connection| -> R from {}`. They run the pumps while `body` runs, and stop them when `body` returns. They return `Result<(R, NetReport), NetError>`.
- `Listener` is a `Copy` struct with the port. `Listener.close` goes away. The report comes from the end of `serve`.
- `Connection` keeps its framing, so `try_send` can encode on the caller.
- The codec is a `move` parameter, because the pumps own it. `A`, `M` and `C` are `std.Shareable`, because the pumps share them.
- `Tcp.serve` keeps a pool of `max_connections` connection tasks, and forks them with a recursive function, one `scope` for each task. The accept loop hands each accepted socket to the pool through a channel. A connection task reads in its own thread and forks one writer task. The target gets each message from the task that reads, so the pump keeps a refused message (NET-8).
- `Udp.bind` is not part of this change. Its stub signature stays until its own issue.

## Signature set

Signature set: 202c77913b7086ea376d4e7ee7f3dc070b2bf4e97d5943050322b97c4d64e451

## Consequences

- A program starts the server or the client inside a closure. The closure result cannot hold a borrow of what it captured.
- A test that uses a loopback socket needs `std.tasks.PoolTasks` and the real `std.sys.Net.Live`. It binds 127.0.0.1 with port 0.
- The pool holds at most 100 tasks, so the stack depth of the recursion is small.
