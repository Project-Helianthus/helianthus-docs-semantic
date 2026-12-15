---
status: "Partial read-only correspondence for five managed Gree VRF CAN points, the indoor-unit fault bit and configured indoor air supply."
---

# Gree VRF CAN thermal correspondence

`thermal.mapping.gree.vrf` describes five read-only correspondences and
configured indoor air supply using `helianthus.pack.thermal` 1.0.0.
The [mapping record](gree-vrf-can-thermal-v1.json)
and its offline checks use the existing [thermal pack](../packs/thermal-hvac-v1.md)
and [element catalog](../element-catalog-v1.json). This document adds no pack
definition, write operation, plane assignment, runtime or acceptance vector.
It leaves existing MCP and GraphQL contracts in place. The
[terminal-unit fault](#terminal-unit-fault) is a sixth, separate member of the
record and leaves the five correspondences unchanged.
The [resource identity section](#resource-identity-and-relationships) states
the graph hand-off for the observation subjects and the configured relation.

## Managed records

Use the managed driver's native point members from the native documentation
snapshot cited below. Scope each member to its exact interface instance and
local name
`point.<family>.<unit>.<type>.<coordinate>.<kind>`. Keep `data` and
`addressed_data` distinct. Unit is the native register address, type is the
register type, and coordinate is the zero-padded byte offset for these
`byte` members. Keep the receive generation with the observation. Unit
address, class and member coordinates supply native evidence. Resolving
equipment, zones and their relationships is tracked in [#69](https://github.com/Project-Helianthus/helianthus-docs-semantic/issues/69).

Consume the decoded native `value` with its dictionary `unit` and retain
the `raw` bytes separately. For example, `20:00` decodes the synthetic byte
123 to 23 °C. `73:00` decodes the synthetic word 230 to 23 °C. Apply the
thermal conversion to 23 °C in each case. The presentation value is a
separate member. The candidate `can.v1.read` wrapper is specified separately
from the managed member and its deployment is outside this correspondence.

## Correspondences

| Native point | Semantic target | Required placement | Exact example |
| --- | --- | --- | --- |
| `20:00` indoor ambient air temperature | `thermal.measurement.air_temperature` in `unit.kelvin` | Configured indoor unit and its declared zone | 23 °C + 273.15 = 296.15 K |
| `73:00` temperature setpoint observation | `thermal.setpoint.temperature_setpoint` in `unit.kelvin` | Configured indoor unit and its declared zone | 23 °C + 273.15 = 296.15 K |
| `20:09` relative humidity | `thermal.measurement.humidity` in `unit.ratio` | `humidity_sensor_zone` for this unit and point | 56 % / 100 = 0.56 |
| `20:18` wired-remote humidity | `thermal.measurement.humidity` in `unit.ratio` | `wired_remote_humidity_zone` for this unit and point | 42 % / 100 = 0.42 |
| `31:85` own-module running capacity in per mille | `thermal.status.heat_generator_operation` symbol `thermal.status.heat_generator_operation.active` | Configured outdoor module | 1 ‰ establishes active module operation |

The zone fields have subject kind `resource.zone` and dimension
`thermal.dimension.zone`. The module status has subject kind
`resource.heat_generator` and dimension `thermal.dimension.heat_generator`.
Each dimension names the resolved resource for that fact. The driver admits
humidity with decoded device class and exact measurement placement. A
generic `zones` air-supply association alone supplies neither humidity
placement. One humidity declaration supplies only its own point. If both
sources measure the same zone, keep their observations and evidence
independent.

A strictly positive capacity is the basis for the module's `active` symbol.
Zero supplies no operation fact, including `idle`. Keep the original value
in per mille. The reference capacity remains unknown, so the value supplies
no thermal power, duty cycle, demand ratio or system-wide operation status.

## Provenance and withholding

Retain the native member, generation, raw bytes, decode, unit, validity and
receipt evidence. Keep the receipt in its original time domain and retain
the evidence for the chosen subject and source priority. Both humidity
observations carry their own configured zone association evidence
(`evidence.configuration.gree_humidity_zone`). The temperature and
`20:09` correspondences use `OriginNativeObservation` and
`AssertionObserved`. Only `20:18` and `31:85` add the specific public
`native.can/v1` certification from `driver.canbusreg`. For `20:18` the
declaration locates the wired remote in the installer-declared zone. For
`31:85` the declaration establishes module operation above zero. Both
retain their native evidence and receipt with `OriginDeclared` and
`AssertionInferred`.

Require a complete, good observation for the selected member and current
receive generation. Withhold semantic output for absent, incomplete,
ambiguous, stale or invalid evidence, unresolved placement, or values
outside the thermal field's bounds. The setpoint range is 223.15 through
423.15 K, inclusive. Keep native evidence when available. An absent input
supplies no default value. Partial updates preserve unrelated good evidence
and the native provider's last complete point and receipt, subject to its
existing validity and generation fences. A fenced point supplies no fresh
semantic observation.

## Resource identity and relationships

The mapping record's `graph` member applies the hand-off of
[graph contract section 15](../graph.md#15-hand-off-from-native-owners) to the
resource kinds named by the five observations and the air-supply relation.
The member is required.
`scripts/mapping_gate_graph_rules.py` checks it against the current
[element catalog](../element-catalog-v1.json), and the Gree validator compares
it with the published hand-off. A missing `graph` member fails this validator.
The shared checker reports a missing member only as `graph_not_stated`.

| Kind | Anchor class | Anchor basis and source | Scheme | Parent kind |
| --- | --- | --- | --- | --- |
| `resource.zone` | `function` | `operator_slot`, source `operator_label` | none listed | none stated |
| `resource.heat_generator` | `equipment` | `operator_slot`, source `operator_label` | none listed | none stated |
| `resource.terminal_unit` | `equipment` | `operator_slot`, source `operator_label` | none listed | none stated |

The `zones`, `humidity_sensor_zone` and `wired_remote_humidity_zone`
associations resolve to `resource.zone`. `module_anchor` resolves to
`resource.heat_generator`. For a decoded indoor unit, the configured
`GreeUnit.Anchor` is the equipment slot for `resource.terminal_unit`
(`equipment_anchor` in the mapping record). The gateway allocates each
`ResourceID` from the anchor key, as
[graph contract section 6.3](../graph.md#63-allocation-identification-schemes-and-what-can-be-detected)
states. The key is the kind, the absent parent and the slot text that the
installer's configuration declares. A native observation is evidence for the
resource and is not an allocation. The CAN interface instance, the unit
coordinate, the position of an entry in a slot collection, the display label,
the retained opaque identifier partition and the decoded device class never
enter the key. None of them alone identifies a zone or equipment, or proves
membership of a system or a thermal circuit. A declaration that names a parent
supplies no resource here, because this record states no parent kind. Two
humidity associations that name one zone slot refer to one zone. Each keeps
its own point, receipt and configuration evidence.

The `graph.selectors` member lists the four interpretation selectors this
record uses: interface instance, unit coordinate, decoded device class and
receive generation. All four are classified as provenance. The native owner
has not classified any of them as identity evidence.

### Configured indoor air supply

The managed Gree VRF CAN driver (`native.can/v1`) admits this edge for a
configured unit whose class has decoded as indoor and whose own `zones`
list explicitly names a zone and supplies a non-empty basis. The configured
unit coordinate associates the decode with the equipment anchor. The driver
validates the configuration, including valid anchor and zone tokens, unique
unit coordinates and equipment anchors within the instance, and no repeated
zone within one unit. It can publish the terminal unit as soon as the
configured anchor has an indoor class, even before a zone is declared.
Each valid `zones` entry supplies the zone resource and an edge from the
terminal unit to that zone. A missing class, a non-indoor class, or a missing
or invalid declaration supplies no air-supply edge.

The edge uses `thermal.relation.air_supply` 1.0.0 with basis class
`configuration`, operator origin, and `evidence.configuration.gree_zone`
for the unit's declaration. Both endpoints are current resources with
operator-slot anchors and their own configuration evidence. The driver
constructs the endpoint references with `GreeEquipmentKey` and `ZoneKey`
in the configured bridge and driver instance scope. The historical
`thermal-system` segment of the driver's zone reference names a
`resource.zone` here. The relation instance names both endpoints by
`ResourceID`. Two indoor units with distinct equipment slots and the same
zone slot in that scope supply two edges to one zone, as permitted by the
catalog's many-to-many definition. Optional source priority and setting
ownership serve their separate read and setting roles.

The driver's `qualified` link state records admission of the declared edge.
The [graph validity rules](../graph.md#73-rules) require current endpoints
and govern withdrawal of the configured relation. Observation generation and
point validity continue to govern fresh observations. A bus address,
interface, display label, module state, or observed temperature cannot supply
the edge. A `humidity_sensor_zone` or `wired_remote_humidity_zone`
declaration can place its own measurement in a zone, including the same zone
used by an air-supply declaration. Each humidity declaration independently
leaves air supply unknown.

### What stays unknown

The [native evidence](https://github.com/Project-Helianthus/helianthus-docs-canbus/pull/75)
(section **What one interface establishes**, see the references) grades these questions as Unknown: whether one interface carries one system,
whether an outdoor module's values belong to a system or to a refrigerant
circuit, how an indoor, hot-water or tank unit relates to a system or circuit,
and whether any field is a stable unit token. It grades the unit that supplies
system aggregates as a Hypothesis. The `identity` member records these grades.
For endpoints known independently without an explicit valid air-supply
declaration, section 15 still applies. The resources stay distinct and the
relation stays unknown.

- `graph.relations` lists the configured indoor air-supply path and permits no
  absence statement for either endpoint. `graph.relayed`, `graph.joins` and
  `graph.aggregates` are empty.
- `relation_dispositions` lists every catalog relation that can name one of
  the published kinds. Air supply is `configured_if_declared` within the
  stated scope and `unknown_not_absent` otherwise. All other listed
  relationships remain `unknown_not_absent`. The validator derives the list
  from the catalog, so a later relation naming a published kind needs a
  disposition.
- Module state stays module state. The `31:85` status describes the one
  configured module and states nothing about a system, a circuit or another
  module.

## Terminal-unit fault

The managed read table maps one further native point to the terminal unit. The
mapping record keeps it in its own `terminal_unit_fault` member, apart from the
five `rows`, because it names a configured equipment anchor and no zone.

| Native point name | Native point | Signal | Semantic target |
| --- | --- | --- | --- |
| `indoor_unit_fault` | `1e:00` bit 0, member type `1e`, coordinate `0000`, kind `bit` | `IDUTotalSta`: set reads `Error`, clear reads `Normal` | `thermal.status.terminal_unit_fault` |

The set bit selects `thermal.status.terminal_unit_fault.present`. The clear bit
selects `thermal.status.terminal_unit_fault.clear`. The native point name and
the signal come from the typed-point and dictionary documents cited below. The
fact, its two symbols and the dimension `thermal.dimension.terminal_unit` come
from the existing thermal pack and element catalog. The managed read table
supplies the same two symbols for the point. The mapping record states
`OriginNativeObservation` and `AssertionObserved`, with no certification
statement, because the native signal is read as stated.

The observation reaches the subject kind `resource.terminal_unit` through the
`equipment_anchor` association. The configured `GreeUnit.Anchor` is the slot
text, as the [resource identity section](#resource-identity-and-relationships)
states. Evaluate it with an exact observation and four conditions:

- The member is the exact `point.<family>.<unit>.1e.0000.bit` of the current
  interface instance, and its receive generation equals the current one. A
  generation that differs supplies no fresh value.
- The decoded device class is `indoor`, on the observation and on the
  configured unit. Another or an unresolved class supplies no value.
- The configured unit has a valid equipment anchor, and that unit is the one
  whose interface instance and coordinate the observation carries. A record from
  another unit's coordinate, or from the same coordinate on another interface
  instance, never reaches this anchor. The unit coordinate and the interface
  name never stand for the anchor.
- The `<unit>` segment of the member is the seven-bit native address as two
  lowercase hexadecimal digits, `00` through `7f`, without a prefix. Match it
  literally. A malformed string, such as an unpadded `8`, an uppercase digit,
  `80` or a name that is not an address, supplies no value even when the
  record, the scope and the equipment repeat it. It is never normalised or
  converted into a configured anchor.
- The point has complete, good evidence with its decoded value, its enumeration
  label and its receipt. The retained container byte carries the bit. A bit
  that is clear in a byte whose other bits are set reads `clear`.

The managed factory also needs a declared source priority for the unit. It
takes that priority from the unit's declared zone priorities and publishes none
when they are absent or differ. This is a source-priority condition. The fault
is not placed in a zone, and the declaration is not an air-supply basis for it.
A missing priority supplies no value.

Absent data, an absent point, a stale generation, a wrong or unresolved class
or a missing equipment anchor each withhold the fault. The previous good
evidence of unrelated points stays as the
[provenance and withholding](#provenance-and-withholding) section states.

The value stays the one reported by the reporting indoor unit:

- Do not derive it from another error flag. `system_fault_with_shutdown`,
  `system_fault_without_shutdown`, `system_fault_unrecoverable` and
  `system_fault_recoverable` are four separate system flags at their own
  coordinates. The other bits of the container never supply it. The native
  dictionary states that the bit is not defined as the combination of every
  fault bit.
- Do not attach it to a zone. A zone declaration, a humidity declaration and
  the air-supply relation never carry it.
- Do not turn it into a system alarm. `thermal.status.fault` and
  `thermal.status.heat_generator_fault` take no value from it, and it states
  nothing about a system, a circuit or another unit.

An indoor unit that reports a clear bit supplies `clear` for that unit alone.
It does not supply `clear` for any aggregate. An absent point supplies no
default.

## Evidence and open work

The correspondence is proven by the managed bindings and offline examples
for the documented inputs. Physical qualification and full-family
acceptance remain outside that evidence. A contradictory point definition,
different managed conversion or incompatible thermal contract would
invalidate the affected row.

For each reference, open the resulting `main` revision from the pull request's
merge event. Browse the file tree at that revision and resolve the listed
paths from the repository root.

- Native point contract and dictionary. Use the **Managed driver native point members**
  section of `protocols/gree/gree-vrf-receive-provider.md` and the entries
  under `protocols/gree/dictionary/` in the tree produced by the
  2026-12-14 merge at 19:22:01 UTC. [Native documentation PR #92](https://github.com/Project-Helianthus/helianthus-docs-canbus/pull/92).
  See also [native contract issue #64](https://github.com/Project-Helianthus/helianthus-docs-canbus/issues/64)
  and [native documentation PR #89](https://github.com/Project-Helianthus/helianthus-docs-canbus/pull/89).
- Native identity and system-membership statements: section **What one
  interface establishes** of `protocols/gree/vrf-canbus.md`, read in the tree
  produced by the 2026-11-22 merge at 14:11:09 UTC of
  [native documentation PR #75](https://github.com/Project-Helianthus/helianthus-docs-canbus/pull/75).
  That section was introduced by
  [native documentation PR #70](https://github.com/Project-Helianthus/helianthus-docs-canbus/pull/70)
  and is unchanged by later merges.
  Their open work remains under
  [native contract issue #64](https://github.com/Project-Helianthus/helianthus-docs-canbus/issues/64).
- Managed read bindings (`driver/rows/gree/read.go`), factory admission
  (`driver/can_factory_gree_instance.go`), publication tests
  (`driver/rows/gree/factory_publication_test.go`), and synthetic reads
  (`driver/rows/gree/testdata/reads.json`) use the tree produced by the
  2026-12-07 merge at 07:31:57 UTC. [Managed driver PR #298](https://github.com/Project-Helianthus/helianthus-canbusreg/pull/298).
- System graph and publication, remaining native points and mapping catalog
  disposition remain under [#66](https://github.com/Project-Helianthus/helianthus-docs-semantic/issues/66).
  The [VRF field dispositions](../packs/thermal-vrf-field-dispositions-v1.md)
  continue to track their existing field review.
- Canonical resource identity and relationships remain under
  [#69](https://github.com/Project-Helianthus/helianthus-docs-semantic/issues/69).
  The remaining full-family work is a native token for each unit, native
  system membership, and any relation between units, zones, systems and
  circuits. Each needs a native statement or an independent configuration
  before a relation, join or aggregate can leave unknown.
- SemReg's family-level acceptance remains under
  [helianthus-semreg#89](https://github.com/Project-Helianthus/helianthus-semreg/issues/89).
- Gateway integration and publication acceptance remain under
  [helianthus-gateway#1535](https://github.com/Project-Helianthus/helianthus-gateway/issues/1535)
  and [helianthus-gateway#1536](https://github.com/Project-Helianthus/helianthus-gateway/issues/1536).
- Configured air supply in the managed driver. In the tree produced by the
  2026-12-14 merge at 23:49:13 UTC, see `driver/can_factory_gree_instance.go`
  for `retainGree` class admission and `greeRecords` and `greeAirSupply`
  relation construction, `driver/can_factory_gree.go` for `GreeUnits.Validate`
  and `relationBasis`, and `driver/can_factory_identity_test.go` for the
  two-unit identity test. [Managed driver PR #306](https://github.com/Project-Helianthus/helianthus-canbusreg/pull/306).
- Terminal-unit fault: native point name `indoor_unit_fault`, signal
  `IDUTotalSta` and its set and clear labels. Use the typed-point and
  dictionary pages `protocols/gree/gree-vrf-can-typed-point-mcp-v1.md` and
  `protocols/gree/gree-vrf-can-dictionary.md`, and the entry for type `1e`
  under `protocols/gree/dictionary/`, in the tree produced by the 2026-12-15
  merge at 02:56:43 UTC. [Native documentation PR #96](https://github.com/Project-Helianthus/helianthus-docs-canbus/pull/96).
- Terminal-unit fault in the managed driver. The read table
  `driver/rows/gree/read.go` binds `1e:00` bit 0 to the indoor class and the
  terminal unit. The synthetic read `driver/rows/gree/testdata/reads.json`
  and the factory `driver/can_factory_gree_instance.go` supply the example and
  the class, equipment and priority admission. Read them in the tree produced
  by the 2026-12-14 merge at 23:49:13 UTC. [Managed driver PR #306](https://github.com/Project-Helianthus/helianthus-canbusreg/pull/306).
  The zone and module rows keep their earlier reference above. The synthetic
  read example covers the set bit. The clear case here follows the native
  `Normal` label and the managed read table's `clear` symbol.
- The system source, the remaining fault flags and the full-family work stay
  open under [#66](https://github.com/Project-Helianthus/helianthus-docs-semantic/issues/66).
  This correspondence adds no pack definition, no admission or release policy,
  no operation, no runtime change and no live qualification.
