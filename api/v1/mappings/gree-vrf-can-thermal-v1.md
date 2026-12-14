---
status: "Partial read-only correspondence for five managed Gree VRF CAN points."
---

# Gree VRF CAN thermal correspondence

`thermal.mapping.gree.vrf` describes five read-only correspondences to
`helianthus.pack.thermal` 1.0.0. The [mapping record](gree-vrf-can-thermal-v1.json)
and its offline checks use the existing [thermal pack](../packs/thermal-hvac-v1.md)
and [element catalog](../element-catalog-v1.json). This document adds no pack
definition, write operation, plane assignment, runtime or acceptance vector.
It leaves existing MCP and GraphQL contracts in place.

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
- SemReg's family-level acceptance remains under
  [helianthus-semreg#89](https://github.com/Project-Helianthus/helianthus-semreg/issues/89).
- Gateway integration and publication acceptance remain under
  [helianthus-gateway#1535](https://github.com/Project-Helianthus/helianthus-gateway/issues/1535)
  and [helianthus-gateway#1536](https://github.com/Project-Helianthus/helianthus-gateway/issues/1536).
