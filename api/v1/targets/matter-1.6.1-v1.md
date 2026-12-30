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
cites the type and records its factor, offset, rounding and representation
bounds. When the specification leaves a rounding choice open, the target
states the design it uses. A column that names a cluster element and does not
cite those four stays `unknown` with reason `matter.unmapped.v1` and has no
target. `evse.ac.current` stays `transformed` on the conversion this descriptor
already states. The rows listed under
[Thermostat, Water Heater, Pump and Heat Pump](#thermostat-water-heater-pump-and-heat-pump)
and under
[Solar Power, Battery Storage, Energy EVSE and Electrical Sensor](#solar-power-battery-storage-energy-evse-and-electrical-sensor)
are `transformed` with reason `matter.cited_conversion.v1`. The ambient zone
temperature row has one [alternate target](#standalone-zone-temperature-readout)
under the same source binding. Every other
reviewed column still lacks one of the four parts, so its row stays `unknown`
with no target.

Each catalog event has one projection row. Its `event` member repeats the
service, trigger, condition, symbols, payload and origin of the catalog. The row
is `transformed` where a table names its device type, cluster, event and fields:
[Water Heater and Device Energy Management events](#water-heater-and-device-energy-management-events)
and [Energy EVSE events](#energy-evse-events). It is `withheld`, with a
`target_construct` and no target, where those tables name a Matter event that no
endpoint emits. Every other event row is `unknown`, reason `matter.unmapped.v1`,
with no target. An event the catalog does not admit has no roster row. Dimensions,
effect rules and read portals have no roster row.

`helianthus.pack.energy_management` 1.0.0 adds one unknown row, reason
`matter.unmapped.v1`, for each of its facts, capabilities, operations and events,
except the eleven facts under [Heat Pump](#heat-pump), the operation
`energy.operation.adjust_power` and the events `energy.event.power_adjust_start`,
`energy.event.power_adjust_end`, `energy.event.paused` and
`energy.event.resumed`. `energy.service.subject` is unsupported, reason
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
The rows of the four published accuracy subjects carry these fields, as stated
under [Solar Power, Battery Storage, Energy EVSE and Electrical
Sensor](#solar-power-battery-storage-energy-evse-and-electrical-sensor). The
facts stay scalar, and no struct is published by a pack.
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
measured facts, the two ratio facts and the two current limits. The measured
and ratio facts are `transformed`. Each of the two current limits has one
`unknown` row, reason `matter.unmapped.v1`, and no target member.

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
have empty bounds, no default and no declared value, and each has one
`transformed` row to the field of `ElectricalPowerMeasurement.Accuracy` it is
named for, in the entry of its measurement type. These facts hold a value only
when a device publishes it. A measured range or accuracy range that no driver
publishes is a missing value, and the declared range of the endpoint stands in
for it.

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
has one `transformed` row, and a dimension has no row.
The current projection uses values published by a device. The proposed
certification path below has its own source and publication rules.

The mandatory values of Electrical Power Measurement that have no catalog
element are declared for each electrical sensor. `PowerMode` follows from the
element it accompanies: alternating current for ac elements and direct current
for dc elements. Import is positive in `ActivePower`, and the sign rule of each
device type is declared beside it. `NumberOfMeasurementTypes` is the length of
the `Accuracy` list.

## Electrical Sensor pilot: every mandatory value and its source

The member `electrical_sensor_pilot` of the descriptor names each mandatory
value of Power Topology `0x009C` and Electrical Power Measurement `0x0090` for
device type `0x0510` on one charger phase, with its source. A value has one of
two sources: a catalog element with one cited conversion, or a declared constant
that the specification or a recorded design sentence of this project fixes. The
member `elements` lists the elements, and `declared_values` holds the constants.
A value with neither source would stand in `unsourced` with its reason. That
list is empty.

The row shape gains two optional members of `target`, for use by a later row
that has a source. `field` names a member of a list entry by its attribute and
its field path, as `Accuracy` and `MeasurementType`. `declared` marks a constant
and carries the sentence that fixes it. A row that uses neither keeps the shape
`device_type_id`, `cluster_id`, `attribute_id` and `value`, and the rules for
existing rows are unchanged. 54 rows use `field`: the 40 accuracy facts named
above, `energy.esa.adjustment_cause`, `energy.esa.adjustment_maximum_duration`,
`energy.esa.adjustment_maximum_power`, `energy.esa.adjustment_minimum_duration`,
`energy.esa.adjustment_minimum_power`, `evse.energy.lifetime`,
`infrastructure.energy.export`, `infrastructure.energy.import`,
`pv.dc.aggregate_energy`, `pv.energy.generated`, `storage.energy.charged`,
`storage.energy.discharged`, `thermal.energy.electrical_consumed` and
`thermal.mode.dhw_supported`. Each is one member of its attribute, not the whole
attribute. No roster row uses `declared`: a constant is not a catalog element,
so it stands in a `declared_values` list.

The elements of the pilot are `evse.ac.current`, whose rule is below,
`evse.ac.voltage` and `evse.ac.active_power`, whose rows are under [Energy
EVSE](#energy-evse), and the ten `evse.accuracy` elements of the meter of the
charger, whose rows are under [Power mode, sign and
accuracy](#power-mode-sign-and-accuracy). The declared values are:

| Value | Basis | Sentence | Matter 1.6.1 clause |
| --- | --- | --- | --- |
| Power Topology `FeatureMap` | design | The sensor of one charger phase measures its own endpoint and the endpoints below it, so Power Topology has feature TreeTopology. | Core, 11.8.4 Features |
| Electrical Power Measurement `PowerMode` | design | The sensor of one charger phase measures alternating current, so PowerMode is AC. | Application Cluster, 2.13.6.1 PowerMode Attribute; Application Cluster, 2.13.5.1 PowerModeEnum Type |
| Electrical Power Measurement `NumberOfMeasurementTypes` | design | The sensor of one charger phase has one Accuracy entry each for ActivePower, Voltage and ActiveCurrent, so NumberOfMeasurementTypes is the length of that list, 3. | Application Cluster, 2.13.6.2 NumberOfMeasurementTypes Attribute |
| Electrical Power Measurement `Accuracy` | design | The sensor of one charger phase takes each published value of the accuracy elements of the meter of that charger, because the meter states one accuracy for each measurement type and not one for each phase. Where the source states none, the entry declares the widest accuracy range the attribute allows, over the full value range, which makes no claim about precision. Measured is true only where the source says so. An accuracy of a measurement type without an entry here adds none. | Application Cluster, 2.13.6.3 Accuracy Attribute; Application Cluster, 2.13.5.2.2 MeasurementAccuracyStruct Type |
| Electrical Power Measurement `FeatureMap` | design | The sensor of one charger phase measures alternating current, so only feature AlternatingCurrent is set. | Application Cluster, 2.13.4 Features |
| Electrical Power Measurement `ActivePower sign` | design | Charging power enters the charger, so ActivePower of the sensor of one charger phase is positive while it charges and negative while the vehicle supplies power. | Application Cluster, 2.13.6.9 ActivePower Attribute |

A device publishes a value from its own data. A resource with a missing
mandatory value stays withheld, unless this page declares a value for it.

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

`evse.ac.current` is `transformed`, with reason
`matter.phase_association_by_relation.v1`, to device/cluster/attribute
`0x0510 / 0x0090 / 0x0005`. Multiply exact amperes by 1000; emit only an integral,
non-null signed `amperage-mA` value within the inclusive bounds
`-4611686018427387904..4611686018427387904`. That conversion cites factor
1000, offset 0, rounding exact, and those representation bounds. The attribute
is nullable, but this positive projection never emits null. No rounding,
truncation, saturation or floating-point approximation is permitted: `1.234 A` is `1234 mA`, whereas
`0.0001 A` is nonrepresentable. Signed values and exact bounds are preserved.

For this row, require exactly one eligible, pack-validated, phase-qualified source FactKey;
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
the three model identities of `model_source`. No relation row is `unrepresentable`: the
catalog's admission record of every core type used here names a construct of
the target data model.

Kernel-v1 `ItemKind` names facts, relations, capabilities and operations only,
so a service is never a requested item, and neither is an event. Each service is
`unsupported` with `matter.service_not_requested_item.v1`, a null `requested`
member and no FactKey. Its subject has no allocated endpoint in this target.
Each catalog event has a null `requested` member and no FactKey, whether its row
is `transformed`, `withheld` or `unknown`.

Every fact, capability and operation that is not `transformed` remains kernel-v1 `unknown` with
`matter.unmapped.v1` and irreversible policy loss. They create no target lookup,
inferred fallback, intent, authority, route, operation or control. A similar
name or model identity cannot promote them. Protocol-native facts still require
the public native documentation owner's contract before a semantic mapping.

## Values that a device does not publish

A value that a device does not report does not remove the device. Each row below
lists the sources of one attribute in order, and the first rule whose input is
published applies. So a published value always comes first, and a rule never
replaces it. A published empty symbol set is a value: it gives an empty list, or
a bitmap with no bit set.

The descriptor holds each list in the `rules` member of the declared value of
the attribute. A step with `element` takes that element, converted as its row
states, from the subject of the endpoint or the one its relation reaches. A step
with `value` gives that value; with `while_any` it applies only while one of the
named elements is published with the named value. `BatCapacity` is left out as
its row states, and the Device Energy Management part is an endpoint with a
`when` and the elements in `requires`.

`storage.status.protection`, `storage.status.alarm` and `evse.status.fault` are
read only as a condition of a rule. None of them has an attribute of its own, so
their rows stay `unknown`.

| Attribute | Rules in order | Basis | Sentence | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- |
| Power Source `ActiveBatFaults` | `storage.status.faults`; one entry Unspecified while `storage.status.protection` is active or `storage.status.alarm` is present; empty list | design | Where a pack publishes no storage.status.faults, ActiveBatFaults has the one entry Unspecified while storage.status.protection is active or storage.status.alarm is present, and is empty otherwise; an empty list says that no fault is active. | Core, 11.7.7.19 ActiveBatFaults Attribute |
| Power Source `ActiveBatChargeFaults` | `storage.status.charge_faults`; empty list | design | Where a pack publishes no storage.status.charge_faults, ActiveBatChargeFaults is empty; an empty list says that no charge fault is active. | Core, 11.7.7.31 ActiveBatChargeFaults Attribute |
| Power Source `BatChargeLevel` | `storage.status.charge_level`; OK | design | Where a pack publishes no storage.status.charge_level, BatChargeLevel is OK: the level says whether somebody has to act, the system of a home battery charges it, and its exact charge is in BatPercentRemaining. | Core, 11.7.7.15 BatChargeLevel Attribute |
| Power Source `BatReplacementNeeded` | `storage.status.replacement_needed`; false | design | Where a pack publishes no storage.status.replacement_needed, BatReplacementNeeded is false, because nothing says that the battery has to be replaced. | Core, 11.7.7.16 BatReplacementNeeded Attribute |
| Power Source `BatCapacity` | `equipment.power.battery_capacity`; attribute left out | clause | BatCapacity is optional in the Power Source cluster, so a pack that publishes no rated capacity has the attribute left out. | Core, 11.7.7.25 BatCapacity Attribute |
| Energy EVSE `SupplyState` | `evse.status.supply`; Disabled while `evse.limit.allocated_current` is 0; ChargingEnabled | design | Where a charger publishes no evse.status.supply, SupplyState is Disabled while evse.limit.allocated_current is 0, and ChargingEnabled otherwise. | Application Cluster, Energy EVSE Cluster: SupplyState Attribute |
| Energy EVSE `FaultState` | `evse.status.fault_cause`; Other while `evse.status.fault` is present or `evse.status.state` is fault; NoError | design | Where a charger publishes no evse.status.fault_cause, FaultState is Other while evse.status.fault is present or evse.status.state is fault, and NoError otherwise. | Application Cluster, Energy EVSE Cluster: FaultState Attribute |
| Energy EVSE `CircuitCapacity` | `evse.limit.configured_current`; 0 mA | design | Where a charger publishes no evse.limit.configured_current, CircuitCapacity is 0 mA, so that the target states no capacity that no source states. | Application Cluster, Energy EVSE Cluster: CircuitCapacity Attribute |
| Energy EVSE `MinimumChargeCurrent` | `evse.limit.minimum_charge_current`; 6000 mA | clause | Where a charger publishes no evse.limit.minimum_charge_current, MinimumChargeCurrent has the fallback value of the attribute, 6000 mA, the lowest current that IEC 61851-1 can signal. | Application Cluster, Energy EVSE Cluster: MinimumChargeCurrent Attribute |
| Energy EVSE `MaximumChargeCurrent` | `evse.limit.allocated_current`; `evse.limit.configured_current`; 0 mA | design | Where a charger publishes no evse.limit.allocated_current, MaximumChargeCurrent is evse.limit.configured_current, and where it publishes neither, 0 mA, so that the target states no current that no source states. | Application Cluster, Energy EVSE Cluster: MaximumChargeCurrent Attribute |
| Water Heater Management `HeaterTypes` | `thermal.dhw.heater_types`; Other | design | Where a hot water circuit publishes no thermal.dhw.heater_types, HeaterTypes has the one bit Other. | Application Cluster, 9.5.7.1 HeaterTypes Attribute |
| Water Heater Management `HeatDemand` | `thermal.dhw.heat_demand`; no bit set | design | Where a hot water circuit publishes no thermal.dhw.heat_demand, HeatDemand has no bit set, which claims no demand. | Application Cluster, 9.5.7.2 HeatDemand Attribute |
| Water Heater Management `BoostState` | `thermal.dhw.boost_state`; Inactive | design | Where a hot water circuit publishes no thermal.dhw.boost_state, BoostState is Inactive. | Application Cluster, 9.5.7.6 BoostState Attribute |
| Device Energy Management part of a heat pump | present only while the device publishes every mandatory `energy.esa.*` value of the cluster | design | The Device Energy Management part of a heat pump is present only while the device publishes energy.esa.type, energy.esa.can_generate, energy.esa.state, energy.esa.minimum_power, energy.esa.maximum_power and energy.esa.opt_out, the two powers with a stated direction. | Device Library, 14.5.6 Device Type Requirements |
| Device Energy Management part of a battery storage device | present only while the device publishes every mandatory `energy.esa.*` value of the cluster | design | The Device Energy Management part of a battery storage device is present only while the device publishes energy.esa.type, energy.esa.can_generate, energy.esa.state, energy.esa.minimum_power, energy.esa.maximum_power and energy.esa.opt_out, the two powers with a stated direction. | Device Library, Battery Storage Device Type: Device Type Requirements |
| Device Energy Management part of a charger | present only while the device publishes every mandatory `energy.esa.*` value of the cluster | design | The Device Energy Management part of a charger is present only while the device publishes energy.esa.type, energy.esa.can_generate, energy.esa.state, energy.esa.minimum_power, energy.esa.maximum_power and energy.esa.opt_out, the two powers with a stated direction. | Device Library, Energy EVSE Device Type: Device Type Requirements |

## Thermostat, Water Heater, Pump and Heat Pump

Each mandatory attribute of Thermostat `0x0301`, Water Heater `0x050F`, Pump
`0x0303` and Heat Pump `0x0309` has one source: a catalog element with one
cited conversion, or a declared value. The exceptions are under
[Requirements that are not met](#requirements-that-are-not-met). The element
rows are in the roster. The declared values are in the member
`device_type_sources`, one entry per device type. The basis of a declared value
is `clause`, when the specification fixes it, or `design`, when a sentence of
this project does.

Heating and cooling are two sides of one zone, and the elements a zone
publishes give the features of its Thermostat. In all, 56 facts and 15
operations of this section are mapped, the cooling setpoint and its limits,
the two zone modes and the dead band among them.

Mandatory means mandatory for the device type, or mandatory under a feature
this target sets. The Descriptor attributes and the global lists follow from
the [composition](#composition-of-the-endpoints).

### Evidence

Every identifier, type, conformance statement and pump scale of this section
comes from the Matter 1.6.1 specifications of the Connectivity Standards
Alliance: the Application Cluster Specification, the Device Library
Specification, the Core Specification and the Standard Namespaces. The member
`evidence` names the clause for each one, and the tables of this section repeat
it. A basis of `design` marks a choice of this project; the clause beside it
defines the attribute and does not state the choice.

| Device type | Identifier | Revision | Cluster and element conformance |
| --- | --- | --- | --- |
| Power Source `0x0011` | Device Library, 2.2.2 Classification | Device Library, 2.2.1 Revision History | Device Library, 2.2.3 Cluster Requirements |
| Thermostat `0x0301` | Device Library, 9.1.2 Classification | Device Library, 9.1.1 Revision History | Device Library, 9.1.5 Cluster Requirements |
| Temperature Sensor `0x0302` | Device Library, 7.4.2 Classification | Device Library, 7.4.1 Revision History | Device Library, 7.4.4 Cluster Requirements |
| Pump `0x0303` | Device Library, 5.5.2 Classification | Device Library, 5.5.1 Revision History | Device Library, 5.5.5 Cluster Requirements |
| Heat Pump `0x0309` | Device Library, 14.5.3 Classification | Device Library, 14.5.2 Revision History | Device Library, 14.5.5 Cluster Requirements; Device Library, 14.5.6 Device Type Requirements; Device Library, 14.5.6.1 Cluster Requirements on Component Device Types; Device Library, 14.5.6.2 Element Requirements on Component Device Types; Device Library, 14.5.6.3 Semantic Tag Requirements on Component Device Types |
| Device Energy Management `0x050D` | Device Library, 2.7.2 Classification | Device Library, 2.7.1 Revision History | Device Library, 2.7.4 Cluster Requirements |
| Water Heater `0x050F` | Device Library, 14.2.3 Classification | Device Library, 14.2.2 Revision History | Device Library, 14.2.5 Cluster Requirements; Device Library, 14.2.6 Element Requirements |
| Electrical Sensor `0x0510` | Device Library, 2.6.2 Classification | Device Library, 2.6.1 Revision History | Device Library, 2.6.3 Cluster Requirements |

| Cluster | Identifier | Revision | Features | Attributes and commands |
| --- | --- | --- | --- | --- |
| Identify `0x0003` | Application Cluster, 1.2.3 Cluster ID | Application Cluster, 1.2.1 Revision History | Core, 7.13.2 FeatureMap Attribute | Application Cluster, 1.2.5 Attributes |
| Groups `0x0004` | Application Cluster, 1.3.3 Cluster ID | Application Cluster, 1.3.1 Revision History | Application Cluster, 1.3.4 Features | Application Cluster, 1.3.6 Attributes; Application Cluster, 1.3.7 Commands |
| On/Off `0x0006` | Application Cluster, 1.5.3 Cluster ID | Application Cluster, 1.5.1 Revision History | Application Cluster, 1.5.4 Features | Application Cluster, 1.5.6 Attributes; Application Cluster, 1.5.7 Commands |
| Descriptor `0x001D` | Core, 9.5.3 Cluster ID | Core, 9.5.1 Revision History | Core, 9.5.4 Features | Core, 9.5.6 Attributes |
| Power Source `0x002F` | Core, 11.7.3 Cluster ID | Core, 11.7.1 Revision History | Core, 11.7.4 Features | Core, 11.7.7 Attributes |
| Electrical Power Measurement `0x0090` | Application Cluster, 2.13.3 Cluster ID | Application Cluster, 2.13.1 Revision History | Application Cluster, 2.13.4 Features | Application Cluster, 2.13.6 Attributes |
| Electrical Energy Measurement `0x0091` | Application Cluster, 2.12.3 Cluster ID | Application Cluster, 2.12.1 Revision History | Application Cluster, 2.12.4 Features | Application Cluster, 2.12.6 Attributes |
| Water Heater Management `0x0094` | Application Cluster, 9.5.3 Cluster ID | Application Cluster, 9.5.1 Revision History | Application Cluster, 9.5.4 Features | Application Cluster, 9.5.7 Attributes; Application Cluster, 9.5.8 Commands |
| Device Energy Management `0x0098` | Application Cluster, 9.2.3 Cluster ID | Application Cluster, 9.2.1 Revision History | Application Cluster, 9.2.4 Features | Application Cluster, 9.2.8 Attributes; Application Cluster, 9.2.9 Commands |
| Power Topology `0x009C` | Core, 11.8.3 Cluster ID | Core, 11.8.1 Revision History | Core, 11.8.4 Features | Core, 11.8.5 Attributes |
| Water Heater Mode `0x009E` | Application Cluster, 9.6.3 Cluster ID | Application Cluster, 9.6.1 Revision History | Application Cluster, 9.6.4 Features | Application Cluster, 9.6.6 Attributes; Application Cluster, 1.10.6 Attributes; Application Cluster, 1.10.7 Commands |
| Pump Configuration and Control `0x0200` | Application Cluster, 4.2.3 Cluster ID | Application Cluster, 4.2.1 Revision History | Application Cluster, 4.2.4 Features | Application Cluster, 4.2.7 Attributes |
| Thermostat `0x0201` | Application Cluster, 4.3.3 Cluster ID | Application Cluster, 4.3.1 Revision History | Application Cluster, 4.3.4 Features | Application Cluster, 4.3.11 Attributes; Application Cluster, 4.3.12 Commands |
| Temperature Measurement `0x0402` | Application Cluster, 2.3.3 Cluster ID | Application Cluster, 2.3.1 Revision History | Core, 7.13.2 FeatureMap Attribute | Application Cluster, 2.3.4 Attributes |

The global attributes of every cluster are in Core, 7.13 Global Elements.

Steps and ranges of the mapped quantities of Pump Configuration and Control:

| Attribute | Step | Range | Matter 1.6.1 clause |
| --- | --- | --- | --- |
| MaxPressure `0x0000` | 0.1 kPa | -3276.7 to 3276.7 kPa | Application Cluster, 4.2.7.1 MaxPressure Attribute |
| MaxSpeed `0x0001` | 1 rpm | 0 to 65534 rpm | Application Cluster, 4.2.7.2 MaxSpeed Attribute |
| MaxFlow `0x0002` | 0.1 cubic metre per hour | 0 to 6553.4 cubic metre per hour | Application Cluster, 4.2.7.3 MaxFlow Attribute |
| MinConstPressure `0x0003` | 0.1 kPa | -3276.7 to 3276.7 kPa | Application Cluster, 4.2.7.4 MinConstPressure Attribute |
| MaxConstPressure `0x0004` | 0.1 kPa | -3276.7 to 3276.7 kPa | Application Cluster, 4.2.7.5 MaxConstPressure Attribute |
| MinCompPressure `0x0005` | 0.1 kPa | -3276.7 to 3276.7 kPa | Application Cluster, 4.2.7.6 MinCompPressure Attribute |
| MaxCompPressure `0x0006` | 0.1 kPa | -3276.7 to 3276.7 kPa | Application Cluster, 4.2.7.7 MaxCompPressure Attribute |
| MinConstSpeed `0x0007` | 1 rpm | 0 to 65534 rpm | Application Cluster, 4.2.7.8 MinConstSpeed Attribute |
| MaxConstSpeed `0x0008` | 1 rpm | 0 to 65534 rpm | Application Cluster, 4.2.7.9 MaxConstSpeed Attribute |
| MinConstFlow `0x0009` | 0.1 cubic metre per hour | 0 to 6553.4 cubic metre per hour | Application Cluster, 4.2.7.10 MinConstFlow Attribute |
| MaxConstFlow `0x000A` | 0.1 cubic metre per hour | 0 to 6553.4 cubic metre per hour | Application Cluster, 4.2.7.11 MaxConstFlow Attribute |
| MinConstTemp `0x000B` | 0.01 degree Celsius | -273.15 to 327.67 degree Celsius | Application Cluster, 4.2.7.12 MinConstTemp Attribute |
| MaxConstTemp `0x000C` | 0.01 degree Celsius | -273.15 to 327.67 degree Celsius | Application Cluster, 4.2.7.13 MaxConstTemp Attribute |
| Capacity `0x0013` | 0.005 percent | 0 to 163.835 percent | Application Cluster, 4.2.7.17 Capacity Attribute |

### Composition of the endpoints

The member `composition` gives the source of each mandatory Descriptor
`0x001D` attribute and of the global lists of every cluster. The member
`endpoints` of a device type gives the values.

| Device type | Endpoint, revision | Server clusters | Parts |
| --- | --- | --- | --- |
| Thermostat | `0x0301`, 7 | `0x0003`, `0x0004`, `0x001D`, `0x0201` | none |
| Standalone zone Temperature Sensor | `0x0302`, 3 | `0x0003`, `0x001D`, `0x0402` | none |
| Water Heater | `0x050F`, 1 | `0x001D`, `0x0094`, `0x009E`, `0x0201` | none |
| Pump | `0x0303`, 4 | `0x0003`, `0x0006`, `0x001D`, `0x0200` | none |
| Heat Pump | `0x0309`, 1 | `0x001D` | `0x0011`, `0x0510`, `0x050D` when available, `0x0302` when mounted |
| Heat Pump part | `0x0011`, 1 | `0x001D`, `0x002F` | none |
| Heat Pump part | `0x0510`, 1 | `0x001D`, `0x0090`, `0x0091`, `0x009C` | none |
| Heat Pump part | `0x050D`, 3 | `0x001D`, `0x0098` | none |
| Heat Pump flow water sensor | `0x0302`, 3 | `0x0003`, `0x001D`, `0x0402` | none |

The Device Energy Management part of a heat pump, and its place in `PartsList`,
exist only while the [device publishes its
values](#values-that-a-device-does-not-publish).

- `DeviceTypeList`: DeviceTypeList names the device type of the endpoint and its revision. (Core, 9.5.6.1 DeviceTypeList Attribute)
- `ServerList`: ServerList names the server clusters of the endpoint. (Core, 9.5.6.2 ServerList Attribute)
- `ClientList`: ClientList names the client clusters of the endpoint; no endpoint of this target has one. (Core, 9.5.6.3 ClientList Attribute)
- `PartsList`: PartsList names the endpoints below the endpoint; the descriptor gives their device types, and the implementation that allocates them fills in the numbers. (Core, 9.5.6.4 PartsList Attribute)
- `FeatureMap`: Feature TagList is set on an endpoint that carries a semantic tag, and on no other. (Core, 9.5.4.1 TagList Feature)
- `ClusterRevision`: ClusterRevision is the revision of the cluster in Matter 1.6.1. (Core, 9.5.1 Revision History)
- `GeneratedCommandList`: GeneratedCommandList names the response commands the mounted cluster sends. (Core, 7.13.5 GeneratedCommandList Attribute)
- `AcceptedCommandList`: AcceptedCommandList names the commands the mounted cluster accepts. (Core, 7.13.4 AcceptedCommandList Attribute)
- `AttributeList`: AttributeList names the attributes the mounted cluster has, the global ones included. (Core, 7.13.3 AttributeList Attribute)

### How a value is converted

A quantity is multiplied by the factor, divided by the divisor, and then the
offset is added. The result is rounded to the nearest step of the target type,
and a tie goes to the even step. A result outside the bounds gives no payload
for the whole document, as for every transformed row. A symbol becomes the code
listed for it. A symbol set becomes the sum of the listed bits, or one list
entry per mode number for the supported hot water modes.

Each zone, hot water circuit, pump, heat generator and energy subject has its
own endpoint, so one source key is required per endpoint. This target still
allocates no endpoint. If the resource does not publish the element:

- `null`: the attribute is nullable and is null, where the endpoint has it.
- `feature_not_set`: the feature that asks for the attribute is not set.
- `attribute_omitted`: the optional attribute is left out.
- `declared_value`: the declared value of the same attribute stands in, or
  its [rules](#values-that-a-device-does-not-publish) apply in their order.
- `endpoint_withheld`: the endpoint has no complete source and is withheld.

### Thermostat

| Element | Attribute, cluster / id | Conversion | Bounds | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- |
| `thermal.measurement.air_temperature` | LocalTemperature `0x0201` / `0x0000` | × 100 − 27315 | -27315 to 32767, null | Application Cluster, 4.3.11.2 LocalTemperature Attribute |
| `thermal.limit.absolute_minimum_heating_setpoint` | AbsMinHeatSetpointLimit `0x0201` / `0x0003` | × 100 − 27315 | -27315 to 32767 | Application Cluster, 4.3.11.5 AbsMinHeatSetpointLimit Attribute |
| `thermal.limit.absolute_maximum_heating_setpoint` | AbsMaxHeatSetpointLimit `0x0201` / `0x0004` | × 100 − 27315 | -27315 to 32767 | Application Cluster, 4.3.11.6 AbsMaxHeatSetpointLimit Attribute |
| `thermal.limit.absolute_minimum_cooling_setpoint` | AbsMinCoolSetpointLimit `0x0201` / `0x0005` | × 100 − 27315 | -27315 to 32767 | Application Cluster, 4.3.11.7 AbsMinCoolSetpointLimit Attribute |
| `thermal.limit.absolute_maximum_cooling_setpoint` | AbsMaxCoolSetpointLimit `0x0201` / `0x0006` | × 100 − 27315 | -27315 to 32767 | Application Cluster, 4.3.11.8 AbsMaxCoolSetpointLimit Attribute |
| `thermal.setpoint.occupied_cooling` | OccupiedCoolingSetpoint `0x0201` / `0x0011` | × 100 − 27315 | -27315 to 32767 | Application Cluster, 4.3.11.11 OccupiedCoolingSetpoint Attribute |
| `thermal.setpoint.occupied_heating` | OccupiedHeatingSetpoint `0x0201` / `0x0012` | × 100 − 27315 | -27315 to 32767 | Application Cluster, 4.3.11.12 OccupiedHeatingSetpoint Attribute |
| `thermal.setpoint.temperature_setpoint` | OccupiedHeatingSetpoint `0x0201` / `0x0012` | × 100 − 27315 | -27315 to 32767 | Application Cluster, 4.3.11.12 OccupiedHeatingSetpoint Attribute |
| `thermal.limit.minimum_heating_setpoint` | MinHeatSetpointLimit `0x0201` / `0x0015` | × 100 − 27315 | -27315 to 32767 | Application Cluster, 4.3.11.15 MinHeatSetpointLimit Attribute |
| `thermal.limit.maximum_heating_setpoint` | MaxHeatSetpointLimit `0x0201` / `0x0016` | × 100 − 27315 | -27315 to 32767 | Application Cluster, 4.3.11.16 MaxHeatSetpointLimit Attribute |
| `thermal.limit.minimum_cooling_setpoint` | MinCoolSetpointLimit `0x0201` / `0x0017` | × 100 − 27315 | -27315 to 32767 | Application Cluster, 4.3.11.17 MinCoolSetpointLimit Attribute |
| `thermal.limit.maximum_cooling_setpoint` | MaxCoolSetpointLimit `0x0201` / `0x0018` | × 100 − 27315 | -27315 to 32767 | Application Cluster, 4.3.11.18 MaxCoolSetpointLimit Attribute |
| `thermal.limit.minimum_setpoint_deadband` | MinSetpointDeadBand `0x0201` / `0x0019` | × 10 | 0 to 127 | Application Cluster, 4.3.11.19 MinSetpointDeadBand Attribute |
| `thermal.mode.zone_cooling` | SystemMode `0x0201` / `0x001C` | off 0; auto, eco and on 3 | 0 to 9 | Application Cluster, 4.3.11.22 SystemMode Attribute; 4.3.10.20 SystemModeEnum Type |
| `thermal.mode.zone` | SystemMode `0x0201` / `0x001C` | off 0; auto, comfort, eco and on 4 | 0 to 9 | Application Cluster, 4.3.11.22 SystemMode Attribute; 4.3.10.20 SystemModeEnum Type |

`thermal.setpoint.temperature_setpoint` is the source of
`OccupiedHeatingSetpoint` only in a zone that does not publish
`thermal.setpoint.occupied_heating`. The two are different facts, so a zone
that publishes both uses the occupied one.

| Value | Basis | Sentence | Matter 1.6.1 clause |
| --- | --- | --- | --- |
| Thermostat `FeatureMap` | design | The feature map follows the facts a zone publishes: Heating with a heating setpoint and thermal.mode.zone, Cooling with thermal.setpoint.occupied_cooling and thermal.mode.zone_cooling, both when both pairs are published, and AutoMode only with both. A heating setpoint is thermal.setpoint.occupied_heating or thermal.setpoint.temperature_setpoint. A zone with neither pair has no Thermostat endpoint. | Application Cluster, 4.3.4 Features |
| Thermostat `ControlSequenceOfOperation` | design | The control sequence follows the feature map: HeatingOnly with Heating alone, CoolingOnly with Cooling alone and CoolingAndHeating with both. No reheat is claimed. A write of any valid value of the enumeration is accepted and ignored: it sends no request, and the declared value stays. | Application Cluster, 4.3.11.21 ControlSequenceOfOperation Attribute; Application Cluster, 4.3.10.16 ControlSequenceOfOperationEnum Type |
| Thermostat `AbsMinHeatSetpointLimit` | design | Where a zone with Heating publishes no absolute minimum that admits its setpoint, AbsMinHeatSetpointLimit is -50 degree Celsius, the lower end of the range of the setpoint in the thermal pack. The default range of the cluster never applies, and the device itself refuses a value it cannot take. | Application Cluster, 4.3.11.5 AbsMinHeatSetpointLimit Attribute; Application Cluster, 4.3.6 Setpoint Limits |
| Thermostat `AbsMaxHeatSetpointLimit` | design | Where a zone with Heating publishes no absolute maximum that admits its setpoint, AbsMaxHeatSetpointLimit is 150 degree Celsius, the upper end of the range of the setpoint in the thermal pack, less MinSetpointDeadBand in a zone with AutoMode. The default range of the cluster never applies, and the device itself refuses a value it cannot take. | Application Cluster, 4.3.11.6 AbsMaxHeatSetpointLimit Attribute; Application Cluster, 4.3.6 Setpoint Limits |
| Thermostat `AbsMinCoolSetpointLimit` | design | Where a zone with Cooling publishes no absolute minimum that admits its setpoint, AbsMinCoolSetpointLimit is -50 degree Celsius, the lower end of the range of the setpoint in the thermal pack, plus MinSetpointDeadBand in a zone with AutoMode. The default range of the cluster never applies, and the device itself refuses a value it cannot take. | Application Cluster, 4.3.11.7 AbsMinCoolSetpointLimit Attribute; Application Cluster, 4.3.6 Setpoint Limits |
| Thermostat `AbsMaxCoolSetpointLimit` | design | Where a zone with Cooling publishes no absolute maximum that admits its setpoint, AbsMaxCoolSetpointLimit is 150 degree Celsius, the upper end of the range of the setpoint in the thermal pack. The default range of the cluster never applies, and the device itself refuses a value it cannot take. | Application Cluster, 4.3.11.8 AbsMaxCoolSetpointLimit Attribute; Application Cluster, 4.3.6 Setpoint Limits |
| Thermostat `MinSetpointDeadBand` | design | A published dead band counts only where the reported cooling setpoint is at least that far above the reported heating setpoint. Where a zone with AutoMode publishes no such dead band, MinSetpointDeadBand is 0, the lower end of the range of the attribute, and the default of the cluster never applies. | Application Cluster, 4.3.11.19 MinSetpointDeadBand Attribute; Application Cluster, 4.3.6 Setpoint Limits |
| Identify `IdentifyTime` | design | No identification runs until a client starts one, so IdentifyTime starts at 0 and the Identify server counts a started time down. | Application Cluster, 1.2.5.1 IdentifyTime Attribute |
| Identify `IdentifyType` | design | The heating equipment gives no identification signal of its own, so IdentifyType is None. | Application Cluster, 1.2.5.2 IdentifyType Attribute; Application Cluster, 1.2.4.1 IdentifyTypeEnum Type |
| Identify `FeatureMap` | clause | The Identify cluster defines no feature. | Core, 7.13.2 FeatureMap Attribute |
| Groups `NameSupport` | design | The Matter library keeps the group table of the node and a name for each group, so NameSupport has bit GroupNames. No fact of the catalog holds a group. | Application Cluster, 1.3.6.1 NameSupport Attribute; Application Cluster, 1.3.5.1 NameSupportBitmap Type |
| Groups `FeatureMap` | design | The node of this target is always able to communicate, so its Thermostat has the Groups cluster. Feature GroupNames is set, as bit GroupNames of NameSupport requires. | Application Cluster, 1.3.4 Features; Device Library, 9.1.5 Cluster Requirements; Device Library, 1.1.4 Common Capability Conditions |
| Descriptor `TagList` | design | Where a node has two or more endpoints of this device type under one parent, each carries one semantic tag of the Common Number namespace, numbered from 1 in the order of the resource identities; a single endpoint carries none. | Core, 9.5.6.5 TagList Attribute; Core, 9.2.9 Disambiguation; Standard Namespaces, 8 Common Number Semantic Tag Namespace |

`ClusterRevision` is a clause constant of each cluster: Thermostat 11, Identify 6, Groups 4.

The features of a zone and what they carry:

| Zone publishes | FeatureMap | ControlSequenceOfOperation | SystemMode values |
| --- | --- | --- | --- |
| a heating setpoint and `thermal.mode.zone` | Heating, 1 | HeatingOnly, 2 | Off 0, Heat 4 |
| `thermal.setpoint.occupied_cooling` and `thermal.mode.zone_cooling` | Cooling, 2 | CoolingOnly, 0 | Off 0, Cool 3 |
| both pairs | Heating, Cooling and AutoMode, 35 | CoolingAndHeating, 4 | Off 0, Auto 1, Cool 3, Heat 4 |

Every attribute, command and write route of a side needs the feature of that
side, so a side without its feature has none. The heating setpoint and its
limits are carried only with Heating, and the cooling setpoint and its limits
only with Cooling. MinSetpointDeadBand is carried only with AutoMode. A zone
with neither pair has no Thermostat endpoint.

`thermal.mode.zone` is the mode of the heating side and
`thermal.mode.zone_cooling` is the mode of the cooling side, and `SystemMode` is
derived from them (design; Application Cluster, 4.3.11.22 SystemMode Attribute;
4.3.10.20 SystemModeEnum Type):

With both Heating and Cooling, SystemMode is Off when both modes are off, Heat
when only the heating mode is not off, Cool when only the cooling mode is not
off, and Auto when neither is off. With one of the two features it is the code
of the mode of that side.

| Heating mode | Cooling mode | SystemMode |
| --- | --- | --- |
| off | off | Off, 0 |
| not off | off | Heat, 4 |
| off | not off | Cool, 3 |
| not off | not off | Auto, 1 |

A missing mode of a side the zone advertises withholds the endpoint, as for any
missing source of `SystemMode`, and an unavailable one gives no payload for the
whole document. The value is never taken from the other side, from a setpoint or
from a default.

`thermal.configuration.control_sequence` stays `unknown`, because the declared
sequence follows from the facts the zone publishes. So does
`thermal.operation.set_control_sequence`: the declared sequence can differ from
the configured one, and a write of the value just read must not turn off cooling
or reheat.

#### Setpoint limits

The rules below hold for a zone and for a hot water circuit. The clause of the
relations between limits and setpoint is Application Cluster, 4.3.6 Setpoint
Limits.

- The published setpoint is always inside the reported limits. A published limit
  that would exclude the setpoint counts as not published. Both are compared
  after conversion.
- An absolute limit that counts as not published has its declared value, -50 or
  150 degree Celsius, moved by the dead band in a zone with AutoMode as the
  declared values state. -50 and 150 degree Celsius are the ends of the
  setpoint range in the [thermal pack](../packs/thermal-hvac-v1.md), 223.15 to
  423.15 K. The default range of the cluster never applies.
- The same rules hold for the cooling setpoint of a zone and its four limits
  (design): a published limit that would exclude it counts as not published.
- `MinHeatSetpointLimit`, `MaxHeatSetpointLimit`, `MinCoolSetpointLimit` and
  `MaxCoolSetpointLimit` are left out when the zone publishes none, and always
  for hot water. The absolute limit then takes their place, as their fallback
  states (Application Cluster, 4.3.11 Attributes).
- A write of a setpoint outside the reported limits of its side is refused with
  `CONSTRAINT_ERROR` (Application Cluster, 4.3.11.11 OccupiedCoolingSetpoint
  Attribute; 4.3.11.12 OccupiedHeatingSetpoint Attribute). Inside them the
  device decides: a value it cannot take is refused by the device.

#### Dead band between the two setpoints

With AutoMode the cooling setpoint is at least `MinSetpointDeadBand` above the
heating setpoint (Application Cluster, 4.3.6 Setpoint Limits; 4.3.11.19
MinSetpointDeadBand Attribute). The attribute counts in steps of 0.1 kelvin and
the setpoints in steps of 0.01 degree. This project keeps the rule as follows.

| Basis | Sentence | Matter 1.6.1 clause |
| --- | --- | --- |
| design | In a zone with AutoMode a setpoint write that would bring the two setpoints closer than MinSetpointDeadBand also requests the other setpoint, at the written value plus the dead band for cooling or less the dead band for heating. Where that value is outside the reported limits of the other side, the write is refused with CONSTRAINT_ERROR and sends no request. Where one of the two requests is refused, the write ends with FAILURE and both setpoints follow the values read back. | Application Cluster, 4.3.6 Setpoint Limits |
| design | In a zone with AutoMode SetpointRaiseLower stops a heating setpoint at the cooling maximum less the dead band and a cooling setpoint at the heating minimum plus the dead band, and then moves the other setpoint as a write does. | Application Cluster, 4.3.6 Setpoint Limits |

No catalog operation sets the dead band, so no write of `MinSetpointDeadBand`
reaches an operation.

#### Standalone zone temperature readout

**Requirements.** Matter R1.6.1 Device Library §§7.4.1–7.4.5 define
Temperature Sensor `0x0302` revision 3 as a Simple endpoint with Identify
`0x0003` and Temperature Measurement `0x0402` servers. The Base Device Type
requires Descriptor `0x001D` (§1.1.7). Core §§9.2.1, 9.2.7.3 and 9.2.8 govern
the endpoint's type, single parent and Root Node membership. Core §9.2.9 and
Device Library §§1.1.6.1 and 1.1.8 require disambiguation for overlapping
application types on sibling endpoints. For Temperature Sensor the mechanism
is Descriptor `TagList` `0x0004` and feature bit 0 (Core §§9.5.4.1 and 9.5.6.5).

**Placement and identity.** This target puts the zone endpoint directly below
the Root Node. The Root Node's `PartsList` includes its address, and the zone
has empty `PartsList` and `ClientList`. The same zone has one address within
the node while exposed, keyed by the exact `ResourceID` of its `resource.zone`. Updates,
expiry, and changes between Temperature Sensor and Thermostat keep that address.
Temporary withholding or refusal reserves the address for the same zone.
The binding owns persistent allocation across restart and retirement of removed
addresses under Core §9.2.10. A withdrawn endpoint is removed from `PartsList`.
If the zone is exposed again after removal, it gets a new address under the
dynamic allocation rules. An in-place change of device type replaces the
endpoint's type list, server list, attributes and routes together. The binding
reports the configuration change and changed fixed attributes as required by
Core §9.2.11. The Thermostat keeps its existing Descriptor and feature rules.

The target puts one tag on each standalone readout, including a singleton.
Common Location `0x06`, Zone `0x04` is the standard tag (Standard Namespaces
chapter 7). The target qualifies it with `Zone {endpoint_number}` in decimal,
using the standard `Label` field (Core §7.19.2.46) and `MfgCode: null`.
For example, endpoints 4 and 7 carry `Zone 4` and `Zone 7`. Their tag sets
stay distinct if the temperatures match. A surviving readout keeps its label
as siblings appear, change type or are withdrawn. The label is local to the node. The target
omits optional `EndpointUniqueID` (Core §9.5.6.6) and supplies no Bridged Node
device type or manufacturer identity. The Heat Pump flow water sensor remains
a separate child of its generator.

**Source and selection.** The `alternate_target` of
`thermal.measurement.air_temperature` uses the row's exact runtime FactKey in
`thermal.dimension.zone` and the same snapshot and revision binding as the
Thermostat mapping. Admission requires one qualified, observed quantity of
that exact zone in `unit.kelvin`. A room, terminal, system, or another zone
cannot supply the reading. Terminal and system modes do not count as zone mode
evidence. The generic setpoint alone admits neither a Thermostat feature nor a
readout.

The existing same-zone Heating and Cooling admission rules take priority.
Keep the complete Thermostat, including `LocalTemperature`, its admitted
features and their routes. Loss of one side keeps the remaining admitted side.
A missing or rejected input of an advertised side follows the existing
Thermostat absence and refusal rules. Only a change in admission that leaves
neither side permits the sensor alternative. Conversely, admission of either
side replaces the readout with the Thermostat. Only one of these application
device types is selected for the zone at a time. If an admission change leaves
the zone with neither representation, remove its endpoint and retire its address.

| Attribute | Basis | Value | Matter 1.6.1 clause |
| --- | --- | --- | --- |
| Temperature Measurement `MeasuredValue` `0x0000` | clause and design | Read-only. Convert as `K × 100 − 27315`, nearest ties to even. Encoded range −27315 to 32767, nullable. | Application Cluster, 2.3.4.1 MeasuredValue Attribute; Core, 7.19.2.9 Temperature Type |
| Temperature Measurement `MinMeasuredValue` `0x0001` and `MaxMeasuredValue` `0x0002` | clause | Mandatory, read-only and null because the measuring range is unknown. | Application Cluster, 2.3.4.2 MinMeasuredValue Attribute; 2.3.4.3 MaxMeasuredValue Attribute |
| Temperature Measurement `FeatureMap` and `ClusterRevision` | clause | `0` and `6`. The cluster has no commands. | Core, 7.13 Global Elements; Application Cluster, 2.3.1 Revision History |
| Identify `IdentifyTime` and `IdentifyType` | design | Start the local timer at `0`. Use `None` for the effect, since no identification signal is established. | Application Cluster, 1.2.4.1 IdentifyTypeEnum Type; 1.2.5.1 IdentifyTime Attribute; 1.2.5.2 IdentifyType Attribute |
| Identify `FeatureMap` and `ClusterRevision` | clause | `0` and `6`. | Core, 7.13 Global Elements; Application Cluster, 1.2.1 Revision History |

The conversion uses the exact Kelvin quantity before rounding. For example,
294.655 K gives 2150 (21.50 °C). At most 0.005 °C of sub-step precision is lost
on the wire. The [thermal pack](../packs/thermal-hvac-v1.md) still governs
semantic admission. The source quantity, precision and lineage remain upstream.
The wire bounds supply no sensor-specific range. Optional `Tolerance` and
Thermostat User Interface Configuration are omitted. The required Identify
command `0x00` and write of `IdentifyTime` operate on the endpoint's local
countdown (Application Cluster §§1.2.5.1 and 1.2.6.1). Optional `TriggerEffect`
is omitted. The readout has no HVAC command, setpoint, mode or control route.

**Absence and withdrawal.** The first admitted ambient observation establishes
readout eligibility while the measurement and zone remain published. Each
eligible update replaces the reading. A missing sample in an admitted cut,
including confirmed expiry or unavailability represented by absence in the
matching [evaluation view](../kernel.md#type-evaluationview), leaves an
eligible sensor in place with `MeasuredValue` null. If the supplied cut itself
is stale, unavailable, conflicted, invalid, revision-mismatched, ambiguous,
or has a nonrepresentable converted value, the whole-document guards return
no payload. The last-known-good state stays upstream and never supplies a
current readout. Measurement withdrawal clears eligibility and removes a
mounted sensor. An admitted Thermostat remains subject to its own absence
rules. Zone withdrawal removes the endpoint and its routes. If the binding
later republishes the zone after removal, a new admitted observation is needed
for the readout whenever its measurement admission was withdrawn.

### Water Heater

| Element | Attribute, cluster / id | Conversion | Bounds | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- |
| `thermal.dhw.heater_types` | HeaterTypes `0x0094` / `0x0000` | immersion_element_1 1, immersion_element_2 2, heat_pump 4, boiler 8, other 16 | 0 to 31 | Application Cluster, 9.5.7.1 HeaterTypes Attribute; 9.5.6.1 WaterHeaterHeatSourceBitmap Type |
| `thermal.dhw.heat_demand` | HeatDemand `0x0094` / `0x0001` | immersion_element_1 1, immersion_element_2 2, heat_pump 4, boiler 8, other 16 | 0 to 31 | Application Cluster, 9.5.7.2 HeatDemand Attribute; 9.5.6.1 WaterHeaterHeatSourceBitmap Type |
| `thermal.dhw.boost_state` | BoostState `0x0094` / `0x0005` | inactive 0, active 1 | 0 to 1 | Application Cluster, 9.5.7.6 BoostState Attribute; 9.5.6.2 BoostStateEnum Type |
| `thermal.mode.dhw_supported` | SupportedModes.Mode `0x009E` / `0x0000` | off 0, auto 1, eco 2, manual and on 3, timed 5, vacation 6 | 0 to 255 | Application Cluster, 1.10.6.1 SupportedModes Attribute |
| `thermal.mode.dhw` | CurrentMode `0x009E` / `0x0001` | off 0, auto 1, eco 2, manual and on 3, timed 5, vacation 6 | 0 to 255 | Application Cluster, 1.10.6.2 CurrentMode Attribute |
| `thermal.measurement.dhw_temperature` | LocalTemperature `0x0201` / `0x0000` | × 100 − 27315 | -27315 to 32767, null | Application Cluster, 4.3.11.2 LocalTemperature Attribute |
| `thermal.setpoint.dhw_temperature_setpoint` | OccupiedHeatingSetpoint `0x0201` / `0x0012` | × 100 − 27315 | -27315 to 32767 | Application Cluster, 4.3.11.12 OccupiedHeatingSetpoint Attribute |
| `thermal.dhw.setpoint_temperature_minimum` | AbsMinHeatSetpointLimit `0x0201` / `0x0003` | × 100 − 27315 | -27315 to 32767 | Application Cluster, 4.3.11.5 AbsMinHeatSetpointLimit Attribute |
| `thermal.dhw.setpoint_temperature_maximum` | AbsMaxHeatSetpointLimit `0x0201` / `0x0004` | × 100 − 27315 | -27315 to 32767 | Application Cluster, 4.3.11.6 AbsMaxHeatSetpointLimit Attribute |

| Value | Basis | Sentence | Matter 1.6.1 clause |
| --- | --- | --- | --- |
| Thermostat `FeatureMap` | clause | The Water Heater device type requires the Thermostat cluster with feature Heating; no other feature is set. | Application Cluster, 4.3.4 Features; Device Library, 14.2.6 Element Requirements |
| Thermostat `ControlSequenceOfOperation` | clause | With feature Heating alone the only control sequence without reheat is HeatingOnly. A write of any valid value of the enumeration is accepted and ignored: it sends no request, and the declared value stays. | Application Cluster, 4.3.11.21 ControlSequenceOfOperation Attribute; Application Cluster, 4.3.10.16 ControlSequenceOfOperationEnum Type |
| Thermostat `AbsMinHeatSetpointLimit` | design | Where a hot water circuit publishes no absolute minimum that admits its setpoint, AbsMinHeatSetpointLimit is -50 degree Celsius, the lower end of the range of the setpoint in the thermal pack. The default range of the cluster never applies, and the device itself refuses a value it cannot take. | Application Cluster, 4.3.11.5 AbsMinHeatSetpointLimit Attribute; Application Cluster, 4.3.6 Setpoint Limits |
| Thermostat `AbsMaxHeatSetpointLimit` | design | Where a hot water circuit publishes no absolute maximum that admits its setpoint, AbsMaxHeatSetpointLimit is 150 degree Celsius, the upper end of the range of the setpoint in the thermal pack. The default range of the cluster never applies, and the device itself refuses a value it cannot take. | Application Cluster, 4.3.11.6 AbsMaxHeatSetpointLimit Attribute; Application Cluster, 4.3.6 Setpoint Limits |
| Thermostat `SystemMode` | design | The thermostat of a hot water circuit is Off while thermal.mode.dhw is off and Heat in every other mode; the exact mode is in Water Heater Mode. | Application Cluster, 4.3.11.22 SystemMode Attribute; Application Cluster, 4.3.10.20 SystemModeEnum Type |
| Water Heater Mode `SupportedModes.Label` | design | The label of a hot water mode is the English name of its symbol; the entry that manual and on share is Manual. | Application Cluster, 1.10.5.2.1 Label Field |
| Water Heater Mode `SupportedModes.ModeTags` | design | The mode tags of a hot water mode state its meaning: off is Off, auto is Auto and Timed, eco is LowEnergy, manual and on are Manual, timed is Timed, vacation is Vacation. No two entries have the same tags, so manual and on are one entry. Each tag is a ModeTagStruct with its Value and no MfgCode. | Application Cluster, 1.10.5.2.3 ModeTags Field; Application Cluster, 9.6.7.1 Mode Tags; Application Cluster, 1.10.6.1 SupportedModes Attribute |
| Water Heater Mode `FeatureMap` | clause | The only feature bit of Water Heater Mode, OnOff, is disallowed. | Application Cluster, 9.6.4 Features |
| Water Heater Management `FeatureMap` | design | Neither EnergyManagement nor TankPercent is set, because the elements behind them stay unmapped. | Application Cluster, 9.5.4 Features |
| Descriptor `TagList` | design | Where a node has two or more endpoints of this device type under one parent, each carries one semantic tag of the Common Number namespace, numbered from 1 in the order of the resource identities; a single endpoint carries none. | Core, 9.5.6.5 TagList Attribute; Core, 9.2.9 Disambiguation; Standard Namespaces, 8 Common Number Semantic Tag Namespace |

`ClusterRevision` is a clause constant of each cluster: Thermostat 11, Water Heater Mode 1, Water Heater Management 2.

A limit comes from the same `thermal.dimension.dhw_setpoint` record as the
setpoint. That is the one record whose `thermal.dhw.setpoint_temperature_value`
equals `thermal.setpoint.dhw_temperature_setpoint`. With no such record, or with
more than one, the circuit counts as publishing no limits. The rules under
[Setpoint limits](#setpoint-limits) then apply.

`SupportedModes` holds one entry for each mode number of the symbols the circuit
reports in `thermal.mode.dhw_supported`. The numbers are fixed, so reading or
writing one needs no search through the mode tags. `manual` and `on` have the
same tags, and no two entries may (Application Cluster, 1.10.6.1 SupportedModes
Attribute). They share mode 3, labelled Manual, whether the circuit reports both
or only one. Reading either gives mode 3. Choosing mode 3 requests `manual` where
the circuit offers it and `on` otherwise. The attribute takes 2 to 255 entries; a
circuit whose modes give fewer than two entries is withheld. `CurrentMode` is
always one of these entries: the last part of the symbol of `thermal.mode.dhw`
must be in the reported list. A current mode that is not in it is not
representable.

### Pump

| Element | Attribute, cluster / id | Conversion | Bounds | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- |
| `thermal.status.pump_running` | OnOff `0x0006` / `0x0000` | off 0, on 1 | 0 to 1 | Application Cluster, 1.5.6.2 OnOff Attribute |
| `thermal.nameplate.pump_maximum_pressure` | MaxPressure `0x0200` / `0x0000` | × 1 / 100 | -32767 to 32767, null | Application Cluster, 4.2.7.1 MaxPressure Attribute |
| `thermal.nameplate.pump_maximum_speed` | MaxSpeed `0x0200` / `0x0001` | × 60 | 0 to 65534, null | Application Cluster, 4.2.7.2 MaxSpeed Attribute |
| `thermal.nameplate.pump_maximum_flow` | MaxFlow `0x0200` / `0x0002` | × 36000 | 0 to 65534, null | Application Cluster, 4.2.7.3 MaxFlow Attribute |
| `thermal.nameplate.pump_minimum_constant_pressure` | MinConstPressure `0x0200` / `0x0003` | × 1 / 100 | -32767 to 32767, null | Application Cluster, 4.2.7.4 MinConstPressure Attribute |
| `thermal.nameplate.pump_maximum_constant_pressure` | MaxConstPressure `0x0200` / `0x0004` | × 1 / 100 | -32767 to 32767, null | Application Cluster, 4.2.7.5 MaxConstPressure Attribute |
| `thermal.nameplate.pump_minimum_compensated_pressure` | MinCompPressure `0x0200` / `0x0005` | × 1 / 100 | -32767 to 32767, null | Application Cluster, 4.2.7.6 MinCompPressure Attribute |
| `thermal.nameplate.pump_maximum_compensated_pressure` | MaxCompPressure `0x0200` / `0x0006` | × 1 / 100 | -32767 to 32767, null | Application Cluster, 4.2.7.7 MaxCompPressure Attribute |
| `thermal.nameplate.pump_minimum_constant_speed` | MinConstSpeed `0x0200` / `0x0007` | × 60 | 0 to 65534, null | Application Cluster, 4.2.7.8 MinConstSpeed Attribute |
| `thermal.nameplate.pump_maximum_constant_speed` | MaxConstSpeed `0x0200` / `0x0008` | × 60 | 0 to 65534, null | Application Cluster, 4.2.7.9 MaxConstSpeed Attribute |
| `thermal.nameplate.pump_minimum_constant_flow` | MinConstFlow `0x0200` / `0x0009` | × 36000 | 0 to 65534, null | Application Cluster, 4.2.7.10 MinConstFlow Attribute |
| `thermal.nameplate.pump_maximum_constant_flow` | MaxConstFlow `0x0200` / `0x000A` | × 36000 | 0 to 65534, null | Application Cluster, 4.2.7.11 MaxConstFlow Attribute |
| `thermal.nameplate.pump_minimum_constant_temperature` | MinConstTemp `0x0200` / `0x000B` | × 100 − 27315 | -27315 to 32767, null | Application Cluster, 4.2.7.12 MinConstTemp Attribute |
| `thermal.nameplate.pump_maximum_constant_temperature` | MaxConstTemp `0x0200` / `0x000C` | × 100 − 27315 | -27315 to 32767, null | Application Cluster, 4.2.7.13 MaxConstTemp Attribute |
| `thermal.mode.pump_effective_operation` | EffectiveOperationMode `0x0200` / `0x0011` | normal 0, minimum 1, maximum 2, local 3 | 0 to 3 | Application Cluster, 4.2.7.15 EffectiveOperationMode Attribute; 4.2.6.2 OperationModeEnum Type |
| `thermal.mode.pump_effective_control` | EffectiveControlMode `0x0200` / `0x0012` | constant_speed 0, constant_pressure 1, proportional_pressure 2, constant_flow 3, constant_temperature 5, automatic 7 | 0 to 7 | Application Cluster, 4.2.7.16 EffectiveControlMode Attribute; 4.2.6.3 ControlModeEnum Type |
| `thermal.measurement.pump_capacity` | Capacity `0x0200` / `0x0013` | × 20000 | 0 to 32767, null | Application Cluster, 4.2.7.17 Capacity Attribute |
| `thermal.mode.pump_operation` | OperationMode `0x0200` / `0x0020` | normal 0, minimum 1, maximum 2, local 3 | 0 to 3 | Application Cluster, 4.2.7.22 OperationMode Attribute; 4.2.6.2 OperationModeEnum Type |

| Value | Basis | Sentence | Matter 1.6.1 clause |
| --- | --- | --- | --- |
| Pump Configuration and Control `FeatureMap` | design | The feature map is derived from what the pump publishes: a control mode is a feature when the pump publishes a limit of that mode or runs in it. SPD is also set while an operation mode is minimum or maximum, and LOCAL while one is local, because those modes require the feature. The cluster requires at least one of the five constant or compensated modes, so a pump that shows none has no endpoint. | Application Cluster, 4.2.4 Features; Application Cluster, 4.2.6.2 OperationModeEnum Type; Application Cluster, 4.2.6.3 ControlModeEnum Type; Application Cluster, 4.2.7 Attributes |
| On/Off `FeatureMap` | design | A pump is no light and accepts On as well as Off, so no feature of the On/Off cluster is set. | Application Cluster, 1.5.4 Features |
| Identify `IdentifyTime` | design | No identification runs until a client starts one, so IdentifyTime starts at 0 and the Identify server counts a started time down. | Application Cluster, 1.2.5.1 IdentifyTime Attribute |
| Identify `IdentifyType` | design | The heating equipment gives no identification signal of its own, so IdentifyType is None. | Application Cluster, 1.2.5.2 IdentifyType Attribute; Application Cluster, 1.2.4.1 IdentifyTypeEnum Type |
| Identify `FeatureMap` | clause | The Identify cluster defines no feature. | Core, 7.13.2 FeatureMap Attribute |
| Descriptor `TagList` | design | Where a node has two or more endpoints of this device type under one parent, each carries one semantic tag of the Common Number namespace, numbered from 1 in the order of the resource identities; a single endpoint carries none. | Core, 9.5.6.5 TagList Attribute; Core, 9.2.9 Disambiguation; Standard Namespaces, 8 Common Number Semantic Tag Namespace |

Ten limits belong to one control mode each. The pump has such an attribute only
with the feature of that mode or with AUTO, as its conformance states. With
neither, the attribute is not exposed at all, not even as null. An exposed limit
that the pump does not publish is null.

| Feature, or AUTO | Attributes |
| --- | --- |
| PRSCONST | MinConstPressure, MaxConstPressure |
| PRSCOMP | MinCompPressure, MaxCompPressure |
| SPD | MinConstSpeed, MaxConstSpeed |
| FLW | MinConstFlow, MaxConstFlow |
| TEMP | MinConstTemp, MaxConstTemp |

`ClusterRevision` is a clause constant of each cluster: Pump Configuration and Control 5, On/Off 6, Identify 6.

### Heat Pump

A Heat Pump is composed of at least a Power Source `0x0011`, an Electrical
Sensor `0x0510` and a Device Energy Management `0x050D` endpoint (Device
Library, 14.5.6 Device Type Requirements).

| Element | Attribute, cluster / id | Conversion | Bounds | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- |
| `thermal.measurement.electrical_power` | ActivePower `0x0090` / `0x0008` | × 1000 | -4611686018427387904 to 4611686018427387904, null | Application Cluster, 2.13.6.9 ActivePower Attribute |
| `thermal.energy.electrical_consumed` | PeriodicEnergyImported.Energy `0x0091` / `0x0003` | × 5 / 18 | 0 to 4611686018427387904, null | Application Cluster, 2.12.6.4 PeriodicEnergyImported Attribute |
| `energy.esa.type` | ESAType `0x0098` / `0x0000` | evse 0, space_heating 1, water_heating 2, space_cooling 3, space_heating_cooling 4, battery_storage 5, solar_pv 6, fridge_freezer 7, washing_machine 8, dishwasher 9, cooking 10, home_water_pump 11, irrigation_water_pump 12, pool_pump 13, other 255 | 0 to 255 | Application Cluster, 9.2.8.1 ESAType Attribute; 9.2.7.2 ESATypeEnum Type |
| `energy.esa.can_generate` | ESACanGenerate `0x0098` / `0x0001` | false 0, true 1 | 0 to 1 | Application Cluster, 9.2.8.2 ESACanGenerate Attribute |
| `energy.esa.state` | ESAState `0x0098` / `0x0002` | offline 0, online 1, fault 2, power_adjust_active 3, paused 1 | 0 to 3 | Application Cluster, 9.2.8.3 ESAState Attribute; 9.2.7.3 ESAStateEnum Type |
| `energy.esa.minimum_power` | AbsMinPower `0x0098` / `0x0003` | × 1000 | -9223372036854775808 to 9223372036854775807 | Application Cluster, 9.2.8.4 AbsMinPower Attribute |
| `energy.esa.maximum_power` | AbsMaxPower `0x0098` / `0x0004` | × 1000 | -9223372036854775808 to 9223372036854775807 | Application Cluster, 9.2.8.5 AbsMaxPower Attribute |
| `energy.esa.adjustment_minimum_power` | PowerAdjustmentCapability.PowerAdjustCapability.MinPower `0x0098` / `0x0005` | × 1000 | -9223372036854775808 to 9223372036854775807, null | Application Cluster, 9.2.8.6 PowerAdjustmentCapability Attribute; 9.2.7.10.1 MinPower Field |
| `energy.esa.adjustment_maximum_power` | PowerAdjustmentCapability.PowerAdjustCapability.MaxPower `0x0098` / `0x0005` | × 1000 | -9223372036854775808 to 9223372036854775807, null | Application Cluster, 9.2.8.6 PowerAdjustmentCapability Attribute; 9.2.7.10.2 MaxPower Field |
| `energy.esa.adjustment_minimum_duration` | PowerAdjustmentCapability.PowerAdjustCapability.MinDuration `0x0098` / `0x0005` | × 1 | 0 to 4294967295, null | Application Cluster, 9.2.8.6 PowerAdjustmentCapability Attribute; 9.2.7.10.3 MinDuration field |
| `energy.esa.adjustment_maximum_duration` | PowerAdjustmentCapability.PowerAdjustCapability.MaxDuration `0x0098` / `0x0005` | × 1 | 0 to 4294967295, null | Application Cluster, 9.2.8.6 PowerAdjustmentCapability Attribute; 9.2.7.10.4 MaxDuration field |
| `energy.esa.adjustment_cause` | PowerAdjustmentCapability.Cause `0x0098` / `0x0005` | no_adjustment 0, local_optimization 1, grid_optimization 2 | 0 to 2, null | Application Cluster, 9.2.8.6 PowerAdjustmentCapability Attribute; 9.2.7.12.1 Cause field; 9.2.7.8 PowerAdjustReasonEnum Type |
| `energy.esa.opt_out` | OptOutState `0x0098` / `0x0007` | no_opt_out 0, local_opt_out 1, grid_opt_out 2, opt_out 3 | 0 to 3 | Application Cluster, 9.2.8.8 OptOutState Attribute; 9.2.7.4 OptOutStateEnum Type |

Power drawn by the generator is positive, in line with the import sense of
`ActivePower`. The energy row carries the element with period `day` and period
offset 0. The Device Energy Management values come from the energy subject of the
same generator. The own code of `paused` needs feature Pausable, which is not set,
so that state becomes Online and the row declares the loss.

`PowerAdjustmentCapability` takes at most eight entries (Application Cluster,
9.2.7.11 PowerAdjustCapabilityStruct Type). A subject with more ranges is not
representable. The attribute is nullable, and null states that no adjustment is
possible (Application Cluster, 9.2.8.6 PowerAdjustmentCapability Attribute).
`OptOutState` is not nullable, so a generator that publishes no
`energy.esa.opt_out` has no Device Energy Management part, as for the other
mandatory values of this cluster.

The time zone is the element `equipment.time.timezone` of the unit of the meter.
A text that does not fix the local midnight counts as missing. An observation
time on another clock is never read as UTC.

| Value | Basis | Sentence | Matter 1.6.1 clause |
| --- | --- | --- | --- |
| Power Source `Status` | design | No element states the supply state of a heat generator, so Status is Unspecified. | Core, 11.7.7.1 Status Attribute; Core, 11.7.6.4 PowerSourceStatusEnum Type |
| Power Source `Order` | design | A heat pump has one power source, so its Order is 0. | Core, 11.7.7.2 Order Attribute |
| Power Source `Description` | design | The power source of a heat pump is described as "Mains". | Core, 11.7.7.3 Description Attribute |
| Power Source `WiredCurrentType` | design | A heat pump is supplied with alternating current, so WiredCurrentType is AC. | Core, 11.7.7.6 WiredCurrentType Attribute; Core, 11.7.6.5 WiredCurrentTypeEnum Type |
| Power Source `EndpointList` | design | The power source of a heat pump supplies the Heat Pump endpoint and all its parts, so EndpointList names exactly those endpoints; the implementation that allocates them fills in the numbers. | Core, 11.7.7.32 EndpointList Attribute |
| Power Source `FeatureMap` | design | A heat pump is supplied by wire and not by a battery, so only feature Wired is set. | Core, 11.7.4 Features; Device Library, 14.5.6.2 Element Requirements on Component Device Types |
| Power Source `0x0011` Descriptor `TagList` | clause | The Power Source endpoint of a heat pump carries the tag Grid of the Power Source namespace. | Core, 9.5.6.5 TagList Attribute; Device Library, 14.5.6.3 Semantic Tag Requirements on Component Device Types; Standard Namespaces, 14.1 Grid Tag |
| Power Topology `FeatureMap` | design | The electrical sensor of a heat pump measures the Heat Pump endpoint and its parts, so Power Topology has feature TreeTopology. | Core, 11.8.4 Features |
| Electrical Power Measurement `PowerMode` | design | A heat pump is supplied with alternating current, so PowerMode is AC. | Application Cluster, 2.13.6.1 PowerMode Attribute; Application Cluster, 2.13.5.1 PowerModeEnum Type |
| Electrical Power Measurement `NumberOfMeasurementTypes` | design | The sensor of a heat pump has ActivePower, Voltage and ActiveCurrent, so NumberOfMeasurementTypes is 3. | Application Cluster, 2.13.6.2 NumberOfMeasurementTypes Attribute |
| Electrical Power Measurement `Accuracy` | design | No element states the accuracy of the electrical power, voltage or current of a heat generator, so each of the three entries claims none: Measured is false, the range is the whole range of the type and the largest error is 100 percent. | Application Cluster, 2.13.6.3 Accuracy Attribute; Application Cluster, 2.13.5.2.2 MeasurementAccuracyStruct Type |
| Electrical Power Measurement `Voltage` | clause | No element states the voltage of a heat generator, and a voltage that cannot be measured is null. | Application Cluster, 2.13.6.5 Voltage Attribute; Device Library, 14.5.6.2 Element Requirements on Component Device Types |
| Electrical Power Measurement `ActiveCurrent` | clause | No element states the current of a heat generator, and a current that cannot be measured is null. | Application Cluster, 2.13.6.6 ActiveCurrent Attribute; Device Library, 14.5.6.2 Element Requirements on Component Device Types |
| Electrical Power Measurement `FeatureMap` | design | The power of a heat pump is measured on alternating current, so only feature AlternatingCurrent is set. | Application Cluster, 2.13.4 Features; Device Library, 14.5.6.2 Element Requirements on Component Device Types |
| Electrical Energy Measurement `Accuracy` | design | No element states the accuracy of the electrical energy of a heat generator, so the entry claims none: Measured is false, the range is the whole range of the type and the largest error is 100 percent. | Application Cluster, 2.12.6.1 Accuracy Attribute; Application Cluster, 2.12.5.1.2 MeasurementAccuracyStruct Type |
| Electrical Energy Measurement `PeriodicEnergyImported.StartTimestamp and PeriodicEnergyImported.EndTimestamp` | design | The energy of the current day starts at midnight in the time zone of the meter and ends at the time of the observation. Both need a published time zone of the meter and an observation time on clock.utc; without either one PeriodicEnergyImported is null. | Application Cluster, 2.12.6.4 PeriodicEnergyImported Attribute; Application Cluster, 2.12.5.2 EnergyMeasurementStruct Type |
| Electrical Energy Measurement `FeatureMap` | design | A heat pump imports energy and publishes it by period, so features ImportedEnergy and PeriodicEnergy are set. | Application Cluster, 2.12.4 Features |
| Device Energy Management `FeatureMap` | design | The Heat Pump device type requires feature PowerAdjustment, so it is set also for a generator that publishes no adjustment. No other feature is set, because no forecast and no other adjustment is mapped. | Application Cluster, 9.2.4 Features; Device Library, 14.5.6.2 Element Requirements on Component Device Types |
| Device Energy Management `PowerAdjustmentCapability` | design | PowerAdjustmentCapability has one entry for each adjustment range that the subject publishes with all four elements, in the order of the range index, and the published cause. Without such a range or without a cause it is null, which states that no power adjustment is possible. | Application Cluster, 9.2.8.6 PowerAdjustmentCapability Attribute; Application Cluster, 9.2.7.11 PowerAdjustCapabilityStruct Type; Application Cluster, 9.2.7.12 PowerAdjustCapability; Application Cluster, 9.2.7.10 PowerAdjustStruct Type |
| Descriptor `TagList` | design | Where a node has two or more endpoints of this device type under one parent, each carries one semantic tag of the Common Number namespace, numbered from 1 in the order of the resource identities; a single endpoint carries none. | Core, 9.5.6.5 TagList Attribute; Core, 9.2.9 Disambiguation; Standard Namespaces, 8 Common Number Semantic Tag Namespace |

`ClusterRevision` is a clause constant of each cluster: Power Source 3, Power Topology 1, Electrical Power Measurement 3, Electrical Energy Measurement 2, Device Energy Management 4.

These declared electrical values belong to the sensor of a heat pump. Every other
electrical sensor has its own under [Solar Power, Battery Storage, Energy EVSE
and Electrical
Sensor](#solar-power-battery-storage-energy-evse-and-electrical-sensor).

#### Measured generator flow water temperature

Matter R1.6.1 (2026-09-16) Device Library `23-27351-011` §§14.5.1 and
14.5.6 allow a Temperature Sensor part for the water leaving the Heat Pump.
Section 7.4 (in particular §§7.4.1, 7.4.2 and 7.4.4) defines Temperature Sensor
`0x0302` revision 3 with mandatory Identify and Temperature Measurement servers.
Section 14.5.6.2 also requires Descriptor `0x001D` feature TAGLIST (bit 0)
on the mounted part. Core `23-27349-012` §§9.5.4.1 and 9.5.6.5 associate
that bit with the `TagList` attribute `0x0004`. The Grid tag in Device
Library §14.5.6.3 applies to the Power Source part.

The first numbered temperature sensor of each Heat Pump carries Common Number One with the label Flow water temperature.
Standard Namespaces `23-31936-009` chapter 8 defines Common Number `0x07`
and One `0x01`. This catalog supplies no standard flow-water role code.
Number 1 follows the target's convention for the first numbered sensor
within a composition. The number alone leaves the measured quantity
ambiguous, so this target adds the human-readable label. Core §7.19.2.46
allows a label to qualify a standard tag that needs it. Core §9.2.9 allows
tags for guidance even on a single part and requires distinct tag sets
when sibling endpoints with overlapping types require disambiguation and
have no device-type-defined method. Generators may each use One on their
own Temperature Sensor child because these children have different parents.

| Attribute | Basis | Value and sentence | Matter 1.6.1 clause |
| --- | --- | --- | --- |
| Temperature Sensor Descriptor `TagList` | design | One entry, `[{"MfgCode":null,"NamespaceID":7,"Tag":1,"Label":"Flow water temperature"}]`. | Core, 9.5.6.5 TagList Attribute; Core, 7.19.2.46 SemanticTagStruct Type; Core, 9.2.9 Disambiguation; Device Library, 14.5.6.2 Element Requirements on Component Device Types; Standard Namespaces, 8 Common Number Semantic Tag Namespace |
| Temperature Measurement `MinMeasuredValue` `0x0001` | clause | MinMeasuredValue is null because the measuring range of the flow sensor is unknown. | Application Cluster, 2.3.4.2 MinMeasuredValue Attribute |
| Temperature Measurement `MaxMeasuredValue` `0x0002` | clause | MaxMeasuredValue is null because the measuring range of the flow sensor is unknown. | Application Cluster, 2.3.4.3 MaxMeasuredValue Attribute |
| Temperature Measurement `FeatureMap` | clause | The Temperature Measurement cluster defines no feature. | Core, 7.13.2 FeatureMap Attribute |
| Identify `IdentifyTime` `0x0000` | design | The Identify timer starts at 0. | Application Cluster, 1.2.5.1 IdentifyTime Attribute |
| Identify `IdentifyType` `0x0001` | design | The target specifies no identification effect for the flow water sensor, so IdentifyType is None. | Application Cluster, 1.2.5.2 IdentifyType Attribute, 1.2.4.1 IdentifyTypeEnum Type |
| Identify `FeatureMap` | clause | The Identify cluster defines no feature. Its FeatureMap is 0. | Core, 7.13.2 FeatureMap Attribute |
| Identify `ClusterRevision` | clause | The Identify cluster revision is 6. | Application Cluster, 1.2.1 Revision History |

| Element | Read attribute, cluster / id | Conversion | Bounds | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- |
| `thermal.measurement.heat_generator_flow_temperature` | MeasuredValue `0x0402` / `0x0000` | × 100 − 27315, nearest ties to even | -27315 to 32767, null | Application Cluster, 2.3.4.1 MeasuredValue Attribute; Core, 7.19.2.9 Temperature Type |

Application Cluster `23-27350-011` §§2.3.1 and 2.3.4 specify revision 6
and the mandatory, nullable read attributes. This target leaves optional
`Tolerance` `0x0003` out because the sensor's tolerance is unknown.
Core §7.19.2.9 specifies a signed 16-bit value in hundredths of a degree
Celsius. The target converts the exact Kelvin quantity, then rounds ties
to even as a design choice. For example, 318.15 K gives 4500 (45.00 °C).
The largest rounding difference is 0.005 °C. Sub-step precision is lost
on the wire, and the original value and lineage stay in SemReg. A rounded
result outside the wire bounds follows the whole-document refusal rule
with no clamping. The wire bounds do not establish the sensor's range.

**Admission.** The first eligible measured flow can establish the Heat Pump
and its flow water Temperature Sensor for the current published generator.
The same admitted graph cut must contain the current `resource.heat_generator`
and one eligible `observed` quantity in `unit.kelvin` with the exact FactKey
on that resource's `thermal.dimension.heat_generator`. The exact snapshot
and revision binding and the existing source and validity guards apply.
Generator return, requested flow or other setpoints, heating or hot water
circuit readings, tank readings and temperature limits cannot feed the
attribute. A bare temperature supplies no resource identity. The projection
creates no write or control route.

Flow alone supplies the existing Heat Pump parent and just the Temperature
Sensor child. The parent's `PartsList` contains the children actually
projected. Electrical values and other parts require their independent
admission. The [requirements that are not met](#requirements-that-are-not-met)
still apply.

**Lifecycle.** Use current, authoritative evidence for the same generator
and exact measurement on its admitted source path. Admitted updates replace
the value. After the first
eligible sample, a cut that confirms measurement presence but carries no
sample keeps the child mounted and reads `MeasuredValue` as null. If the
binding has no independent measurement presence information, a missing
sample in an otherwise admitted cut is treated the same way, while the
resource and source remain eligible. Absence alone neither starts flow
admission nor proves withdrawal. Confirmed expiry or unavailability
represented by sample absence in the matching
[evaluation view](../kernel.md#type-evaluationview) follows the missing-sample
rule. Last-known-good readings stay upstream.

An authoritative withdrawal of the exact measurement, such as a matching
valueless current candidate with availability `withdrawn`, clears flow
admission. An admitted cut that confirms loss of eligibility, such as the end
of the admitted source path, also clears it. Both remove the child from
`PartsList` and remove the parent if it had only flow admission. A parent
with independent admitted values keeps those values and its other admitted
parts. Withdrawal of the generator removes the parent and all its parts
and clears flow admission. After removal, only a new eligible observation
can establish the readout again.

A stale, unavailable, conflicted, invalid, revision-mismatched, ambiguous or
nonrepresentable input that fails a whole-document guard yields no payload and
does not update endpoint admission. A rejected cut supplies neither a null
reading nor evidence of withdrawal. The generator identity and fixed flow
water role identify the child independently of the sample, list order and
Common Number label. Two distinct generators keep separate parents, children
and readings even when the readings match. Endpoint-number allocation is
owned by the binding (Core §§9.2.10 and 9.5.6.4).

### Operations

An operation row names the attribute the operation changes, the catalog
argument, and in `routes` the writes and commands that reach the operation. The
conversion is the one of the attribute, read from the target to the source. A
value that no symbol or bound admits is refused; it is never replaced by
another value.

| Operation | Argument | Cluster | Routes | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- |
| `thermal.operation.set_occupied_cooling` | `thermal.setpoint.occupied_cooling` | Thermostat `0x0201` | write of `OccupiedCoolingSetpoint`, command `SetpointRaiseLower` | Application Cluster, 4.3.11.11 OccupiedCoolingSetpoint Attribute; 4.3.12.1 SetpointRaiseLower Command |
| `thermal.operation.set_occupied_heating` | `thermal.setpoint.occupied_heating` | Thermostat `0x0201` | write of `OccupiedHeatingSetpoint`, command `SetpointRaiseLower` | Application Cluster, 4.3.11.12 OccupiedHeatingSetpoint Attribute; 4.3.12.1 SetpointRaiseLower Command |
| `thermal.operation.set_temperature` | `thermal.setpoint.temperature_setpoint` | Thermostat `0x0201` | write of `OccupiedHeatingSetpoint`, command `SetpointRaiseLower` | Application Cluster, 4.3.11.12 OccupiedHeatingSetpoint Attribute; 4.3.12.1 SetpointRaiseLower Command |
| `thermal.operation.set_minimum_heating_setpoint` | `thermal.limit.minimum_heating_setpoint` | Thermostat `0x0201` | write of `MinHeatSetpointLimit` | Application Cluster, 4.3.11.15 MinHeatSetpointLimit Attribute |
| `thermal.operation.set_maximum_heating_setpoint` | `thermal.limit.maximum_heating_setpoint` | Thermostat `0x0201` | write of `MaxHeatSetpointLimit` | Application Cluster, 4.3.11.16 MaxHeatSetpointLimit Attribute |
| `thermal.operation.set_minimum_cooling_setpoint` | `thermal.limit.minimum_cooling_setpoint` | Thermostat `0x0201` | write of `MinCoolSetpointLimit` | Application Cluster, 4.3.11.17 MinCoolSetpointLimit Attribute |
| `thermal.operation.set_maximum_cooling_setpoint` | `thermal.limit.maximum_cooling_setpoint` | Thermostat `0x0201` | write of `MaxCoolSetpointLimit` | Application Cluster, 4.3.11.18 MaxCoolSetpointLimit Attribute |
| `thermal.operation.set_zone_cooling_mode` | `thermal.mode.zone_cooling` | Thermostat `0x0201` | write of `SystemMode` | Application Cluster, 4.3.11.22 SystemMode Attribute; 4.3.10.20 SystemModeEnum Type |
| `thermal.operation.set_zone_mode` | `thermal.mode.zone` | Thermostat `0x0201` | write of `SystemMode` | Application Cluster, 4.3.11.22 SystemMode Attribute; 4.3.10.20 SystemModeEnum Type |
| `thermal.operation.set_dhw_boost` | `thermal.dhw.boost_state` | Water Heater Management `0x0094` | command `Boost`, command `CancelBoost` | Application Cluster, 9.5.7.6 BoostState Attribute; 9.5.6.2 BoostStateEnum Type; 9.5.8.1 Boost Command; 9.5.8.2 CancelBoost Command |
| `thermal.operation.set_dhw_mode` | `thermal.mode.dhw` | Water Heater Mode `0x009E` | command `ChangeToMode`, write of `SystemMode` | Application Cluster, 1.10.6.2 CurrentMode Attribute; 1.10.7.1 ChangeToMode Command; 4.3.11.22 SystemMode Attribute |
| `thermal.operation.set_dhw_temperature` | `thermal.setpoint.dhw_temperature_setpoint` | Thermostat `0x0201` | write of `OccupiedHeatingSetpoint`, command `SetpointRaiseLower` | Application Cluster, 4.3.11.12 OccupiedHeatingSetpoint Attribute; 4.3.12.1 SetpointRaiseLower Command |
| `thermal.operation.set_pump_running` | `thermal.status.pump_running` | On/Off `0x0006` | command `Off`, command `On`, command `Toggle` | Application Cluster, 1.5.6.2 OnOff Attribute; 1.5.7.1 Off Command; 1.5.7.2 On Command; 1.5.7.3 Toggle Command |
| `thermal.operation.set_pump_operation_mode` | `thermal.mode.pump_operation` | Pump Configuration and Control `0x0200` | write of `OperationMode` | Application Cluster, 4.2.7.22 OperationMode Attribute; 4.2.6.2 OperationModeEnum Type |
| `energy.operation.adjust_power` | `energy.esa.requested_power` | Device Energy Management `0x0098` | command `PowerAdjustRequest`, command `CancelPowerAdjustRequest` | Application Cluster, 9.2.8.3 ESAState Attribute; 9.2.9.1 PowerAdjustRequest Command; 9.2.9.2 CancelPowerAdjustRequest Command |

- `SetpointRaiseLower` carries a signed `Amount` in steps of 0.1 kelvin. The
  argument is the last observed setpoint plus that amount. Mode Heat uses the
  heating operation, Cool the cooling operation, and Both each one whose feature
  is set. No write reaches an operation whose feature is not set: each route of a
  heating operation carries `only_with_feature` Heating and each route of a
  cooling operation `only_with_feature` Cooling in the descriptor. A mode that
  names only a side without its feature reaches no operation.
- `SetpointRaiseLower` stops at the reported limits: a sum outside them becomes
  the limit, and that is not an error (Application Cluster, 4.3.12.1.3 Effect on
  Receipt). The descriptor names the limits in `limits`; the first of each list
  that the endpoint has is the one that counts.
- Of the `SystemMode` values of a zone, Off needs no particular feature, Heat
  needs Heating, Cool needs Cooling and Auto needs both. Any other value, and a
  value whose feature is not set, is refused (Application Cluster, 4.3.10.20
  SystemModeEnum Type). `thermal.operation.set_zone_mode` is reached only with
  Heating and `thermal.operation.set_zone_cooling_mode` only with Cooling.
- A write of SystemMode requests off from each side it turns off and auto from
  each side it turns on, through the operation of that side, and sends nothing
  to a side that is already as written. Where a request is refused, the write
  ends with FAILURE, a request the device accepted stands, and SystemMode
  follows the modes read back.
- For a hot water circuit `SystemMode` Off requests the symbol `off` and Heat
  requests `auto`; it has no other value.
- A write of the SystemMode value that the endpoint reports is accepted, sends no request and changes nothing; only a different value requests a mode.
  So Heat written to a zone in `comfort` or `eco`, or to a circuit in
  `vacation`, `eco` or `manual`, leaves that mode as it is, and Auto written to a
  zone in `comfort` whose cooling mode is off requests only the cooling mode.
- `ChangeToMode` requests the symbol whose number is in `NewMode`. Mode 3
  requests `manual`, or `on` where the circuit does not offer `manual`.
- A request for a hot water mode that is not in `SupportedModes` is refused.
  This holds for `ChangeToMode` and for the `SystemMode` write.
- `Boost` requests `active` and `CancelBoost` requests `inactive`. The fields of
  `BoostInfo` fill the six declared parameters of the operation, and a field the
  client leaves out sends no parameter. `TargetPercentage` and `TargetReheat`
  need feature TankPercent. It is not set, so a `Boost` that carries either
  field is refused. Under that feature `TargetReheat` needs `TargetPercentage`
  and is not above it. A `TemporarySetpoint` outside the reported limits is
  refused (Application Cluster, 9.5.6.3.4 TemporarySetpoint Field).
- `OperationMode` Minimum and Maximum are accepted only with feature SPD, and
  Local only with feature LOCAL.
- `Toggle` requests the other symbol than the observed one.
- `PowerAdjustRequest` requests the power in `Power`, with `Duration` and `Cause`
  as the two declared parameters. It is rejected with `CONSTRAINT_ERROR` when
  `PowerAdjustmentCapability` is null, when none of its entries admits both power
  and duration, or when `OptOutState` does not permit the cause. It is rejected
  with `FAILURE` when `ESAState` is neither Online nor PowerAdjustActive
  (Application Cluster, 9.2.9.1.4 Effect on receipt; 9.2.8.8 OptOutState
  Attribute). A generator without a published adjustment therefore answers every
  such request with `CONSTRAINT_ERROR`.
- `CancelPowerAdjustRequest` requests the observed power with duration 0, which
  ends the adjustment. It is rejected with `INVALID_IN_STATE` when `ESAState` is
  not PowerAdjustActive (Application Cluster, 9.2.9.2.1 Effect on receipt).
- `ControlSequenceOfOperation` is read as declared. For a zone and for a Water
  Heater, a write of any valid value is accepted and ignored (Application
  Cluster, 4.3.11.21 ControlSequenceOfOperation Attribute). No write reaches
  `thermal.operation.set_control_sequence`.

These rules are design sentences of this project: the derivation of
`SystemMode` from the two zone modes, the request of `auto` for a side that is
turned on, the `FAILURE` of a write with a refused request, the dead band rules
of a write and of `SetpointRaiseLower`, the accepted write of the reported
`SystemMode`, the observed setpoint as the base of `SetpointRaiseLower`, the
rounding rule, the mode numbers, the duration 0 of `CancelPowerAdjustRequest`,
the choice between the two heating setpoints, the record that gives the hot
water limits, and the rule for a limit that would exclude the setpoint.

### Water Heater and Device Energy Management events

An event row names the Matter event that stands for one record of the catalog
event. The event is emitted once for each record.

| Catalog event | Device type | Cluster / event id | Matter event | Fields | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- | --- |
| `thermal.event.dhw_boost_started` | Water Heater `0x050F` | `0x0094` / `0x00` | `BoostStarted` | `BoostInfo.Duration` from `thermal.dhw.boost_duration`, × 1, 1 to 4294967295; `BoostInfo.TemporarySetpoint` from `thermal.dhw.boost_temporary_setpoint`, × 100 - 27315, -27315 to 32767 | Application Cluster, 9.5.9 Events |
| `thermal.event.dhw_boost_ended` | Water Heater `0x050F` | `0x0094` / `0x01` | `BoostEnded` | none | Application Cluster, 9.5.9 Events |
| `energy.event.power_adjust_start` | Device Energy Management `0x050D` | `0x0098` / `0x00` | `PowerAdjustStart` | none | Application Cluster, 9.2.10 Events |

A `BoostStarted` is not emitted while the duration is not published or does not
fit. `BoostInfo.TemporarySetpoint` is left out while the setpoint is not
published. `OneShot` and `EmergencyBoost` are left out, because the payload of
the catalog event does not carry them, and `TargetPercentage` and `TargetReheat`
because feature TankPercent is not set.

The next events have a Matter event that no endpoint of this target emits. Their
rows are `withheld`.

| Catalog event | Device type | Cluster / event id | Matter event | Fields | Why no endpoint emits it | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- | --- | --- |
| `energy.event.power_adjust_end` | Device Energy Management `0x050D` | `0x0098` / `0x01` | `PowerAdjustEnd` | `Cause` from `energy.esa.adjustment_end_cause`; `Duration` and `EnergyUse` have no source | no element states the mandatory fields `Duration` and `EnergyUse` | Application Cluster, 9.2.10 Events |
| `energy.event.paused` | Device Energy Management `0x050D` | `0x0098` / `0x02` | `Paused` | none | feature Pausable is not set | Application Cluster, 9.2.10 Events |
| `energy.event.resumed` | Device Energy Management `0x050D` | `0x0098` / `0x03` | `Resumed` | `Cause` from `energy.esa.adjustment_end_cause` | feature Pausable is not set | Application Cluster, 9.2.10 Events |

### Requirements that are not met

The specification asks for the following, and this target has no source or rule
for it. An endpoint that lacks one of these does not conform yet, and this
target does not claim that it does.

- Thermostat with AutoMode: where the published heating setpoint is above the
  published cooling setpoint, the two do not keep the dead band even at 0
  (Application Cluster, 4.3.6 Setpoint Limits). This target reports them as
  published.
- Thermostat with AutoMode: the specification also relates the limits of the two
  sides by the dead band (Application Cluster, 4.3.6 Setpoint Limits). This
  target reports a published limit unchanged and sends a limit write without
  checking these relations.
- Water Heater: `SupportedModes` has a mode with tag Off and one with tag Manual
  (Application Cluster, 9.6.6.1 SupportedModes Attribute), and one with tag Timed
  (Device Library, 14.2.6 Element Requirements). A circuit need not report such
  modes.
- Heat Pump: the device type requires a Device Energy Management part (Device
  Library, 14.5.6 Device Type Requirements). A heat pump that does not publish
  every mandatory `energy.esa.*` value of the cluster has none.
- Heat Pump admitted by flow alone: the Temperature Sensor is optional and
  supplies none of the mandatory Power Source, Electrical Sensor or Device
  Energy Management parts. The flow-only composition falls short of Device
  Library §14.5.6.
- Heat Pump flow water sensor: the target declares the Identify attribute
  sources above. The binding's local identification method and runtime
  handling of the required Identify command remain unknown (Device Library,
  7.4.4 Cluster Requirements and Application Cluster, 1.2.6.1 Identify
  Command). No equipment operation is derived from Identify.
- Heat Pump: a Device Energy Management endpoint that accepts adjustment commands
  also has the Device Energy Management Mode cluster `0x009F` (Device Library,
  2.7.3 Conditions; Device Library, 2.7.4 Cluster Requirements).
  `energy.esa.mode` is its mode number. `energy.esa.mode_supported` is a text
  without a published format, so the labels and tags of `SupportedModes` cannot be
  read from it yet.
- Heat Pump: a Thermostat endpoint or client belongs to the device (Device
  Library, 14.5.6 Device Type Requirements). The composition has neither.
- Heat Pump: a sensor on polyphase wiring has feature PolyphasePower (Device
  Library, 14.5.6.2 Element Requirements on Component Device Types). No element
  states the wiring of a heat generator, so the feature is not set.
- Heat Pump: the event `PeriodicEnergyMeasured` (Application Cluster, 2.12.7
  Events) has no catalog event.
- Device Energy Management: feature PowerAdjustment is set and `PowerAdjustEnd`
  is not emitted, because no element states its `Duration` and `EnergyUse`
  (Application Cluster, 9.2.10 Events). This holds for every endpoint with the
  cluster.

### Optional attributes that stay unmapped

| Optional attribute | Element | Reason |
| --- | --- | --- |
| `OutdoorTemperature` | `thermal.measurement.outdoor_air_temperature` | `matter.unmapped.v1` |
| `Occupancy` | `thermal.status.occupancy` | `matter.unmapped.v1` |
| `LocalTemperatureCalibration` | `thermal.calibration.temperature_offset` | `matter.unmapped.v1` |
| `UnoccupiedCoolingSetpoint` | `thermal.setpoint.unoccupied_cooling` | `matter.unmapped.v1` |
| `UnoccupiedHeatingSetpoint` | `thermal.setpoint.unoccupied_heating` | `matter.unmapped.v1` |
| `RemoteSensing` | `thermal.configuration.remote_sensing` | `matter.unmapped.v1` |
| `ThermostatRunningMode` | `thermal.action.zone_state` | `matter.unmapped.v1` |
| `TemperatureSetpointHold` | `thermal.hold.state` | `matter.unmapped.v1` |
| `TemperatureSetpointHoldDuration` | `thermal.hold.duration` | `matter.unmapped.v1` |
| `ThermostatRunningState` | `thermal.status.zone_running_state` | `matter.unmapped.v1` |
| `SetpointChangeSource` | `thermal.setpoint.change_source` | `matter.unmapped.v1` |
| `SetpointChangeAmount` | `thermal.setpoint.change_amount` | `matter.unmapped.v1` |
| `SetpointChangeSourceTimestamp` | `thermal.setpoint.change_time` | `matter.unmapped.v1` |
| `EmergencyHeatDelta` | `thermal.configuration.emergency_heat_delta` | `matter.unmapped.v1` |
| `ACType` | `thermal.configuration.ac_type` | `matter.unmapped.v1` |
| `ACRefrigerantType` | `thermal.configuration.refrigerant_type` | `matter.unmapped.v1` |
| `ACCompressorType` | `thermal.configuration.compressor_type` | `matter.unmapped.v1` |
| `ACLouverPosition` | `thermal.measurement.louver_position` | `matter.unmapped.v1` |
| `ACCoilTemperature` | `thermal.measurement.coil_temperature` | `matter.unmapped.v1` |
| `ACCapacity` | `thermal.nameplate.cooling_capacity` | `matter.unmapped.v1` |
| `ACErrorCode` | `thermal.status.terminal_unit_errors` | `matter.unmapped.v1` |
| `PresetTypes` | `thermal.preset.supported_scenarios` | `matter.unmapped.v1` |
| `NumberOfPresets` | `thermal.preset.maximum_count` | `matter.unmapped.v1` |
| `ActivePresetHandle` | `thermal.preset.active_handle` | `matter.unmapped.v1` |
| `ScheduleTypes` | `thermal.program.supported_types` | `matter.unmapped.v1` |
| `NumberOfSchedules` | `thermal.program.maximum_count` | `matter.unmapped.v1` |
| `ActiveScheduleHandle` | `thermal.program.active_handle` | `matter.unmapped.v1` |
| `SetpointHoldExpiryTimestamp` | `thermal.hold.expiry` | `matter.unmapped.v1` |
| `MaxThermostatSuggestions` | `thermal.suggestion.maximum_count` | `matter.unmapped.v1` |
| `TankVolume` | `thermal.nameplate.store_volume` | `matter.unmapped.v1` |
| `EstimatedHeatRequired` | `thermal.dhw.estimated_heat_required` | `matter.unmapped.v1` |
| `TankPercentage` | `thermal.dhw.charge_ratio` | `matter.unmapped.v1` |
| `PumpStatus` | `thermal.status.pump` | `matter.unmapped.v1` |
| `Speed` | `thermal.measurement.pump_speed` | `matter.unmapped.v1` |
| `LifetimeRunningHours` | `thermal.measurement.pump_running_time` | `matter.unmapped.v1` |
| `Power` | `thermal.measurement.pump_power` | `matter.unmapped.v1` |
| `LifetimeEnergyConsumed` | `thermal.energy.pump_consumed` | `matter.unmapped.v1` |
| `ControlMode` | `thermal.mode.pump_control` | `matter.unmapped.v1` |

An optional attribute that is not in this table and not in a table above has no
catalog element of its own, or only qualified preset, program, series, slot or
suggestion elements. Those rows keep reason `matter.unmapped.v1` as well.

## Solar Power, Battery Storage, Energy EVSE and Electrical Sensor

Each mandatory attribute of Solar Power `0x0017`, Battery Storage `0x0018`,
Energy EVSE `0x050C` and Electrical Sensor `0x0510`, and of the parts each one
requires, has one source: a catalog element with one cited conversion, or a
declared value. The four entries are in the member `device_type_sources`. What
is not established is under [Gaps and requirements that are not
met](#gaps-and-requirements-that-are-not-met). Each endpoint of an entry lists
its `elements`, and each declared value names its `endpoint` by the position in
that list, from 0. So two sensors of one device keep separate sources. The same
rows serve every device that publishes the elements, whatever its make or
protocol.

A clause is named by its number and title. Where the number is not recorded, the
clause is named by its cluster or device type and its title. A basis of `design`
marks a choice of this project; the clause beside it defines the attribute and
does not state the choice.

| Device type | Identifier | Revision | Cluster and element conformance |
| --- | --- | --- | --- |
| Solar Power `0x0017` | Device Library, Solar Power Device Type: Classification | Device Library, Solar Power Device Type: Revision History | Device Library, Solar Power Device Type: Cluster Requirements; Device Library, Solar Power Device Type: Device Type Requirements; Device Library, Solar Power Device Type: Element Requirements on Component Device Types |
| Battery Storage `0x0018` | Device Library, Battery Storage Device Type: Classification | Device Library, Battery Storage Device Type: Revision History | Device Library, Battery Storage Device Type: Cluster Requirements; Device Library, Battery Storage Device Type: Device Type Requirements; Device Library, Battery Storage Device Type: Element Requirements on Component Device Types |
| Energy EVSE `0x050C` | Device Library, Energy EVSE Device Type: Classification | Device Library, Energy EVSE Device Type: Revision History | Device Library, Energy EVSE Device Type: Cluster Requirements; Device Library, Energy EVSE Device Type: Element Requirements; Device Library, Energy EVSE Device Type: Device Type Requirements; Device Library, Energy EVSE Device Type: Element Requirements on Component Device Types |

| Cluster | Identifier | Revision | Features | Attributes and commands |
| --- | --- | --- | --- | --- |
| Energy EVSE `0x0099` | Application Cluster, Energy EVSE Cluster: Cluster ID | Application Cluster, Energy EVSE Cluster: Revision History | Application Cluster, Energy EVSE Cluster: Features | Application Cluster, Energy EVSE Cluster: Attributes; Application Cluster, Energy EVSE Cluster: Commands |
| Energy EVSE Mode `0x009D` | Application Cluster, Energy EVSE Mode Cluster: Cluster ID | Application Cluster, Energy EVSE Mode Cluster: Revision History | Application Cluster, Energy EVSE Mode Cluster: Features | Application Cluster, Energy EVSE Mode Cluster: Attributes; Application Cluster, 1.10.6 Attributes; Application Cluster, Energy EVSE Mode Cluster: Commands |

### Endpoints and parts

| Device type | Endpoint | Device type of the endpoint, revision | Server clusters | Parts | Condition |
| --- | --- | --- | --- | --- | --- |
| Solar Power | 0 | `0x0017`, 1 | `0x001D` | `0x0011`, `0x0510`, `0x0510` | always |
| Solar Power | 1 | `0x0011`, 1 | `0x001D`, `0x002F` | none | always |
| Solar Power | 2 | `0x0510`, 1 | `0x001D`, `0x0090`, `0x0091`, `0x009C` | none | always |
| Solar Power | 3 | `0x0510`, 1 | `0x001D`, `0x0090`, `0x0091`, `0x009C` | none | the inverter publishes at least one of the elements of this endpoint |
| Battery Storage | 0 | `0x0018`, 2 | `0x001D` | `0x0011`, `0x0011`, `0x0510`, `0x0510`, `0x050D` | always |
| Battery Storage | 1 | `0x0011`, 1 | `0x001D`, `0x002F` | none | always |
| Battery Storage | 2 | `0x0011`, 1 | `0x001D`, `0x002F` | none | always |
| Battery Storage | 3 | `0x0510`, 1 | `0x001D`, `0x0090`, `0x0091`, `0x009C` | none | always |
| Battery Storage | 4 | `0x0510`, 1 | `0x001D`, `0x0090`, `0x0091`, `0x009C` | none | always |
| Battery Storage | 5 | `0x050D`, 3 | `0x001D`, `0x0098` | none | the device publishes every mandatory `energy.esa.*` value of the cluster |
| Energy EVSE | 0 | `0x050C`, 2 | `0x001D`, `0x0099`, `0x009D` | `0x0011`, `0x0510`, `0x050D` | always |
| Energy EVSE | 1 | `0x0011`, 1 | `0x001D`, `0x002F` | none | always |
| Energy EVSE | 2 | `0x0510`, 1 | `0x001D`, `0x0090`, `0x0091`, `0x009C` | none | always |
| Energy EVSE | 3 | `0x050D`, 3 | `0x001D`, `0x0098` | none | the device publishes every mandatory `energy.esa.*` value of the cluster |
| Electrical Sensor | 0 | `0x0510`, 1 | `0x001D`, `0x0090`, `0x0091`, `0x009C` | none | always |
| Electrical Sensor | 1 | `0x0510`, 1 | `0x001D`, `0x0090`, `0x009C` | none | the grid connection has a phase that publishes at least one of the elements of this endpoint; one endpoint for each such phase |

One endpoint takes the elements of one subject. An element of another subject is
reached by the relations in `related_by`: the system of an inverter, the
interface of a pack, the connector, session or meter of a charger, or the meter
of a grid connection. Exactly one such subject counts. With none or several, the
element counts as not published.

### Power mode, sign and accuracy

- `PowerMode` follows from the element it accompanies: alternating current for
  ac elements and direct current for dc elements. The elements of a battery pack
  are at its direct current terminals, and `storage.interface.ac_power`, a grid
  connection and a charger are on alternating current. The feature DirectCurrent
  or AlternatingCurrent agrees with the mode.
- Import is positive in `ActivePower`. Each signed element has one positive
  direction for every source ([graph
  EN-4](../graph.md#12-power-and-energy-the-subject-rule)), and the driver has
  converted the source to it, so each signed row has one factor. Its
  `sign_rule` names the element's `sign_reference`. A value whose candidate
  carries `quality.reason.direction_unstated` is null here and stays published
  in the semantic facts. The power of the direct current side of an inverter is
  never negative, so its row has the factor -1000. The signed rows and their
  factors are:

  | Element | Positive value of the element | Attribute | Factor |
  | --- | --- | --- | --- |
  | `pv.ac.aggregate_active_power` | generated power that leaves the inverter | ActivePower | -1000 |
  | `storage.interface.ac_power` | charging | ActivePower | 1000 |
  | `storage.pack.power` | charging | ActivePower | 1000 |
  | `storage.pack.current` | charging | ActiveCurrent | 1000 |
  | `evse.ac.total_active_power` | power that enters the vehicle | ActivePower | 1000 |
  | `evse.ac.active_power` | power that enters the vehicle | ActivePower | 1000 |
  | `infrastructure.power.pcc` | flow from the grid into the premises | ActivePower | 1000 |
  | `infrastructure.ac.active_power` | flow from the grid into the premises | ActivePower | 1000 |
  | `energy.esa.minimum_power` | power that the appliance takes | AbsMinPower | 1000 |
  | `energy.esa.maximum_power` | power that the appliance takes | AbsMaxPower | 1000 |
  | `energy.esa.adjustment_minimum_power` | power that the appliance takes | PowerAdjustmentCapability MinPower | 1000 |
  | `energy.esa.adjustment_maximum_power` | power that the appliance takes | PowerAdjustmentCapability MaxPower | 1000 |
  | `thermal.measurement.electrical_power` | power that the heat generator takes | ActivePower | 1000 |

  The `energy.esa` and `thermal` rows name
  `infrastructure.relation.feeder_circuit`. A value without a stated direction
  withholds the endpoint of `AbsMinPower` and `AbsMaxPower`, which are not
  nullable, and is null in the other three. `energy.esa.requested_power` is the
  argument of `energy.operation.adjust_power` and has the same direction: a
  positive `Power` of `PowerAdjustRequest` asks the appliance to take power.
- `Voltage` and `ActiveCurrent` are magnitudes, except `storage.pack.current`,
  which follows the sign rule of its power.
- `Accuracy` has one entry for each measurement type the sensor has: 5
  ActivePower, 1 Voltage, 2 ActiveCurrent and 11 Frequency.
  `NumberOfMeasurementTypes` is the length of the `Accuracy` list.
- A source that states an accuracy publishes it, field by field, through the
  accuracy elements. Where a source states none, the endpoint is not left out:
  the entry declares the widest accuracy range the attribute allows, over the
  full value range, which makes no claim about precision. `Measured` is true
  only where the source says that the value is measured.

The accuracy elements fill the entry of their `MeasurementType` in the
`Accuracy` list of these sensors:

| Accuracy elements | Sensor | Measurement types with an entry |
| --- | --- | --- |
| `pv.accuracy` | Solar Power, endpoint 2 | ActivePower, Voltage, ActiveCurrent, Frequency |
| `storage.accuracy` | Battery Storage, endpoint 4 | ActivePower, Voltage, ActiveCurrent |
| `evse.accuracy` | Energy EVSE, endpoint 2 | ActivePower, Frequency |
| `evse.accuracy` | the sensor of each charger phase | ActivePower, Voltage, ActiveCurrent |
| `infrastructure.accuracy` | Electrical Sensor, endpoint 0 | ActivePower, Frequency |
| `infrastructure.accuracy` | Electrical Sensor, endpoint 1, each phase | ActivePower, Voltage, ActiveCurrent |

A charger or a grid connection as a whole has no `Voltage` or `ActiveCurrent`
value, so the accuracy of these two types goes to the sensors of its phases. A
phase takes the elements of the meter of its charger or grid connection. An
accuracy never adds an entry to a list, so `NumberOfMeasurementTypes` stays as
declared.

| Element | Attribute, cluster / id | Conversion | Bounds | If not published | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- | --- |
| `evse.accuracy.measured` | Accuracy.Measured `0x0090` / `0x0002` | false 0, true 1 | 0 to 1 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `evse.accuracy.measured_maximum_active_current` | Accuracy.MaxMeasuredValue `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `evse.accuracy.measured_maximum_active_power` | Accuracy.MaxMeasuredValue `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `evse.accuracy.measured_minimum_active_current` | Accuracy.MinMeasuredValue `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `evse.accuracy.measured_minimum_active_power` | Accuracy.MinMeasuredValue `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `evse.accuracy.range_maximum_active_current` | Accuracy.AccuracyRanges.RangeMax `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `evse.accuracy.range_maximum_active_power` | Accuracy.AccuracyRanges.RangeMax `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `evse.accuracy.range_minimum_active_current` | Accuracy.AccuracyRanges.RangeMin `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `evse.accuracy.range_minimum_active_power` | Accuracy.AccuracyRanges.RangeMin `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `evse.accuracy.ratio_maximum` | Accuracy.AccuracyRanges.PercentMax `0x0090` / `0x0002` | × 10000 | 0 to 10000 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `infrastructure.accuracy.measured` | Accuracy.Measured `0x0090` / `0x0002` | false 0, true 1 | 0 to 1 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `infrastructure.accuracy.measured_maximum_active_current` | Accuracy.MaxMeasuredValue `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `infrastructure.accuracy.measured_maximum_active_power` | Accuracy.MaxMeasuredValue `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `infrastructure.accuracy.measured_minimum_active_current` | Accuracy.MinMeasuredValue `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `infrastructure.accuracy.measured_minimum_active_power` | Accuracy.MinMeasuredValue `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `infrastructure.accuracy.range_maximum_active_current` | Accuracy.AccuracyRanges.RangeMax `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `infrastructure.accuracy.range_maximum_active_power` | Accuracy.AccuracyRanges.RangeMax `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `infrastructure.accuracy.range_minimum_active_current` | Accuracy.AccuracyRanges.RangeMin `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `infrastructure.accuracy.range_minimum_active_power` | Accuracy.AccuracyRanges.RangeMin `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `infrastructure.accuracy.ratio_maximum` | Accuracy.AccuracyRanges.PercentMax `0x0090` / `0x0002` | × 10000 | 0 to 10000 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `pv.accuracy.measured` | Accuracy.Measured `0x0090` / `0x0002` | false 0, true 1 | 0 to 1 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `pv.accuracy.measured_maximum_active_current` | Accuracy.MaxMeasuredValue `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `pv.accuracy.measured_maximum_active_power` | Accuracy.MaxMeasuredValue `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `pv.accuracy.measured_minimum_active_current` | Accuracy.MinMeasuredValue `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `pv.accuracy.measured_minimum_active_power` | Accuracy.MinMeasuredValue `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `pv.accuracy.range_maximum_active_current` | Accuracy.AccuracyRanges.RangeMax `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `pv.accuracy.range_maximum_active_power` | Accuracy.AccuracyRanges.RangeMax `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `pv.accuracy.range_minimum_active_current` | Accuracy.AccuracyRanges.RangeMin `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `pv.accuracy.range_minimum_active_power` | Accuracy.AccuracyRanges.RangeMin `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `pv.accuracy.ratio_maximum` | Accuracy.AccuracyRanges.PercentMax `0x0090` / `0x0002` | × 10000 | 0 to 10000 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `storage.accuracy.measured` | Accuracy.Measured `0x0090` / `0x0002` | false 0, true 1 | 0 to 1 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `storage.accuracy.measured_maximum_active_current` | Accuracy.MaxMeasuredValue `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `storage.accuracy.measured_maximum_active_power` | Accuracy.MaxMeasuredValue `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `storage.accuracy.measured_minimum_active_current` | Accuracy.MinMeasuredValue `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `storage.accuracy.measured_minimum_active_power` | Accuracy.MinMeasuredValue `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `storage.accuracy.range_maximum_active_current` | Accuracy.AccuracyRanges.RangeMax `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `storage.accuracy.range_maximum_active_power` | Accuracy.AccuracyRanges.RangeMax `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `storage.accuracy.range_minimum_active_current` | Accuracy.AccuracyRanges.RangeMin `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `storage.accuracy.range_minimum_active_power` | Accuracy.AccuracyRanges.RangeMin `0x0090` / `0x0002` | × 1000 | -4611686018427387904 to 4611686018427387904 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |
| `storage.accuracy.ratio_maximum` | Accuracy.AccuracyRanges.PercentMax `0x0090` / `0x0002` | × 10000 | 0 to 10000 | declared value | Application Cluster, 2.13.6.3 Accuracy Attribute |

### Power source

`equipment.dimension.unit` admits any equipment or component, so the inverter,
the pack or the charger itself is the subject of an `equipment.power` element.
Four of these elements feed the Power Source endpoint of more than one device
type. A published value replaces the declared one:

| Element | Attribute, cluster / id | Conversion | Bounds | If not published | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- | --- |
| `equipment.power.source_status` | Status `0x002F` / `0x0000` | unspecified 0, active 1, standby 2, unavailable 3 | 0 to 3 | declared value | Core, 11.7.7.1 Status Attribute |
| `equipment.power.source_order` | Order `0x002F` / `0x0001` | × 1 | 0 to 255 | declared value | Core, 11.7.7.2 Order Attribute |
| `equipment.power.source_description` | Description `0x002F` / `0x0002` | same text | 0 to 60 bytes | declared value | Core, 11.7.7.3 Description Attribute |
| `equipment.power.wired_current_type` | WiredCurrentType `0x002F` / `0x0005` | ac 0, dc 1 | 0 to 1 | declared value | Core, 11.7.7.6 WiredCurrentType Attribute |

The first three feed endpoint 1 of Solar Power and of Energy EVSE, and endpoint 2
of Battery Storage. A pack has two power sources and publishes these three once,
for its battery, so the wired source of Battery Storage, endpoint 1, keeps
declared values. `equipment.power.wired_current_type` feeds endpoint 1 of all
three device types. The bounds of a text count its bytes.

### Solar Power

A solar power device is one inverter. Its first sensor carries the alternating
current side and its second one the direct current side. The energy of
`pv.energy.generated` belongs to the whole system, so it counts only for a
system with one inverter.

| Element | Attribute, cluster / id | Conversion | Bounds | If not published | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- | --- |
| `pv.ac.aggregate_active_power` | ActivePower `0x0090` / `0x0008` | × -1000 | -4611686018427387904 to 4611686018427387904 | null | Application Cluster, 2.13.6.9 ActivePower Attribute |
| `pv.ac.aggregate_voltage` | Voltage `0x0090` / `0x0004` | × 1000 | -4611686018427387904 to 4611686018427387904 | null | Application Cluster, 2.13.6.5 Voltage Attribute |
| `pv.ac.aggregate_current` | ActiveCurrent `0x0090` / `0x0005` | × 1000 | -4611686018427387904 to 4611686018427387904 | null | Application Cluster, 2.13.6.6 ActiveCurrent Attribute |
| `pv.ac.frequency` | Frequency `0x0090` / `0x000E` | × 1000 | 0 to 1000000 | null | Application Cluster, Electrical Power Measurement Cluster: Frequency Attribute |
| `pv.energy.generated` | CumulativeEnergyExported.Energy `0x0091` / `0x0002` | × 5 / 18 | 0 to 4611686018427387904 | null | Application Cluster, Electrical Energy Measurement Cluster: CumulativeEnergyExported Attribute |
| `pv.dc.aggregate_power` | ActivePower `0x0090` / `0x0008` | × -1000 | -4611686018427387904 to 4611686018427387904 | null | Application Cluster, 2.13.6.9 ActivePower Attribute |
| `pv.dc.aggregate_voltage` | Voltage `0x0090` / `0x0004` | × 1000 | -4611686018427387904 to 4611686018427387904 | null | Application Cluster, 2.13.6.5 Voltage Attribute |
| `pv.dc.aggregate_current` | ActiveCurrent `0x0090` / `0x0005` | × 1000 | -4611686018427387904 to 4611686018427387904 | null | Application Cluster, 2.13.6.6 ActiveCurrent Attribute |
| `pv.dc.aggregate_energy` | CumulativeEnergyExported.Energy `0x0091` / `0x0002` | × 5 / 18 | 0 to 4611686018427387904 | null | Application Cluster, Electrical Energy Measurement Cluster: CumulativeEnergyExported Attribute |

| Endpoint | Value | Basis | Sentence | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- |
| 0 | Descriptor `TagList` | design | Where a node has two or more endpoints of this device type under one parent, each carries one semantic tag of the Common Number namespace, numbered from 1 in the order of the resource identities; a single endpoint carries none. | Core, 9.5.6.5 TagList Attribute; Core, 9.2.9 Disambiguation; Standard Namespaces, 8 Common Number Semantic Tag Namespace |
| 1 | Power Source `Status` | design | Where the source states no supply state of the power source of a solar power device, Status is Unspecified. | Core, 11.7.7.1 Status Attribute; Core, 11.7.6.4 PowerSourceStatusEnum Type |
| 1 | Power Source `Order` | design | A solar power device has one power source, so where the source states no order, its Order is 0. | Core, 11.7.7.2 Order Attribute |
| 1 | Power Source `Description` | design | Where the source states no description, the power source of a solar power device is described as "Solar". | Core, 11.7.7.3 Description Attribute |
| 1 | Power Source `WiredCurrentType` | design | Where the source states no current type, the wired source of a solar power device is on alternating current, so WiredCurrentType is AC. | Core, 11.7.7.6 WiredCurrentType Attribute; Core, 11.7.6.5 WiredCurrentTypeEnum Type |
| 1 | Power Source `EndpointList` | design | The wired source of a solar power device belongs to its endpoint and all its parts, so EndpointList names exactly those endpoints; the implementation that allocates them fills in the numbers. | Core, 11.7.7.32 EndpointList Attribute |
| 1 | Power Source `FeatureMap` | design | The wired source of a solar power device is no battery, so only feature Wired is set. | Core, 11.7.4 Features; Device Library, Solar Power Device Type: Element Requirements on Component Device Types |
| 2 | Descriptor `TagList` | design | The alternating current sensor of a solar power device is the first of its sensors and carries number 1 of the Common Number namespace. | Core, 9.5.6.5 TagList Attribute; Core, 9.2.9 Disambiguation; Standard Namespaces, 8 Common Number Semantic Tag Namespace |
| 2 | Power Topology `FeatureMap` | design | The alternating current sensor measures the solar power device and its parts, so Power Topology has feature TreeTopology. | Core, 11.8.4 Features |
| 2 | Electrical Power Measurement `PowerMode` | design | The alternating current sensor of a solar power device measures alternating current, so PowerMode is AC. | Application Cluster, 2.13.6.1 PowerMode Attribute; Application Cluster, 2.13.5.1 PowerModeEnum Type |
| 2 | Electrical Power Measurement `NumberOfMeasurementTypes` | design | The alternating current sensor of a solar power device has one Accuracy entry each for ActivePower, Voltage, ActiveCurrent and Frequency, so NumberOfMeasurementTypes is the length of that list, 4. | Application Cluster, 2.13.6.2 NumberOfMeasurementTypes Attribute |
| 2 | Electrical Power Measurement `Accuracy` | design | The alternating current sensor of a solar power device takes each published value of the accuracy elements of the inverter. Where the source states none, the entry declares the widest accuracy range the attribute allows, over the full value range, which makes no claim about precision. Measured is true only where the source says so. | Application Cluster, 2.13.6.3 Accuracy Attribute; Application Cluster, 2.13.5.2.2 MeasurementAccuracyStruct Type |
| 2 | Electrical Power Measurement `FeatureMap` | design | The alternating current sensor of a solar power device measures alternating current, so only feature AlternatingCurrent is set. | Application Cluster, 2.13.4 Features; Device Library, Solar Power Device Type: Element Requirements on Component Device Types |
| 2 | Electrical Power Measurement `ActivePower sign` | design | Generated power leaves the device, so ActivePower of the alternating current sensor of a solar power device is negative while it generates and positive while it draws power. | Application Cluster, 2.13.6.9 ActivePower Attribute |
| 2 | Electrical Energy Measurement `Accuracy` | design | The alternating current sensor of a solar power device takes the published ratio and measured flag of measurement type electrical_energy of the inverter. Where the source states none, the entry declares the widest accuracy range the attribute allows, over the full value range, which makes no claim about precision. Measured is true only where the source says so. | Application Cluster, 2.12.6.1 Accuracy Attribute; Application Cluster, 2.12.5.1.2 MeasurementAccuracyStruct Type |
| 2 | Electrical Energy Measurement `CumulativeEnergyExported.EndTimestamp` | design | The energy of the alternating current sensor of a solar power device counts up to the time of the observation, so EndTimestamp of CumulativeEnergyExported is that time and no start is stated. An observation time that is not on clock.utc makes CumulativeEnergyExported null. | Application Cluster, Electrical Energy Measurement Cluster: CumulativeEnergyExported Attribute; Application Cluster, 2.12.5.2 EnergyMeasurementStruct Type |
| 2 | Electrical Energy Measurement `FeatureMap` | design | A solar power device exports energy on its alternating current side and publishes the energy as a running total, so features ExportedEnergy and CumulativeEnergy are set. | Application Cluster, 2.12.4 Features; Device Library, Solar Power Device Type: Element Requirements on Component Device Types |
| 3 | Descriptor `TagList` | design | The direct current sensor of a solar power device is the second of its sensors and carries number 2 of the Common Number namespace. | Core, 9.5.6.5 TagList Attribute; Core, 9.2.9 Disambiguation; Standard Namespaces, 8 Common Number Semantic Tag Namespace |
| 3 | Power Topology `FeatureMap` | design | The direct current sensor measures the solar power device and its parts, so Power Topology has feature TreeTopology. | Core, 11.8.4 Features |
| 3 | Electrical Power Measurement `PowerMode` | design | The direct current sensor of a solar power device measures direct current, so PowerMode is DC. | Application Cluster, 2.13.6.1 PowerMode Attribute; Application Cluster, 2.13.5.1 PowerModeEnum Type |
| 3 | Electrical Power Measurement `NumberOfMeasurementTypes` | design | The direct current sensor of a solar power device has one Accuracy entry each for ActivePower, Voltage and ActiveCurrent, so NumberOfMeasurementTypes is the length of that list, 3. | Application Cluster, 2.13.6.2 NumberOfMeasurementTypes Attribute |
| 3 | Electrical Power Measurement `Accuracy` | design | No element states the accuracy of the values of the direct current sensor of a solar power device, so the entry declares the widest accuracy range the attribute allows, over the full value range, which makes no claim about precision. Measured is false, because no source says that the values are measured. | Application Cluster, 2.13.6.3 Accuracy Attribute; Application Cluster, 2.13.5.2.2 MeasurementAccuracyStruct Type |
| 3 | Electrical Power Measurement `FeatureMap` | design | The direct current sensor of a solar power device measures direct current, so only feature DirectCurrent is set. | Application Cluster, 2.13.4 Features; Device Library, Solar Power Device Type: Element Requirements on Component Device Types |
| 3 | Electrical Power Measurement `ActivePower sign` | design | The direct current power of an inverter is generated power and never negative, so ActivePower of the direct current sensor of a solar power device is its negated value. | Application Cluster, 2.13.6.9 ActivePower Attribute |
| 3 | Electrical Energy Measurement `Accuracy` | design | No element states the accuracy of the energy of the direct current sensor of a solar power device, so the entry declares the widest accuracy range the attribute allows, over the full value range, which makes no claim about precision. Measured is false, because no source says that the energy is measured. | Application Cluster, 2.12.6.1 Accuracy Attribute; Application Cluster, 2.12.5.1.2 MeasurementAccuracyStruct Type |
| 3 | Electrical Energy Measurement `CumulativeEnergyExported.EndTimestamp` | design | The energy of the direct current sensor of a solar power device counts up to the time of the observation, so EndTimestamp of CumulativeEnergyExported is that time and no start is stated. An observation time that is not on clock.utc makes CumulativeEnergyExported null. | Application Cluster, Electrical Energy Measurement Cluster: CumulativeEnergyExported Attribute; Application Cluster, 2.12.5.2 EnergyMeasurementStruct Type |
| 3 | Electrical Energy Measurement `FeatureMap` | design | A solar power device exports energy on its direct current side and publishes the energy as a running total, so features ExportedEnergy and CumulativeEnergy are set. | Application Cluster, 2.12.4 Features; Device Library, Solar Power Device Type: Element Requirements on Component Device Types |

`ClusterRevision` is a clause constant of each cluster: Power Source 3, Power
Topology 1, Electrical Power Measurement 3, Electrical Energy Measurement 2.

### Battery Storage

A battery storage device is one battery pack. It has a wired source and a
battery, a sensor on each side, and, while it publishes the values of that
cluster, a Device Energy Management endpoint. The rows of that endpoint are the
`energy.esa` rows under [Heat Pump](#heat-pump).

An attribute has one source. The charge ratio, charge level, replacement flag and
fault lists of the battery come from the `storage` elements, so
`equipment.power.battery_charge_ratio`, `equipment.power.battery_charge_level`,
`equipment.power.battery_replacement_needed`, `equipment.power.battery_faults` and
`equipment.power.battery_charge_faults` stay unmapped. The other battery
attributes come from the `equipment.power` elements; `storage.pack.voltage` and
`storage.pack.current` feed the direct current sensor.

`storage.state.time_remaining` and `storage.state.time_to_full` are in seconds,
as their two attributes are. Each attribute takes the `equipment.power` element
of the same time where it is published, and the `storage` element only where it
is not.

| Element | Attribute, cluster / id | Conversion | Bounds | If not published | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- | --- |
| `storage.state.soc` | BatPercentRemaining `0x002F` / `0x000C` | × 200 | 0 to 200 | null | Core, 11.7.7.13 BatPercentRemaining Attribute |
| `storage.status.charge_level` | BatChargeLevel `0x002F` / `0x000E` | ok 0, warning 1, critical 2 | 0 to 2 | declared value | Core, 11.7.7.15 BatChargeLevel Attribute |
| `storage.status.replacement_needed` | BatReplacementNeeded `0x002F` / `0x000F` | false 0, true 1 | 0 to 1 | declared value | Core, 11.7.7.16 BatReplacementNeeded Attribute |
| `storage.status.faults` | ActiveBatFaults `0x002F` / `0x0012` | unspecified 0, over_temperature 1, under_temperature 2 | 0 to 2 | declared value | Core, 11.7.7.19 ActiveBatFaults Attribute |
| `storage.status.charge_faults` | ActiveBatChargeFaults `0x002F` / `0x001E` | unspecified 0, ambient_too_hot 1, ambient_too_cold 2, battery_too_hot 3, battery_too_cold 4, battery_absent 5, battery_over_voltage 6, battery_under_voltage 7, charger_over_voltage 8, charger_under_voltage 9, safety_timeout 10 | 0 to 10 | declared value | Core, 11.7.7.31 ActiveBatChargeFaults Attribute |
| `storage.state.time_remaining` | BatTimeRemaining `0x002F` / `0x000D` | × 1 | 0 to 4294967294 | null | Core, 11.7.7.14 BatTimeRemaining Attribute |
| `storage.state.time_to_full` | BatTimeToFullCharge `0x002F` / `0x001B` | × 1 | 0 to 4294967294 | null | Core, 11.7.7.28 BatTimeToFullCharge Attribute |
| `equipment.power.battery_voltage` | BatVoltage `0x002F` / `0x000B` | × 1000 | 0 to 4294967294 | null | Core, 11.7.7.12 BatVoltage Attribute |
| `equipment.power.battery_time_remaining` | BatTimeRemaining `0x002F` / `0x000D` | × 1 | 0 to 4294967294 | null | Core, 11.7.7.14 BatTimeRemaining Attribute |
| `equipment.power.battery_replaceability` | BatReplaceability `0x002F` / `0x0010` | unspecified 0, not_replaceable 1, user_replaceable 2, factory_replaceable 3 | 0 to 3 | declared value | Core, 11.7.7.17 BatReplaceability Attribute |
| `equipment.power.battery_capacity` | BatCapacity `0x002F` / `0x0018` | × 1000 | 0 to 4294967295 | attribute left out | Core, 11.7.7.25 BatCapacity Attribute |
| `equipment.power.battery_charge_state` | BatChargeState `0x002F` / `0x001A` | unknown 0, charging 1, full 2, not_charging 3 | 0 to 3 | declared value | Core, 11.7.7.27 BatChargeState Attribute |
| `equipment.power.battery_time_to_full` | BatTimeToFullCharge `0x002F` / `0x001B` | × 1 | 0 to 4294967294 | null | Core, 11.7.7.28 BatTimeToFullCharge Attribute |
| `equipment.power.battery_functional_while_charging` | BatFunctionalWhileCharging `0x002F` / `0x001C` | false 0, true 1 | 0 to 1 | declared value | Core, 11.7.7.29 BatFunctionalWhileCharging Attribute |
| `equipment.power.battery_charging_current` | BatChargingCurrent `0x002F` / `0x001D` | × 1000 | 0 to 4294967294 | null | Core, 11.7.7.30 BatChargingCurrent Attribute |
| `storage.interface.ac_power` | ActivePower `0x0090` / `0x0008` | × 1000 | -4611686018427387904 to 4611686018427387904 | null | Application Cluster, 2.13.6.9 ActivePower Attribute |
| `storage.pack.power` | ActivePower `0x0090` / `0x0008` | × 1000 | -4611686018427387904 to 4611686018427387904 | null | Application Cluster, 2.13.6.9 ActivePower Attribute |
| `storage.pack.voltage` | Voltage `0x0090` / `0x0004` | × 1000 | -4611686018427387904 to 4611686018427387904 | null | Application Cluster, 2.13.6.5 Voltage Attribute |
| `storage.pack.current` | ActiveCurrent `0x0090` / `0x0005` | × 1000 | -4611686018427387904 to 4611686018427387904 | null | Application Cluster, 2.13.6.6 ActiveCurrent Attribute |
| `storage.energy.charged` | CumulativeEnergyImported.Energy `0x0091` / `0x0001` | × 5 / 18 | 0 to 4611686018427387904 | null | Application Cluster, Electrical Energy Measurement Cluster: CumulativeEnergyImported Attribute |
| `storage.energy.discharged` | CumulativeEnergyExported.Energy `0x0091` / `0x0002` | × 5 / 18 | 0 to 4611686018427387904 | null | Application Cluster, Electrical Energy Measurement Cluster: CumulativeEnergyExported Attribute |

| Endpoint | Value | Basis | Sentence | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- |
| 0 | Descriptor `TagList` | design | Where a node has two or more endpoints of this device type under one parent, each carries one semantic tag of the Common Number namespace, numbered from 1 in the order of the resource identities; a single endpoint carries none. | Core, 9.5.6.5 TagList Attribute; Core, 9.2.9 Disambiguation; Standard Namespaces, 8 Common Number Semantic Tag Namespace |
| 1 | Descriptor `TagList` | design | The wired source of a battery storage device carries number 1 of the Common Number namespace. | Core, 9.5.6.5 TagList Attribute; Core, 9.2.9 Disambiguation; Standard Namespaces, 8 Common Number Semantic Tag Namespace |
| 1 | Power Source `Status` | design | The supply state that a pack publishes is that of its battery and says nothing of the wired source, so Status of the wired source of a battery storage device is Unspecified. | Core, 11.7.7.1 Status Attribute; Core, 11.7.6.4 PowerSourceStatusEnum Type |
| 1 | Power Source `Order` | design | The wired source of a battery storage device comes first, so its Order is 0. | Core, 11.7.7.2 Order Attribute |
| 1 | Power Source `Description` | design | The wired source of a battery storage device is described as "Mains". | Core, 11.7.7.3 Description Attribute |
| 1 | Power Source `WiredCurrentType` | design | Where the source states no current type, the wired source of a battery storage device is on alternating current, so WiredCurrentType is AC. | Core, 11.7.7.6 WiredCurrentType Attribute; Core, 11.7.6.5 WiredCurrentTypeEnum Type |
| 1 | Power Source `EndpointList` | design | The wired source of a battery storage device belongs to its endpoint and all its parts, so EndpointList names exactly those endpoints; the implementation that allocates them fills in the numbers. | Core, 11.7.7.32 EndpointList Attribute |
| 1 | Power Source `FeatureMap` | design | The wired source of a battery storage device is no battery, so only feature Wired is set. | Core, 11.7.4 Features; Device Library, Battery Storage Device Type: Element Requirements on Component Device Types |
| 2 | Descriptor `TagList` | design | The battery of a battery storage device carries number 2 of the Common Number namespace. | Core, 9.5.6.5 TagList Attribute; Core, 9.2.9 Disambiguation; Standard Namespaces, 8 Common Number Semantic Tag Namespace |
| 2 | Power Source `Status` | design | Where the source states no supply state of a battery pack, Status is Unspecified. | Core, 11.7.7.1 Status Attribute; Core, 11.7.6.4 PowerSourceStatusEnum Type |
| 2 | Power Source `Order` | design | Where the source states no order, the battery of a battery storage device comes after its wired source, so its Order is 1. | Core, 11.7.7.2 Order Attribute |
| 2 | Power Source `Description` | design | Where the source states no description, the battery of a battery storage device is described as "Battery". | Core, 11.7.7.3 Description Attribute |
| 2 | Power Source `EndpointList` | design | The battery of a battery storage device belongs to its endpoint and all its parts, so EndpointList names exactly those endpoints; the implementation that allocates them fills in the numbers. | Core, 11.7.7.32 EndpointList Attribute |
| 2 | Power Source `BatReplaceability` | design | Where the source does not state whether a battery pack can be replaced, BatReplaceability is Unspecified. | Core, 11.7.7.17 BatReplaceability Attribute |
| 2 | Power Source `BatChargeState` | design | Where the source states no charge state of a battery pack, BatChargeState is Unknown. | Core, 11.7.7.27 BatChargeState Attribute |
| 2 | Power Source `BatFunctionalWhileCharging` | design | Where the source does not state it, a battery storage device stays in service while its battery charges, so BatFunctionalWhileCharging is true. | Core, 11.7.7.29 BatFunctionalWhileCharging Attribute |
| 2 | Power Source `FeatureMap` | design | The battery of a battery storage device is charged and discharged, so features Battery and Rechargeable are set. | Core, 11.7.4 Features; Device Library, Battery Storage Device Type: Element Requirements on Component Device Types |
| 3 | Descriptor `TagList` | design | The alternating current sensor of a battery storage device carries number 1 of the Common Number namespace. | Core, 9.5.6.5 TagList Attribute; Core, 9.2.9 Disambiguation; Standard Namespaces, 8 Common Number Semantic Tag Namespace |
| 3 | Power Topology `FeatureMap` | design | The alternating current sensor measures the battery storage device and its parts, so Power Topology has feature TreeTopology. | Core, 11.8.4 Features |
| 3 | Electrical Power Measurement `PowerMode` | design | The alternating current sensor of a battery storage device measures alternating current, so PowerMode is AC. | Application Cluster, 2.13.6.1 PowerMode Attribute; Application Cluster, 2.13.5.1 PowerModeEnum Type |
| 3 | Electrical Power Measurement `NumberOfMeasurementTypes` | design | The alternating current sensor of a battery storage device has one Accuracy entry each for ActivePower, Voltage and ActiveCurrent, so NumberOfMeasurementTypes is the length of that list, 3. | Application Cluster, 2.13.6.2 NumberOfMeasurementTypes Attribute |
| 3 | Electrical Power Measurement `Accuracy` | design | No element states the accuracy of the values of the alternating current sensor of a battery storage device, so the entry declares the widest accuracy range the attribute allows, over the full value range, which makes no claim about precision. Measured is false, because no source says that the values are measured. | Application Cluster, 2.13.6.3 Accuracy Attribute; Application Cluster, 2.13.5.2.2 MeasurementAccuracyStruct Type |
| 3 | Electrical Power Measurement `FeatureMap` | design | The alternating current sensor of a battery storage device measures alternating current, so only feature AlternatingCurrent is set. | Application Cluster, 2.13.4 Features; Device Library, Battery Storage Device Type: Element Requirements on Component Device Types |
| 3 | Electrical Power Measurement `ActivePower sign` | design | Charging power enters the device, so ActivePower of the alternating current sensor of a battery storage device is positive while it charges and negative while it discharges. | Application Cluster, 2.13.6.9 ActivePower Attribute |
| 3 | Electrical Energy Measurement `Accuracy` | design | No element states the accuracy of the energy of the alternating current sensor of a battery storage device, so the entry declares the widest accuracy range the attribute allows, over the full value range, which makes no claim about precision. Measured is false, because no source says that the energy is measured. | Application Cluster, 2.12.6.1 Accuracy Attribute; Application Cluster, 2.12.5.1.2 MeasurementAccuracyStruct Type |
| 3 | Electrical Energy Measurement `FeatureMap` | design | A battery storage device exports energy on its alternating current side and publishes the energy as a running total, so features ExportedEnergy and CumulativeEnergy are set. | Application Cluster, 2.12.4 Features; Device Library, Battery Storage Device Type: Element Requirements on Component Device Types |
| 3 | Electrical Power Measurement `Voltage` | design | No element states the voltage of the alternating current side of a battery pack, so Voltage is null. | Application Cluster, 2.13.6.5 Voltage Attribute; Device Library, Battery Storage Device Type: Element Requirements on Component Device Types |
| 3 | Electrical Power Measurement `ActiveCurrent` | design | No element states the current of the alternating current side of a battery pack, so ActiveCurrent is null. | Application Cluster, 2.13.6.6 ActiveCurrent Attribute; Device Library, Battery Storage Device Type: Element Requirements on Component Device Types |
| 3 | Electrical Energy Measurement `CumulativeEnergyExported` | design | No element states the energy of the alternating current side of one battery pack, so CumulativeEnergyExported is null. | Application Cluster, Electrical Energy Measurement Cluster: CumulativeEnergyExported Attribute |
| 4 | Descriptor `TagList` | design | The direct current sensor of a battery storage device carries number 2 of the Common Number namespace. | Core, 9.5.6.5 TagList Attribute; Core, 9.2.9 Disambiguation; Standard Namespaces, 8 Common Number Semantic Tag Namespace |
| 4 | Power Topology `FeatureMap` | design | The direct current sensor measures the battery storage device and its parts, so Power Topology has feature TreeTopology. | Core, 11.8.4 Features |
| 4 | Electrical Power Measurement `PowerMode` | design | The direct current sensor of a battery storage device measures direct current, so PowerMode is DC. | Application Cluster, 2.13.6.1 PowerMode Attribute; Application Cluster, 2.13.5.1 PowerModeEnum Type |
| 4 | Electrical Power Measurement `NumberOfMeasurementTypes` | design | The direct current sensor of a battery storage device has one Accuracy entry each for ActivePower, Voltage and ActiveCurrent, so NumberOfMeasurementTypes is the length of that list, 3. | Application Cluster, 2.13.6.2 NumberOfMeasurementTypes Attribute |
| 4 | Electrical Power Measurement `Accuracy` | design | The direct current sensor of a battery storage device takes each published value of the accuracy elements of the pack. Where the source states none, the entry declares the widest accuracy range the attribute allows, over the full value range, which makes no claim about precision. Measured is true only where the source says so. | Application Cluster, 2.13.6.3 Accuracy Attribute; Application Cluster, 2.13.5.2.2 MeasurementAccuracyStruct Type |
| 4 | Electrical Power Measurement `FeatureMap` | design | The direct current sensor of a battery storage device measures direct current, so only feature DirectCurrent is set. | Application Cluster, 2.13.4 Features; Device Library, Battery Storage Device Type: Element Requirements on Component Device Types |
| 4 | Electrical Power Measurement `ActivePower sign` | design | Charging power enters the pack, so ActivePower and ActiveCurrent of the direct current sensor of a battery storage device are positive while the pack charges and negative while it discharges. | Application Cluster, 2.13.6.9 ActivePower Attribute |
| 4 | Electrical Energy Measurement `Accuracy` | design | The direct current sensor of a battery storage device takes the published ratio and measured flag of measurement type electrical_energy of the pack. Where the source states none, the entry declares the widest accuracy range the attribute allows, over the full value range, which makes no claim about precision. Measured is true only where the source says so. | Application Cluster, 2.12.6.1 Accuracy Attribute; Application Cluster, 2.12.5.1.2 MeasurementAccuracyStruct Type |
| 4 | Electrical Energy Measurement `CumulativeEnergyImported.EndTimestamp` | design | The energy of the direct current sensor of a battery storage device counts up to the time of the observation, so EndTimestamp of CumulativeEnergyImported is that time and no start is stated. An observation time that is not on clock.utc makes CumulativeEnergyImported null. | Application Cluster, Electrical Energy Measurement Cluster: CumulativeEnergyImported Attribute; Application Cluster, 2.12.5.2 EnergyMeasurementStruct Type |
| 4 | Electrical Energy Measurement `CumulativeEnergyExported.EndTimestamp` | design | The energy of the direct current sensor of a battery storage device counts up to the time of the observation, so EndTimestamp of CumulativeEnergyExported is that time and no start is stated. An observation time that is not on clock.utc makes CumulativeEnergyExported null. | Application Cluster, Electrical Energy Measurement Cluster: CumulativeEnergyExported Attribute; Application Cluster, 2.12.5.2 EnergyMeasurementStruct Type |
| 4 | Electrical Energy Measurement `FeatureMap` | design | A battery pack imports and exports energy and publishes the energy as a running total, so features ImportedEnergy, ExportedEnergy and CumulativeEnergy are set. | Application Cluster, 2.12.4 Features; Device Library, Battery Storage Device Type: Element Requirements on Component Device Types |
| 5 | Device Energy Management `FeatureMap` | design | The Battery Storage device type requires feature PowerAdjustment, so it is set also for a battery that publishes no adjustment. No other feature is set, because no forecast and no other adjustment is mapped. | Application Cluster, 9.2.4 Features; Device Library, Battery Storage Device Type: Element Requirements on Component Device Types |
| 5 | Device Energy Management `PowerAdjustmentCapability` | design | PowerAdjustmentCapability has one entry for each adjustment range that the subject publishes with all four elements, in the order of the range index, and the published cause. Without such a range or without a cause it is null, which states that no power adjustment is possible. | Application Cluster, 9.2.8.6 PowerAdjustmentCapability Attribute; Application Cluster, 9.2.7.11 PowerAdjustCapabilityStruct Type; Application Cluster, 9.2.7.12 PowerAdjustCapability; Application Cluster, 9.2.7.10 PowerAdjustStruct Type |

`ClusterRevision` is a clause constant of each cluster: Power Source 3, Power
Topology 1, Electrical Power Measurement 3, Electrical Energy Measurement 2,
Device Energy Management 4.

### Energy EVSE

A charger is one EVSE with one connector. Its sensor measures the whole charger;
the sensor of one charger phase is the
[pilot](#electrical-sensor-pilot-every-mandatory-value-and-its-source).
`MaximumChargeCurrent` is the allocated current, because `EnableCharging` sets
that element. The Device Energy Management rows are the `energy.esa` rows under
[Heat Pump](#heat-pump), and that endpoint exists only while the charger
publishes the values of its cluster.

| Element | Attribute, cluster / id | Conversion | Bounds | If not published | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- | --- |
| `evse.energy.session` | SessionEnergyCharged `0x0099` / `0x0042` | × 5 / 18 | 0 to 9223372036854775807 | null | Application Cluster, Energy EVSE Cluster: SessionEnergyCharged Attribute |
| `evse.limit.allocated_current` | MaximumChargeCurrent `0x0099` / `0x0007` | × 1000 | 0 to 9223372036854775807 | declared value | Application Cluster, Energy EVSE Cluster: MaximumChargeCurrent Attribute |
| `evse.limit.charging_enabled_until` | ChargingEnabledUntil `0x0099` / `0x0003` | - 946684800 s | 0 to 4294967295 | null | Application Cluster, Energy EVSE Cluster: ChargingEnabledUntil Attribute |
| `evse.limit.configured_current` | CircuitCapacity `0x0099` / `0x0005` | × 1000 | 0 to 9223372036854775807 | declared value | Application Cluster, Energy EVSE Cluster: CircuitCapacity Attribute |
| `evse.limit.minimum_charge_current` | MinimumChargeCurrent `0x0099` / `0x0006` | × 1000 | 0 to 9223372036854775807 | declared value | Application Cluster, Energy EVSE Cluster: MinimumChargeCurrent Attribute |
| `evse.limit.user_maximum_charge_current` | UserMaximumChargeCurrent `0x0099` / `0x0009` | × 1000 | 0 to 9223372036854775807 | attribute left out | Application Cluster, Energy EVSE Cluster: UserMaximumChargeCurrent Attribute |
| `evse.session.duration` | SessionDuration `0x0099` / `0x0041` | × 1 | 0 to 4294967295 | null | Application Cluster, Energy EVSE Cluster: SessionDuration Attribute |
| `evse.status.fault_cause` | FaultState `0x0099` / `0x0002` | no_error 0, meter_failure 1, over_voltage 2, under_voltage 3, over_current 4, contact_wet_failure 5, contact_dry_failure 6, ground_fault 7, power_loss 8, power_quality 9, pilot_short_circuit 10, emergency_stop 11, ev_disconnected 12, wrong_power_supply 13, live_neutral_swap 14, over_temperature 15, other 255 | 0 to 255 | declared value | Application Cluster, Energy EVSE Cluster: FaultState Attribute |
| `evse.status.state` | State `0x0099` / `0x0000` | not_plugged_in 0, plugged_in_no_demand 1, plugged_in_demand 2, plugged_in_charging 3, session_ending 5, fault 6, plugged_in_discharging null | 0 to 6 | null | Application Cluster, Energy EVSE Cluster: State Attribute |
| `evse.status.supply` | SupplyState `0x0099` / `0x0001` | disabled 0, discharging_enabled 0, charging_enabled 1, enabled 1, disabled_error 3, disabled_diagnostics 4 | 0 to 4 | declared value | Application Cluster, Energy EVSE Cluster: SupplyState Attribute |
| `evse.target.next_required_energy` | NextChargeRequiredEnergy `0x0099` / `0x0025` | × 5 / 18 | 0 to 9223372036854775807 | null | Application Cluster, Energy EVSE Cluster: NextChargeRequiredEnergy Attribute |
| `evse.target.next_start` | NextChargeStartTime `0x0099` / `0x0023` | - 946684800 s | 0 to 4294967295 | null | Application Cluster, Energy EVSE Cluster: NextChargeStartTime Attribute |
| `evse.target.next_state_of_charge` | NextChargeTargetSoC `0x0099` / `0x0026` | × 100 | 0 to 100 | null | Application Cluster, Energy EVSE Cluster: NextChargeTargetSoC Attribute |
| `evse.target.next_target_time` | NextChargeTargetTime `0x0099` / `0x0024` | - 946684800 s | 0 to 4294967295 | null | Application Cluster, Energy EVSE Cluster: NextChargeTargetTime Attribute |
| `evse.vehicle.approximate_efficiency` | ApproximateEVEfficiency `0x0099` / `0x0027` | × 3600000 | 0 to 65534 | null | Application Cluster, Energy EVSE Cluster: ApproximateEVEfficiency Attribute |
| `evse.ac.total_active_power` | ActivePower `0x0090` / `0x0008` | × 1000 | -4611686018427387904 to 4611686018427387904 | null | Application Cluster, 2.13.6.9 ActivePower Attribute |
| `evse.ac.frequency` | Frequency `0x0090` / `0x000E` | × 1000 | 0 to 1000000 | null | Application Cluster, Electrical Power Measurement Cluster: Frequency Attribute |
| `evse.energy.lifetime` | CumulativeEnergyImported.Energy `0x0091` / `0x0001` | × 5 / 18 | 0 to 4611686018427387904 | null | Application Cluster, Electrical Energy Measurement Cluster: CumulativeEnergyImported Attribute |
| `evse.ac.active_power` | ActivePower `0x0090` / `0x0008` | × 1000 | -4611686018427387904 to 4611686018427387904 | null | Application Cluster, 2.13.6.9 ActivePower Attribute |
| `evse.ac.voltage` | Voltage `0x0090` / `0x0004` | × 1000 | -4611686018427387904 to 4611686018427387904 | null | Application Cluster, 2.13.6.5 Voltage Attribute |

An epoch time counts seconds from the start of 2000 in UTC, so 946684800 is
taken from the seconds since 1970. A time that is not on `clock.utc` is null. A
null `ChargingEnabledUntil` says that no end is published.

| Endpoint | Value | Basis | Sentence | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- |
| 0 | Descriptor `TagList` | design | Where a node has two or more endpoints of this device type under one parent, each carries one semantic tag of the Common Number namespace, numbered from 1 in the order of the resource identities; a single endpoint carries none. | Core, 9.5.6.5 TagList Attribute; Core, 9.2.9 Disambiguation; Standard Namespaces, 8 Common Number Semantic Tag Namespace |
| 0 | Energy EVSE `SessionID` | design | The session identifier of a charger is a text and SessionID is a number, so SessionID is null. | Application Cluster, Energy EVSE Cluster: SessionID Attribute |
| 0 | Energy EVSE `FeatureMap` | design | The Energy EVSE device type requires feature ChargingPreferences. No other feature is set, because no charger of this target exposes discharging, the vehicle or a card. | Application Cluster, Energy EVSE Cluster: Features; Device Library, Energy EVSE Device Type: Element Requirements |
| 0 | Energy EVSE Mode `SupportedModes` | design | No published format gives the labels and tags of evse.mode_supported, so SupportedModes has the two modes of every charger with charging commands and charging targets: Manual and Time of use. | Application Cluster, 1.10.6.1 SupportedModes Attribute; Application Cluster, 1.10.5.2.1 Label Field; Application Cluster, 1.10.5.2.3 ModeTags Field; Application Cluster, Energy EVSE Mode Cluster: SupportedModes Attribute |
| 0 | Energy EVSE Mode `CurrentMode` | design | No element says that a charger follows charging targets, so CurrentMode is Manual. A request for Manual changes nothing, and a request for the other mode is answered with InvalidInMode. | Application Cluster, 1.10.6.2 CurrentMode Attribute; Application Cluster, 1.10.7.1 ChangeToMode Command |
| 0 | Energy EVSE Mode `FeatureMap` | clause | The one feature of the cluster is not allowed, so FeatureMap is 0. | Application Cluster, Energy EVSE Mode Cluster: Features |
| 1 | Power Source `Status` | design | Where the source states no supply state of the power source of a charger, Status is Unspecified. | Core, 11.7.7.1 Status Attribute; Core, 11.7.6.4 PowerSourceStatusEnum Type |
| 1 | Power Source `Order` | design | A charger has one power source, so where the source states no order, its Order is 0. | Core, 11.7.7.2 Order Attribute |
| 1 | Power Source `Description` | design | Where the source states no description, the power source of a charger is described as "Mains". | Core, 11.7.7.3 Description Attribute |
| 1 | Power Source `WiredCurrentType` | design | Where the source states no current type, the wired source of a charger is on alternating current, so WiredCurrentType is AC. | Core, 11.7.7.6 WiredCurrentType Attribute; Core, 11.7.6.5 WiredCurrentTypeEnum Type |
| 1 | Power Source `EndpointList` | design | The wired source of a charger belongs to its endpoint and all its parts, so EndpointList names exactly those endpoints; the implementation that allocates them fills in the numbers. | Core, 11.7.7.32 EndpointList Attribute |
| 1 | Power Source `FeatureMap` | design | The wired source of a charger is no battery, so only feature Wired is set. | Core, 11.7.4 Features |
| 2 | Power Topology `FeatureMap` | design | The sensor of a charger measures the charger and its parts, so Power Topology has feature TreeTopology. | Core, 11.8.4 Features |
| 2 | Electrical Power Measurement `PowerMode` | design | The sensor of a charger measures alternating current, so PowerMode is AC. | Application Cluster, 2.13.6.1 PowerMode Attribute; Application Cluster, 2.13.5.1 PowerModeEnum Type |
| 2 | Electrical Power Measurement `NumberOfMeasurementTypes` | design | The sensor of a charger has one Accuracy entry each for ActivePower and Frequency, so NumberOfMeasurementTypes is the length of that list, 2. | Application Cluster, 2.13.6.2 NumberOfMeasurementTypes Attribute |
| 2 | Electrical Power Measurement `Accuracy` | design | The sensor of a charger takes each published value of the accuracy elements of the meter. Where the source states none, the entry declares the widest accuracy range the attribute allows, over the full value range, which makes no claim about precision. Measured is true only where the source says so. An accuracy of a measurement type without an entry here adds none. | Application Cluster, 2.13.6.3 Accuracy Attribute; Application Cluster, 2.13.5.2.2 MeasurementAccuracyStruct Type |
| 2 | Electrical Power Measurement `FeatureMap` | design | The sensor of a charger measures alternating current, so only feature AlternatingCurrent is set. | Application Cluster, 2.13.4 Features |
| 2 | Electrical Power Measurement `ActivePower sign` | design | Charging power enters the charger, so ActivePower of the sensor of a charger is positive while it charges and negative while the vehicle supplies power. | Application Cluster, 2.13.6.9 ActivePower Attribute |
| 2 | Electrical Energy Measurement `Accuracy` | design | The sensor of a charger takes the published ratio and measured flag of measurement type electrical_energy of the meter. Where the source states none, the entry declares the widest accuracy range the attribute allows, over the full value range, which makes no claim about precision. Measured is true only where the source says so. | Application Cluster, 2.12.6.1 Accuracy Attribute; Application Cluster, 2.12.5.1.2 MeasurementAccuracyStruct Type |
| 2 | Electrical Energy Measurement `CumulativeEnergyImported.EndTimestamp` | design | The energy of the sensor of a charger counts up to the time of the observation, so EndTimestamp of CumulativeEnergyImported is that time and no start is stated. An observation time that is not on clock.utc makes CumulativeEnergyImported null. | Application Cluster, Electrical Energy Measurement Cluster: CumulativeEnergyImported Attribute; Application Cluster, 2.12.5.2 EnergyMeasurementStruct Type |
| 2 | Electrical Energy Measurement `FeatureMap` | design | A charger imports energy and publishes the energy as a running total, so features ImportedEnergy and CumulativeEnergy are set. | Application Cluster, 2.12.4 Features |
| 3 | Device Energy Management `FeatureMap` | design | The Energy EVSE device type requires feature PowerForecastReporting. Feature PowerAdjustment is set too, because the energy subject carries its state and its adjustment ranges. | Application Cluster, 9.2.4 Features; Device Library, Energy EVSE Device Type: Element Requirements on Component Device Types |
| 3 | Device Energy Management `PowerAdjustmentCapability` | design | PowerAdjustmentCapability has one entry for each adjustment range that the subject publishes with all four elements, in the order of the range index, and the published cause. Without such a range or without a cause it is null, which states that no power adjustment is possible. | Application Cluster, 9.2.8.6 PowerAdjustmentCapability Attribute; Application Cluster, 9.2.7.11 PowerAdjustCapabilityStruct Type; Application Cluster, 9.2.7.12 PowerAdjustCapability; Application Cluster, 9.2.7.10 PowerAdjustStruct Type |
| 3 | Device Energy Management `Forecast` | design | No forecast is mapped, so Forecast is null. | Application Cluster, Device Energy Management Cluster: Forecast Attribute |

`ClusterRevision` is a clause constant of each cluster: Energy EVSE 4, Energy
EVSE Mode 2, Power Source 3, Power Topology 1, Electrical Power Measurement 3,
Electrical Energy Measurement 2, Device Energy Management 4.

### Energy EVSE events

| Catalog event | Device type | Cluster / event id | Matter event | Fields | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- | --- |
| `evse.event.ev_connected` | Energy EVSE `0x050C` | `0x0099` / `0x00` | `EVConnected` | `SessionID` null | Application Cluster, Energy EVSE Cluster: EVConnected Event |
| `evse.event.ev_not_detected` | Energy EVSE `0x050C` | `0x0099` / `0x01` | `EVNotDetected` | `SessionID` null; `State` from `evse.status.state`; `SessionDuration` from `evse.session.duration`, × 1; `SessionEnergyCharged` from `evse.energy.session`, × 5 / 18 | Application Cluster, Energy EVSE Cluster: EVNotDetected Event |
| `evse.event.energy_transfer_started` | Energy EVSE `0x050C` | `0x0099` / `0x02` | `EnergyTransferStarted` | `SessionID` null; `State` from `evse.status.state`; `MaximumCurrent` from `evse.limit.allocated_current`, × 1000 | Application Cluster, Energy EVSE Cluster: EnergyTransferStarted Event |
| `evse.event.energy_transfer_stopped` | Energy EVSE `0x050C` | `0x0099` / `0x03` | `EnergyTransferStopped` | `SessionID` null; `State` from `evse.status.state`; `Reason` Other (2); `EnergyTransferred` from `evse.energy.session`, × 5 / 18 | Application Cluster, Energy EVSE Cluster: EnergyTransferStopped Event |
| `evse.event.fault` | Energy EVSE `0x050C` | `0x0099` / `0x04` | `Fault` | `SessionID` null; `State` from `evse.status.state`; `FaultStatePreviousState` and `FaultStateCurrentState` from `evse.status.fault_cause` | Application Cluster, Energy EVSE Cluster: Fault Event |

The charger values come from the same connector and session as the attributes of
[Energy EVSE](#energy-evse), at the revision that raises the event.
`FaultStatePreviousState` is the fault cause of the revision before it. `State`
and the two fault states use the codes of the attribute rows. Feature V2X is not
set, so `MaximumDischargeCurrent`, `EnergyDischarged` and
`SessionEnergyDischarged` are left out, and no event with `State` is emitted while
the state is `plugged_in_discharging`, which has no code without that feature. An
event is also not emitted while a mandatory field has no published source value or
a value does not fit.

No source states why a transfer stopped, so `Reason` is Other. A declared field of
an event row carries that sentence:

- No source states why a transfer stopped, so Reason is Other.

`SessionID` is null for the reason that the attribute is: the session identifier
is a text and `SessionID` is a number. The declaration of `Fault` names a nullable
`SessionID`; a nullable `SessionID` is not recorded for the other four events.

| Catalog event | Device type | Cluster / event id | Matter event | Fields | Why no endpoint emits it | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- | --- | --- |
| `evse.event.rfid` | Energy EVSE `0x050C` | `0x0099` / `0x05` | `RFID` | `UID` from `evse.session.rfid_token` | feature RFID is not set, and no octet encoding of the text token is stated | Application Cluster, Energy EVSE Cluster: RFID Event |

`evse.event.rfid` also has the eeBUS citation `SPINE:Identification.userRfidTag`
in the [eeBUS target](eebus-spine-1.3.0-v1.md).

### Electrical Sensor

This is the sensor of a grid connection: endpoint 0 is the whole connection, and
endpoint 1 is one of its phases.

| Element | Attribute, cluster / id | Conversion | Bounds | If not published | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- | --- |
| `infrastructure.power.pcc` | ActivePower `0x0090` / `0x0008` | × 1000 | -4611686018427387904 to 4611686018427387904 | null | Application Cluster, 2.13.6.9 ActivePower Attribute |
| `infrastructure.ac.frequency` | Frequency `0x0090` / `0x000E` | × 1000 | 0 to 1000000 | null | Application Cluster, Electrical Power Measurement Cluster: Frequency Attribute |
| `infrastructure.energy.import` | CumulativeEnergyImported.Energy `0x0091` / `0x0001` | × 5 / 18 | 0 to 4611686018427387904 | null | Application Cluster, Electrical Energy Measurement Cluster: CumulativeEnergyImported Attribute |
| `infrastructure.energy.export` | CumulativeEnergyExported.Energy `0x0091` / `0x0002` | × 5 / 18 | 0 to 4611686018427387904 | null | Application Cluster, Electrical Energy Measurement Cluster: CumulativeEnergyExported Attribute |
| `infrastructure.ac.active_power` | ActivePower `0x0090` / `0x0008` | × 1000 | -4611686018427387904 to 4611686018427387904 | null | Application Cluster, 2.13.6.9 ActivePower Attribute |
| `infrastructure.ac.voltage` | Voltage `0x0090` / `0x0004` | × 1000 | -4611686018427387904 to 4611686018427387904 | null | Application Cluster, 2.13.6.5 Voltage Attribute |
| `infrastructure.ac.current` | ActiveCurrent `0x0090` / `0x0005` | × 1000 | -4611686018427387904 to 4611686018427387904 | null | Application Cluster, 2.13.6.6 ActiveCurrent Attribute |

| Endpoint | Value | Basis | Sentence | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- |
| 0 | Descriptor `TagList` | design | Where a node has two or more endpoints of this device type under one parent, each carries one semantic tag of the Common Number namespace, numbered from 1 in the order of the resource identities; a single endpoint carries none. | Core, 9.5.6.5 TagList Attribute; Core, 9.2.9 Disambiguation; Standard Namespaces, 8 Common Number Semantic Tag Namespace |
| 0 | Power Topology `FeatureMap` | design | The sensor of a grid connection measures its own endpoint and the endpoints below it, so Power Topology has feature TreeTopology. | Core, 11.8.4 Features |
| 0 | Electrical Power Measurement `PowerMode` | design | The sensor of a grid connection measures alternating current, so PowerMode is AC. | Application Cluster, 2.13.6.1 PowerMode Attribute; Application Cluster, 2.13.5.1 PowerModeEnum Type |
| 0 | Electrical Power Measurement `NumberOfMeasurementTypes` | design | The sensor of a grid connection has one Accuracy entry each for ActivePower and Frequency, so NumberOfMeasurementTypes is the length of that list, 2. | Application Cluster, 2.13.6.2 NumberOfMeasurementTypes Attribute |
| 0 | Electrical Power Measurement `Accuracy` | design | The sensor of a grid connection takes each published value of the accuracy elements of the meter. Where the source states none, the entry declares the widest accuracy range the attribute allows, over the full value range, which makes no claim about precision. Measured is true only where the source says so. An accuracy of a measurement type without an entry here adds none. | Application Cluster, 2.13.6.3 Accuracy Attribute; Application Cluster, 2.13.5.2.2 MeasurementAccuracyStruct Type |
| 0 | Electrical Power Measurement `FeatureMap` | design | The sensor of a grid connection measures alternating current, so only feature AlternatingCurrent is set. | Application Cluster, 2.13.4 Features |
| 0 | Electrical Power Measurement `ActivePower sign` | design | Power from the grid enters the premises, so ActivePower of the sensor of a grid connection is positive for import and negative for export. | Application Cluster, 2.13.6.9 ActivePower Attribute |
| 0 | Electrical Energy Measurement `Accuracy` | design | The sensor of a grid connection takes the published ratio and measured flag of measurement type electrical_energy of the meter. Where the source states none, the entry declares the widest accuracy range the attribute allows, over the full value range, which makes no claim about precision. Measured is true only where the source says so. | Application Cluster, 2.12.6.1 Accuracy Attribute; Application Cluster, 2.12.5.1.2 MeasurementAccuracyStruct Type |
| 0 | Electrical Energy Measurement `CumulativeEnergyImported.EndTimestamp` | design | The energy of the sensor of a grid connection counts up to the time of the observation, so EndTimestamp of CumulativeEnergyImported is that time and no start is stated. An observation time that is not on clock.utc makes CumulativeEnergyImported null. | Application Cluster, Electrical Energy Measurement Cluster: CumulativeEnergyImported Attribute; Application Cluster, 2.12.5.2 EnergyMeasurementStruct Type |
| 0 | Electrical Energy Measurement `CumulativeEnergyExported.EndTimestamp` | design | The energy of the sensor of a grid connection counts up to the time of the observation, so EndTimestamp of CumulativeEnergyExported is that time and no start is stated. An observation time that is not on clock.utc makes CumulativeEnergyExported null. | Application Cluster, Electrical Energy Measurement Cluster: CumulativeEnergyExported Attribute; Application Cluster, 2.12.5.2 EnergyMeasurementStruct Type |
| 0 | Electrical Energy Measurement `FeatureMap` | design | A grid connection imports and exports energy and publishes the energy as a running total, so features ImportedEnergy, ExportedEnergy and CumulativeEnergy are set. | Application Cluster, 2.12.4 Features |
| 1 | Power Topology `FeatureMap` | design | The sensor of one phase of a grid connection measures its own endpoint and the endpoints below it, so Power Topology has feature TreeTopology. | Core, 11.8.4 Features |
| 1 | Electrical Power Measurement `PowerMode` | design | The sensor of one phase of a grid connection measures alternating current, so PowerMode is AC. | Application Cluster, 2.13.6.1 PowerMode Attribute; Application Cluster, 2.13.5.1 PowerModeEnum Type |
| 1 | Electrical Power Measurement `NumberOfMeasurementTypes` | design | The sensor of one phase of a grid connection has one Accuracy entry each for ActivePower, Voltage and ActiveCurrent, so NumberOfMeasurementTypes is the length of that list, 3. | Application Cluster, 2.13.6.2 NumberOfMeasurementTypes Attribute |
| 1 | Electrical Power Measurement `Accuracy` | design | The sensor of one phase of a grid connection takes each published value of the accuracy elements of the meter of that connection, because the meter states one accuracy for each measurement type and not one for each phase. Where the source states none, the entry declares the widest accuracy range the attribute allows, over the full value range, which makes no claim about precision. Measured is true only where the source says so. An accuracy of a measurement type without an entry here adds none. | Application Cluster, 2.13.6.3 Accuracy Attribute; Application Cluster, 2.13.5.2.2 MeasurementAccuracyStruct Type |
| 1 | Electrical Power Measurement `FeatureMap` | design | The sensor of one phase of a grid connection measures alternating current, so only feature AlternatingCurrent is set. | Application Cluster, 2.13.4 Features |
| 1 | Electrical Power Measurement `ActivePower sign` | design | Power from the grid enters the premises, so ActivePower of the sensor of one phase is positive for import and negative for export. | Application Cluster, 2.13.6.9 ActivePower Attribute |
| 1 | Descriptor `TagList` | design | Where a node has two or more endpoints of this device type under one parent, each carries one semantic tag of the Common Number namespace, numbered from 1 in the order of the resource identities; a single endpoint carries none. | Core, 9.5.6.5 TagList Attribute; Core, 9.2.9 Disambiguation; Standard Namespaces, 8 Common Number Semantic Tag Namespace |

`ClusterRevision` is a clause constant of each cluster: Power Topology 1,
Electrical Power Measurement 3, Electrical Energy Measurement 2.

### Charger operations

| Operation | Argument | Cluster | Routes | Matter 1.6.1 clause |
| --- | --- | --- | --- | --- |
| `evse.operation.set_supply` | `evse.status.supply` | Energy EVSE `0x0099` | command `Disable`, command `EnableCharging`, command `EnableDischarging` | Application Cluster, Energy EVSE Cluster: SupplyState Attribute; Energy EVSE Cluster: Disable Command; EnableCharging Command; EnableDischarging Command |
| `evse.operation.set_user_maximum_charge_current` | `evse.limit.user_maximum_charge_current` | Energy EVSE `0x0099` | write of `UserMaximumChargeCurrent` | Application Cluster, Energy EVSE Cluster: UserMaximumChargeCurrent Attribute |
| `evse.operation.set_vehicle_efficiency` | `evse.vehicle.approximate_efficiency` | Energy EVSE `0x0099` | write of `ApproximateEVEfficiency` | Application Cluster, Energy EVSE Cluster: ApproximateEVEfficiency Attribute |

- `EnableCharging` requests `charging_enabled`. `ChargingEnabledUntil` fills
  `evse.limit.charging_enabled_until`, and null sends no such parameter.
  `MinimumChargeCurrent` fills `evse.limit.minimum_charge_current` and
  `MaximumChargeCurrent` fills `evse.limit.allocated_current`.
- `Disable` requests `disabled`. It is the way to stop charging; a current of 0
  A is not.
- `EnableDischarging` requests `discharging_enabled` and needs feature V2X. The
  feature is not set, so the command is refused.
- A write of `UserMaximumChargeCurrent` requests the charging current limit of
  the user, in amperes, exactly.
- A write of `ApproximateEVEfficiency` requests the efficiency in metre per
  joule: the written value divided by 3600000, rounded half to even to 12 decimal
  places. A written null requests nothing and is refused.

### Gaps and requirements that are not met

- Battery Storage: `BatCapacity` is a rating in mAh and not nullable. Its source is
  `equipment.power.battery_capacity`. `storage.capacity.full_charge` does not say
  that it is a rating and does not stand in, so a pack that publishes no rated
  capacity has the attribute left out. The Battery Storage device type asks for
  it (Device Library, Battery Storage Device Type: Element Requirements on
  Component Device Types), so that battery endpoint does not conform yet.
- The scale of `Frequency`, millihertz, is read from its range, 0 to 1000000. No
  clause that names the scale is recorded.
- Clause numbers of the Energy EVSE and Energy EVSE Mode clusters, of the Solar
  Power, Battery Storage and Energy EVSE device types, and of the attributes
  named without a number are not recorded.
- Semantic tags: the tag values that name a solar or battery source, and an
  alternating or direct current sensor, are not established. The parts carry
  Common Number tags instead.
- Solar Power: the condition under which a Device Energy Management part is
  required is not established, so the composition has none.
- Energy EVSE: `SessionID` is a number and the catalog has a text, so it is
  null. The labels of `evse.mode_supported` have no published format, so the
  modes are declared.
- Energy EVSE: feature ChargingPreferences also asks for the commands
  `SetTargets`, `GetTargets` and `ClearTargets`, which are not mapped here.
- Energy EVSE: a null `SessionID` may not be representable in `EVConnected`,
  `EVNotDetected`, `EnergyTransferStarted` and `EnergyTransferStopped`, for which
  a nullable field is not recorded.
- Energy EVSE: the device type requires a Device Energy Management part (Device
  Library, Energy EVSE Device Type: Device Type Requirements). A charger that
  does not publish every mandatory `energy.esa.*` value of the cluster has none,
  so it does not conform yet.
- Battery Storage: the Device Energy Management part is optional, so a pack that
  does not publish every mandatory `energy.esa.*` value of the cluster has none.

## Units of eight quantities

The Matter text states a unit for each of these quantities. The element has the
SI unit, and the factor turns a value of the element into the Matter value. The
`unit_conversions` list of this target records each factor with one example in
both directions.

| Element | Matter value and section | Matter unit | Unit of the element | Factor, element to Matter | Example: Matter value = element value |
| --- | --- | --- | --- | --- | --- |
| `storage.state.time_remaining` | Power Source `BatTimeRemaining`; Core, 11.7.7.14 | second | `unit.second` | 1 | 5400 = 5400 |
| `storage.state.time_to_full` | Power Source `BatTimeToFullCharge`; Core, 11.7.7.28 | second | `unit.second` | 1 | 3600 = 3600 |
| `evse.vehicle.approximate_efficiency` | Energy EVSE `ApproximateEVEfficiency`; Application Cluster, 9.3.8.16 | km/kWh × 1000 | `unit.metre_per_joule` | 3600000 | 6000 = 0.001666666667 |
| `infrastructure.ac.harmonic_current` | Electrical Power Measurement `HarmonicCurrents`, field `Measurement`; Application Cluster, 2.13.5.4.2 | milliampere | `unit.ampere` | 1000 | 1500 = 1.5 |
| `infrastructure.ac.harmonic_phase` | Electrical Power Measurement `HarmonicPhases`, field `Measurement`; Application Cluster, 2.13.5.4.2 | millidegree, positive when the phase leads | `unit.radian`, positive when the phase leads | 180000 / π | -30000 = -0.523598775598 |
| `energy.grid.carbon_intensity` | Electrical Grid Conditions field `GridCarbonIntensity`; Application Cluster, 9.13.5.2.3 | g CO2e/kWh | `unit.kilogram_per_joule` | 3600000000 | 360 = 0.0000001 |
| `energy.grid.local_carbon_intensity` | Electrical Grid Conditions field `LocalCarbonIntensity`; Application Cluster, 9.13.5.2.5 | g CO2e/kWh | `unit.kilogram_per_joule` | 3600000000 | 90 = 0.000000025 |
| `energy.tariff.component_threshold` | Commodity Tariff `TariffComponents`, field `Threshold`; Application Cluster, 9.12.5.16.7 | the unit of `TariffUnit` | the unit of its tariff | 1 | 250 = 250 |

- A value from Matter is divided by the factor. Where the quotient does not
  terminate, it is rounded half to even to 12 decimal places for the efficiency
  and the harmonic phase and to 15 for the two carbon intensities. Converting
  back and rounding to a whole Matter value gives the value that was read
  ([unit rule](../../README.md#unit-rule)). A value toward Matter is rounded half
  to even to a whole value.
- The unit of `energy.tariff.component_threshold` is the one that
  `energy.tariff.unit_basis` states for the same tariff: kilowatt-hour for
  `energy` and kilovolt-ampere-hour for `apparent_energy`. A null `Threshold`
  means any level and publishes no value.
- Only `ApproximateEVEfficiency` is written.
- The rows of the two battery times and of the efficiency are `transformed`. The
  rows of the two harmonic elements, the two carbon intensities and the tariff
  threshold stay `unknown`: this target composes no endpoint that carries them.
  The composed sensors set neither of the harmonic features, and no endpoint
  has the Electrical Grid Conditions or the Commodity Tariff cluster. Their
  factors are stated here for whoever reads or writes the Matter value.

## Explicit losses and compatibility

The `evse.ac.current` row retains the historical unit-loss declaration: only exact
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
permission on the `evse.ac.current` row, a dropped or wrong relation citation, a
promoted relation or service, an event row whose trigger, condition, symbols or
payload differ from the catalog, another event or event field, or erased loss
must independently fail. A mandatory
attribute of the eight device types without a source, an attribute with two
sources, a protocol declaration without its specification, version and clause, a
pump limit without the feature that asks for it, a Descriptor or global list
without a source, a lost write route and an
operation row whose argument is not the catalog argument fail too.
`evse.ac.current` remains one of the transformed rows. Row identity, source binding and cited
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
