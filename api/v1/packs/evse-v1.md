# EVSE capability pack v1

`helianthus.pack.evse/v1` has exact PackRef `{id: "helianthus.pack.evse",
version: "1.0.0"}`. It is the accepted software-0.7 typed input over
`helianthus.semantic.kernel/v1`; its machine-significant catalog is
[evse-acceptance-vectors.json](evse-acceptance-vectors.json). Every indexed item
is an exact `DefinitionRef` owned by this PackRef.

## Fields and topology

The catalog declares electrical phase measurements, session and lifetime energy
counters, advertised/configured/allocated/actual current limits, and connection,
charging, readiness, and fault facts.
`evse.limit.allocated_current_phase` is in ampere on the phase dimension, with
the same bounds as `evse.limit.allocated_current`. The two facts stay
distinct: the connector allocation remains on the connector dimension, and
`evse.operation.set_allocated_current` continues to name that field only.
Quantities use canonical volt,
ampere, watt, hertz, and joule units under the
[unit rule](../../README.md#unit-rule): the session and lifetime energy
counters are in joule, and their bounds are the exact conversions of their
earlier customary bounds. A customary unit appears only at display, in a
consumer. Published Decimal bounds are pack validation bounds, never a claim
about a device's nameplate capability.

Ten facts carry what an electrical measurement of the EVSE meter states about
its accuracy, each on `evse.dimension.meter` and qualified by
`evse.dimension.measurement_type`, a symbol dimension with the same seventeen
measurement types as the PV inverter and the infrastructure meter.
`evse.accuracy.measured` is a boolean and `evse.accuracy.ratio_maximum` is
`unit.ratio`. Eight more carry the measured minimum, the measured maximum, and
the minimum and maximum of one accuracy range, one set for `active_current`
(`unit.ampere`) and one for `active_power` (`unit.watt`):
`evse.accuracy.measured_minimum_active_current`,
`evse.accuracy.measured_maximum_active_current`,
`evse.accuracy.range_minimum_active_current`,
`evse.accuracy.range_maximum_active_current`,
`evse.accuracy.measured_minimum_active_power`,
`evse.accuracy.measured_maximum_active_power`,
`evse.accuracy.range_minimum_active_power` and
`evse.accuracy.range_maximum_active_power`. The bounds of all ten are empty,
none has a default and none holds a declared value. The Matter field constraint
of `-2^62` to `2^62` limits the integer representation in the Matter unit and
is not a bound of the measured quantity. A value that a device does not publish
stays absent, and a value stated in a certification is a separate reference
and is never held in these facts. `evse.evcem.measurement_type` is a different
fact and is not this qualifier. This pack does not publish an Accuracy struct.

Fact keys distinguish asset, EVSE, connector, phase, session, meter, and vehicle. The
declared asset-to-EVSE, EVSE-to-connector, connector-to-phase,
connector-to-session, and EVSE-to-meter cardinalities preserve records without
inventing a connector, phase, meter, membership, or simultaneous-session claim.
Native records richer than these relations remain native evidence.

Unknown, unavailable, unsupported, stale, withdrawn, and conflicting states use
kernel quality, availability, and conflict records. They are never substituted
into EVSE symbols. The `relative_or_unknown` Tesla state remains native-only and
does not yield an absolute allocation.

### Station lifetime energy

`evse.energy.station_lifetime_charged` and
`evse.energy.station_lifetime_discharged` are optional, non-negative quantities
in joules, keyed by `evse.dimension.asset` on the reporting station. The
direction describes energy transferred to or from the vehicle, respectively.
The read-only `evse.service.station` and `evse.portal.read.station` use the
same station asset key. Multiple EVSEs on the same station do not create multiple station
totals. The meter-scoped `evse.energy.lifetime` and
`evse.energy.lifetime_exported` remain independent readings. A station total
does not establish the meter, connector, metrology point, or session that
contributed to it.

Sigenergy Modbus V2.9 §5.3 lists cumulative charged and discharged
energy for the DC charger attached to the addressed hybrid inverter.
The distinct station statistics and the per-session readings establish
separate scopes. They do not prove a common reset rule or a Sigenergy
driver mapping. [Sigenergy Modbus Protocol V2.9, rows 153–154](https://github.com/ks00410/sigenergy-modbus-profile/blob/fba1ef6b57ebe02013ffe088bfe6cf559edc5991/references/Sigenergy%20Modbus%20Protocol%202026-05-13%20V2.9.pdf)

For the observed Gen 3 Wall Connector RS-485 firmware 26.34.0 and 26.42.0,
a qualified current lifetime result can supply a charged value from
`chargingEnergy.energyWh` and a discharged value from
`dischargingEnergy.energyWh`. Each qualifies only when its energy value
and type are present, `accumulationType` is 1 as observed for the lifetime
response, and its `periodS` wrapper is absent. Other types and responses
with a period wrapper stay native. The two values are independent. Convert the exact observed binary32 Wh value
by multiplying by 3,600. A value that the canonical decimal cannot
represent exactly remains native evidence. Omission does not produce a zero. An explicitly
reported zero remains a value. Reset and continuity behavior is unresolved.
[TEDAPI specification §6.4.2](https://github.com/Project-Helianthus/helianthus-docs-modbus/blob/aff1012ca768716cfe1370a9be6e42942d2d2503/protocols/tesla/tedapi-specification.md#642-63--64-wcapigetlifetimestatsrequest--wcapigetlifetimestatsresponse)

Keep each observation's source, original receipt, and evidence when a later
acquisition omits that direction or fails. Normal host freshness and retention
apply to the retained observation. A retired source withdraws its candidates
under the existing lifecycle rules. A new qualified result carries its own
receipt and source. A decrease is an observed total and supplies no usage delta,
reset, rollover, or continuity across source generations. These facts define no
automatic Matter or eeBUS mapping.

The accepted catalog IDs are:

```text
evse.ac.voltage                    evse.ac.current
evse.ac.active_power               evse.ac.frequency
evse.energy.session                evse.energy.lifetime
evse.limit.advertised_current      evse.limit.configured_current
evse.limit.allocated_current       evse.limit.actual_current
evse.limit.allocated_current_phase
evse.status.connection             evse.status.charging
evse.status.readiness              evse.status.fault
evse.dimension.asset               evse.dimension.evse
evse.dimension.connector           evse.dimension.phase
evse.dimension.session             evse.dimension.meter
evse.service.evse                  evse.service.connector
evse.service.phase                 evse.service.session
evse.service.meter
evse.relation.asset_evse           evse.relation.evse_connector
evse.relation.connector_phase      evse.relation.connector_session
evse.relation.evse_meter
evse.relation.connector_vehicle
evse.relation.connector_supply
evse.capability.read.evse          evse.capability.read.connector
evse.capability.read.phase         evse.capability.read.session
evse.capability.read.meter         evse.capability.set_allocated_current
evse.operation.set_allocated_current
evse.effect.set_allocated_current
evse.portal.read.evse              evse.portal.read.connector
evse.portal.read.phase             evse.portal.read.session
evse.portal.read.meter
evse.portal.operation.set_allocated_current
```


`resource.vehicle` is equipment on the physical, energy and diagnostic planes.
`evse.dimension.vehicle` uses that kind. `evse.service.vehicle` reads it through
`evse.capability.read.vehicle` and `evse.portal.read.vehicle`. Qualifier
dimensions `evse.dimension.target_schedule` and `evse.dimension.target` are
quantity indexes in `unit.one`. Each admitted operation has one capability and
one effect rule. `evse.relation.connector_vehicle` hosts the connector and the
vehicle, one to one.

The numeric set case of `evse.operation.set_allocated_current` still takes
`evse.limit.allocated_current` in amperes. Its catalog `release` case takes
only boolean `false` to clear that limit on `evse.dimension.connector`, under
`evse.capability.set_allocated_current` and `evse.effect.set_allocated_current`
on the same single setting-owner route. The
[driver contract](../driver-contract.md#11-element-structure-for-the-matter-and-eebus-union)
defines the closed case: `true` or a request mixing the release and numeric
set arguments is rejected. There is no numeric fallback. The release outcome
is acknowledgement only: at best `acknowledged_unverified`, with no readback.
The enabled state remains Unknown.

A qualified `evse.capability.set_allocated_current` instance may publish an
empty constraint list or a constraint on `evse.limit.allocated_current`. The
constraint follows the
[kernel rule](../kernel.md#constraints-on-a-value-that-the-operation-sets): it
records what was observed, and a request with another value is admitted. The
same rule holds for the constraints of every other EVSE setting operation, the
per-phase operations among them. SemReg still validates the operation argument,
binding, generation, capability and intent before dispatch. The setting route
supplies the limits. Its setting owner evaluates the device rules before
transmission and refuses a value that the limits of the device or of its
specification exclude.

Two conditions of the vehicle stay. Each is what the vehicle states about the
size of a request, under
[vehicle charging coordination](#vehicle-charging-coordination), and the source
of both is CEVC as the [native CEVC write scope][coord-native-write] states it:

- Slot count of a power curve: an advertised `curve.slot_count_max` constrains
  the requested slots and the resulting set.
- Slot and count limits of a tariff: the supplied limits for slots, tiers per
  tariff, boundaries per tier and incentives per tier constrain the complete
  request, and `tariff.slot_ids_supported=true` disallows the unnumbered form.

A watt value becomes ampere by the watt-to-ampere rule. RR05 is the row that
converts it: measured voltage when SemReg has one, else the specification
nominal voltage, marked declared. The gateway does not convert it. A
verification level recorded beside an element blocks nothing. No element is
marked sensitive or hidden.

New quantities use `unit.ampere`, `unit.watt`, `unit.joule`, `unit.second`,
`unit.one`, `unit.ratio`, `unit.metre`, `unit.metre_per_joule` or
`unit.currency`. A new quantity bound is empty.
`evse.vehicle.approximate_efficiency` is a quantity in `unit.metre_per_joule`:
the distance that the vehicle travels for each joule. The Matter Energy EVSE
attribute ApproximateEVEfficiency is a uint16 in kilometres for each
kilowatt-hour times 1000, so the attribute holds 3600000 times the SI value.

`evse.ac.active_power`, `evse.ac.total_active_power` and
`evse.vehicle.ac_power` are signed. Power that enters the vehicle is positive,
and power from the vehicle is negative, on the charger, the connector, its
phases and the vehicle ([graph EN-4](../graph.md#12-power-and-energy-the-subject-rule)).
Their sign reference is `evse.relation.connector_supply`, a `supplies`
definition from the connector to the vehicle. It names the direction and
asserts no vehicle or connection instance. The driver converts the source's
convention with the source document as evidence. Where the source states no
direction, the value stays published with
`quality.reason.direction_unstated`. `evse.summary.cost` is not a flow and its
direction is `not_applicable`.

`evse.mode` is the uint8 mode identifier. `evse.mode_supported` keeps that
identifier and the ModeTag metadata as text. A ModeTag is not the mode value.
`evse.operation.set_evse_mode` writes the identifier.
`evse.operation.set_allocated_current_with_expiry` is the provisional limit
with expiry. It does not replace `evse.operation.set_allocated_current` and it
does not supply a minimum charge current. `evse.operation.set_supply` keeps
enable, disable and diagnostics. Pause below the minimum current is supply
disabled, never a 0 A write of the allocated current.

`evse.event.fault` and `evse.event.rfid` are `changed` events, emitted with an
empty payload. Four more events are emitted on `evse.service.connector`:

| Event | Trigger | Condition | Symbols | Payload |
| --- | --- | --- | --- | --- |
| `evse.event.ev_connected` | `evse.status.connection` | entered | `connected` | `evse.session.identifier` |
| `evse.event.ev_not_detected` | `evse.status.connection` | entered | `disconnected` | `evse.session.identifier`, `evse.session.duration`, `evse.energy.session` |
| `evse.event.energy_transfer_started` | `evse.status.state` | entered | `plugged_in_charging`, `plugged_in_discharging` | `evse.session.identifier`, `evse.limit.allocated_current` |
| `evse.event.energy_transfer_stopped` | `evse.status.state` | left | `plugged_in_charging`, `plugged_in_discharging` | `evse.session.identifier`, `evse.energy.session` |

A change between the two named symbols of `evse.status.state` neither starts nor
stops an energy transfer ([kernel event record](../kernel.md#event-record)). The
specification level on these rows blocks nothing.

Public citations are Matter 1.6.1 Energy EVSE, Energy EVSE Mode, Electrical
Power Measurement and Electrical Energy Measurement; EV Commissioning and
Configuration V1.0.1 scenarios EVCC-sc1, EVCC-sc2, EVCC-sc3, EVCC-sc4, EVCC-sc6,
EVCC-sc7 and EVCC-sc8; Overload Protection by EV Charging Current Curtailment
V1.0.1b scenarios OPEV-sc1 and OPEV-sc3; Optimization of Self-Consumption During
EV Charging V1.0.1b scenario OSCEV-sc1; EV Charging Electricity Measurement
V1.0.1 scenarios EVCEM-sc1 and EVCEM-sc2; EV Charging Summary V1.0.1 scenario
EVCS-sc1; Coordinated EV Charging V1.0.1 scenario CEVC-sc1; EV State of Charge
V1.0.0 RC1 scenarios EVSOC-sc1, EVSOC-sc2, EVSOC-sc3 and EVSOC-sc4; Monitoring
of Power Consumption V1.0.0 requirement MPC-011.

The additional catalog IDs are `evse.status.state`, `evse.status.supply`,
`evse.status.fault_cause`, `evse.limit.charging_enabled_until`,
`evse.limit.allocated_current_expiry`, `evse.limit.discharging_enabled_until`,
`evse.limit.minimum_charge_current`, `evse.limit.maximum_discharge_current`,
`evse.limit.user_maximum_charge_current`, `evse.limit.failsafe_current`,
`evse.limit.recommended_current_phase`, `evse.limit.vehicle_minimum_current_phase`,
`evse.limit.vehicle_maximum_current_phase`,
`evse.configuration.randomization_delay_window`, `evse.mode`,
`evse.mode_supported`, `evse.ac.total_active_power`, `evse.ac.connected_phases`,
`evse.energy.lifetime_exported`, `evse.session.identifier`, `evse.session.start`,
`evse.session.duration`, `evse.energy.session_discharged`,
`evse.session.rfid_token`, `evse.session.communication_standard`,
`evse.session.asymmetric_charging`, `evse.demand.minimum_energy`,
`evse.demand.optimal_energy`, `evse.demand.maximum_energy`,
`evse.demand.departure_time`, `evse.summary.energy_grid`,
`evse.summary.energy_self_produced`, `evse.summary.self_produced_ratio`,
`evse.summary.cost`, `evse.summary.currency`, `evse.summary.end`,
`evse.target.schedule_count`, `evse.target.days`, `evse.target.time_of_day`,
`evse.target.state_of_charge`, `evse.target.added_energy`,
`evse.target.next_start`, `evse.target.next_target_time`,
`evse.target.next_required_energy`, `evse.target.next_state_of_charge`,
`evse.vehicle.approximate_efficiency`, `evse.vehicle.state_of_charge`,
`evse.vehicle.battery_capacity`, `evse.vehicle.state_of_health`,
`evse.vehicle.travel_range`, `evse.vehicle.identifier`,
`evse.vehicle.minimum_power`, `evse.vehicle.maximum_power`,
`evse.vehicle.standby_power`, `evse.vehicle.sleep`, `evse.vehicle.connection`,
`evse.vehicle.ac_power`, `evse.dimension.vehicle`,
`evse.dimension.target_schedule`, `evse.dimension.target`,
`evse.service.vehicle`, `evse.capability.read.vehicle`,
`evse.capability.set_supply`, `evse.capability.set_allocated_current_with_expiry`,
`evse.capability.set_user_maximum_charge_current`,
`evse.capability.set_randomization_delay_window`,
`evse.capability.set_vehicle_efficiency`, `evse.capability.set_target`,
`evse.capability.clear_targets`, `evse.capability.set_evse_mode`,
`evse.capability.set_allocated_current_phase`,
`evse.capability.set_recommended_current_phase`,
`evse.capability.set_failsafe_current`, `evse.operation.set_supply`,
`evse.operation.set_allocated_current_with_expiry`,
`evse.operation.set_user_maximum_charge_current`,
`evse.operation.set_randomization_delay_window`,
`evse.operation.set_vehicle_efficiency`, `evse.operation.set_target`,
`evse.operation.clear_targets`, `evse.operation.set_evse_mode`,
`evse.operation.set_allocated_current_phase`,
`evse.operation.set_recommended_current_phase`,
`evse.operation.set_failsafe_current`, `evse.effect.set_supply`,
`evse.effect.set_allocated_current_with_expiry`,
`evse.effect.set_user_maximum_charge_current`,
`evse.effect.set_randomization_delay_window`,
`evse.effect.set_vehicle_efficiency`, `evse.effect.set_target`,
`evse.effect.clear_targets`, `evse.effect.set_evse_mode`,
`evse.effect.set_allocated_current_phase`,
`evse.effect.set_recommended_current_phase`, `evse.effect.set_failsafe_current`,
`evse.portal.read.vehicle`, `evse.event.fault`, `evse.event.rfid`,
`evse.event.ev_connected`, `evse.event.ev_not_detected`,
`evse.event.energy_transfer_started` and `evse.event.energy_transfer_stopped`.

## Use-case, actor, and scenario facts

Each admitted use-case, actor, and scenario fact is on `evse.dimension.connector`.
Text facts are on the physical plane.
`evse.cevc.heartbeat_timeout`, `evse.opev.heartbeat_timeout` and
`evse.oscev.heartbeat_timeout` are `unit.second` on the diagnostic plane,
with aggregation member, direction not applicable, and an empty minimum.
The maximum is 60 s for `evse.cevc.heartbeat_timeout` (Coordinated EV Charging
V1.0.1 CEVC-046 and CEVC-049) and 4 s for `evse.opev.heartbeat_timeout`
(Overload Protection by EV Charging Current Curtailment V1.0.1b OPEV-005) and
`evse.oscev.heartbeat_timeout` (Optimization of Self-Consumption During EV
Charging V1.0.1b OSCEV-005).
No operation is added. The earlier EVSE rows stay.
Each new fact is an unknown Matter 1.6.1 row with reason `matter.unmapped.v1`.
No pack version is raised.

```text
evse.cevc.actor
evse.cevc.brand_name
evse.cevc.cevc_001
evse.cevc.cevc_007
evse.cevc.cevc_012
evse.cevc.cevc_015
evse.cevc.cevc_023
evse.cevc.cevc_028
evse.cevc.cevc_054
evse.cevc.device_code
evse.cevc.earliest_time_series_start_time
evse.cevc.electrical_connection_id
evse.cevc.hardware_revision
evse.cevc.heartbeat_counter
evse.cevc.heartbeat_timeout
evse.cevc.heartbeat_timestamp
evse.cevc.incentive_slot
evse.cevc.incentive_slot_constraints
evse.cevc.incentive_table
evse.cevc.incentive_table_constraints
evse.cevc.incentive_table_description
evse.cevc.manufacturer_label
evse.cevc.measurement_id
evse.cevc.operating_state
evse.cevc.permitted_value_set
evse.cevc.scope_type
evse.cevc.serial_number
evse.cevc.slot_count_max
evse.cevc.slot_count_min
evse.cevc.slot_duration_min
evse.cevc.slot_value_max
evse.cevc.slot_value_min
evse.cevc.slot_value_step_size
evse.cevc.software_revision
evse.cevc.tariff_constraints
evse.cevc.tariff_description
evse.cevc.tier
evse.cevc.time_period
evse.cevc.time_series_constraints_data
evse.cevc.time_series_description_data
evse.cevc.time_series_id
evse.cevc.time_series_slot
evse.cevc.time_series_type
evse.cevc.time_series_writeable
evse.cevc.unit
evse.cevc.use_case_name
evse.cevc.use_case_version
evse.cevc.vendor_code
evse.cevc.vendor_name
evse.evcc.actor
evse.evcc.brand_name
evse.evcc.device_code
evse.evcc.device_name
evse.evcc.electrical_connection_id
evse.evcc.evcc_006
evse.evcc.evcc_007
evse.evcc.evcc_017
evse.evcc.evcc_018
evse.evcc.evcc_019
evse.evcc.hardware_revision
evse.evcc.identification_id
evse.evcc.identification_value
evse.evcc.iso15118
evse.evcc.key_id
evse.evcc.key_name
evse.evcc.manufacturer_description
evse.evcc.manufacturer_label
evse.evcc.measurement_id
evse.evcc.one
evse.evcc.operating_state
evse.evcc.parameter_id
evse.evcc.permitted_value_set
evse.evcc.scope_type
evse.evcc.serial_number
evse.evcc.software_revision
evse.evcc.use_case_name
evse.evcc.use_case_version
evse.evcc.value_type
evse.evcc.vendor_code
evse.evcc.vendor_name
evse.evcem.ac_measured_phases
evse.evcem.ac_measurement_variant
evse.evcem.actor
evse.evcem.brand_name
evse.evcem.current
evse.evcem.device_code
evse.evcem.electrical_connection_id
evse.evcem.hardware_revision
evse.evcem.manufacturer_label
evse.evcem.measurement_constraints_data
evse.evcem.measurement_id
evse.evcem.measurement_type
evse.evcem.parameter_id
evse.evcem.permitted_value_set
evse.evcem.scope_type
evse.evcem.serial_number
evse.evcem.software_revision
evse.evcem.timestamp
evse.evcem.use_case_name
evse.evcem.use_case_version
evse.evcem.value_range_min
evse.evcem.value_source
evse.evcem.vendor_code
evse.evcem.vendor_name
evse.evcem.voltage_type
evse.evcs.actor
evse.evcs.bill_constraints_data
evse.evcs.bill_data
evse.evcs.bill_description_data
evse.evcs.bill_writeable
evse.evcs.brand_name
evse.evcs.device_code
evse.evcs.electrical_connection_id
evse.evcs.evcs_009
evse.evcs.hardware_revision
evse.evcs.manufacturer_label
evse.evcs.permitted_value_set
evse.evcs.position
evse.evcs.position_count_max
evse.evcs.position_count_min
evse.evcs.scope_type
evse.evcs.serial_number
evse.evcs.software_revision
evse.evcs.supported_bill_type
evse.evcs.total
evse.evcs.use_case_name
evse.evcs.use_case_version
evse.evcs.vendor_code
evse.evcs.vendor_name
evse.evsecc.actor
evse.evsecc.brand_name
evse.evsecc.device_code
evse.evsecc.device_name
evse.evsecc.electrical_connection_id
evse.evsecc.hardware_revision
evse.evsecc.manufacturer_label
evse.evsecc.operating_state
evse.evsecc.permitted_value_set
evse.evsecc.scope_type
evse.evsecc.serial_number
evse.evsecc.software_revision
evse.evsecc.use_case_name
evse.evsecc.use_case_version
evse.evsecc.vendor_code
evse.evsecc.vendor_name
evse.evsoc.actor
evse.evsoc.brand_name
evse.evsoc.characteristic_context
evse.evsoc.commodity_type
evse.evsoc.current
evse.evsoc.device_code
evse.evsoc.electrical_connection_id
evse.evsoc.evsoc_002
evse.evsoc.hardware_revision
evse.evsoc.manufacturer_label
evse.evsoc.measurement_constraints_data
evse.evsoc.measurement_id
evse.evsoc.measurement_type
evse.evsoc.permitted_value_set
evse.evsoc.scope_type
evse.evsoc.serial_number
evse.evsoc.software_revision
evse.evsoc.timestamp
evse.evsoc.use_case_name
evse.evsoc.use_case_version
evse.evsoc.value_range_min
evse.evsoc.value_source
evse.evsoc.value_state
evse.evsoc.vendor_code
evse.evsoc.vendor_name
evse.opev.actor
evse.opev.brand_name
evse.opev.device_code
evse.opev.electrical_connection_id
evse.opev.hardware_revision
evse.opev.heartbeat_counter
evse.opev.heartbeat_timeout
evse.opev.heartbeat_timestamp
evse.opev.is_limit_changeable
evse.opev.last_error_code
evse.opev.limit_category
evse.opev.limit_type
evse.opev.load_control_limit_data
evse.opev.load_control_limit_description_data
evse.opev.manufacturer_label
evse.opev.measurement_id
evse.opev.opev_004
evse.opev.parameter_id
evse.opev.permitted_value_set
evse.opev.scale
evse.opev.scope_type
evse.opev.serial_number
evse.opev.software_revision
evse.opev.unit
evse.opev.use_case_name
evse.opev.use_case_version
evse.opev.vendor_code
evse.opev.vendor_name
evse.oscev.actor
evse.oscev.brand_name
evse.oscev.device_code
evse.oscev.electrical_connection_id
evse.oscev.hardware_revision
evse.oscev.heartbeat_counter
evse.oscev.heartbeat_timeout
evse.oscev.heartbeat_timestamp
evse.oscev.is_limit_changeable
evse.oscev.limit_category
evse.oscev.limit_type
evse.oscev.load_control_limit_data
evse.oscev.load_control_limit_description_data
evse.oscev.manufacturer_label
evse.oscev.measurement_id
evse.oscev.operating_state
evse.oscev.parameter_id
evse.oscev.permitted_value_set
evse.oscev.scale
evse.oscev.scope_type
evse.oscev.serial_number
evse.oscev.software_revision
evse.oscev.unit
evse.oscev.use_case_name
evse.oscev.use_case_version
evse.oscev.vendor_code
evse.oscev.vendor_name
```

## Capability and operation boundary

Read capabilities require a qualified current binding. `evse.operation.set_allocated_current`
keeps the generic set case; it requires the exact
`evse.limit.allocated_current` argument, current source epoch, driver
generation, semantic revision, qualified active capability, exact native route,
and authority admission. Dispatch, acknowledgement, readback, and terminal
outcome remain distinct. `applied` requires current-generation confirming
readback under the exact pack-owned effect rule; blind retry after an
indeterminate handoff is forbidden.

This is not an EVSE enable/disable, start/stop, reset, or native write recipe.
The Tesla candidate contributes no sender, control route, or live authority, so
it cannot admit this operation. Another exact qualified native owner may expose
the generic shape only when its own route and action-time authority contract
permit it.

### Per-phase current limits

| Operation | Required state argument and effect fact | Current parameter and readback fact | Role |
| --- | --- | --- | --- |
| `evse.operation.set_allocated_current_phase` | `evse.limit.allocated_current_phase_active` | `evse.limit.allocated_current_phase` | Overload protection, obligation |
| `evse.operation.set_recommended_current_phase` | `evse.limit.recommended_current_phase_active` | `evse.limit.recommended_current_phase` | Self-consumption, recommendation |

Each operation uses its own `evse.capability.set_allocated_current_phase` or
`evse.capability.set_recommended_current_phase` on the exact
`evse.service.phase` instance. Resolve that phase through
`evse.relation.connector_phase` for the connector associated with the EVSE
and, for a vehicle route, with the vehicle. Admission requires the qualified
active capability and its current setting-owner route. An allocation and a
recommendation on the same phase are independent.

The `phase_current_cases` in the acceptance vectors define the two cases.
A set supplies boolean `true` and the corresponding exact nonnegative
quantity in `unit.ampere`, including an explicit zero. Deactivation
supplies boolean `false`. It may omit the quantity, or carry a supplied
quantity whose presence is preserved and whose magnitude has no effect while
inactive. Reject a missing state, a set without a quantity, or a duplicate,
undeclared, wrong-role or wrong-unit argument. An omitted native active flag
does not by itself establish an effective state or supply a canonical argument.

Each existing `evse.effect.set_allocated_current_phase` or
`evse.effect.set_recommended_current_phase` tests the explicit boolean on
that same phase against the requested state. Qualified current-generation
readback of that state and the corresponding current fact reports whether the
limit is effective and whether a magnitude was supplied. Active readback with
no magnitude leaves the effective amperes unknown. While inactive, a supplied
magnitude remains evidence and is not an effective cap. A partial observation
preserves permitted last-known-good evidence with its original lineage and
freshness. It does not fill a missing field in the new observation. An
acknowledgement, a stale observation, or readback from another phase or role
does not confirm the effect.

OPEV and OSCEV scenario 1 distinguish these roles and the active state.
Phase duration, expiry, and command deadlines are unspecified here. The
scenario descriptions mention a period without an unambiguous phase field
contract. Changeability, measurement linkage and permitted-value presence
need qualified native evidence. The connector-wide allocation, release and
expiry retain their connector scope and existing effect rules.

### Vehicle charging coordination

The coordination subject is the exact committed `ResourceRef` (asset ID and
resource ID) of kind `resource.vehicle`, carried by `evse.dimension.vehicle`
on `evse.service.vehicle`. Resolve the vehicle, connector, and owning EVSE
through `evse.relation.connector_vehicle` and `evse.relation.evse_connector`
in the same committed graph cut. Use the exact qualified service, capability
instance, native binding, source epoch, and driver generation for that cut.
An EVSE, connector, native address, or reported vehicle identifier alone
cannot select the vehicle. The connector is relationship context for these
routes. Existing connector and phase operations retain their authority and
subjects. [EV output entity binding][coord-topology]

The following fields and qualifiers form the v1 typed input. Every qualifier
listed for a field is part of its key. Series and tariff identifiers come
from the selected vehicle binding and stay stable across patches, reads,
and deletes. Demand, curve, and plan have distinct series identities. A
curve write requires the selected curve identity. Series slots use a series
plus slot ID.
Tariff descriptions use tariff, tier, boundary and incentive IDs as
applicable. Tariff intervals use tariff, time-table and time-slot IDs
before tier, boundary or incentive qualifiers are added. The `key.*` fields
carry those same nonnegative integral IDs in `unit.one` when an intent
needs to select them. Position within a list or a time value does not
stand in for an identity. A native interval that lacks a stable slot
identifier stays in evidence if the owner cannot resolve its exact key.
[SPINE TimeSeries §§5.3.29.2–4 and IncentiveTable §§5.2.1.2–4][coord-spine]

| Read capability suffix under `evse.capability.read.vehicle_` | Projection under `evse.coordination.` |
| --- | --- |
| `charging_demand` | Read-only single demand series with relative arrival and departure offsets (`demand.start`, `demand.end`) in seconds and supplied minimum, optimum and maximum demand in joules. Convert a Wh value to joules by multiplying by 3600. |
| `power_curve` | Relative start and end offsets and the selected slot ID, duration in seconds and maximum power in watts. An independently observed nominal value stays separate from maximum power. Publish the server's update-request flag when supplied. |
| `tariff_description` | The selected tariff's description presence, tier kind, boundary kind, incentive kind and applicable currency. Preserve other description metadata in native evidence. Publish the server's update-request flag when supplied. |
| `incentives` | Independent values presence, interval start and end offsets in seconds, lower and supplied upper boundaries, and typed incentive values under the description's corresponding IDs. Power boundaries use watts, energy boundaries use joules, and count boundaries use `unit.one`. |
| `charging_plan` | Read-only plan series with relative period, source slot ordering, each slot's ID and duration in seconds, maximum watts and supplied minimum or nominal watts. A plan received after a write is a separate observation. |

For Coordinated EV Charging (CEVC) 1.0.1, the Guard and Broker read demand
and charging-plan series in scenarios 1 and 4. The Guard is the curve-setting
peer in scenario 2, and the Broker is the tariff-setting peer in scenario 3.
A CEM can fill both roles. Keep the grants and read evidence independent.
Match a relative offset to the established origin of its own series or
interval within the bound exchange. An unresolved origin or omitted endpoint
stays unknown.
The adapter retains native timing, units, sign, precision and presence with
the projected fields. It does not infer a UTC time from a duration. Generic
IncentiveTable units apply only when the owner establishes their applicability
to the selected tariff. Project currency as given, energy-denominated price
as currency per joule, percentages as ratios, and emission intensity as
kilograms per joule. A bare scaled number with no established kind and unit
stays native evidence. The CEVC role assignments above use the “Actors and
use cases” section of `api/_candidate/eebus-remote-sources-v1.md` as merged
in [eeBUS documentation PR 201][coord-actors].
[SPINE TimeSeries §5.3.29 and IncentiveTable §§4.3.14 and 5.2.1][coord-spine]

#### Setting cases and observed effect

Each operation below has the capability and effect rule with the same suffix
in `evse.capability.*` and `evse.effect.*`. The argument is a boolean on the
selected series or tariff. The typed true case patches the selected record.
The false case carries the root selector alone and requests keyed deletion
of the indicated data. Both cases carry a predicate. Reject duplicate,
undeclared, mixed-case or incorrectly typed arguments before dispatch.

| Operation | Role and primary argument | True case | False case |
| --- | --- | --- | --- |
| `evse.operation.change_vehicle_power_curve` | Guard, `evse.coordination.curve.slots_present` | Select one writable curve series and one existing slot, with relative period, positive duration, and maximum watts. Patch the period and selected slot fields. Preserve nominal power, sibling slots and other series. | With the series selector alone, clear the selected series' slot data. With the series and slot selectors, delete only the selected slot. |
| `evse.operation.change_vehicle_tariff_description` | Broker, `evse.coordination.tariff.description_present` | Select one writable tariff and supply a keyed tier, boundary and incentive description with their kinds, plus currency when applicable and established. Partial updates preserve unaddressed data. | Delete the selected description entry by tariff ID where the owner exposes that inverse. |
| `evse.operation.change_vehicle_incentives` | Broker, `evse.coordination.tariff.values_present` | Select the writable tariff and a keyed relative interval with tier, boundary and incentive IDs. An admitted patch supplies an ordered pair of relative endpoints, one lower boundary matching the keyed description, an explicitly supplied upper boundary of the same kind when supported, and exactly one value of the selected incentive kind and unit. | Delete the selected values entry by tariff ID independently of the description. |

The adapter must resolve the exact writable series or tariff and establish
field-level support and merge behavior before translating a typed patch.
Unresolved or ambiguous selectors, unsupported fields, missing grants, and
wrong peers yield no dispatch. The eeBUS documentation owner defines native
selection and dispatch. The write, inverse and readback evidence for these
cases comes from the bound-client tests as merged in eeBUS registry PR 281.
[`TestPeerCEVCTimeSeriesLimit`][coord-series] in
`driver/examples/peer/peer_cevc_series_test.go` covers the curve selector
and effects. [`TestPeerCEVCIncentiveTable`][coord-incentive] in
`driver/examples/peer/peer_cevc_incentive_test.go` covers the tariff selector
and the separate description and values effects. Serving admission depends
on the actor contract and the applicable capability and authority.
[CEVC-sc2–sc3][coord-actors]

Capture acknowledgement separately for each dispatch, including description
and values. Confirm with qualified current-generation readback of the same
vehicle, binding, role and exact keys. Each effect rule derives one
`ExpectedEffect` from the admitted intent. The FactKey includes the pack ID
and version, the fact ID below, and dimensions sorted by ID. The vehicle
dimension carries the committed vehicle resource ID as text. Each selector
dimension carries its exact `key.*` quantity.

| Patch fact under `evse.coordination.` | Selector dimensions besides vehicle |
| --- | --- |
| `curve.slot_record` | Series and series slot |
| `curve.records` | Series |
| `tariff.description_record` | Tariff, tier, boundary and incentive |
| `tariff.values_record` | Tariff, time table, time slot, tier, boundary and incentive |
| `tariff.interval_records` | Tariff |

For a single-record patch, the catalog's effect fact is the corresponding
record fact.
Its `Value` has kind `text` and carries one canonical JSON object. The keys
are the field IDs without the `evse.coordination.` prefix, and the members
are their canonical kernel `Value` objects. Use the kernel's canonical JSON
and text rules. The `contains` predicate expects exactly the supplied
non-selector patch fields. The adapter projects the independently observed
fields of the exact keyed block from the qualified native read, with the
native evidence retained. It omits unobserved fields. The pack evaluator
takes that one candidate and compares every requested field by exact typed
value. Missing requested fields are inconclusive. A complete observation
with a differing requested value contradicts the patch. Additional valid
fields from the same record leave the comparison unchanged. Curve readback
may also carry the nominal power and curve update-request flag. Description
readback may also carry its update-request flag. A boolean presence
candidate has a different FactKey and cannot confirm a patch.

A grouped curve patch uses the same series setting and one intent. Its
arguments are the series selector, `curve.slots_present=true`, and
`curve.records`. The `records` value contains one or more slot records ordered
by their numeric slot identifiers. Each record supplies its slot identifier,
positive duration and maximum watts. An optional first record carries supplied
relative series endpoints. Unobserved endpoints remain absent. A grouped
write keeps sibling slots and unspecified fields outside its requested patch.
Nominal power remains an observed field in this group. The setting owner
receives the complete group in one call after validation.

The qualified setting owner must supply a current aggregate for the addressed
series. An advertised `curve.slot_count_max` constrains the requested slots
and the resulting set formed with existing siblings. An absent advertisement
is not replaced by a default. The `contains` effect on `curve.records` checks
all requested fields of every selected slot plus the supplied relative series
endpoints. A complete current, qualified same-owner aggregate that differs on
a requested field contradicts the request. Missing requested fields or slots
leave it inconclusive. The pack groups the intent without claiming physical
rollback or safety across multiple owners. [Native CEVC write scope][coord-native-write]

A compound curve update adds `curve.removed_slots` to a grouped patch.
Its nonempty records contain only `key.series_slot` selectors ordered by
unique numeric slot ID. All removal targets must be positively observed in
the current aggregate of the same qualified series owner. The owner validates
the whole request and applies every removal before the partial updates in
that same call. Count the resulting set after removals and updates against
the owner’s advertised limit. A partial update may recreate a removed slot.

The `curve.records` effect requires a typed row with `curve.slot_present=false`
and `key.series_slot` for every removed slot the request leaves absent. Each
absence row occupies that slot’s normal numeric position in the aggregate.
The owner reports these rows only with qualified observation of absence.
Omission leaves the result inconclusive, and coexisting positive data for a
removed slot in the same owner’s readback cut prevents confirmation. A slot
removed and recreated in one request is confirmed by its final updated
values. Siblings outside the request remain outside the effect. This contract
covers the ordering and selected settings of one owner. Empty-parent
persistence and crash recovery remain unspecified.
[Native CEVC write scope][coord-native-write]

An unnumbered tariff list replacement uses the tariff selector,
`tariff.values_present=true`, and `tariff.interval_records`. The complete
ordered list is one owner intent. Each interval record may carry relative
endpoints and contains `tariff.tier_records`. Each tier carries
`tariff.boundary_records` and `tariff.incentive_records`. Interval IDs stay
absent. A sole tier, boundary or incentive can omit its ID; an omitted
single-member ID has the effective value one. Multiple members at any of
those levels need distinct explicit identifiers.

A single unrestricted interval can omit both endpoints. Otherwise, each
interval needs its start and the last needs its end. An omitted earlier end
uses the next interval's start. An earlier explicit end may leave a gap.
Reject overlapping intervals. Adjacent tier bounds with the same boundary
identity can resolve an omitted bound from the neighboring supplied bound.
The outer bound can be open. Refuse an ambiguous interior bound or conflicting
boundary kinds. Keep omitted inputs absent in the typed operation.

The qualified setting owner must supply a current unnumbered aggregate at
that tariff. `tariff.slot_ids_supported=true` disallows this form. Supplied
limits for slots, tiers per tariff, boundaries per tier and incentives per
tier constrain the complete request. Preserve the existing numbered interval
path. Match an `equal` effect against a qualified, current, complete ordered
aggregate from the same owner. Compare resolved endpoints and member IDs
without replacing omitted fields in the request or in evidence. [Native CEVC write scope][coord-native-write]

A deletion uses `equal` and expected `false` on a boolean presence fact.
Whole-series deletion uses `curve.slots_present` keyed by vehicle and series.
Confirm whole-series deletion from a current observation of empty slot data.
Single-slot deletion uses `curve.slot_present` keyed by vehicle, series and
slot. Admit that deletion only against a currently observed slot of the
qualified setting owner. Confirm from a current, qualified observation of
that slot's absence. Other slots, series and vehicles stay outside the mutation
scope. CEVC 1.0.1 §3.4.2 (cover 2019-07-01) and SPINE Protocol 1.3.0
§§5.3.4.2 and 5.3.4.7.1 establish the native selection rule. The representation
of the parent record after deleting its final slot remains unspecified here. [Native CEVC write scope][coord-native-write]
For a tariff deletion
require an authoritative read showing absence of the selected entry in the
particular list. An omitted row, stale observation or acknowledgement leaves
the effect unknown unless the evidence establishes the exact effect.
Retain permitted last-known-good candidates with their own lineage and
freshness. Keep a server's update request separate from a client's
acknowledgement and from its effect. [Curve exemplar][coord-series],
[description and value exemplar][coord-incentive],
[SPINE update-required behavior][coord-spine]

#### Timing and unresolved owner facts

##### Vehicle peer diagnosis

Project the peer observations on `evse.service.vehicle` in the qualified
vehicle cut. Use the committed vehicle subject and the
`evse.dimension.coordination_peer_role` qualifier for each fact. The role
is `cem`, `energy_guard` or `energy_broker`. Guard and Broker keys remain
distinct when a shared peer entity supplies both roles. The same role on a
different vehicle has a separate key. [EV actor diagnosis][coord-diagnosis]

| Peer role | Heartbeat | Operating state and last-error code |
| --- | --- | --- |
| `cem` | OSCEV-sc2, advertised timeout at most 4 seconds | OSCEV-sc3, mandatory state and optional code |
| `energy_guard` | CEVC-sc5, advertised timeout at most 60 seconds | CEVC-sc7, mandatory state and code |
| `energy_broker` | CEVC-sc6, advertised timeout at most 60 seconds | CEVC-sc8, mandatory state and code |

The heartbeat carries the creation timestamp, unsigned counter in `unit.one`
and timeout in `unit.second`. Preserve the timestamp's native time domain.
Project `peer.timestamp` as a kernel time point where the time and clock are
established. Keep a relative timestamp without an established origin in native
evidence. A duration alone supplies no wall-clock time. Project the admitted
`normal_operation` and `failure` symbols as `peer.operating_state` and
preserve any native extension in evidence. [EV actor diagnosis][coord-diagnosis]

`evse.coordination.peer.last_error_code` carries the supplied code as opaque
kernel text. A state-only observation, including `failure`, has no current
code. A state-only CEVC read leaves that role's mandatory code missing.
Omission in a partial notification supplies no replacement for the retained
code on that exact key. A return to normal operation alone also supplies no
replacement. Code vocabulary, a no-error sentinel and retention across restart
are unknown. The native contract allows for receiver truncation of codes
beyond 128 characters. Preserve the observed text and its native evidence
under the kernel text contract without adding a truncation rule.
[EV actor diagnosis][coord-diagnosis]

A missing heartbeat field supplies no new field value. A missed heartbeat
concerns availability or freshness for that role and supplies no code,
code-receipt deadline, replacement power, tariff or plan.
[EV actor diagnosis][coord-diagnosis]

##### Coordination timing and owner gaps

CEVC-sc2 and CEVC-sc3 specify a 55-second response window for the applicable
curve or tariff refresh. The owner resolves its scenario trigger and the
plan's publication timing for CEVC-sc4 at the edge. These windows do not
supply an Intent deadline. [CEVC-sc2–sc8][coord-actors],
[SPINE DeviceDiagnosis][coord-spine]

- The eeBUS demand and plan mapping owns the conflicting presence and sign
  rows for demand time/value/bounds and plan optional power. It must also
  resolve which plan ID references constraints and the optional measurement
  link. Keep those details unknown until the bound feature establishes them.
- The eeBUS curve mapping owns relative period and slot-time omissions,
  exponent/default handling, conditional constraint hints, and the conflict
  between the actor rows on partial-write obligation. The exemplar proves
  the concrete relative-period update and series inverse. Initial charging
  parameters after timeout stay unknown.
- The eeBUS tariff mapping owns the description write-table reference,
  tier-field presence, supported interval and slot-ID forms, upper-boundary
  presence and sign, and incentive type, unit, currency and constraint
  presence where the actor tables disagree. The relative keyed interval,
  separate description and values acknowledgements and both tariff-key
  inverses are exemplar evidence. An exemplar number alone establishes no
  CEVC incentive unit.
- The eeBUS serving mapping owns the applicable timing trigger for the
  55-second response and plan publication windows.
  Reused or missing clause numbers supply no extra field or route.
  [CEVC revision and actors][coord-actors]

The native use-case details belong in the [eeBUS actor and projection
contract][coord-actors]. The [EV leaf][coord-ev-leaf] owns the serving
implementation and its role-specific proof, including verification on the
committed EV topology.

Reject a claimed mapping if an owner shows a different writer for the
same native scenario, a different selected subject or identity, or
readback that cannot separate the requested series, tariff or list.
The acceptance vectors are synthetic typed fixtures. Catalog membership
does not qualify hardware, enable a route, or assert a protocol projection
in either target roster.

The exact coordination identifiers are:

```text
evse.capability.change_vehicle_incentives
evse.capability.change_vehicle_power_curve
evse.capability.change_vehicle_tariff_description
evse.capability.read.vehicle_charging_demand
evse.capability.read.vehicle_charging_plan
evse.capability.read.vehicle_incentives
evse.capability.read.vehicle_power_curve
evse.capability.read.vehicle_tariff_description
evse.coordination.curve.duration
evse.coordination.curve.end
evse.coordination.curve.maximum_power
evse.coordination.curve.nominal_power
evse.coordination.curve.records
evse.coordination.curve.removed_slots
evse.coordination.curve.slot_count_max
evse.coordination.curve.slot_present
evse.coordination.curve.slot_record
evse.coordination.curve.slots_present
evse.coordination.curve.start
evse.coordination.curve.update_requested
evse.coordination.demand.end
evse.coordination.demand.maximum_energy
evse.coordination.demand.minimum_energy
evse.coordination.demand.optimum_energy
evse.coordination.demand.start
evse.coordination.key.boundary
evse.coordination.key.incentive
evse.coordination.key.series
evse.coordination.key.series_slot
evse.coordination.key.tariff
evse.coordination.key.tier
evse.coordination.key.time_slot
evse.coordination.key.time_table
evse.coordination.peer.counter
evse.coordination.peer.last_error_code
evse.coordination.peer.operating_state
evse.coordination.peer.timeout
evse.coordination.peer.timestamp
evse.coordination.plan.duration
evse.coordination.plan.end
evse.coordination.plan.maximum_power
evse.coordination.plan.minimum_power
evse.coordination.plan.nominal_power
evse.coordination.plan.slot_order
evse.coordination.plan.start
evse.coordination.tariff.absolute_cost
evse.coordination.tariff.absolute_cost_per_energy
evse.coordination.tariff.boundary_kind
evse.coordination.tariff.carbon_intensity
evse.coordination.tariff.currency
evse.coordination.tariff.boundary_records
evse.coordination.tariff.incentive_records
evse.coordination.tariff.interval_records
evse.coordination.tariff.max_boundaries_per_tier
evse.coordination.tariff.max_incentives_per_tier
evse.coordination.tariff.max_tiers_per_tariff
evse.coordination.tariff.slot_count_max
evse.coordination.tariff.slot_ids_supported
evse.coordination.tariff.tier_records
evse.coordination.tariff.description_present
evse.coordination.tariff.description_record
evse.coordination.tariff.incentive_kind
evse.coordination.tariff.lower_count
evse.coordination.tariff.lower_energy
evse.coordination.tariff.lower_power
evse.coordination.tariff.relative_cost
evse.coordination.tariff.renewable_ratio
evse.coordination.tariff.slot_end
evse.coordination.tariff.slot_start
evse.coordination.tariff.tier_kind
evse.coordination.tariff.update_requested
evse.coordination.tariff.upper_count
evse.coordination.tariff.upper_energy
evse.coordination.tariff.upper_power
evse.coordination.tariff.values_present
evse.coordination.tariff.values_record
evse.dimension.coordination_boundary
evse.dimension.coordination_incentive
evse.dimension.coordination_peer_role
evse.dimension.coordination_series
evse.dimension.coordination_series_slot
evse.dimension.coordination_tariff
evse.dimension.coordination_tier
evse.dimension.coordination_time_slot
evse.dimension.coordination_time_table
evse.effect.change_vehicle_incentives
evse.effect.change_vehicle_power_curve
evse.effect.change_vehicle_tariff_description
evse.operation.change_vehicle_incentives
evse.operation.change_vehicle_power_curve
evse.operation.change_vehicle_tariff_description
```

[coord-topology]: https://github.com/Project-Helianthus/helianthus-docs-eebus/blob/main/api/_candidate/eebus-output-binding-contract-v1.md#entities
[coord-native-write]: https://github.com/Project-Helianthus/helianthus-docs-eebus/blob/main/api/_candidate/eebus-remote-sources-v1.md#coordinated-ev-charging-writes
[coord-actors]: https://github.com/Project-Helianthus/helianthus-docs-eebus/pull/201/files
[coord-ev-leaf]: https://github.com/Project-Helianthus/helianthus-eebusreg/tree/main/driver/output/ev
[coord-spine]: https://github.com/Project-Helianthus/helianthus-docs-eebus/blob/main/protocols/spine-resources-1.3.0.md
[coord-series]: https://github.com/Project-Helianthus/helianthus-eebusreg/pull/281/files
[coord-incentive]: https://github.com/Project-Helianthus/helianthus-eebusreg/pull/281/files
[coord-diagnosis]: https://github.com/Project-Helianthus/helianthus-docs-eebus/blob/main/api/_candidate/eebus-output-binding-contract-v1.md#ev-actor-diagnosis

## Lifecycle, counters, and projection loss

Source epoch, driver generation, semantic revision, qualification, activation,
generation fencing, partial updates, stale/unknown evidence, and permitted
last-known-good retention remain separate. Publication requires current source,
generation, revision, and qualified active capability. Partial publication
changes only supplied valid fields. Withdrawal is explicit and generation-fenced.
Stale or unknown evidence cannot promote, authorize, or operate.

Session/lifetime counter decrease does not prove reset or wrap. Native evidence
is required and the result is counter-continuity evidence or explicit loss.
Projection loss records native enums/bitfields, precision/range, connector,
phase, session, and meter topology, direction/reference, counter continuity,
unavailable fields, conflicts, vendor extensions, and unsupported operations.

## Portal contribution descriptors

Read descriptors consume promoted EVSE, connector, phase, session, and meter
facts. The operation descriptor exposes only a currently admitted operation
affordance. Portal consumes promoted definitions and admission; it cannot define
semantic truth, native routes, authority, lifecycle, or an unavailable Tesla
sender.

## Native mapping boundary

Inputs are semantic documentation `f81f04b026ccfc0bb4107c5a361e7bee146a166a`,
semreg `cc9b324225e945598128eeabe977e7fa0af6dc93`, Tesla Modbus documentation
`d16ff91ff808803fa31c67a6a10eb2a4faa70937`, Tesla registry
`75e4e3988a7682068c02d8ac24f737b7f24a029f`, eeBUS ledger
`28199bfebed14935fef4cbcf3c4f425fb15213ea`, M6.25 donor
`cedf238e34f879815ba773e9cd76b2b31c2822a3`, and Matter draft
`29b4768a513cf566011ab8cd60df1bc495204953`.

The Tesla FBE0/FDE0 row is an offline `family_compatible` native candidate.
It retains allocated and actual current separately, preserves the state byte,
and maps relative/unknown state to no absolute semantic allocation. It has no
sender, control route, or live authority. The eeBUS mapping is `qualified`
with `declared_by_specification` from [the declared native revisions](https://github.com/Project-Helianthus/helianthus-docs-eebus/blob/28199bfebed14935fef4cbcf3c4f425fb15213ea/protocols/eebus-normative-source-ledger.md).
The [eeBUS inbound mapping gate](../mappings/eebus-inbound-v1.md) states the
EVSE, connector, session and vehicle read mappings. Native peer admission
and each scoped operation retain their own requirements. Matter remains a
design input for rows without a selected runtime mapping.

## Compatibility and validation

The five-domain catalog has thermal/HVAC, PV/inverter, storage/BMS, and EVSE
accepted; infrastructure remains the required follow-on. This is typed 0.7
documentation only. It creates no semreg runtime, native driver, gateway,
Portal UI, Home Assistant entity, deployment, hardware qualification, live
action, 0.8 IR, or code generation. The version rule of
[api/README.md](../../README.md#version-rule) applies, including its rule for
in-place changes until the 0.7 release.

Run `python3 scripts/validate_evse_pack_v1.py`,
`python3 scripts/test_validate_evse_pack_v1.py`, and `./scripts/check_docs.sh`.
