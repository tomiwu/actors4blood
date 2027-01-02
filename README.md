# actors4blood

actors4blood is an actor library for the [Blood](https://blood-lang.org) programming language.

Status: in development. There is no release yet. See [docs/PRD.md](docs/PRD.md) for the plan, [docs/overview.md](docs/overview.md) for the design and [docs/contracts.md](docs/contracts.md) for the package contracts.

## Goals

- Typed actors with moved messages and a linear reply, so a lost message does not compile.
- Bounded mailboxes and supervision of declared errors.
- Actors that run in parallel on named execution contexts.
- Later versions add streams, network adapters, agents, persistence and telemetry.

## Example

[examples/hello-actors](examples/hello-actors/README.md) is a small program with a counter and a supervised worker.

## Requirements

- Blood 0.0.30
- Clang 16 or later

## Checks

`bash scripts/precommit.sh` runs the same checks as CI, in the same order: `check`, `lint`, `test`, `build`, `crap`, `bench`, `consumers` and `model`. In CI, the job `gate` succeeds only when every CI job succeeds. Branch protection on main requires only `gate` (`scripts/protect-main.sh`).

## License

This repository is public because actors4blood is a generic library. It is available under the [MIT license](LICENSE).
