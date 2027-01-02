# ADR 0018: Waited is not sealed to the streams package

Date: 2 January 2027. Status: accepted. It changes a public item of `actors4blood-streams` (issue #82).

## Context

`Waited` was `pub linear enum`. Blood seals the variants of a `linear` enum to its own package. A user outside the package could not match `Done` or `Pending`. The compiler reported `privacy_violation: Done is sealed to its own package`. The tests inside the package did not see this.

## Decision

- `Waited` is `pub enum`. The `linear` keyword goes away.
- The compiler still tracks the value as linear, because `Pending` holds a `Running`, which is linear. A `Waited` that is not consumed gives `linear_not_consumed`. A `match` that drops `running` also gives `linear_not_consumed`.
- The meaning of `Running.wait` does not change. The signature of `wait` does not change.
- `scripts/consumers.sh` has a consumer outside the package. It calls `Running.wait` and matches `Pending` and `Done`. The check fails when `Waited` is sealed again.

## Signature set

Signature set: c5b1ad21e33974de2fb227bdfaaddc639b27a538841eb2c84d919e2cb989dff4

## Consequences

- A program outside the package matches both variants of `Waited`.
- A later `linear enum` in a public result needs the same consumer check.
