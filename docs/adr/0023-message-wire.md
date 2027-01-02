# ADR 0023: The MessageWire helper of the generated JSON functions

Date: 2 January 2027. Status: accepted. Adds public items to the core (issue #59). Follows ADR 0022.

## Context

Issue #59 makes `@derive(actors4blood.Actor)` generate `<Service>.Msg.encode` and `<Service>.Msg.decode` (DRV-12, DRV-13). The generated code runs in the package of the consumer. In Blood 0.0.30 a `uses` path of a deriver must name a `pub` item. A `priv` item is refused with `unbound_name`. So the helper that the generated code calls must be public.

## Decision

- The core has a public struct `MessageWire` and six public functions: `open`, `field`, `entry`, `encode`, `unknown` and `unit`. Their signatures are in `docs/contracts.md`, section 3.12.
- The generated `encode` borrows the message. It calls `MessageWire.entry` for each field and `MessageWire.encode` for the tag. A variant without fields is a JSON string. A variant with fields is an object with one key, the variant name.
- The generated `decode` calls `MessageWire.open`, matches the tag, and reads each field with `MessageWire.field`. A variant without fields calls `MessageWire.unit`. An unknown tag gives `MessageWire.unknown`. `std.Json` accepts a unit variant as a string or as an object with an empty payload. Any other payload of a unit variant is `Malformed`.
- A variant with a `Reply` is never written or read. Both generated functions give `HoldsReply { tag }` for it.
- A program does not call `MessageWire`. The generated code calls it. The payload field of the struct is private.

## Alternatives

- Generate the whole JSON text in the deriver. The plan becomes large, and each service repeats the same code.
- Use one `std.Json` derive for the enum. A `Reply` has no JSON, and `Msg` does not derive `std.Json`.

## Signature set

Signature set: 4815d791e6f7308e8ae3f18d22f4a1e143f67797eae65bfe757dc33baaf0774c
