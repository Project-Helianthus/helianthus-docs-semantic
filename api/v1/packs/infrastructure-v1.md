# Electrical infrastructure capability pack v1

`helianthus.pack.infrastructure/v1` has exact PackRef `{id:
"helianthus.pack.infrastructure", version: "1.0.0"}`. It is the accepted
software-0.7 typed input over `helianthus.semantic.kernel/v1`; its
machine-significant catalog is
[infrastructure-acceptance-vectors.json](infrastructure-acceptance-vectors.json).
Every indexed item is an exact `DefinitionRef` owned by this PackRef.

The accepted catalog IDs are:

```text
infrastructure.ac.voltage                 infrastructure.ac.voltage_line_line
infrastructure.ac.current                 infrastructure.ac.active_power
infrastructure.ac.reactive_power          infrastructure.ac.apparent_power
infrastructure.ac.frequency               infrastructure.ac.power_factor
infrastructure.power.import_active        infrastructure.power.export_active
infrastructure.power.import_reactive      infrastructure.power.export_reactive
infrastructure.power.apparent             infrastructure.power.pcc
infrastructure.energy.import              infrastructure.energy.export
infrastructure.energy.self_consumption    infrastructure.limit.fallback_power
infrastructure.accuracy.measured          infrastructure.accuracy.ratio_maximum
infrastructure.accuracy.measured_minimum_active_current
infrastructure.accuracy.measured_maximum_active_current
infrastructure.accuracy.range_minimum_active_current
infrastructure.accuracy.range_maximum_active_current
infrastructure.accuracy.measured_minimum_active_power
infrastructure.accuracy.measured_maximum_active_power
infrastructure.accuracy.range_minimum_active_power
infrastructure.accuracy.range_maximum_active_power
infrastructure.status.connection          infrastructure.status.readiness
infrastructure.status.breaker             infrastructure.status.fault
infrastructure.dimension.site
infrastructure.dimension.grid_connection  infrastructure.dimension.feeder
infrastructure.dimension.circuit          infrastructure.dimension.phase
infrastructure.dimension.meter            infrastructure.dimension.line_pair
infrastructure.dimension.measurement_type
infrastructure.service.site               infrastructure.service.line_pair
infrastructure.service.grid_connection    infrastructure.service.feeder
infrastructure.service.circuit            infrastructure.service.phase
infrastructure.service.meter
infrastructure.relation.site_grid_connection
infrastructure.relation.grid_connection_feeder
infrastructure.relation.feeder_circuit
infrastructure.relation.circuit_phase
infrastructure.relation.grid_connection_meter
infrastructure.relation.site_load
infrastructure.relation.load_meter
infrastructure.capability.read.site
infrastructure.capability.read.grid_connection
infrastructure.capability.read.feeder
infrastructure.capability.read.circuit
infrastructure.capability.read.phase
infrastructure.capability.read.meter
infrastructure.portal.read.site           infrastructure.portal.read.grid_connection
infrastructure.portal.read.feeder         infrastructure.portal.read.circuit
infrastructure.portal.read.phase          infrastructure.portal.read.meter
infrastructure.portal.read.line_pair
```

## Electrical topology and fields

Infrastructure means electrical site, grid-connection, feeder, circuit, phase,
line-pair, and meter semantics. It does not mean host, network, deployment, or
building automation infrastructure. The catalog records site-to-grid-connection,
grid-connection-to-feeder, feeder-to-circuit, circuit-to-phase,
grid-connection-to-meter, site-to-load, and meter-to-load membership as
explicit one-to-many relations. It never
invents a site member, phase, meter, circuit, topology, or aggregation. It
declares no relation that places a line pair in that topology.

The typed fields cover per-phase voltage, current, active/reactive/apparent
power; line-to-line voltage on the line-pair dimension; grid frequency and
power factor; direction-separated import/export active/reactive power plus
non-directional apparent power; import/export energy counters; and connection,
readiness, breaker, and fault state. Line-to-line voltage is
`infrastructure.ac.voltage_line_line` on `infrastructure.dimension.line_pair`.
It is not the phase voltage `infrastructure.ac.voltage`, and it is not stored
on `infrastructure.dimension.phase`. The line-pair service has a read
descriptor and no read capability. Self-consumption is
`infrastructure.energy.self_consumption`. It is not the import counter.
`infrastructure.accuracy.measured` is a boolean and
`infrastructure.accuracy.ratio_maximum` is `unit.ratio` on
`infrastructure.dimension.meter`. Both are qualified by
`infrastructure.dimension.measurement_type`. The ratio bounds are empty.

Eight further facts carry the values an electrical measurement states for its
measured range and for one accuracy range, one set for each measurement type
the pilot serves. For `active_current` the facts are
`infrastructure.accuracy.measured_minimum_active_current`,
`infrastructure.accuracy.measured_maximum_active_current`,
`infrastructure.accuracy.range_minimum_active_current` and
`infrastructure.accuracy.range_maximum_active_current`, each `unit.ampere`. For
`active_power` the facts are
`infrastructure.accuracy.measured_minimum_active_power`,
`infrastructure.accuracy.measured_maximum_active_power`,
`infrastructure.accuracy.range_minimum_active_power` and
`infrastructure.accuracy.range_maximum_active_power`, each `unit.watt`. Each is
on `infrastructure.dimension.meter` and qualified by
`infrastructure.dimension.measurement_type`. The bounds of all eight are empty.
The Matter field constraint of `-2^62` to `2^62` limits the integer
representation in the Matter unit and is not a bound of the measured quantity.
No fact has a default and none holds a declared value. A value that a device
does not publish stays absent, and a value stated in a certification is a
separate reference and is never held in these facts.

This pack does not publish an Accuracy struct.
Point-of-coupling power is `infrastructure.power.pcc`.
It is not the import/export pair. The fallback grid limit is
`infrastructure.limit.fallback_power`. It is not the PV export limit.
Quantities use canonical volt,
ampere, watt, volt-ampere-reactive, volt-ampere, hertz, ratio, and joule units
under the [unit rule](../../README.md#unit-rule): the import and export energy
counters are in joule, and their bounds are the exact conversions of their
earlier customary bounds. A customary unit appears only at display, in a
consumer. Published Decimal bounds are pack validation bounds, never a site
capacity or a device nameplate claim.

Unknown, unavailable, unsupported, stale, withdrawn, and conflicting values use
kernel quality, availability, and conflict records. They are not symbols. Native
values which mix import/export, phases, topology, aggregation, state, or units
remain native evidence until a separately qualified mapping accounts for loss.

## Grid-connection measurement scope and passive orientation

This section owns the v1 semantic prerequisite for a passive grid-boundary
read. It uses the subject, direction and meter-role rules in
[graph v1](../graph.md#12-power-and-energy-the-subject-rule).

### Identifying the measurement point

For each supplied quantity, the mapping MUST resolve a single
`resource.grid_connection` to the actual measured boundary. The evidence
MUST identify the native measurement channel and quantity in the exact source
profile and version, and bind the observation through its current source,
epoch, native binding and unfenced driver generation. The channel includes
the native measurement position within that binding. Lineage and channel
evidence distinguish multiple measurements on one connection and multiple
channels on one meter. For phase quantities the mapping MUST also resolve the
native phase selector to one `resource.phase` at that same boundary. A phase
label, an array index or a graph relation to a circuit elsewhere on the site
does not establish this attribution on its own. Use existing resource
identity, relation instances, source lineage and evidence references for
these joins.

A current, qualified `infrastructure.relation.grid_connection_meter`
instance can supply the boundary association when the native channel's
evidence places its quantity at the configured measuring point. Use the exact
relation definition and its grid connection and reporting meter endpoints.
The relation is one-to-many. The mapping MUST resolve which meter and channel
supply the requested point independently of how many meters are configured.
A direct native boundary measurement can
supply the association through its own qualified scope evidence. Where the
exact association is missing or multiple candidates remain for a requested
point, withhold that read. A downstream `relation.electrical_supply` edge to
one appliance describes that edge's flow and supplies no whole-boundary
association or orientation.

| Quantity at the evidenced point | Existing semantic operand |
| --- | --- |
| Active power across the whole boundary | `infrastructure.power.pcc` on the grid connection, in the element's direction. A site or plant total qualifies only when its source contract identifies that exact boundary. |
| Active power for one boundary phase | `infrastructure.ac.active_power` on the resolved phase, in the element's direction. |
| Signed current for one boundary phase | The exact signed phase-current observation in native evidence. `infrastructure.ac.current` is a non-negative phase magnitude. |
| Voltage for one boundary phase | `infrastructure.ac.voltage` on the resolved phase, independent of flow direction. |

### Qualifying the passive read

The positive direction is flow from the external grid into the premises
across the same boundary. Import (consumption) is positive and export
(production) is negative. It is the direction of the catalog elements, so the
stored fact and the passive read have the same sign. The native registry MUST
provide current, unambiguous evidence of what a positive reading means for the
exact native quantity, channel, boundary and phase, where applicable. A
documented native convention may apply to multiple channels only within its
explicit scope. The observation, scope, association and orientation MUST agree
in a current coherent view. A superseded configuration or mapping revision
cannot qualify a read.
The driver keeps the value of a positive-import source and negates the value
of a positive-export source exactly. It first applies the exact source-backed
conversion to the canonical unit and retains the original value, unit and
lineage. A qualified measured zero produces zero under either orientation.
Zero, like any signed value, requires the full evidence. Where the evidence for
the orientation is missing, the driver publishes the value as the source gives
it with `quality.reason.direction_unstated`, and the passive read withholds it.

| Evidence at read time | Passive read |
| --- | --- |
| Boundary, channel or required phase missing, ambiguous or stale | Withhold each affected quantity, including voltage when its placement is unresolved. |
| Scoped signed sample present and orientation missing, ambiguous, unknown or stale | Withhold the affected directed power or signed phase current from the passive read. A published power fact stays with `quality.reason.direction_unstated`. Independently qualified voltage can remain available. |
| Sample unavailable, stale or invalid under its native validity rule | Withhold that quantity, even when scope and sign are established. |
| Multiple measurements share a connection | Read each independently at its evidenced scope. Site power does not establish a phase sign. A power reading does not provide signed current. |

The passive read selects facts and does not convert them a second time.
Direction-separated import/export power and energy counters keep their own
meaning and continuity rules. They are neither normalized again nor
substituted for a signed sample.
The read does not choose or sum meters, combine totals with phases, infer
polarity from a number, or fill a gap with zero. Withholding preserves native
evidence and permitted last-known-good state with its recorded quality. Other
supplied valid quantities may still be read. Stale or conflicting evidence
cannot refresh a current result.

### Native mapping obligations

The native registry owns the exact profile, version, resource and channel
selectors, measured scope, phase mapping, sign convention, and sample validity
rules. This section is the semantic owner path for the passive eeBUS consumer.
[helianthus-eebusreg#214](https://github.com/Project-Helianthus/helianthus-eebusreg/issues/214)

MGCP V1.0.0 §2.6.1
(MGCP-001 and MGCP-002) defines the signed active-power and phase-current wire
convention and leaves voltage independent of direction. §2.6.2 governs native
validity. Native binding, validity and wire behavior remain with the eeBUS
owners.

- The Huawei S-Dongle plant grid-power comparison verifies positive-import
  polarity and directional outputs for its documented gateway path. It provides
  a power operand when boundary placement qualifies for that path. Current
  sign and other channels require separate evidence.
  [Registry comparison #593](https://github.com/Project-Helianthus/helianthus-modbusreg/issues/593)
- The Huawei EMMA site comparison derives direction from a qualified
  paired-counter interval and retains native signed power. Simultaneous
  advances or unchanged counters give no direction. The older logger and
  built-in-meter paths retain unknown polarity. The interval result does not
  establish a general positive convention or a current convention.
  [Registry comparison #498](https://github.com/Project-Helianthus/helianthus-modbusreg/issues/498)

The release comparisons are source-specific evidence. Qualification of
additional native channels is open until their owners provide the joins
above. A mismatch in source, scope, phase, or sign evidence disqualifies that
projection. The passive read adds no field, relation definition or runtime API.

## Capability and operation boundary

The catalog supplies read capabilities for the site, grid connection, feeder,
circuit, phase, and meter services. They require a qualified current binding.
It deliberately indexes no operations, effect rules, or Portal operation
descriptor: no qualified native route proves an infrastructure control action.

Consequently this pack does not publish generic import/export limit control,
enable/disable, breaker actuation, reset, or a live recipe. A future operation
requires a new reviewed pack version with an exact argument and effect rule,
current source/generation/revision admission, qualified active capability, exact
route, action-time authority, dispatch/acknowledgement/readback evidence,
terminal outcomes, and no blind retry after an indeterminate handoff. A Portal
may consume only currently promoted read facts; it cannot create topology,
semantic truth, authority, or a route.

## Lifecycle, counters, and loss

Source epoch, driver generation, semantic revision, qualification, activation,
generation fencing, partial updates, stale/unknown evidence, and permitted
last-known-good retention remain independent. Publication requires a current
source/generation/revision and qualified active capability. Partial publication
changes supplied valid fields only; withdrawal is explicit and generation-fenced.
Stale or unknown evidence cannot promote, authorize, or operate. A
verification level recorded beside an element blocks nothing. No element is
marked sensitive or hidden.

Import/export counter decrease does not prove reset or wrap. Native evidence is
required; the result is counter-continuity evidence or explicit loss. Projection
loss records native enums/bitfields, precision/range, phase/grid/feeder/circuit/
meter topology, direction/reference, aggregation, counter continuity,
unavailable fields, conflicts, vendor extensions, and unsupported operations.

## Native evidence boundary

Inputs are semantic documentation `e22451c8ca3d3f7275635216450f8fb2d216801e`,
semreg `cc9b324225e945598128eeabe977e7fa0af6dc93`, eBUS documentation
`5d66c66ef15e6bb2d473a341dae17dc9f9e25e05`, Modbus documentation/registry
`7ba9c333539c4381c06584cab0dc86c7e9280767` /
`7853d903970a4fdded35abaef01fe30f7e93be6a`, eeBUS ledger/M6.25 donor
`28199bfebed14935fef4cbcf3c4f425fb15213ea` /
`cedf238e34f879815ba773e9cd76b2b31c2822a3`, and Matter draft
`29b4768a513cf566011ab8cd60df1bc495204953`.

No donor proves a universal electrical-infrastructure mapping. eBUS remains
identity/provenance-only unknown evidence. Modbus evidence catalogs
profile-specific candidates, but this infrastructure row remains unknown until
an exact relevant profile is selected; neither gains projection, promotion,
control route, or live authority. The eeBUS mapping is
`qualified` with `declared_by_specification` from [the declared native revisions](https://github.com/Project-Helianthus/helianthus-docs-eebus/blob/28199bfebed14935fef4cbcf3c4f425fb15213ea/protocols/eebus-normative-source-ledger.md).
The [eeBUS inbound mapping gate](../mappings/eebus-inbound-v1.md) states the grid
and monitored-unit read mappings and their configuration-only relation gaps.
Matter remains a design input for rows without a selected runtime mapping.
A read declaration confers no operation authority.

## Compatibility and validation

The five-domain catalog has thermal/HVAC, PV/inverter, storage/BMS, EVSE, and
infrastructure accepted. This is typed 0.7 documentation only. It creates no
semreg runtime, native driver, gateway, Portal UI, Home Assistant entity,
deployment, hardware qualification, live action, 0.8 IR, or code generation.
The version rule of [api/README.md](../../README.md#version-rule) applies,
including its rule for in-place changes until the 0.7 release.

Run `python3 scripts/validate_infrastructure_pack_v1.py`,
`python3 scripts/test_validate_infrastructure_pack_v1.py`, and
`./scripts/check_docs.sh`.

## Load, events, and further fields

`resource.load` is a function on the physical and energy planes.
`infrastructure.dimension.load` and `infrastructure.service.load` use those planes.
`infrastructure.portal.read.load` reads every load-dimension field.
`infrastructure.capability.read.load` is not a member.
`infrastructure.dimension.harmonic_order` is `unit.one` and stores no minimum.
`infrastructure.ac.phase_power_factor` is a signed quantity in `unit.ratio` on `infrastructure.dimension.phase` with empty bounds.
`infrastructure.ac.harmonic_current` is `unit.ampere` and `infrastructure.ac.harmonic_phase` is `unit.radian`, each on `infrastructure.dimension.phase` for one `infrastructure.dimension.harmonic_order`.
A harmonic phase is positive when the phase leads.
The Matter Electrical Power Measurement lists state the current in milliamperes and the phase in millidegrees.
`infrastructure.limit.pv_curtailment_factor` is closed from 0 to 1.
Empty bounds stay empty.
A signed quantity of the grid connection or of a phase is positive for flow
from the public grid into the premises
([graph EN-4](../graph.md#12-power-and-energy-the-subject-rule)).
`infrastructure.power.pcc`, `infrastructure.ac.active_power`,
`infrastructure.ac.reactive_power` and `infrastructure.ac.power_factor` name
`infrastructure.relation.grid_connection_feeder`. The load quantities,
`infrastructure.ac.phase_power_factor`, `infrastructure.ac.reactive_current`
and `infrastructure.mpc.ac_power` name
`infrastructure.relation.feeder_circuit`, which has the same sense. Reactive
power and power factor follow the active power of the same subject, and what a
source states about quadrants stays as it is.
`pv.configuration.grid_code` is not an infrastructure element.
`infrastructure.event.supply_condition_changed` is derived from `infrastructure.status.supply_condition`.
`infrastructure.event.energy_measured` is emitted from `infrastructure.energy.import` with payload `infrastructure.energy.export`.

```text
infrastructure.load.active_power
infrastructure.load.phase_active_power
infrastructure.load.energy_consumed
infrastructure.load.energy_produced
infrastructure.energy.reactive_import
infrastructure.energy.reactive_export
infrastructure.energy.apparent_import
infrastructure.energy.apparent_export
infrastructure.energy.phase_import
infrastructure.energy.phase_export
infrastructure.ac.phase_power_factor
infrastructure.ac.reactive_current
infrastructure.ac.apparent_current
infrastructure.ac.neutral_current
infrastructure.ac.harmonic_current
infrastructure.ac.harmonic_phase
infrastructure.limit.pv_curtailment_factor
infrastructure.meter.kind
infrastructure.meter.point_of_delivery
infrastructure.meter.protocol_version
infrastructure.meter.power_threshold
infrastructure.meter.apparent_power_threshold
infrastructure.meter.power_threshold_source
infrastructure.status.supply_condition
infrastructure.mgcp.use_case_name
infrastructure.mpc.use_case_name
infrastructure.mgcp.actor
infrastructure.mpc.actor
infrastructure.mgcp.use_case_version
infrastructure.mpc.use_case_version
infrastructure.mpc.ac_power
infrastructure.mgcp.ac_current
infrastructure.mpc.ac_voltage
infrastructure.mpc.value_state
infrastructure.mgcp.value_source
infrastructure.mgcp.value_range_min
infrastructure.mpc.value_range_min
infrastructure.mpc.one
infrastructure.mgcp.per
infrastructure.mpc.per
infrastructure.mgcp.slots
infrastructure.mpc.slots
infrastructure.mgcp.committed_power_plan
infrastructure.dimension.harmonic_order
infrastructure.dimension.load
infrastructure.service.load
infrastructure.portal.read.load
infrastructure.event.supply_condition_changed
infrastructure.event.energy_measured
```
