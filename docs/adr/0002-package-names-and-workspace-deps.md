# ADR 0002: Package names and dependencies between packages

Date: 1 January 2027. Status: accepted.

## Context

Blood 0.0.30 has these rules for a package that a user fetches with `Dep { source: .Git { path } }`:

- The name is lower-case ASCII words with digits and `_`. A hyphen is not allowed. `actors4blood-testkit` is refused.
- A fetched package cannot use a `.Path` dependency. A dependency on a sibling package must have no source: `Dep { name: "actors4blood", caps: [] }`. The fetched repository must have `workspace.blood` at its root.
- crap4blood analyzes one package at a time. It does not support workspaces.

## Decision

- The directory of the testkit is `packages/actors4blood-testkit`. The package name and namespace are `actors4blood_testkit`.
- A workspace member depends on a sibling member by name, without a source.
- Each package under `packages/` has a public `version()` function. The CI job `consumers` calls it from an external project.
- `scripts/crap.sh` copies each package with all other members into a private workspace and runs crap4blood on the copy.

## Consequences

- A user of the testkit writes `Dep { name: "actors4blood_testkit", source: .Git { url, rev, path: "packages/actors4blood-testkit" } }`.
- The repository root must keep `workspace.blood` with every member.
