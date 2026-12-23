---
status: "Proposed mapping decision"
---
# eBUS boiler flow-temperature limits

Both B509 settings belong to the individual Vaillant BAI boiler as a heat
generator (`thermal.dimension.heat_generator`). They cap its flow-temperature
setpoint for two distinct services, space heating and domestic hot water
(DHW) storage charging. The released thermal catalog has no matching fact or
managed operation for either ceiling. [Docs Semantic #416](https://github.com/Project-Helianthus/helianthus-docs-semantic/issues/416)

## Native evidence and supported values

| B509 setting | Boiler configuration role | Admitted inclusive input domain |
| --- | --- | --- |
| `0x0E04`, `maximum_heating_flow_temperature_setpoint` | Heating flow-temperature ceiling. The vendor correspondence labels it d.71. | 20–80 °C (293.15–353.15 K) |
| `0x0F04`, `maximum_dhw_flow_temperature_setpoint` | Flow-temperature ceiling while charging DHW storage. The vendor correspondence labels it d.78. | 30–80 °C (303.15–353.15 K) |

The public register map describes these as target-dependent candidates.
The vendor labels corroborate the two roles. The native map leaves
family-wide range and selector applicability unknown.

The source of the printed ranges is the
[boiler register page of helianthus-docs-ebus](https://github.com/Project-Helianthus/helianthus-docs-ebus/blob/main/protocols/vaillant/ebus-vaillant-b509-boiler-register-map.md#additional-read-candidates),
which quotes the device manuals. They print 40 to 80 °C for the heating
ceiling, and 50 to 80 °C or 55 to 80 °C for the DHW charging ceiling, with a
factory setting of 75 °C. The printed range depends on the model. The lower
ends admitted above, 20 °C and 30 °C, are wider than the printed ones. The
reply of a boiler to a value outside its own range is not documented.

The ranges above constrain writes. Reads decode the configured
ceiling independently of those input bounds. Both settings use signed
little-endian DATA2c in °C, with a 1/16 °C step and an unavailable sentinel.
The native writer truncates the Celsius input to the wire grid after its
own range check. For example, 55.1 °C becomes 55.0625 °C (328.2125 K). The
absolute kelvin grid is anchored at 273.15 K.
[Boiler register map](https://github.com/Project-Helianthus/helianthus-docs-ebus/blob/main/protocols/vaillant/ebus-vaillant-b509-boiler-register-map.md#additional-read-candidates),
[vendor name correspondence](https://github.com/Project-Helianthus/helianthus-docs-ebus/blob/main/protocols/vaillant/fixtures/b509-register-name-correspondence.csv),
[native writer](https://github.com/Project-Helianthus/helianthus-ebusreg/blob/main/driver/rows/native/b509_write_rows.go),
[native vectors](https://github.com/Project-Helianthus/helianthus-ebusreg/blob/main/driver/rows/native/b509_vectors_test.go)

The heating hook tries `0x0E04` first and selects `0xA500` only if a
decodable reply identifies that fallback after the primary read fails.
The selectors remain distinct in native evidence. Target-specific
applicability of `0xA500` is unknown beyond the existing hook behavior.
The DHW hook has a single selector. The native write requires an accepted
acknowledgement and a fresh matching readback of the encoded value from the
same boiler and selected register. The legacy `SetBoilerConfig` path also
requires live readback and only then publishes the normalized value. Missing
or mismatched readback leaves the effect unconfirmed. A retained good value
can still be useful as an observation with its original provenance and age.
[Native writer](https://github.com/Project-Helianthus/helianthus-ebusreg/blob/main/driver/rows/native/b509_write_rows.go),
[legacy setter](https://github.com/Project-Helianthus/helianthus-ebusreg/blob/main/driver/vaillant/owner/semantic_vaillant_boiler_config.go),
[legacy behavior vectors](https://github.com/Project-Helianthus/helianthus-ebusreg/blob/main/driver/vaillant/owner/semantic_behaviour_support_replies_test.go)

## Released catalog comparison

| Released contract | Subject and meaning |
| --- | --- |
| `thermal.limit.circuit_flow_temperature_maximum` and `thermal.operation.set_circuit_flow_temperature_maximum` | Maximum for an individual thermal circuit, such as the controller's B524 heating-circuit maximum. |
| `thermal.dhw.setpoint_temperature_maximum` | Bound on a keyed DHW temperature setpoint record on the DHW resource. Its record key identifies the setpoint whose value may be changed by `thermal.dhw.operation_set_temperature_setpoint`. |
| `thermal.setpoint.heat_generator_flow_temperature` and `thermal.operation.set_heat_generator_flow_temperature` | Active generator flow target. The subject matches the boiler but the operation changes the target itself. |
| `thermal.setpoint.dhw_temperature_setpoint` and `thermal.operation.set_dhw_temperature` | Requested DHW temperature. The source and effect concern the DHW target. |
| `thermal.measurement.heat_generator_flow_temperature` | Observed generator flow temperature. |

The controller's B524 system DHW flow ceiling (`0x0046`) also has its own
owner. A matching value or a hydraulic relation cannot establish identity
with the B509 boiler ceiling.
[Released element catalog](../element-catalog-v1.json),
[thermal pack](../packs/thermal-hvac-v1.md),
[B524 register map](https://github.com/Project-Helianthus/helianthus-docs-ebus/blob/main/protocols/vaillant/ebus-vaillant-b524-register-map.md),
[DHW role analysis](https://github.com/Project-Helianthus/helianthus-docs-ebus/blob/main/architecture/dhw-setpoint-semreg-cutover.md#native-roles-and-current-behavior)

## Managed contract for review

The [companion eBUSReg draft](https://github.com/Project-Helianthus/helianthus-ebusreg/pull/610/files)
includes the factory tests for these two native methods. See
`driver/ebus_factory_registry_test.go`, including
`TestEbusFactoryRegistersIndexedOperations` and
`TestEbusFactoryNumericBoilerMethodsFollowDeviceRoute`. The
[draft test run](https://github.com/Project-Helianthus/helianthus-ebusreg/actions/runs/47513751860/job/145654678268)
records the tested draft revision and the successful race suite.
The [released write inventory](https://github.com/Project-Helianthus/helianthus-ebusreg/blob/main/driver/vaillant/writes/testdata/pre_port_writes.json)
leaves the managed form unknown and supplies no typed argument. The
missing operand is the requested absolute ceiling quantity for the
identified boiler and service, with a canonical fact for the resulting
ceiling and a capability, operation and effect bound to that fact.

The smallest proposed contract keeps two independently readable ceilings
on the existing heat-generator subject. Each setter takes one exact kelvin
quantity and affects only its own ceiling. Bind each capability instance to
the qualified boiler setting owner and selector. For this mapping, accept
only values representable on the stated grid and within the per-setting
range. This proposed managed input rule keeps the requested quantity and
expected effect exact while preserving the legacy native normalization.

Use the [driver Session contract](../driver-contract.md) for admission,
route and revision fences. Confirm application with a fresh later
observation of the same ceiling, from the same owner and selected register,
correlated to the write and matching the expected encoded value. Preserve
delivery, acknowledgement and readback as separate evidence. Missing
readback leaves application unverified, and contradictory readback records
a conflict. Keep both managed routes unavailable until the definitions and
target-qualified bindings exist. A qualified source showing a different
owner, temperature role or grid would invalidate the corresponding mapping.
[Companion eBUSReg #578](https://github.com/Project-Helianthus/helianthus-ebusreg/issues/578)
