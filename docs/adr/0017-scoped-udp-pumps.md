# ADR 0017: Udp.bind takes the body of the program as a closure

Date: 2 January 2027. Status: accepted. It changes public items of `actors4blood-net` (issue #40).

## Context

ADR 0016 explains that a pump task belongs to a `scope` and cannot outlive the call that starts it. The UDP adapter has the same limit. `Udp.bind` cannot return a `UdpSocket` and leave the reader and writer pumps running.

## Decision

- `Udp.bind` takes `body: |UdpSocket| -> R from {}`. It runs the reader pump and the writer pump while `body` runs, and stops them when `body` returns. It returns `Result<(R, NetReport), NetError>`.
- `UdpSocket` is a `Copy` handle with the port and the write queue. `UdpSocket.close` goes away. The report comes from the end of `Udp.bind`.
- The codec is a `move` parameter, because the pumps own it. `A`, `M` and `C` are `std.Shareable`, because the pumps share them.
- The reader calls `recv_from` on a socket from `std.sys.bind_udp`. The writer calls `send_to` on the same socket, so one socket talks to many peers. `dial_udp` is not used, because it fixes one peer.
- One datagram is one message. A datagram is at most 65507 bytes. A larger message gives `FrameTooLarge` on send. The write queue has `DEFAULT_OUT_CAPACITY` datagrams.
- A datagram that the codec refuses, that the target refuses, or that is longer than 65507 bytes, is counted in `NetReport.refused`. The reader goes on.
- `NetError.NotImplemented` goes away, because no stub is left in the net package.

## Signature set

Signature set: ced66a4693332eeadf1e0aafc3f0cb0856155083772f6128826ae90c7310827e

## Consequences

- A program starts the UDP socket inside a closure, as it starts TCP.
- A test that uses a loopback socket needs `std.tasks.PoolTasks` and the real `std.sys.Net.Live`. It binds 127.0.0.1 with port 0.
