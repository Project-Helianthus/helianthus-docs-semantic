# Storage and BMS capability pack v1

`helianthus.pack.storage/v1` has exact PackRef `{id: "helianthus.pack.storage", version: "1.1.0"}` and is the accepted software-0.7 typed input over `helianthus.semantic.kernel/v1`. Its machine-significant catalog is [storage-bms-acceptance-vectors.json](storage-bms-acceptance-vectors.json). Version 1.0.0 is superseded and non-implementable for operations because it required a precondition that has no source in any implemented standard or device documentation; a normal `>=1.0.0,<2.0.0` range remains major-version compatible, while exact references use 1.1.0.

The companion [exact contract tables](storage-bms-contract-tables.json) fix each
field's kind, unit, dimension, optionality and bounded/unbounded shape; service,
relation, capability, operation, effect, and Portal tuples are fixed there
as well. They require admission, authority, exact route and current
generation before operation dispatch, then separate acknowledgement, readback,
terminal outcome, and applied effect confirmation.

For verified storage-only inverter placement, use the core graph's
[`relation.storage_system_inverter`](../graph.md#storage-only-inverter-placement).
The pack's `storage.relation.system_battery` continues to express battery
membership. The core `relation.storage_coupling` continues to express
electrical coupling. The placement adds no storage pack definition or native
write authority.

The table's `definition_index` is a complete kernel `DefinitionRef` index for
fields, services, capabilities, operations, and effect rules. Every reference
names `helianthus.pack.storage` version `1.1.0`; no owner or version is inferred
from a DefinitionID. Quantity bounds use kernel `Decimal` objects
`{coefficient, exponent10}`, never string or floating-point comparisons.

Each canonical field record declares optionality. State of charge and health are
ratios bounded from 0 through 1. Energy, capacity, pack voltage, cell-voltage
extrema, and admitted charge and discharge power limits have a minimum of 0 and an explicit
unbounded maximum. `storage.limit.charge_current` and `storage.limit.discharge_current` are `unit.ampere` on `storage.dimension.pack`, and both bounds are empty. Pack and cell temperatures are in kelvin with a minimum of 0,
absolute zero, and an explicit unbounded maximum. Pack current and pack power retain
explicit unbounded minimum and maximum because their native reference or sign is
not normalized by this contract. Symbol records carry their complete accepted set.

`storage.state.time_remaining` and `storage.state.time_to_full` are quantities in
`unit.second` on `storage.dimension.pack`: the time until the battery pack is
empty and the time until it is full. The Matter Power Source attributes
BatTimeRemaining and BatTimeToFullCharge state both in seconds. Neither value is
negative, and both bounds are empty. A value that a device does not publish
stays absent.

Ten facts carry what an electrical measurement of the battery pack states about
its accuracy, each on `storage.dimension.pack` and qualified by
`storage.dimension.measurement_type`, a symbol dimension with the same
seventeen measurement types as the PV inverter and the infrastructure meter.
`storage.accuracy.measured` is a boolean and `storage.accuracy.ratio_maximum`
is `unit.ratio`. Eight more carry the measured minimum, the measured maximum,
and the minimum and maximum of one accuracy range, one set for `active_current`
(`unit.ampere`) and one for `active_power` (`unit.watt`):
`storage.accuracy.measured_minimum_active_current`,
`storage.accuracy.measured_maximum_active_current`,
`storage.accuracy.range_minimum_active_current`,
`storage.accuracy.range_maximum_active_current`,
`storage.accuracy.measured_minimum_active_power`,
`storage.accuracy.measured_maximum_active_power`,
`storage.accuracy.range_minimum_active_power` and
`storage.accuracy.range_maximum_active_power`. The bounds of all ten are empty,
none has a default and none holds a declared value. The Matter field constraint
of `-2^62` to `2^62` limits the integer representation in the Matter unit and
is not a bound of the measured quantity. A value that a device does not publish
stays absent, and a value stated in a certification is a separate reference
and is never held in these facts. This pack does not publish an Accuracy
struct.

Limit operations use the complete kernel outcomes: `rejected`,
`failed_no_contact`, `acknowledged_unverified`, `applied`, `no_effect`,
`conflict`, and `indeterminate`. ACK without confirming current-generation
readback is `acknowledged_unverified`; unknown delivery is `indeterminate`.
Blind retry or route fallback is forbidden after a possible side effect or an
indeterminate outcome.

The catalog defines state of charge/health, pack voltage/current/power, the joule counters `storage.energy.charged` and `storage.energy.discharged`, the joule capacities `storage.energy.remaining`, `storage.energy.usable_capacity` and `storage.energy.nominal_capacity`, charge and discharge capacity, pack/cell temperature, cell voltage extrema, alarms/protection/warnings, operating state, and charge/discharge limits. Canonical units follow the [unit rule](../../README.md#unit-rule) and are SI: a ratio from 0 to 1 (`unit.ratio`), volt, ampere, watt, joule (`unit.joule`), ampere-hour (`unit.ampere_hour`), and kelvin (`unit.kelvin`). The rule's strict reading is a working reading, not yet confirmed by the project owner; that percent becomes a ratio from 0 to 1 and that ampere-hour is kept, so both capacities stay in ampere-hours, are decided by the project owner. A joule capacity is not derived from an ampere-hour capacity. A customary unit appears only at display, in a consumer, and a mapping gate states each conversion as an exact factor and offset with a `unit` loss. Missing data is unavailable evidence, never zero. Raw native bitfields and validity remain native evidence whenever a symbol is lossy.

Every signed storage quantity is positive while it charges, the direction of
`storage.interface.ac_power`, and negative while it discharges. Its sign
reference is `storage.relation.interface_supply`, for pack current and pack
power as for the interface, system, setpoint and configuration quantities
([graph EN-4](../graph.md#12-power-and-energy-the-subject-rule)). The driver
converts the source's convention with the source document as evidence. Where
the source states no direction, the value stays published with
`quality.reason.direction_unstated`.

System, battery, pack, module, cell, string, and inverter/charger interface remain separate FactKey dimensions and relation records. Aggregate fields retain native aggregation/reference/sign evidence; this pack never infers membership, a cell count, a sign from values, or an arithmetic aggregate.

Publication requires exact source epoch, current driver generation, exact semantic revision, and qualified active capability. Partial publication changes supplied valid fields only and preserves permitted last-known-good data. Withdrawal is explicit and generation-fenced; stale/unknown evidence cannot promote or authorize. Counter decrease never proves reset/wrap; native evidence is required.

The limit operation shapes are `storage.operation.set_charge_limit` and `storage.operation.set_discharge_limit`. Neither carries a status predicate: the seventeen storage operations declare only the four generic preconditions (current generation, qualified active capability, exact route, admitted authority). A caller-supplied Precondition on either limit operation is validated by the generic kernel rule.

For `storage.operation.set_charge_limit` and
`storage.operation.set_discharge_limit`, a qualified capability may publish
explicit empty instance `constraints: []` or a scalar instance constraint on
the limit. The scalar follows the
[kernel rule](../kernel.md#constraints-on-a-value-that-the-operation-sets): it
records what was observed, and a request with another value is admitted. The
current-generation setting owner validates the writable range, and the request
still supplies a typed watt argument. A value outside an applicable bound
declared on the chosen route is `rejected` before dispatch. The device's
observed setting is a fact about its current value. The owner checks the
device's active limits when applying a new request. The
[acceptance vectors](storage-bms-acceptance-vectors.json) cover both forms,
with a new value over a published limit as an admitted case.

The qualified-current `storage.capability.read.interface` covers `storage.limit.charge_power` and `storage.limit.discharge_power`. Through that capability, `storage.portal.read.interface` exposes those two fields. An exact qualified native route, capability, generation, and authority are required before dispatch. ACK, readback, and terminal outcome remain separate. `applied` needs exact current-generation readback. No generic contactor, enable/disable, balancing, firmware, reset, or raw native write is published.

Control of Battery also admits `storage.operation.set_ac_power`, `storage.operation.set_dc_power` and `storage.operation.set_pcc_power`. Each keeps its power argument and the ordered parameters `storage.setpoint.active` and `storage.setpoint.duration`. Sections 2.6.1.1 and 2.6.2.1 and scenarios COB-005/1, COB-005/2, COB-006/1 and COB-006/2 state that an eeBUS scenario may omit validity duration, a supplied duration starts counting at receipt, including while the setpoint is inactive, and a duration that reaches zero deactivates the setpoint. The omitted duration and the explicit zero are distinct records. Neither is a command execution deadline. `storage.capacity.remaining` and `storage.capacity.full_charge` stay `unit.ampere_hour` with `storage.capacity.charge` and `storage.capacity.discharge`. No joule value is derived from an ampere-hour capacity without a stated voltage. A verification level recorded beside an element blocks nothing. No element is marked sensitive or hidden.

Projection loss covers native enum/bitfield, precision/range, cell/module topology, signed direction, aggregation/reference, counter reset/wrap, unavailable fields, conflicts, extensions, and unsupported operations. Portal consumes promoted read facts and current admitted operations; it cannot define truth, routes, authority, or lifecycle.

Inputs are semantic docs `346cda9b675a03a7d1a8c886a3467eab84ce8fb2`, semreg projection `cc9b324225e945598128eeabe977e7fa0af6dc93`, CAN docs/registry `665a5f22f78c349b5e3063bda158af250a3f44b6` / `f7faed93c81332c0878fc1c12feca1c86d1475a8`, RS-485 docs/registry `c9d37b7f7cd5ebc6c4125565648a7deb094aaa7a` / `8ff4076ceacc61592798f10cd8a4a81cc13f1592`, eeBUS ledger `28199bfebed14935fef4cbcf3c4f425fb15213ea`, and Matter draft `29b4768a513cf566011ab8cd60df1bc495204953`.

The selected Growatt CAN V1.04 read mapping is `qualified` with
`declared_by_specification`. It has no recorded physical verification
(`physical_qualified=false`) or control route. The configured driver stages
the source-defined storage candidates through SemReg.
[CAN V1.04 field bindings](https://github.com/Project-Helianthus/helianthus-canbusreg/pull/113)
and [managed publication](https://github.com/Project-Helianthus/helianthus-canbusreg/pull/228)
state that boundary.

Growatt 1xSxxP RS-485 has a typed acquisition and SemReg publication
entry point. The candidate record still lacks ordinary managed factory
registration for that selected instance. The earlier gateway composition
is separate from that handoff.
[Released storage publisher](https://github.com/Project-Helianthus/helianthus-modbusreg/blob/8ff4076ceacc61592798f10cd8a4a81cc13f1592/driver/storage/growatt_native.go)
[Managed factory issue](https://github.com/Project-Helianthus/helianthus-modbusreg/issues/539)

The eeBUS mapping is `qualified` with `declared_by_specification` from [the declared native revisions](https://github.com/Project-Helianthus/helianthus-docs-eebus/blob/28199bfebed14935fef4cbcf3c4f425fb15213ea/protocols/eebus-normative-source-ledger.md).
The [eeBUS inbound mapping gate](../mappings/eebus-inbound-v1.md) declares the
BatterySystem observations on the storage system. It records the AC
direction rule of each row and does not infer a battery-pack terminal direction from
system measurements. Matter remains a design input for rows without a selected
runtime mapping. Control requires a separate scoped operation.

The five-domain catalog has thermal/HVAC and storage/BMS accepted, PV/inverter in exact-HEAD review, and EVSE/infrastructure follow-ons. This is typed 0.7 documentation only: no IR/codegen, runtime, driver, gateway, consumer, deployment, or live behavior, and no live authority. Run `python3 scripts/validate_storage_bms_pack_v1.py`, `python3 scripts/test_validate_storage_bms_pack_v1.py`, and `./scripts/check_docs.sh`.
