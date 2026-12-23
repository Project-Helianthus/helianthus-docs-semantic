# Immutable pack metadata v1

`helianthus.semantic.pack-metadata/v1` is an accepted, protocol-neutral read-only contract for the accepted capability packs. The schema list is open: the catalog validator and this validator read one source list, and a later pack is added on that list. This fixture contains the seven accepted packs, including `helianthus.pack.energy_management` 1.0.0 and `helianthus.pack.equipment` 1.0.0. Its machine-readable fixture is [pack-metadata-v1.json](pack-metadata-v1.json), constrained by the [JSON Schema](pack-metadata-v1.schema.json) and validated against the exact accepted source contracts by `scripts/validate_pack_metadata_v1.py`.

Immutable means read-only at run time. Until the 0.7 release the metadata changes in place whenever an accepted pack changes in place ([api/README.md](../README.md#version-rule)).

This contract provides SemReg's future external descriptor validator with already accepted pack facts. It does not define Portal descriptors, labels or views; native membership; protocol mappings; operation admission; runtime composition; compatibility aliases; or control behavior. eeBUS normative mappings remain unresolved where their owning contract says so.

## Data and ordering

Each record is an exact `PackRef` or `DefinitionRef`. The fixture contains energy management 1.0.0, equipment 1.0.0, EVSE 1.0.0, electrical infrastructure 1.0.0, PV/inverter 1.0.0, storage/BMS 1.1.0, and thermal/HVAC 1.0.0. Its source paths are accepted vectors, with storage field and operation detail from accepted storage contract tables.

`units` and `definitions` are bytewise sorted by `(pack id, pack version, definition id, definition version)`. Fields include their exact canonical unit (or `null` for a non-quantity) and dimension. Services include their exact fact-key dimension. Capabilities include their owning service. Operations use the exact five-part `{operation, capability, service, argument, effect}` shape, and may carry optional `parameters`: a sorted unique list of definition references of the same pack, none equal to the argument. Each record lists under `events` the exact reference of every event that its pack declares, in the same order as `definitions`, which holds those references too. A pack without an event has an empty list. A consumer fills `DefinitionIndex.Events` of the [kernel](kernel.md#event-record) from this list. `storage.state.soc` has canonical `unit.ratio`; neither `storage.state_of_charge` nor `storage.unit.ratio` is a definition.

Operations may also carry an optional closed `release` member of the form
`{"argument":{"value_kind":"boolean","value":false}}`. The nested `argument`
is closed too. Only `pv.operation.set_active_power_limit` and
`evse.operation.set_allocated_current` carry it, and it equals each operation's
catalog declaration. The literal uses the existing `argument` field ID, with
no parameter. The existing `effect` identifies the operation in the
[kernel intent](kernel.md#type-expectedeffect); release adds no predicate or
separate definition. The five-part lookup and numeric set case are unchanged.

Canonical units follow the [unit rule](../README.md#unit-rule): a canonical unit is SI, and a customary unit appears only at display, in a consumer. The rule's strict reading is a working reading until the project owner confirms it. Every record carries only SI units: `unit.joule` for every energy field, `unit.kelvin` for every temperature, and `unit.ratio` for every dimensionless quantity, including the storage state of charge and state of health. The storage record keeps `unit.ampere_hour` for its two capacities, as decided by the project owner. The equipment record keeps `unit.ampere_hour` for `equipment.power.battery_capacity`. The unit rule also names further SI units and two currency identifiers; a record carries one only when a pack field declares it. This metadata follows each pack in place.

The constructor required of the owning SemReg implementation rejects duplicate, ambiguous, cross-pack, wrong-version, missing-definition, wrong-unit or malformed relations that differ from the accepted source. It deep-copies inputs and returns deep copies of every collection. This repository does not implement the SemReg runtime API.

## Required queries

| Query | Required result |
| --- | --- |
| `Packs()` | Canonically ordered deep copy of this fixture's seven `PackRef`s. The schema does not cap the list at five. |
| `HasDefinition(ref)` | True only for an exact exported definition, including quantity units. |
| `CanonicalUnit(field)` | Exact unit for an exact quantity field; no result otherwise. |
| `ServiceOwnsCapability(service, capability)` | True only for exact same-pack ownership. |
| `FieldMatches(field, service, capability)` | True only when ownership holds and field/service dimensions are equal. |
| `OperationMatches(operation, capability, service, argument, effect)` | True only for one exact pack-owned five-part shape. |

Every unknown, wrong-version, cross-pack, wrong-unit, service, capability, operation, argument, or effect query fails closed. Lookup keys are typed tuples, not concatenated strings.

## Validation and limits

Run `python3 scripts/validate_pack_metadata_schema_v1.py`, `python3 scripts/validate_pack_metadata_v1.py`, `python3 scripts/test_validate_pack_metadata_v1.py`, then `./scripts/check_docs.sh`. The repository-contained validator executes the Draft 2020-12 features used by this strict schema without a third-party dependency and separately enforces that this fixture is exactly the seven accepted PackRefs. The schema list itself is the open source list. The focused tests include raw-schema missing/malformed references, malformed operations, extra/incorrect packs, source drift mutations, canonical-order rejection, complete FieldMatches typed-reference probes, and deep-copy query isolation. They do not establish implementation, native qualification, Portal acceptance, interoperability or physical-device behavior.
