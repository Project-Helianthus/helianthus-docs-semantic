---
status: "adoption contract under `helianthus.gateway.eebus-projection/v1`,\npre-1.0 and not stable before Helianthus 1.0. The\n[machine-readable descriptor](eebus-spine-1.3.0-v1.json) is the eeBUS SPINE\n1.3.0 target. It records fact-table citations and does not emit a datagram\nor allocate an entity."
---

# eeBUS SPINE 1.3.0 projection contract v1

Status: adoption contract under `helianthus.gateway.eebus-projection/v1`,
pre-1.0 and not stable before Helianthus 1.0. The
[machine-readable descriptor](eebus-spine-1.3.0-v1.json) is the eeBUS SPINE
1.3.0 target. It records fact-table citations and does not emit a datagram
or allocate an entity.

## Evidence and model identities

The target is `eebus.spine` revision 1.3.0. The contract is
`helianthus.gateway.eebus-projection/v1`, status
`adoption_projection_contract_pre_1_0`, mapping revision 1.

Source-model inspection is **Hypothesis**. The inspection basis is the
fact-table scenario, feature, function and conversion cells. Requirement
text is not copied. Execution is **Unknown**. Standards equivalence is
**Unknown**. A cited row records target equivalence **Hypothesis**.

A public document is cited by name and revision. A restricted use case is
cited by its name, its revision and its scenario identifier, as the fact
tables record them. Requirement prose is not copied. SPINE is cited by the
name SPINE and revision 1.3.0, together with the clause numbers the source
states, only when that source names this revision. The file-level target
version stays 1.3.0.

The descriptor does not ship a node, pair devices, emit a datagram,
allocate an entity, certify a product, claim conformance, claim a live
device, or claim a physical result. It does not copy use-case requirement
text. The two draft use cases excluded by the publication rule are not
cited.

The projection contract is owned by
Project-Helianthus/helianthus-docs-semantic. Kernel and packs are owned by
Project-Helianthus/helianthus-semreg. The runtime implementation is owned
by Project-Helianthus/helianthus-eebusreg.

## Accounting and admission

The roster is derived from the [element catalog](../element-catalog-v1.json):
one row for every fact, capability, operation, service, relation definition
and event owned by an accepted pack. Core-owned elements, dimensions,
effect rules and presentations are not requested. Rows sort by exact pack
ID, pack version, item ID and item version. Kind is part of row identity.

Each fact, capability, operation and relation row preserves its typed
kernel-v1 request and exact snapshot and revision binding. Fact rows keep
their canonical runtime FactKey dimensions, read from the catalog subject.
A service or an event is not a kernel-v1 requested item, so its `requested`
member is null. A relation row keeps the catalog core type and, when the
catalog states one, the medium.

A row whose fact-table eeBUS cell is empty is `unknown` with reason
`eebus.unmapped.v1` and has no target. A catalog element with no fact-table
eeBUS cell is unknown the same way. A cell that names only a Matter device
type or cluster element is unknown the same way. A cited row uses reason
`eebus.cited.v1`.

A citation may name use cases, scenario identifiers, SPINE features,
functions, keys, one stated parameter, entity types, scopes and a unit
conversion. A unit conversion is recorded only when the source states the
native unit, the power-of-ten scale, the scale used when the scale is
absent, and the canonical unit. The algorithm is
`number_times_ten_to_scale`. A factor is recorded only when the source
states a whole number of joules per watt-hour and the canonical unit is
`unit.joule`. A source that leaves the conversion or the scale undeclared
omits the conversion. No factor, offset or rounding is invented.

## Events

Each event row has an `event` member with the service, trigger, condition,
symbols, payload and origin of the catalog event. A symbol is one of its
trigger fact. An event row is cited, or unknown, by the same rule as a fact row.

| Catalog event | Condition and symbols of the trigger | Citation |
| --- | --- | --- |
| `evse.event.ev_connected` | `evse.status.connection` entered `connected` | EV Commissioning and Configuration V1.0.1, EVCC-sc1 |
| `evse.event.ev_not_detected` | `evse.status.connection` entered `disconnected` | EV Commissioning and Configuration V1.0.1, EVCC-sc8 |
| `evse.event.rfid` | `evse.session.rfid_token` changed | `Identification.userRfidTag` |
| `energy.event.heartbeat_lost` | `energy.heartbeat.status` entered `timeout` | LPC-031, LPP-031 |
| `energy.event.failsafe_entered` | `energy.limit.state` entered `failsafe` | LPC-021, LPP-021 |

The LPC scenarios are those of Limitation of Power Consumption V1.0.0 and the
LPP scenarios those of Limitation of Power Production V1.0.0. The two energy
events have origin `derived`. `evse.event.energy_transfer_started`,
`evse.event.energy_transfer_stopped`, `evse.event.fault`, the events
`energy.event.power_adjust_start`, `energy.event.power_adjust_end`,
`energy.event.paused` and `energy.event.resumed`, and the events
`thermal.event.dhw_boost_started` and `thermal.event.dhw_boost_ended` have no
eeBUS citation. Their Matter events are in the
[Matter 1.6.1 target](matter-1.6.1-v1.md).

The trigger of the two transfer events, `evse.status.state`, is cited from
EV Commissioning and Configuration V1.0.1: the connection from scenario 1
(EVCC-sc1) and the operating state from scenario 7 (EVCC-sc7).

## Direction of signed values

A signed electrical power, current or power factor is taken with the sign of
its catalog element ([graph EN-4](../graph.md#12-power-and-energy-the-subject-rule)).
Its cited row carries `target.direction`: the element's `sign_reference` and
the `positive_energy_direction` under which the value keeps its sign. It is
`produce` for the inverter, its phases and the photovoltaic system, and
`consume` for the grid connection, loads, storage and the charger, and for the
power of an energy manager and of a heat generator. Under the
opposite direction the value is negated. SPINE 1.3.0 defines the two
directions for energy and also for power and current (§3.10.1.14), and reads
an omitted direction on an Electrical Connection description as `consume`. A
value with `quality.reason.direction_unstated` is therefore not emitted as a
directed value: `target.direction.unstated` is `not_emitted`. The value stays
published in the semantic facts. A use case that fixes one direction takes the
converted value in that direction.

The power of an energy manager's appliance, of its power series and direct
control, and of a heat generator is positive for power that is taken. Its cited
row states the factor from the value that the use case or function defines:

| Element | Cited by | Factor |
| --- | --- | --- |
| `energy.esa.minimum_power` | MOI-063a, charge power; MOI-065a, discharge power | MOI-063a × 1; MOI-065a × -1 |
| `energy.esa.maximum_power` | MOI-063b, charge power; MOI-065b, discharge power | MOI-063b × 1; MOI-065b × -1 |
| `energy.series.slot_power_nominal`, `slot_power_minimum`, `slot_power_maximum`, `slot_adjustment_minimum_power`, `slot_adjustment_maximum_power` | TimeSeries slots of CEVC, OHPCF, PODF and POEN | × 1 |
| `energy.direct_control.power` | DirectControl activity list | × 1 under `consume`, × -1 under `produce` |
| `thermal.measurement.electrical_power` | MPC-011 | × 1 |

- `target.direction.factor`, `scenario_factors` and
  `description_direction_factors` hold these factors.
- The direct control direction is the one that
  `energy.direct_control.positive_energy_direction` states. Where it states
  none, the value has no stated direction.
- The fact table cites the discharge scenarios beside the charge scenarios for
  the minimum and the maximum. A discharge power is negative on the signed
  axis, so which of the two bounds each scenario supplies is not settled:
  `bound_assignment` is `unknown` on both rows, and no bound is taken from
  them until it is settled.
- `energy.esa.adjustment_minimum_power`,
  `energy.esa.adjustment_maximum_power` and `energy.esa.requested_power` have
  no cited row and no factor.
- The eight quantities whose unit the Matter text states have no cited SPINE
  row. Their rows stay `unknown`, and this target converts none of them.

## Row accounting

Each row has one irreversible policy loss. A cited row records that the
citation does not emit a SPINE datagram or allocate an entity. An unknown
row records that no SPINE feature, function, entity, scenario or datagram
is created.

The historical Matter 1.7 ledger is unchanged.
No pack version is raised.

`python3 tests/test_eebus_target.py` checks the roster, the citations, the
empty-cell rule and this page.
