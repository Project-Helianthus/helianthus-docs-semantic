---
status: "Candidate VRF field dispositions for the accepted thermal pack."
---

# Gree VRF thermal field dispositions

This candidate review compares selected native Gree VRF register points with the
published [thermal pack](thermal-hvac-v1.md). It distinguishes an existing
read binding, an existing semantic shape that still needs a native binding, and
native evidence whose meaning or subject cannot yet be represented faithfully. Its scope is
the 0.7 VRF thermal field issue, with related points named only where needed
to explain an existing binding.
A setting statement is separate from the observed result of a command. This
review grants no route, operation or hardware verification. The
[machine-readable dispositions](thermal-vrf-field-dispositions-v1.json)
pin both sources and list each covered native point.

## Sources

The [native dictionary](https://github.com/Project-Helianthus/helianthus-docs-canbus/tree/45329c2e97503574b1926188f0685ab32e0f61c4/protocols/gree/dictionary)
defines the register coordinates, value types and native enumerations. The
[read binding](https://github.com/Project-Helianthus/helianthus-canbusreg/blob/afe6e0b680762b178796c0029b3431dc3e9c87b9/driver/rows/gree/read.go)
and [unbound read operands](https://github.com/Project-Helianthus/helianthus-canbusreg/blob/afe6e0b680762b178796c0029b3431dc3e9c87b9/driver/rows/gree/unbound.go)
record the native owner's existing semantic decisions. The driver's
[SemReg pin](https://github.com/Project-Helianthus/helianthus-canbusreg/blob/afe6e0b680762b178796c0029b3431dc3e9c87b9/go.mod)
already includes the [typed electrical fields](https://github.com/Project-Helianthus/helianthus-semreg/blob/070f2c912fc6/semreg/v1/packs/thermal/union_gen.go)
that the unbound row diagnostics still describe as missing.

## Indoor unit

The point identifiers below use the dictionary's flattened bit coordinates.
For example, bit 4 in container `1f:00` has the point coordinate `1f:04`.

| Native point | Disposition |
| --- | --- |
| `1f:00` bit 0 | Existing terminal-unit power shape `thermal.status.terminal_unit_power`. The current mode binding consumes the bit as evidence on the same indoor unit. A standalone power publication still needs its own native binding. |
| `6f:00` bit 0 | Native power setting. The existing effective-mode row names this point and `71:00` as its native settings. Keep the setting distinct from the observed power bit. The native write can change neighboring bits whose post-write effect is unspecified. |
| `21:00` | Existing terminal-unit mode binding `thermal.mode.terminal_unit` for cooling, dry, fan-only and heating. Same-unit observed power off supplies the off state. Missing power or unmapped native symbols withhold the semantic value and keep the raw symbol. |
| `71:00` | Native requested mode and a setting target of the existing `21:00` binding. Its enumeration differs from effective mode, including separate Auto and auxiliary heating meanings. The association does not establish a one-to-one correspondence between the codebooks. |
| `21:01`, `71:01` | The pack has fan speed step and fan speed step setting on a fan subject. The effective and setting codebooks differ, with stop, automatic and multiple extra speeds. Retain the native codes pending an exact fan subject and a per-codebook step correspondence. |
| `21:02`, `21:03`, `71:02`, `71:03` | The pack's louver position has one terminal-unit symbol and no axis. Keep the two axes and the distinct effective/setting codebooks as native evidence. The reported conflicts remain unresolved. |
| `1e:00` bit 0 | Existing terminal-unit fault binding `thermal.status.terminal_unit_fault`. The separate system fault binding uses `1e:51` and its non-halt fault dependency. |
| `1f:04` | Existing terminal-unit operation binding `thermal.status.terminal_unit_operation`. This indicates active or idle operation, without claiming a measured capacity. |
| `20:09` | Existing zone humidity binding `thermal.measurement.humidity`. The accepted zone descriptor already carries it as a ratio. The row selects between this coordinate and the separate `20:18` source by configuration. |

## Outdoor unit and system

| Native point | Disposition |
| --- | --- |
| `20:50` | Existing system outdoor-air temperature binding `thermal.measurement.outdoor_air_temperature`. |
| `21:51` | Existing system mode binding `thermal.mode.system` for off, cooling, dry, fan-only and heating. Keep the heat-recovery and mixed modes in native evidence. Mode alone establishes no system action. |
| `28:89` | Native frequency in hertz. The compressor speed field measures mechanical rotation, and the native owner lacks a statement that this register reports shaft rate. |
| `14:04` | Native electrical power reported at a unit. The source lists it for indoor units and outdoor modules and leaves the direction unestablished. The thermal pack separates heat-generator `thermal.measurement.electrical_power` from signed fluid-side `thermal.measurement.thermal_power`. The released driver lists this point as unbound. The thermal field is present in its pinned SemReg catalog, but that does not establish an exact measurement point, direction or module subject. |
| `14:0c`, `14:10` | The native dictionary identifies module electrical energy and total electrical energy of the unit, respectively. The released driver lists both as unbound. The existing heat-generator consumption field has period qualifiers, and the native counter period and reset behavior are unspecified. Preserve the two counter scopes. |
| `31:85`, `31:87` | Native running and target capacity in per mille. The reference quantity is unspecified, so neither value establishes thermal power, a duty cycle or the system-level demand ratio. |
| `31:91`, `31:93` | Existing high- and low-side refrigerant-pressure bindings `thermal.measurement.refrigerant_high_side_pressure` and `thermal.measurement.refrigerant_low_side_pressure`. They require exact circuit identity. |
| `20:51`, `20:52` | Existing refrigerant condensing- and evaporating-temperature bindings `thermal.measurement.refrigerant_condensing_temperature` and `thermal.measurement.refrigerant_evaporating_temperature`. They require exact circuit identity and the native row's class admission. |
| `20:53`, `20:54` | Native average pressure codes carried in a temperature-domain representation. Keep the original value until an exact conversion table and pressure reference are established for that subject. |
| `32:50` to `32:58` | Native historical fault codes. A stored slot has no current active/clear meaning and is distinct from live terminal-unit and system fault flags. |

The admitted thermal pack already provides subjects, fields and types for the
existing bindings in this review, including the terminal-unit fault and
operation fields. The remaining rows each require native evidence or an exact
projection contract before an additive definition or route can be proposed.
