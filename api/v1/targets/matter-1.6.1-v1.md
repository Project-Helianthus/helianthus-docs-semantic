---
status: "adoption contract under `helianthus.gateway.matter-projection/v1`,\npre-1.0 and not stable before Helianthus 1.0. The\n[machine-readable descriptor](matter-1.6.1-v1.json) is a separate target in the\nexisting versioned contract. It does not introduce a major or experimental\nnamespace. It does not activate the existing pinned HTTP feed or replace its\nchecker. Those migration edges remain owner-controlled."
---

# Matter 1.6.1 projection contract v1

Status: adoption contract under `helianthus.gateway.matter-projection/v1`,
pre-1.0 and not stable before Helianthus 1.0. The
[machine-readable descriptor](matter-1.6.1-v1.json) is a separate target in the
existing versioned contract. It does not introduce a major or experimental
namespace. It does not activate the existing pinned HTTP feed or replace its
checker. Those migration edges remain owner-controlled.

## Evidence and model identities

The graded report **go-fabric suitability for the Helianthus Matter binding**
provides the source-inspection basis for the adopted Matter 1.6.1 target in
SukramJ/go-fabric v0.13.12. Proven here means verified in the cited source by
that report, not independently executed in this repository. Public versioned
source references are:

- [Electrical Sensor](https://github.com/SukramJ/go-fabric/blob/v0.13.12/device/electrical_sensor_gen.go): device type `0x0510`, revision 1.
- [Power Topology](https://github.com/SukramJ/go-fabric/blob/v0.13.12/cluster/spec/powertopology/definition_gen.go): cluster `0x009C`, revision 1.
- [Electrical Power Measurement](https://github.com/SukramJ/go-fabric/blob/v0.13.12/cluster/spec/electricalpowermeasurement/definition_gen.go): cluster `0x0090`, revision 3, optional nullable `ActiveCurrent` attribute `0x0005`, mA.

The report's model-source inspection is **Proven**; execution, complete
standards equivalence, feature/composition closure, conformance, certification,
controller interoperability, Linux arm64, Pi performance and latency remain
**Unknown**. No upstream source or SDK execution is retained by this descriptor.
Any proposed equivalence beyond those identities is a **Hypothesis** requiring
separate evidence. Optional current does not supply mandatory EPM attributes or
qualify an Electrical Sensor endpoint. Nothing here allocates an endpoint.

The [historical Matter 1.7 ledger](matter-1.7-ballot-0.9-v1.json) is the
accounting input for the fact, capability and operation rows, not a source pin
for this target. Electrical Sensor and Power Topology revisions change from 2 to
1; EPM remains revision 3. This deliberately defers the 1.7-only elements and
does not claim that changing revision constants makes a complete 1.7
implementation equivalent to 1.6.1.

## Accounting and admission

The roster is derived from the [element catalog](../element-catalog-v1.json):
one row for every fact, capability, operation, service, relation definition
and event owned by an accepted pack. Pack versions are Energy management,
Equipment, EVSE, Infrastructure, PV and Thermal `1.0.0`, and Storage `1.1.0`,
as the catalog keys them. Core-owned elements, dimensions, effect rules and
presentations are not requested; the rows that cite them account for them.
Rows sort by exact pack ID, pack version, item ID and item version; kind is
also part of row identity. Each fact, capability, operation and relation row
preserves its typed kernel-v1 request and exact snapshot/revision binding.
Fact rows keep their canonical runtime FactKey dimensions, read from the
catalog subject. These are runtime bindings, not synthetic values supplied by
the descriptor. An event is not a kernel-v1 requested item, so its `requested`
member is null and it has no FactKey.

A reviewed column becomes `transformed` only when one device type, one
cluster, one element and one cited conversion exist together. The conversion
cites the factor, the offset, the rounding and the representation bounds
stated for that element. A column that names a cluster element and does not
cite those four stays `unknown` with reason `matter.unmapped.v1` and has no
target. The reviewed columns for elements already on main name a cluster
element or name none. None of those columns cites one device type, one
cluster, one element and one conversion together, so those rows stay
`unknown` with no target. `evse.ac.current` stays `transformed` on the
conversion this descriptor already states.

Each catalog event has one projection row, `unknown`, reason
`matter.unmapped.v1`, and no target, until a table gives that four-part
mapping. An event the catalog does not admit has no roster row. Dimensions,
effect rules and read portals have no roster row.

`helianthus.pack.energy_management` 1.0.0 adds one unknown row, reason
`matter.unmapped.v1`, for each of its facts, capabilities, operations and
events. `energy.service.subject` is unsupported, reason
`matter.service_not_requested_item.v1`.

`helianthus.pack.equipment` 1.0.0 adds one unknown row, reason
`matter.unmapped.v1`, for each of its facts, capabilities, operations and
events. `equipment.service.unit` and `equipment.service.resource` are
unsupported, reason `matter.service_not_requested_item.v1`.

For the PV inverter and infrastructure meter, the measured boolean is
`ElectricalPowerMeasurement.Accuracy.Measured` or
`ElectricalEnergyMeasurement.Accuracy.Measured`, qualified by `MeasurementType`
in the same `Accuracy` entry. See the electrical measurement accounting for
[power](../../../acceptance/target-research/electrical.md#electricalpowermeasurement)
and [energy](../../../acceptance/target-research/electrical.md#electricalenergymeasurement).

For the maximum ratio, the candidate fields are
`ElectricalPowerMeasurement.Accuracy.AccuracyRanges.PercentMax` and
`ElectricalEnergyMeasurement.Accuracy.AccuracyRanges.PercentMax`. The catalog
association is lossy and applies only when the measurement type has exactly one
`AccuracyRanges` entry with `PercentMax` present. Multiple ranges are unsupported.
The ratio association remains unverified as a complete target projection. Neither
association establishes a `transformed` row, and no struct is published.
`pv.dimension.measurement_type` and `infrastructure.dimension.measurement_type`
have no roster row.

The fed subject is the PV inverter. The catalog members are
`pv.accuracy.measured`, `pv.accuracy.ratio_maximum`,
`pv.dimension.measurement_type`, `infrastructure.accuracy.measured`,
`infrastructure.accuracy.ratio_maximum` and
`infrastructure.dimension.measurement_type`. The two measured facts are
booleans and the two ratio facts are `unit.ratio`, each qualified by its
measurement-type dimension. The pilot added neither
`storage.attribute.chemistry` nor `storage.configuration.battery_type`.
`storage.attribute.chemistry` is still not a catalog member and has no roster
row, so the CAN chemistry gap remains. `storage.configuration.battery_type` was
admitted later and separately through the eeBUS arm. It is a catalog member with
one `unknown` row, reason `matter.unmapped.v1`, and no target member. Neither id
substitutes for the other, and chemistry is not inferred from the battery type.
`storage.limit.charge_current` and
`storage.limit.discharge_current` are catalog members, `unit.ampere` on
`storage.dimension.pack`, with both bounds empty. The six facts are the two
measured facts, the two ratio facts and the two current limits. Each of the
six facts has one `unknown` row, reason `matter.unmapped.v1`, and no target
member.

The PV inverter has eight further facts for the values of one Accuracy entry:
`MinMeasuredValue` is `pv.accuracy.measured_minimum_active_current` and
`pv.accuracy.measured_minimum_active_power`, `MaxMeasuredValue` is
`pv.accuracy.measured_maximum_active_current` and
`pv.accuracy.measured_maximum_active_power`, `RangeMin` is
`pv.accuracy.range_minimum_active_current` and
`pv.accuracy.range_minimum_active_power`, and `RangeMax` is
`pv.accuracy.range_maximum_active_current` and
`pv.accuracy.range_maximum_active_power`. They serve the measurement types
`active_current` and `active_power` only, are `unit.ampere` and `unit.watt`,
have empty bounds, no default and no declared value, and each has one `unknown`
row, reason `matter.unmapped.v1`, and no target member. The Matter column of
each is the field of `ElectricalPowerMeasurement.Accuracy` it is named for; it
is not one device type, cluster, attribute and conversion. These facts hold a
value only when a device publishes it, and a measured range or accuracy range
that no driver publishes is a missing value, not an element with a number.

The infrastructure meter, the EVSE meter and the storage pack have the same
eight value facts as the PV inverter, on `infrastructure.dimension.meter`,
`evse.dimension.meter` and `storage.dimension.pack`, each qualified by its own
`*.dimension.measurement_type`. For the infrastructure meter they are
`infrastructure.accuracy.measured_minimum_active_current`, `infrastructure.accuracy.measured_maximum_active_current`, `infrastructure.accuracy.range_minimum_active_current`, `infrastructure.accuracy.range_maximum_active_current`, `infrastructure.accuracy.measured_minimum_active_power`, `infrastructure.accuracy.measured_maximum_active_power`, `infrastructure.accuracy.range_minimum_active_power` and `infrastructure.accuracy.range_maximum_active_power`. For the EVSE meter they are
`evse.accuracy.measured_minimum_active_current`, `evse.accuracy.measured_maximum_active_current`, `evse.accuracy.range_minimum_active_current`, `evse.accuracy.range_maximum_active_current`, `evse.accuracy.measured_minimum_active_power`, `evse.accuracy.measured_maximum_active_power`, `evse.accuracy.range_minimum_active_power` and `evse.accuracy.range_maximum_active_power`. For the storage pack they are
`storage.accuracy.measured_minimum_active_current`, `storage.accuracy.measured_maximum_active_current`, `storage.accuracy.range_minimum_active_current`, `storage.accuracy.range_maximum_active_current`, `storage.accuracy.measured_minimum_active_power`, `storage.accuracy.measured_maximum_active_power`, `storage.accuracy.range_minimum_active_power` and `storage.accuracy.range_maximum_active_power`.

The EVSE pack and the storage pack also add `evse.accuracy.measured`,
`evse.accuracy.ratio_maximum`, `evse.dimension.measurement_type`,
`storage.accuracy.measured`, `storage.accuracy.ratio_maximum` and
`storage.dimension.measurement_type`, because neither had them. The
infrastructure meter already had its measured fact, its ratio fact and its
measurement-type dimension. The measured fact and the ratio fact of each
subject have the same Matter columns as the PV inverter ones. Every added fact
has one `unknown` row, reason `matter.unmapped.v1`, and no target member, and a
dimension has no row. The current projection uses values published by a device.
The proposed certification path below has its own source and publication rules.

Electrical Power Measurement is not complete: `PowerMode` has no catalog
element and no source in the cited tables, and `AccuracyRanges` as a list has
no catalog element. The values `MinMeasuredValue`, `MaxMeasuredValue`,
`RangeMin` and `RangeMax` have no source value for any measurement type
and stay withheld until a device source adds one. The
mandatory `NumberOfMeasurementTypes` has no catalog count, and `ActivePower` has
several partial sources and no single element id. Electrical Sensor `0x0510` is
therefore not a complete endpoint, and this row does not deliver it.

## Electrical Sensor pilot: every mandatory value and its source

The member `electrical_sensor_pilot` of the descriptor names each mandatory
value of Power Topology `0x009C` and Electrical Power Measurement `0x0090` for
device type `0x0510` that has no source. A value has one of two sources: a
catalog element with one cited conversion, or a declared constant that the
specification or a recorded design sentence of this project fixes. A declared
constant is marked `declared` in the member `declared_values`. A value with
neither source is `unsourced` with its reason, and the endpoint is not called
complete while one is listed.

The row shape gains two optional members of `target`, for use by a later row
that has a source. `field` names a member of a list entry by its attribute and
its field path, as `Accuracy` and `MeasurementType`. `declared` marks a constant
and carries the sentence that fixes it. A row that uses neither keeps the shape
`device_type_id`, `cluster_id`, `attribute_id` and `value`, and the rules for
existing rows are unchanged. No row uses either member now, so
`declared_values` is empty and `evse.ac.current` stays the only `transformed`
row.

Unsourced, with the reason in the descriptor:

- Power Topology `FeatureMap`: no catalog element and no recorded design
  sentence; the specification does not fix it, so no value is declared.
- Electrical Power Measurement `FeatureMap`: the same.
- `PowerMode`: no catalog element states the current type of the measured
  subject. It is not derived from an `ac` or `dc` fact prefix, and no value is
  declared. The Unknown value of the specification is not selected here.
- `NumberOfMeasurementTypes`: a separate mandatory `uint8` count of measurement
  types with no catalog count and no recorded design sentence. It gives no
  evidence of any measured flag and is not derived from a count of accuracy
  entries.
- `MinMeasuredValue`, `MaxMeasuredValue`, `RangeMin` and `RangeMax`: the eight
  PV facts above serve active current and active power only, name no cited
  representation bounds, and no element exists for any other measurement type.
  The rows stay `unknown` with no target member.
- `Accuracy.MeasurementType` and `Accuracy.Measured`: the dimension has no
  roster row. The same-entry field association above supplies no complete
  projection, so the measured fact stays `unknown` with no target.
- `ActivePower`: the catalog sign of `evse.ac.active_power` is
  `native_convention`, and no cited fact ties that sign to the sign rule of the
  attribute. The row stays `unknown`. The attribute is nullable, so
  `ActivePower` is null for the pilot. The same holds for the other partial
  power sources.

A device publishes a value from its own data. A resource with a missing
mandatory value stays withheld.

The proposed [certification reference contract](../certification-references-v1.md#which-accuracy-values-a-record-can-feed)
can carry explicit PV inverter values for `MinMeasuredValue`,
`MaxMeasuredValue`, `RangeMin` and `RangeMax` through the corresponding facts
listed above. It can also carry `Measured` when the certificate states it.
A certificate that states only an accuracy class supplies a reference without
a numeric operand. The record form has no members for either `FeatureMap`,
`PowerMode` or `NumberOfMeasurementTypes`. A certificate supplies no fixed
value in this target, and driver publication from these records remains
pending. The proposed Matter output identifies each certification-derived
measurement type through a Fixed Label with value `certification`.

Only `evse.ac.current` is `transformed`, with reason
`matter.phase_association_by_relation.v1`, to device/cluster/attribute
`0x0510 / 0x0090 / 0x0005`. Multiply exact amperes by 1000; emit only an integral,
non-null signed `amperage-mA` value within the inclusive bounds
`-4611686018427387904..4611686018427387904`. That conversion cites factor
1000, offset 0, rounding exact, and those representation bounds. The attribute
is nullable, but this positive projection never emits null. No rounding,
truncation, saturation or floating-point approximation is permitted: `1.234 A` is `1234 mA`, whereas
`0.0001 A` is nonrepresentable. Signed values and exact bounds are preserved.

Require exactly one eligible, pack-validated, phase-qualified source FactKey;
its pack ID/version, fact ID and exact canonical runtime dimensions must match.
Missing, multiple or ambiguous phase keys refuse the whole document. Stale,
unavailable, conflicted, invalid or revision-mismatched input and
any nonrepresentable value likewise produce **no target payload for the whole
document**, never partial success. Native evidence, source lineage, conflicts,
time domains and partial last-known-good state remain upstream; retained state
cannot substitute for current admission or invent a qualified value.

The positive row's member `relations` cites `evse.relation.connector_phase`,
the one catalog relation of its pack whose far endpoint is the phase dimension
of the source key. The association of the phase-qualified source with its
endpoint is accounted by that relation's own row, not declared as an identity
loss of the scalar value.

Each relation row carries the member `relation` with the catalog core type, and
the medium where the catalog states one. Every `measures` definition and every
`supplies` definition with medium `electrical` is `withheld` with
reason `matter.power_topology_endpoint_unallocated.v1`. Its `target_construct`
names the Power Topology cluster `0x009C` with equivalence **Hypothesis**. That
construct carries an electrical association only between allocated endpoints.
This descriptor allocates none, so no association is emitted. The other
relation definitions remain `unknown` with
`matter.relation_construct_not_adopted.v1`. Their target constructs lie outside
the three adopted model identities. No relation row is `unrepresentable`: the
catalog's admission record of every core type used here names a construct of
the target data model.

Kernel-v1 `ItemKind` names facts, relations, capabilities and operations only,
so a service is never a requested item, and neither is an event. Each service is
`unsupported` with `matter.service_not_requested_item.v1`, a null `requested`
member and no FactKey. Its subject has no allocated endpoint in this target.
Each catalog event is `unknown` with `matter.unmapped.v1`, a null `requested`
member, no FactKey and no target.

Every other fact, capability and operation remains kernel-v1 `unknown` with
`matter.unmapped.v1` and irreversible policy loss. They create no target lookup,
inferred fallback, intent, authority, route, operation or control. A similar
name or model identity cannot promote them. Protocol-native facts still require
the public native documentation owner's contract before a semantic mapping.

## Explicit losses and compatibility

The transformed row retains the historical unit-loss declaration: only exact
integral mA are representable. It declares no separate identity loss; the
cited relation row carries the association and its loss. The projection
cannot reconstruct a phase or an endpoint, collapse multiple phases into a
total, or manufacture an endpoint correspondence. Preserve the original native
and semantic evidence outside the projection. Every service and relation row
declares one irreversible identity loss: no association or endpoint
correspondence is emitted or inferred. Unknown fact, capability, operation and event
rows retain their explicit irreversible policy loss. Absence of a target is not
an unsupported-device qualification.

This target adds an adoption descriptor; it does not silently retarget existing
consumers. The historical ledger, feed, dependency lock and gates remain separate
migration work. The roster bytes and their digest change in place before the
0.7 release; no contract, mapping or pack version is raised. The gateway's
Matter projection pins this descriptor's path and digest; that pin moves in the
same in-place wave as
[helianthus-matterreg#116](https://github.com/Project-Helianthus/helianthus-matterreg/issues/116).
The semantic owner is this repository; kernel, packs and typed
implementation inputs belong to
[helianthus-semreg](https://github.com/Project-Helianthus/helianthus-semreg).
The Matter SDK/runtime boundary belongs to
[helianthus-matterreg](https://github.com/Project-Helianthus/helianthus-matterreg).
This publication changes no eBUS MCP or GraphQL behavior or parity.

## Validation and falsifiers

Run `python3 -m unittest discover -s tests -p 'test_matter161_target.py' -v`.
The standard-library checks validate publication/accounting rules and disposable
JSON contract mutants. They do not test a production converter or SDK runtime.
The expected roster is computed from the element catalog, never from pinned
counts. Model version/revision drift, a transformed row that omits the device
type, the cluster, the element, the factor, the offset, the rounding or the
representation bounds, a missing requested item of any pack and kind, a
requested service, a requested event, weakened phase admission, rounding
permission on the current row, a dropped or wrong relation citation, a
promoted relation or service, or erased loss must independently fail. A
second transformed row that cites all of those conversion fields is admitted.
`evse.ac.current` remains one of them. Row identity, source binding and cited
relation axes are varied independently with valid sibling values; all other
fields remain unchanged in each mutant.

Unresolved: complete model/feature closure, endpoint allocation, reproducible
retained SDK inputs, real binding execution and platform/physical
qualification. Correct this contract if public versioned evidence contradicts
an identity, the element catalog changes, or a loss/guard is shown
insufficient. Such evidence requires reviewed contract correction, not
automatic admission. Full repository publication gates, committed-change
independent review and feed activation are outside this focused offline
evidence.
