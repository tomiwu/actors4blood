# Hello actors

This example shows how to use actors4blood with two actors:

- The counter receives two `Increment` messages with `tell`. It answers a `Get` message from `ask`.
- The worker adds lists of numbers. An empty list causes a declared error. The supervisor restarts the worker, and the worker then processes the next list.

The program depends on `packages/actors4blood`. Its tests also use `packages/actors4blood-testkit`.

## Run

Install Blood 0.0.30 and Clang 16 or later. Run these commands from the root of the repository:

```sh
blood pkg fetch
blood run --release hello_actors.main
```

To run the tests of this example:

```sh
blood test hello_actors
```

## Expected output

```text
Counter: 5
Worker total before the failed job: 5
Worker total after restart: 0
Worker total after the next job: 60
Stopped actors: 2
Dead letters: 0
```

The counter receives 2 and 3. The worker first adds 5. The next job is an empty list, so the worker fails.
The restart sets the worker total to 0. The worker then adds 10, 20 and 30.
The runtime does not send a failed message again.

The program prints the output after the system stops. `System.run` stops all actors and workers before it returns ([main.blood, line 106](src/main.blood#L106)).

## What to look at

- **Move:** [main.blood, lines 65-66 and 76-77](src/main.blood#L76-L77) move a list of numbers to the worker without a copy. The sender cannot use the list after the move. [counter.blood, lines 12-13](src/counter.blood#L12-L13) show that a handler takes its state and its message by move.
- **Reply:** [main.blood, lines 51-54](src/main.blood#L51-L54) ask the counter for its value. The counter uses the linear `Reply` once ([counter.blood, lines 8-10](src/counter.blood#L8-L10)). If the actor cannot handle a message, [counter.blood, lines 22-28](src/counter.blood#L22-L28) cancel the reply.
- **Supervision:** an empty job returns a declared error ([worker.blood, lines 15-20](src/worker.blood#L15-L20)). [worker.blood, lines 33-40](src/worker.blood#L33-L40) restart the worker, at most 3 times in 60 seconds.
