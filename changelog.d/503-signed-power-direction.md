---
status: "unreleased change record"
---
Each signed power, current and power factor element has one
[positive direction](../api/v1/graph.md#12-power-and-energy-the-subject-rule),
the same for every source: into the premises for a grid connection, out of the
inverter for generation, charging for storage, and into the vehicle for a
charger. The driver converts its source, and a source that states no direction
is published with `quality.reason.direction_unstated`. The catalog has no
`native_convention`, and gains the `supplies` definition
`evse.relation.connector_supply`. The
[Matter 1.6.1 target](../api/v1/targets/matter-1.6.1-v1.md) names one factor for
each signed row, -1000 for the alternating current power of an inverter, and
the [eeBUS target](../api/v1/targets/eebus-spine-1.3.0-v1.md) names the energy
direction of each cited row. No version is raised.
