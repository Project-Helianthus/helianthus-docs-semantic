---
status: "accepted source-specific read-only mappings for normalized and direction-qualified eeBUS electrical observations"
---

# Remote eeBUS electrical mapping gate

The [machine-readable normalized rows](eebus-inbound-v1.json) record the
SemReg facts produced from normalized remote eeBUS observations. They follow the
released [eeBUS inbound electrical field table](https://github.com/Project-Helianthus/helianthus-eebusreg/blob/eddcff9c6a2406bfb6ae4773d0dcbfb002195378/driver/inbound/electrical_rows.go)
and its [subject selection and conversions](https://github.com/Project-Helianthus/helianthus-eebusreg/blob/eddcff9c6a2406bfb6ae4773d0dcbfb002195378/driver/inbound/electrical_read.go).
The field names identify normalized native readings, such as `powerPerPhase`.
They are distinct from raw SPINE paths. The qualified system energy section uses
those same field names and requires the native observation and direction
witness before conversion. Device qualification, pairing, writes, and
output use cases have separate contracts. No pack or contract revision changes.

## Resources and subjects

| Native entity | Canonical resource and anchor | Placement of observations |
| --- | --- | --- |
| `GridConnectionPointOfPremises` | `resource.grid_connection`, function | PCC power and frequency stay on the grid connection. Import and export energy use its derived meter. Phase current, voltage and active power use phase resources. |
| `HeatPumpAppliance` | `resource.meter`, equipment | The electrical monitored-unit readings use the meter or its phases. Total power and frequency remain native member readings in this path. |
| `Inverter` | `resource.inverter`, equipment | Frequency uses the inverter. Phase power, voltage and current use inverter phases. Power and energy totals remain native member readings in this path. |
| `EVSE` | `resource.evse`, component | Total active power, frequency and operating-state mappings use the EVSE. Phase facts use the unique connector's phase. Charged energy uses the unique current session. |
| `EV` | `resource.vehicle`, equipment | State of charge, range, capacity and the other vehicle facts use the vehicle. Phase and session facts require their unique connector or session. |
| `PVSystem` | `resource.pv_system`, function | Peak power and the declared AC power and yield totals use the PV system. |
| `BatterySystem` | `resource.storage_system`, function | AC power, charged energy, discharged energy and state of charge use the storage system. |

A remote with an EVSE yields a charging-station resource and one derived
connector slot per reported EVSE entity. The driver creates a charging-session
episode from a connection observation on the unique connector. Its slot uses
the connector and the observation timestamp, with an unspecified episode
operand when the timestamp is absent. If either the
connector or the current session is ambiguous, facts requiring it are withheld.
The manufacturer fields `evse.evsecc.*` and `evse.evcc.*` also use the unique
connector. Unlisted manufacturer fields remain native member evidence.
An unfamiliar electrical entity with supported monitored-unit fields uses the
meter mapping. Missing entity addresses leave identity incomplete. See the
[resource selection rules](https://github.com/Project-Helianthus/helianthus-eebusreg/blob/eddcff9c6a2406bfb6ae4773d0dcbfb002195378/driver/inbound/electrical.go).

## Conversions and evidence

Native watts, amperes, volts, hertz and metres retain their numerical value and
take the matching canonical unit. Watt-hours are multiplied by 3600 and
percentages divided by 100. The percentage rows accept the native `%` and
`pct` spellings. Readings with incompatible units or invalid values are
withheld. Symbols use the row's closed table. The driver withholds unmapped
tokens and records a projection-loss gap. The source retains reading origin and uses its
native evidence rank. The record distinguishes direct facts from native
members that have no catalog publication in this mapping.

## Direction of signed observations

Each signed fact has one positive direction
([graph EN-4](../graph.md#12-power-and-energy-the-subject-rule)). The member
`consume_positive` of a signed row states what a source value whose positive
direction is consumption becomes: `unchanged` or `negated`. The driver applies
it when the native source states the direction: the use case fixes it, or the
matched Electrical Connection description has `positiveEnergyDirection`,
which reads as `consume` when the description omits it. A `produce`
description takes the opposite rule. Without that statement, the driver
publishes the value as the source gives it with
`quality.reason.direction_unstated`; a sign is never inferred from the value.
The inverter phase power and the two PV system totals are the rows that are
negated, because generated power is positive for the photovoltaic side.

The released field table pinned above keeps the native sign and adds no
direction reason. The conversion and the reason code are pending in
helianthus-eebusreg, and this gate claims neither for that release.

The PV system AC totals and storage system AC power provide no
`resource.battery_pack` current, power or orientation. An inverter reading
cannot stand in for a PV-system aggregate. A pack reading cannot stand in for
a storage-system aggregate. These are resource constraints enforced against
the catalog by `scripts/validate_eebus_inbound_mapping.py`.

## Qualified system energy from aggregate use cases

The `qualified_aggregate_energy` rows define the mapping for a native
aggregate observation whose exact AC connection has an effective
`positiveEnergyDirection=consume`. The [native eeBUS contract][aggregate-direction]
describes the observation, connection joins and SPINE default. The energy
mapping needs the current VAPD or VABD actor and scenario and the matching
native direction witness. Missing or conflicting evidence leaves the signed
value in the native view.

| Native observation | Canonical fact | Conversion and subject |
| --- | --- | --- |
| VAPD 3, total yield | `pv.energy.generated` | Negate nonpositive Wh and multiply by 3600 on `resource.pv_system`. |
| VABD 2, charged energy | `storage.system.energy_charged` | Multiply nonnegative Wh by 3600 on `resource.storage_system`. |
| VABD 3, discharged energy | `storage.system.energy_discharged` | Negate nonpositive Wh and multiply by 3600 on `resource.storage_system`. |

Use exact decimal scaling and retain the original value and unit in native
evidence. A −2 Wh yield becomes 7200 J and a −3 Wh discharge becomes 10800 J.
Zero stays zero. The opposite sign for a directional counter does not qualify.
The normalized rows continue to describe the existing normalized input
contract, including the `yieldTotal` mapping to `pv.vapd.ac_yield_total`.
For managed native VAPD `yieldTotal` and VABD `energyCharged` and
`energyDischarged`, use the qualified rows exclusively. A managed native
observation with missing direction, conflicting evidence or the wrong sign
stays native without falling back to the normalized row. A qualified
observation produces its single canonical fact, with the original input
retained as native evidence.

The native AC direction is scoped to the observed system connection.
The normalized `pv.vapd.ac_power_total`, `pv.vapd.ac_yield_total` and
`storage.system.ac_power` rows convert under the same witness and otherwise
carry `quality.reason.direction_unstated`. A sign reference names a direction
and asserts no catalog relation instance. Peak power and state of charge
continue to use their existing independent subject and conversion rules.

## Relations and identity

The driver publishes connector-to-phase, connector-to-live-session and
inverter-to-phase links with the gate-rule basis. A derived meter, phase or
connector slot alone does not establish a configured grid-to-meter,
circuit-to-phase, station-to-EVSE or EVSE-to-connector relation. Those are
explicit configuration-only gaps. A real meter, connected vehicle, or
configured relation needs its own evidence.

The driver keys resources on the installation, driver kind, selected instance,
resource kind and native slot. The native device and entity address locate a
slot within a source. The transport peer identifier scopes source evidence.
Neither a display label nor the peer identifier makes a cross-protocol
asset match. The ranked device identity root can carry a manufacturer and
serial claim when both are present. A token can produce a match claim only if
it fits a declared identification scheme. In the released source these are
EUI-48 and EUI-64 with uppercase hexadecimal form and no separators. Claims
retain their native evidence and leave matching to the host. See the
[identity claim handoff](https://github.com/Project-Helianthus/helianthus-eebusreg/blob/eddcff9c6a2406bfb6ae4773d0dcbfb002195378/driver/inbound/graph.go)
and [token scheme rules](https://github.com/Project-Helianthus/helianthus-eebusreg/blob/eddcff9c6a2406bfb6ae4773d0dcbfb002195378/driver/inbound/identity.go).

[aggregate-direction]: https://github.com/Project-Helianthus/helianthus-docs-eebus/blob/95b1203f32a2b16094519b117187908b1b347b37/api/_candidate/eebus-remote-sources-v1.md#direction-of-aggregate-pv-and-battery-observations
