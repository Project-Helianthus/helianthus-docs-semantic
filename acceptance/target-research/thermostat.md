---
status: "research notes for Matter 1.6.1 thermostat, fan and occupancy clusters; no mapping is decided and no canonical target is written."
---

# Thermostat, fan and occupancy

Matter 1.6.1 cluster accounting for Thermostat, fan and occupancy. Identifiers, conformance, types and units are read from go-fabric@v0.22.2:parity/schema.json (revision 1.6.1, data model revision 21) and the generated cluster and device files cited below. Catalog elements are read from docs-semantic@de3a0b49535582ad51a0ec23011d3aebf9c04c76:api/v1/element-catalog-v1.json and semreg@69a9143a16a0e0b3d9d2c12e358b2aae5042ec89:fixtures/v1/element-catalog-v1.json. Canonical units are the `canonical_unit` field of docs-semantic@de3a0b49535582ad51a0ec23011d3aebf9c04c76:api/v1/pack-metadata-v1.json. Target rows are read from docs-semantic@de3a0b49535582ad51a0ec23011d3aebf9c04c76:api/v1/targets/matter-1.6.1-v1.json and docs-semantic@de3a0b49535582ad51a0ec23011d3aebf9c04c76:api/v1/targets/matter-1.6.1-v1.md. No mapping is chosen. No grade in this note is `exact`. Charge capacity stays `unit.ampere_hour` where the catalog defines it; `storage.capacity.remaining` and `storage.capacity.full_charge` are absent from the pinned catalog. A catalog canonical unit is written beside the Matter unit on each element row that names a catalog field.



Frozen views: docs-semantic `docs-semantic@de3a0b49535582ad51a0ec23011d3aebf9c04c76:`; semreg `semreg@69a9143a16a0e0b3d9d2c12e358b2aae5042ec89:`. go-fabric module `go-fabric` v0.22.2 (`README.md:29`). Matter revision stated by that module: 1.6.1 (`README.md:17`; `go-fabric@v0.22.2:docs/reference/glossary.md:319`; `go-fabric@v0.22.2:parity/schema.json:3`). `go-fabric@v0.22.2:parity/schema.json:2-7` also records `specificationVersion` 17170688, `interactionModelRevision` 12, `dataModelRevision` 21, `sourceCommit` `a commit id recorded in the cited file`. Each cluster file header below names the same matter.js commit `a commit id recorded in the cited file` and Matter 1.6.1.

Catalog status is presence in `api/v1/element-catalog-v1.json` at `docs-semantic@de3a0b49535582ad51a0ec23011d3aebf9c04c76:`. The semreg fixture `fixtures/v1/element-catalog-v1.json` at `semreg@69a9143a16a0e0b3d9d2c12e358b2aae5042ec89:` has `thermal.measurement.air_temperature` at the same line (12537). The two files were not byte-compared. Target disposition is the row in `api/v1/targets/matter-1.6.1-v1.json` at `docs-semantic@de3a0b49535582ad51a0ec23011d3aebf9c04c76:`, read from `docs-semantic@de3a0b49535582ad51a0ec23011d3aebf9c04c76:api/v1/targets/matter-1.6.1-v1.json` and checked for `thermal.measurement.air_temperature` at target JSON lines 8281-8286 (`disposition` `unknown`, `reason` `matter.unmapped.v1`). Every other cited thermal fact and operation in that file has the same disposition and reason. Source status is `defined` when a catalog element id exists, and `no source` when it does not. Whether a driver feeds an element is not in these sources.

Units of thermal facts are not keys on the catalog element. `thermal.measurement.air_temperature` attributes at catalog lines 12552-12571 are `value_kind` `quantity`, subject `resource.zone` via `thermal.dimension.zone`, `aggregation` `member`, `direction` `not_applicable`, and no unit key. The unit, bounds, and symbol lists used below are the field table and symbol paragraph of `api/v1/packs/thermal-hvac-v1.md` at the same docs-semantic SHA.

Matter `temperature` on this cluster is the type name `temperature`, kind int, 16 bits (`go-fabric@v0.22.2:cluster/spec/thermostat/definition_gen.go`). `go-fabric@v0.22.2:cluster/spec/thermostat/values.go:11-16` states that `CelsiusToInt16` encodes a Celsius value as int16 times 0.01 °C for thermostat setpoints and limits (and for the Temperature Measurement server). It does not name `LocalTemperature` or `OutdoorTemperature`. `go-fabric@v0.22.2:cluster/spec/value.go:79` calls an int16 "a temperature in 0.01 °C, for one", as an example on the helper, not a per-attribute declaration. Pack temperatures are `unit.kelvin` (`thermal-hvac-v1.md:22-35`). The pack units section says kelvin is degree Celsius plus 273.15. That is an offset, then a scale of 100 to reach the int16 encoding `values.go` states for setpoints and limits. Correspondence of those quantities is therefore not exact.

Device-type column "mandatory for which device types" uses only the five device files named for this job. An element is listed there only when that file declares the cluster as a mandatory server and the element's conformance text is unconditional `M`. Feature-gated, optional, deprecated, and client-only requirements are not treated as mandatory server elements of those device types. Other device files that also name these clusters are recorded under the cluster, not in that column.

`exact` / `partial` / `candidate` apply only to catalog ids. A prior accounting id that is not in the catalog is written `none in catalog (proposed by <ticket>)`. Ticket ids are the E-prior accounting ticket column, not a new assignment.

Loss is `none` only for an exact correspondence. No row in this group is exact.

## Files read

go-fabric v0.22.2:

- `README.md` (lines 1-29), `go-fabric@v0.22.2:parity/schema.json` (lines 1-8), `go-fabric@v0.22.2:docs/reference/glossary.md` (lines 310-320), `go-fabric@v0.22.2:docs/reference/device-types.md` (sections AirPurifier, ExtractorHood, Fan, HeatPump, OccupancySensor, RoomAirConditioner, TemperatureSensor, Thermostat, ThermostatController, WaterHeater)
- `go-fabric@v0.22.2:cluster/spec/thermostat/definition_gen.go`, `go-fabric@v0.22.2:cluster/spec/thermostat/values.go` (lines 1-36), `go-fabric@v0.22.2:cluster/spec/value.go` (lines 76-80)
- `go-fabric@v0.22.2:cluster/spec/thermostatuserinterfaceconfiguration/definition_gen.go`
- `go-fabric@v0.22.2:cluster/spec/fancontrol/definition_gen.go`
- `go-fabric@v0.22.2:cluster/spec/occupancysensing/definition_gen.go`
- `go-fabric@v0.22.2:device/thermostat_gen.go`, `go-fabric@v0.22.2:device/heat_pump_gen.go`, `go-fabric@v0.22.2:device/room_air_conditioner_gen.go`, `go-fabric@v0.22.2:device/fan_gen.go`, `go-fabric@v0.22.2:device/thermostat_controller_gen.go`, `go-fabric@v0.22.2:device/occupancy_sensor_gen.go` (not in the assigned device list; see that cluster)

docs-semantic `docs-semantic@de3a0b49535582ad51a0ec23011d3aebf9c04c76:`: `api/v1/element-catalog-v1.json` (thermal elements, via `git grep`), `api/v1/targets/matter-1.6.1-v1.json` (air-temperature row), `api/v1/packs/thermal-hvac-v1.md`. semreg `semreg@69a9143a16a0e0b3d9d2c12e358b2aae5042ec89:`: `fixtures/v1/element-catalog-v1.json` (same air-temperature line). Pinned files: `docs-semantic@de3a0b49535582ad51a0ec23011d3aebf9c04c76:api/v1/element-catalog-v1.json`, `docs-semantic@de3a0b49535582ad51a0ec23011d3aebf9c04c76:api/v1/targets/matter-1.6.1-v1.json`.

Prior claims were checked only against a prior accounting lines 578-771; a prior accounting sections 2.1-2.3 and device-type rows a prior claim, a prior claim, a prior claim, a prior claim, a prior claim.

## Device types

### Thermostat

`go-fabric@v0.22.2:device/thermostat_gen.go:17-21`. Id `0x0301`, revision 7, classification `simple`, composition `schema.CompositionTree` (lines 30-32).

Server clusters (lines 33-56):

| Cluster | Id | Conformance | Mandatory field |
|---|---|---|---|
| Identify | 0x0003 | `M` | true |
| Thermostat | 0x0201 | `M` | true |
| Groups | 0x0004 | `Active` | unset |
| EnergyPreference | 0x009B | `O` | unset |
| ThermostatUserInterfaceConfiguration | 0x0204 | `O` | unset |

Client clusters (lines 57-73):

| Cluster | Id | Conformance | Mandatory field |
|---|---|---|---|
| FanControl | 0x0202 | `O` | unset |
| TemperatureMeasurement | 0x0402 | `O` | unset |
| RelativeHumidityMeasurement | 0x0405 | `O` | unset |
| OccupancySensing | 0x0406 | `O` | unset |
| AmbientContextSensing | 0x0431 | `P, [Rev >= v6]` | unset |

`go-fabric@v0.22.2:docs/reference/device-types.md:1109` puts Groups in the Required column as `optional`. The token `Active` is not defined in `go-fabric@v0.22.2:device/thermostat_gen.go`.

### HeatPump

`go-fabric@v0.22.2:device/heat_pump_gen.go:13-17`. Id `0x0309`, revision 1, classification `simple`, composition `schema.CompositionTree` (lines 26-28).

Server: Identify `0x0003`, conformance `O`, Mandatory unset (lines 30-34). Client: Thermostat `0x0201`, conformance `O`, Mandatory unset (lines 35-39). No cluster of this group is a mandatory server or client. Same table in `go-fabric@v0.22.2:docs/reference/device-types.md:594-598`.

### RoomAirConditioner

`go-fabric@v0.22.2:device/room_air_conditioner_gen.go:23-27`. Id `0x0072`, revision 4, classification `simple`, composition `schema.CompositionTree` (lines 36-38).

Server clusters (lines 39-91):

| Cluster | Id | Conformance | Mandatory field | Extra |
|---|---|---|---|---|
| Identify | 0x0003 | `M` | true | |
| OnOff | 0x0006 | `M` | true | `Features` 0x2, `FeatureNames` `DF` |
| Thermostat | 0x0201 | `M` | true | |
| Groups | 0x0004 | `O` | unset | |
| ScenesManagement | 0x0062 | `O` | unset | |
| HepaFilterMonitoring | 0x0071 | `O` | unset | |
| ActivatedCarbonFilterMonitoring | 0x0072 | `O` | unset | |
| FanControl | 0x0202 | `O` | unset | |
| ThermostatUserInterfaceConfiguration | 0x0204 | `O` | unset | element `KeypadLockout` id 0x0001, `PresenceOptional` (lines 78-80) |
| TemperatureMeasurement | 0x0402 | `O` | unset | |
| RelativeHumidityMeasurement | 0x0405 | `O` | unset | |

No client clusters in this file. `go-fabric@v0.22.2:docs/reference/device-types.md:966-976` matches, including KeypadLockout optional on the UI cluster.

### Fan

`go-fabric@v0.22.2:device/fan_gen.go:16-20`. Id `0x002B`, revision 5, classification `simple`, composition `schema.CompositionTree` (lines 29-31).

Server clusters (lines 32-52): Identify `0x0003` `M` Mandatory true; Groups `0x0004` `M` Mandatory true; FanControl `0x0202` `M` Mandatory true; OnOff `0x0006` `O` Mandatory unset. No clients. `go-fabric@v0.22.2:docs/reference/device-types.md:561-564` matches. No feature constraint on FanControl.

### ThermostatController

`go-fabric@v0.22.2:device/thermostat_controller_gen.go:13-17`. Id `0x030A`, revision 2, classification `simple`, composition `schema.CompositionTree` (lines 26-28).

Server: Binding `0x001E`, conformance `Simple & Client`, `Mandatory` true, `BaseMandated` true (lines 30-35). Clients (lines 37-51): Thermostat `0x0201` `M` Mandatory true; Identify `0x0003` `O`; Groups `0x0004` `O`; ScenesManagement `0x0062` `O`. The Thermostat cluster is a mandatory client, not a server. Its attributes are not scored as mandatory server elements of this device type. `go-fabric@v0.22.2:docs/reference/device-types.md:1125-1134` matches.

## How to read the tables

Locator prefix for a cluster is `cluster/spec/<package>/definition_gen.go` in go-fabric v0.22.2. Conformance text is `Conformance.Text` on `Definition`. Access tokens in the notes are the generated comment on the id constant (`R`, `RW`, `R[W]`, privileges `V` / `VO` / `VM`) unless a Definition line is named. `X` in that comment is the nullable quality, `N` non-volatile, `F` fixed, `T` the atomic quality on the two list attributes that set `Atomic: true`.

Pack field locators are `api/v1/packs/thermal-hvac-v1.md` at `docs-semantic@de3a0b49535582ad51a0ec23011d3aebf9c04c76:`. Target rows for cited facts and operations: `unknown` / `matter.unmapped.v1` (extract lines given per id; JSON sample at 8285-8286).

Temperature-setpoint loss, used by name `T-set` below: pack `unit.kelvin`, bounds 223.15 to 423.15, subject zone (`thermal-hvac-v1.md:24-28`); Matter type `temperature` int16; `values.go:11-16` encodes setpoints and limits as int16 times 0.01 °C. Loss: unit, resolution, range, subject (`thermal.dimension.zone` / `resource.zone`). Measurement loss, `T-meas`: same unit family, pack bounds 173.15 to 473.15 (`thermal-hvac-v1.md:22` and `:35`), Matter nullable where noted, and `values.go` does not name the attribute.

## Cluster Thermostat

Id `0x0201`, revision 11 (`definition_gen.go:6-7`, `:23-25`). Package `thermostat`.

Mandatory server on Thermostat `0x0301` and RoomAirConditioner `0x0072`, with no feature constraint (`go-fabric@v0.22.2:device/thermostat_gen.go:40-43`, `go-fabric@v0.22.2:device/room_air_conditioner_gen.go:52-55`). Optional client on HeatPump (`go-fabric@v0.22.2:device/heat_pump_gen.go:37-38`). Mandatory client on ThermostatController (`go-fabric@v0.22.2:device/thermostat_controller_gen.go:39-40`). Outside this job's device list, `go-fabric@v0.22.2:docs/reference/device-types.md:1193` requires Thermostat as a server on WaterHeater `0x050F` revision 1 with feature Heating (`HEAT`). That feature constraint is not applied to the mandatory column here.

`StartOfWeekEnum` (`definition_gen.go:814-840`) and `WeeklyScheduleTransitionStruct` (`:952-983`) are declared in the file and are not referenced by `Definition`.

Bit 3 is not a feature (`:123-134`).

| element | kind | id | type / unit | conformance (as declared) | mandatory for which device types | SemReg element(s) that would feed it | catalog status at docs-semantic@de3a0b49535582ad51a0ec23011d3aebf9c04c76: | target row disposition (+reason) | source status | loss | notes / locator |
|---|---|---|---|---|---|---|---|---|---|---|---|
| HEAT | feature | bit 0 | FeatureMap bit, title Heating | `AUTO, O.a+` | none in this group | none in catalog (`thermal.configuration.control_sequence`) | absent | no row | no source | no source | `:1549`, `:124`. Choice `a`, one or more, after the `AUTO` alternative. |
| COOL | feature | bit 1 | FeatureMap bit, title Cooling | `AUTO, O.a+` | none in this group | none in catalog (`thermal.configuration.control_sequence`) | absent | no row | no source | no source | `:1550`, `:125`. Same choice as HEAT. |
| OCC | feature | bit 2 | FeatureMap bit, title Occupancy | `O` | none in this group | none in catalog (`thermal.status.occupancy`) | absent | no row | no source | no source | `:1551`, `:126`. |
| SB | feature | bit 4 | FeatureMap bit, title Setback | `D` | none in this group | none in catalog | absent | no row | no source | no source | `:1552`, `:127`. Deprecated. |
| AUTO | feature | bit 5 | FeatureMap bit, title AutoMode | `O` | none in this group | none in catalog (`thermal.limit.minimum_setpoint_deadband`) | absent | no row | no source | no source | `:1553`, `:128`. The proposed id is a limit fact, not a feature bit. |
| LTNE | feature | bit 6 | FeatureMap bit, title LocalTemperatureNotExposed | `O` | none in this group | none in catalog (`thermal.calibration.temperature_offset`) | absent | no row | no source | no source | `:1554`, `:129`. |
| MSCH | feature | bit 7 | FeatureMap bit, title MatterScheduleConfiguration | `O` | none in this group | none in catalog (`thermal.program.supported_types`) | absent | no row | no source | no source | `:1555`, `:130`. |
| PRES | feature | bit 8 | FeatureMap bit, title Presets | `O` | none in this group | none in catalog (`thermal.preset.supported_scenarios`) | absent | no row | no source | no source | `:1556`, `:131`. |
| TEVT | feature | bit 9 | FeatureMap bit, title Events | `P, O` | none in this group | none in catalog (eight `thermal.event.*` ids) | absent | no row | no source | no source | `:1557`, `:132`. Provisional, otherwise optional. No `thermal.event.` id in the catalog. |
| TSUGGEST | feature | bit 10 | FeatureMap bit, title ThermostatSuggestions | `[PRES]` | none in this group | none in catalog (`thermal.suggestion.maximum_count`) | absent | no row | no source | no source | `:1558`, `:133`. |
| LocalTemperature | attribute | 0x0000 | `temperature` int16; catalog canonical unit `thermal.measurement.air_temperature` `unit.kelvin` | `M` | Thermostat 0x0301; RoomAirConditioner 0x0072 | `thermal.measurement.air_temperature` partial | present | unknown / matter.unmapped.v1 | defined | T-meas; nullability; aggregation `member` | `:1562-1567`, comment `:30` access `R` `V`, nullable. Pack `:22` zone, `unit.kelvin`, 173.15 to 473.15. Catalog attributes have no unit key (`:12552-12571`). |
| OutdoorTemperature | attribute | 0x0001 | `temperature` int16; catalog canonical unit `thermal.measurement.outdoor_air_temperature` `unit.kelvin` | `O` | none in this group | `thermal.measurement.outdoor_air_temperature` partial | present | unknown / matter.unmapped.v1 (extract line 194) | defined | T-meas; nullability; subject thermal system | `:1569-1574`, `:31` access `R` `V`, nullable, default null. Pack `:35` subject thermal system, `unit.kelvin`, 173.15 to 473.15. |
| Occupancy | attribute | 0x0002 | `OccupancyBitmap` map8 | `OCC` | none in this group | none in catalog (`thermal.status.occupancy`) | absent | no row | no source | no source | `:1577-1579`, `:32` access `R` `V`. Bitmap member `Occupied` bit 0 width 1 conformance `M` (`:337-338`). |
| AbsMinHeatSetpointLimit | attribute | 0x0003 | `temperature` int16 | `[HEAT]` | none in this group | none in catalog (`thermal.limit.absolute_minimum_heating_setpoint`) | absent | no row | no source | no source | `:1583-1589`, `:33` access `R` `V`, fixed, constraint `desc`, default 700. |
| AbsMaxHeatSetpointLimit | attribute | 0x0004 | `temperature` int16 | `[HEAT]` | none in this group | none in catalog (`thermal.limit.absolute_maximum_heating_setpoint`) | absent | no row | no source | no source | `:1592-1598`, `:34` access `R` `V`, fixed, constraint `desc`, default 3000. |
| AbsMinCoolSetpointLimit | attribute | 0x0005 | `temperature` int16 | `[COOL]` | none in this group | none in catalog (`thermal.limit.absolute_minimum_cooling_setpoint`) | absent | no row | no source | no source | `:1601-1607`, `:35` access `R` `V`, fixed, constraint `desc`, default 1600. |
| AbsMaxCoolSetpointLimit | attribute | 0x0006 | `temperature` int16 | `[COOL]` | none in this group | none in catalog (`thermal.limit.absolute_maximum_cooling_setpoint`) | absent | no row | no source | no source | `:1610-1616`, `:36` access `R` `V`, fixed, constraint `desc`, default 3200. |
| PiCoolingDemand | attribute | 0x0007 | `uint8`; catalog canonical unit `thermal.demand.level` `unit.ratio` | `D` | none in this group | none in catalog (`thermal.demand.cooling`) | absent | no row | no source | no source | `:1619-1623`, `:37` access `R` `V`, constraint `0 to 100`. Deprecated. `thermal.demand.level` is a ventilation ratio, not this attribute. |
| PiHeatingDemand | attribute | 0x0008 | `uint8` | `D` | none in this group | none in catalog (`thermal.demand.heating`) | absent | no row | no source | no source | `:1626-1630`, `:38` access `R` `V`, constraint `0 to 100`. Deprecated. |
| HvacSystemTypeConfiguration | attribute | 0x0009 | `HVACSystemTypeBitmap` map8 | `D` | none in this group | none in catalog | absent | no row | no source | no source | `:1633-1636`, `:39` access `R[W]` `VM`. Deprecated. Members, no conformance text on the bitmap def: `CoolingStage` bits 0-1 width 2, `HeatingStage` bits 2-3 width 2, `HeatingIsHeatPump` bit 4, `HeatingUsesFuel` bit 5 (`:317-321`). |
| LocalTemperatureCalibration | attribute | 0x0010 | `SignedTemperature` int8 | `[!LTNE]` | none in this group | none in catalog (`thermal.calibration.temperature_offset`) | absent | no row | no source | no source | `:1639-1644`, `:40` access `RW` `VM`, non-volatile, default 0. No constraint on the Definition. |
| OccupiedCoolingSetpoint | attribute | 0x0011 | `temperature` int16; catalog canonical unit `thermal.setpoint.occupied_cooling` `unit.kelvin` | `COOL` | none in this group | `thermal.setpoint.occupied_cooling` partial | present | unknown / matter.unmapped.v1 (extract line 237) | defined | T-set | `:1647-1653`, `:41` access `RW` `VO`, non-volatile, constraint `desc`, default 2600. Pack `:25`. |
| OccupiedHeatingSetpoint | attribute | 0x0012 | `temperature` int16; catalog canonical unit `thermal.setpoint.occupied_heating` `unit.kelvin`, `thermal.setpoint.temperature_setpoint` `unit.kelvin` | `HEAT` | none in this group | `thermal.setpoint.occupied_heating` partial | present | unknown / matter.unmapped.v1 (extract line 238) | defined | T-set | `:1656-1662`, `:42` access `RW` `VO`, non-volatile, constraint `desc`, default 2000. Pack `:26`. `thermal.setpoint.temperature_setpoint` is a different fact (pack `:107`). |
| UnoccupiedCoolingSetpoint | attribute | 0x0013 | `temperature` int16; catalog canonical unit `thermal.setpoint.unoccupied_cooling` `unit.kelvin` | `COOL & OCC` | none in this group | `thermal.setpoint.unoccupied_cooling` partial | present | unknown / matter.unmapped.v1 (extract line 240) | defined | T-set | `:1665-1671`, `:43` access `RW` `VO`, non-volatile, constraint `desc`, default 2600. Pack `:27`. |
| UnoccupiedHeatingSetpoint | attribute | 0x0014 | `temperature` int16; catalog canonical unit `thermal.setpoint.unoccupied_heating` `unit.kelvin` | `HEAT & OCC` | none in this group | `thermal.setpoint.unoccupied_heating` partial | present | unknown / matter.unmapped.v1 (extract line 241) | defined | T-set | `:1674-1680`, `:44` access `RW` `VO`, non-volatile, constraint `desc`, default 2000. Pack `:28`. |
| MinHeatSetpointLimit | attribute | 0x0015 | `temperature` int16 | `[HEAT]` | none in this group | none in catalog (`thermal.limit.minimum_heating_setpoint`, `thermal.limit.circuit_flow_temperature_minimum`) | absent | no row | no source | no source | `:1683-1689`, `:45` access `RW` `VM`, non-volatile, constraint `desc`, default reference `AbsMinHeatSetpointLimit`. |
| MaxHeatSetpointLimit | attribute | 0x0016 | `temperature` int16 | `[HEAT]` | none in this group | none in catalog (`thermal.limit.maximum_heating_setpoint`, `thermal.limit.circuit_flow_temperature_maximum`) | absent | no row | no source | no source | `:1692-1698`, `:46` access `RW` `VM`, non-volatile, constraint `desc`, default reference `AbsMaxHeatSetpointLimit`. |
| MinCoolSetpointLimit | attribute | 0x0017 | `temperature` int16 | `[COOL]` | none in this group | none in catalog (`thermal.limit.minimum_cooling_setpoint`) | absent | no row | no source | no source | `:1701-1707`, `:47` access `RW` `VM`, non-volatile, constraint `desc`, default reference `AbsMinCoolSetpointLimit`. |
| MaxCoolSetpointLimit | attribute | 0x0018 | `temperature` int16 | `[COOL]` | none in this group | none in catalog (`thermal.limit.maximum_cooling_setpoint`) | absent | no row | no source | no source | `:1710-1716`, `:48` access `RW` `VM`, non-volatile, constraint `desc`, default reference `AbsMaxCoolSetpointLimit`. |
| MinSetpointDeadBand | attribute | 0x0019 | `SignedTemperature` int8 | `AUTO` | none in this group | none in catalog (`thermal.limit.minimum_setpoint_deadband`) | absent | no row | no source | no source | `:1719-1725`, `:49` access `R[W]` `VM`, non-volatile, constraint `0 to 12.7°C` integer bounds 0 to 127, default 20. |
| RemoteSensing | attribute | 0x001A | `RemoteSensingBitmap` map8 | `O` | none in this group | none in catalog (`thermal.configuration.remote_sensing`) | absent | no row | no source | no source | `:1728-1733`, `:50` access `RW` `VM`, non-volatile, default 0. Members: `LocalTemperature` bit 0 `M`; `OutdoorTemperature` bit 1 conformance `OutdoorTemperature`; `Occupancy` bit 2 conformance `OCC` (`:534-537`). |
| ControlSequenceOfOperation | attribute | 0x001B | `ControlSequenceOfOperationEnum` enum8 | `M` | Thermostat 0x0301; RoomAirConditioner 0x0072 | none in catalog (`thermal.configuration.control_sequence`) | absent | no row | no source | no source | `:1736-1741`, `:51` access `RW` `VM`, non-volatile, constraint `desc`. Values: `CoolingOnly` 0 `[COOL]`, `CoolingWithReheat` 1 `[COOL]`, `HeatingOnly` 2 `[HEAT]`, `HeatingWithReheat` 3 `[HEAT]`, `CoolingAndHeating` 4 `[HEAT & COOL]`, `CoolingAndHeatingWithReheat` 5 `[HEAT & COOL]` (`:292-298`). |
| SystemMode | attribute | 0x001C | `SystemModeEnum` enum8; catalog canonical unit `thermal.mode.system` none, `thermal.mode.terminal_unit` none | `M` | Thermostat 0x0301; RoomAirConditioner 0x0072 | `thermal.mode.system` partial; `thermal.mode.terminal_unit` candidate; `thermal.operation.set_mode` partial | present | unknown / matter.unmapped.v1 (extract lines 205, 206, 208) | defined | enumeration; subject; feature gates not in the catalog | `:1744-1749`, `:52` access `RW` `VM`, non-volatile, constraint `desc`. Enum (`:657-666`): `Off` 0 `O`, `Auto` 1 `AUTO`, `Cool` 3 `[COOL]`, `Heat` 4 `[HEAT]`, `EmergencyHeat` 5 `[HEAT]`, `Precooling` 6 `[COOL]`, `FanOnly` 7 `O`, `Dry` 8 `O`, `Sleep` 9 `O`. No value 2. Pack `:90-91` system symbols: auto, cool, dry, emergency_heat, fan_only, heat, off, precooling, sleep. Terminal-unit symbols (`:91`): auto, cool, dry, fan_only, heat, off. `set_mode` takes `thermal.mode.system` (pack `:241-242`). Subject of `thermal.mode.system` is the thermal system (`:37`), not a zone. |
| ThermostatRunningMode | attribute | 0x001E | `ThermostatRunningModeEnum` enum8; catalog canonical unit `thermal.action.state` none | `TEVT & AUTO, [AUTO]` | none in this group | `thermal.action.state` partial | present | unknown / matter.unmapped.v1 (extract line 171) | defined | enumeration; subject; conformance gates | `:1752-1757`, `:53` access `R` `V`, constraint `desc`, default 0. Enum (`:877-880`): `Off` 0 `O`, `Cool` 3 `[COOL]`, `Heat` 4 `[HEAT]`. Pack `:91-92` action symbols: heating, cooling, DHW, ventilating, idle. Subject thermal system (`:38`). |
| TemperatureSetpointHold | attribute | 0x0023 | `TemperatureSetpointHoldEnum` enum8 | `O` | none in this group | none in catalog (`thermal.hold.state`) | absent | no row | no source | no source | `:1760-1766`, `:54` access `RW` `VM`, non-volatile, constraint `desc`, default 0. Values `SetpointHoldOff` 0 `M`, `SetpointHoldOn` 1 `M` (`:857-859`). |
| TemperatureSetpointHoldDuration | attribute | 0x0024 | `uint16` | `O` | none in this group | none in catalog (`thermal.hold.duration`) | absent | no row | no source | no source | `:1769-1775`, `:55` access `RW` `VM`, nullable, non-volatile, constraint `max 1440`, default null. |
| ThermostatProgrammingOperationMode | attribute | 0x0025 | `ProgrammingOperationModeBitmap` map8 | `D` | none in this group | none in catalog | absent | no row | no source | no source | `:1778-1782`, `:56` access `RW` `VM`, constraint `desc`. Deprecated. Members, no conformance on the def: `ScheduleActive` bit 0, `AutoRecovery` bit 1, `Economy` bit 2 (`:484-487`). |
| ThermostatRunningState | attribute | 0x0029 | `RelayStateBitmap` map16; catalog canonical unit `thermal.status.fault` none, `thermal.status.heat_generator_fault` none, `thermal.status.heat_generator_operation` none, `thermal.status.operation` none, `thermal.status.terminal_unit_fault` none, `thermal.status.terminal_unit_operation` none | `O` | none in this group | none in catalog (`thermal.status.fault`, `thermal.status.heat_generator_fault`, `thermal.status.heat_generator_operation`, `thermal.status.operation`, `thermal.status.terminal_unit_fault`, `thermal.status.terminal_unit_operation`, `thermal.status.zone_running_state`) | absent for `thermal.status.zone_running_state`; the other six ids are present and are not counted as feeds | unknown / matter.unmapped.v1 for the six present ids (extract lines 242-248) | no source | no source | `:1785-1789`, `:57` access `R` `V`, constraint `desc`. Members all `M`: `Heat` 0, `Cool` 1, `Fan` 2, `HeatStage2` 3, `CoolStage2` 4, `FanStage2` 5, `FanStage3` 6 (`:509-516`). Pack operation symbols are active or idle, fault symbols clear or present (`:92`). Those symbol sets are not this bitmap, so the present status facts are not feeds. `thermal.status.zone_running_state` is not in the catalog. |
| SetpointChangeSource | attribute | 0x0030 | `SetpointChangeSourceEnum` enum8 | `O` | none in this group | none in catalog (`thermal.setpoint.change_source`) | absent | no row | no source | no source | `:1792-1797`, `:58` access `R` `V`, constraint `desc`, default 0. Values: `Manual` 0 `O`, `Schedule` 1 `[MSCH]`, `External` 2 `O` (`:787-790`). |
| SetpointChangeAmount | attribute | 0x0031 | `TemperatureDifference` int16 | `O` | none in this group | none in catalog (`thermal.setpoint.change_amount`) | absent | no row | no source | no source | `:1800-1805`, `:59` access `R` `V`, nullable, default null. No numeric constraint on the Definition. |
| SetpointChangeSourceTimestamp | attribute | 0x0032 | `epoch-s` uint32 | `O` | none in this group | none in catalog (`thermal.setpoint.change_time`) | absent | no row | no source | no source | `:1808-1811`, `:60` access `R` `V`. |
| OccupiedSetback | attribute | 0x0034 | `UnsignedTemperature` uint8 | `D` | none in this group | none in catalog | absent | no row | no source | no source | `:1814-1819`, `:61` access `RW` `VM`, nullable, non-volatile, constraint `occupiedSetbackMin to occupiedSetbackMax`. Deprecated. |
| OccupiedSetbackMin | attribute | 0x0035 | `UnsignedTemperature` uint8 | `D` | none in this group | none in catalog | absent | no row | no source | no source | `:1822-1827`, `:62` access `R` `V`, nullable, fixed, constraint `max occupiedSetbackMax`. Deprecated. |
| OccupiedSetbackMax | attribute | 0x0036 | `UnsignedTemperature` uint8 | `D` | none in this group | none in catalog | absent | no row | no source | no source | `:1830-1835`, `:63` access `R` `V`, nullable, fixed, constraint `occupiedSetbackMin to 254`. Deprecated. |
| UnoccupiedSetback | attribute | 0x0037 | `UnsignedTemperature` uint8 | `D` | none in this group | none in catalog | absent | no row | no source | no source | `:1838-1843`, `:64` access `RW` `VM`, nullable, non-volatile, constraint `unoccupiedSetbackMin to unoccupiedSetbackMax`. Deprecated. |
| UnoccupiedSetbackMin | attribute | 0x0038 | `UnsignedTemperature` uint8 | `D` | none in this group | none in catalog | absent | no row | no source | no source | `:1846-1851`, `:65` access `R` `V`, nullable, fixed, constraint `max unoccupiedSetbackMax`. Deprecated. |
| UnoccupiedSetbackMax | attribute | 0x0039 | `UnsignedTemperature` uint8 | `D` | none in this group | none in catalog | absent | no row | no source | no source | `:1854-1859`, `:66` access `R` `V`, nullable, fixed, constraint `unoccupiedSetbackMin to 254`. Deprecated. |
| EmergencyHeatDelta | attribute | 0x003A | `UnsignedTemperature` uint8 | `O` | none in this group | none in catalog (`thermal.configuration.emergency_heat_delta`) | absent | no row | no source | no source | `:1862-1867`, `:67` access `RW` `VM`, non-volatile, default 255. No constraint on the Definition. |
| AcType | attribute | 0x0040 | `ACTypeEnum` enum8 | `O` | none in this group | none in catalog (`thermal.configuration.ac_type`) | absent | no row | no source | no source | `:1870-1876`, `:68` access `RW` `VM`, non-volatile, constraint `desc`, default 0. Values all `O`: `Unknown` 0, `CoolingFixed` 1, `HeatPumpFixed` 2, `CoolingInverter` 3, `HeatPumpInverter` 4 (`:266-271`). |
| AcCapacity | attribute | 0x0041 | `uint16` | `O` | none in this group | none in catalog (`thermal.nameplate.cooling_capacity`) | absent | no row | no source | no source | `:1879-1884`, `:69` access `RW` `VM`, non-volatile, default 0. No unit on the type beyond `uint16`. |
| AcRefrigerantType | attribute | 0x0042 | `ACRefrigerantTypeEnum` enum8 | `O` | none in this group | none in catalog (`thermal.configuration.refrigerant_type`) | absent | no row | no source | no source | `:1887-1893`, `:70` access `RW` `VM`, non-volatile, constraint `desc`, default 0. Values all `O`: `Unknown` 0, `R22` 1, `R410A` 2, `R407C` 3 (`:242-246`). |
| AcCompressorType | attribute | 0x0043 | `ACCompressorTypeEnum` enum8 | `O` | none in this group | none in catalog (`thermal.configuration.compressor_type`) | absent | no row | no source | no source | `:1896-1902`, `:71` access `RW` `VM`, non-volatile, constraint `desc`, default 0. Values all `O`: `Unknown` 0, `T1` 1, `T2` 2, `T3` 3 (`:169-173`). |
| AcErrorCode | attribute | 0x0044 | `ACErrorCodeBitmap` map32; catalog canonical unit `thermal.status.terminal_unit_fault` none | `O` | none in this group | `thermal.status.terminal_unit_fault` candidate | present | unknown / matter.unmapped.v1 (extract line 247) | defined | enumeration | `:1905-1909`, `:72` access `RW` `VM`, default 0. Members all `M`: `CompressorFail` 0, `RoomSensorFail` 1, `OutdoorSensorFail` 2, `CoilSensorFail` 3, `FanFail` 4 (`:193-198`). Pack fault symbols are clear or present (`:92`), subject terminal unit (`:60`). |
| AcLouverPosition | attribute | 0x0045 | `ACLouverPositionEnum` enum8; catalog canonical unit `thermal.measurement.valve_position` `unit.ratio` | `O` | none in this group | none in catalog (`thermal.measurement.louver_position`) | absent | no row | no source | no source | `:1912-1918`, `:73` access `RW` `VM`, non-volatile, constraint `desc`, default 0. Values all `O`: `Closed` 1, `Open` 2, `Quarter` 3, `Half` 4, `ThreeQuarters` 5 (`:218-223`). No value 0 in the enum def. `thermal.measurement.valve_position` is `unit.ratio` on a terminal unit (pack `:47`) and is not this enum. |
| AcCoilTemperature | attribute | 0x0046 | `temperature` int16 | `O` | none in this group | none in catalog (`thermal.measurement.coil_temperature`) | absent | no row | no source | no source | `:1921-1926`, `:74` access `R` `V`, nullable, default null. Refrigerant condensing and evaporating temperatures (pack `:44-45`) are saturation temperatures on `thermal.dimension.refrigerant_circuit`, not this attribute. |
| AcCapacityFormat | attribute | 0x0047 | `ACCapacityFormatEnum` enum8 | `O` | none in this group | none in catalog (`thermal.nameplate.cooling_capacity`) | absent | no row | no source | no source | `:1929-1935`, `:75` access `RW` `VM`, non-volatile, constraint `desc`, default 0. Value `BtUh` 0 `O` (`:149-150`). |
| PresetTypes | attribute | 0x0048 | list of `PresetTypeStruct`, constraint `1 to 7` | `PRES` | none in this group | none in catalog (`thermal.preset.supported_scenarios`) | absent | no row | no source | no source | `:1938-1944`, `:76` access `R` `V`, fixed. Fields (`:463-466`): 0 `PresetScenario` `PresetScenarioEnum` `M`; 1 `NumberOfPresets` uint8 `M` default 0; 2 `PresetTypeFeatures` bitmap16 `M` default 0. Scenario values all `M`: `Occupied` 1, `Unoccupied` 2, `Sleep` 3, `Wake` 4, `Vacation` 5, `GoingToSleep` 6, `UserDefined` 254 (`:360-367`). Feature bits `Automatic` 0 `M`, `SupportsNames` 1 `M` (`:430-432`). |
| ScheduleTypes | attribute | 0x0049 | list of `ScheduleTypeStruct`, constraint `1 to 3` | `MSCH` | none in this group | none in catalog (`thermal.program.supported_types`) | absent | no row | no source | no source | `:1947-1953`, `:77` access `R` `V`, fixed. Fields (`:766-769`): 0 `SystemMode` `SystemModeEnum` `M` constraint `desc`; 1 `NumberOfSchedules` uint8 `M` constraint `max numberOfSchedules` default 0; 2 `ScheduleTypeFeatures` bitmap16 `M` constraint `desc` default 0. Feature bits (`:731-735`): `SupportsPresets` 0 `[PRES].b+`, `SupportsSetpoints` 1 `O.b+`, `SupportsNames` 2 `O`, `SupportsOff` 3 `O`. |
| NumberOfPresets | attribute | 0x004A | `uint8` | `PRES` | none in this group | none in catalog (`thermal.preset.maximum_count`) | absent | no row | no source | no source | `:1956-1961`, `:78` access `R` `V`, fixed, constraint `min 1`. |
| NumberOfSchedules | attribute | 0x004B | `uint8` | `MSCH` | none in this group | none in catalog (`thermal.program.maximum_count`) | absent | no row | no source | no source | `:1963-1968`, `:79` access `R` `V`, fixed, constraint `min 1`. |
| NumberOfScheduleTransitions | attribute | 0x004C | `uint8` | `MSCH` | none in this group | none in catalog (`thermal.program.maximum_entries`) | absent | no row | no source | no source | `:1971-1976`, `:80` access `R` `V`, fixed, constraint `min 1`. |
| NumberOfScheduleTransitionPerDay | attribute | 0x004D | `uint8` | `MSCH` | none in this group | none in catalog (`thermal.program.maximum_entries_per_day`) | absent | no row | no source | no source | `:1979-1985`, `:81` access `R` `V`, nullable, fixed, constraint `min 1`. |
| ActivePresetHandle | attribute | 0x004E | `octstr` | `PRES` | none in this group | none in catalog (`thermal.preset.active_handle`) | absent | no row | no source | no source | `:1988-1993`, `:82` access `R` `V`, nullable, non-volatile, constraint `max 16`. |
| ActiveScheduleHandle | attribute | 0x004F | `octstr` | `MSCH` | none in this group | none in catalog (`thermal.program.active_handle`) | absent | no row | no source | no source | `:1996-2001`, `:83` access `R` `V`, nullable, non-volatile, constraint `max 16`. |
| Presets | attribute | 0x0050 | list of `PresetStruct`, constraint `max numberOfPresets` | `PRES` | none in this group | none in catalog (`thermal.dimension.preset` and `thermal.preset.*`) | absent | no row | no source | no source | `:2004-2010`, `:84` access `RW` `VM`, non-volatile, atomic. Fields (`:407-413`): 0 `PresetHandle` octstr `M` nullable max 16; 1 `PresetScenario` enum `M`; 2 `Name` string `O` nullable max 64 default null; 3 `CoolingSetpoint` `temperature` int16 `COOL` constraint `desc` default 2600; 4 `HeatingSetpoint` `temperature` int16 `HEAT` constraint `desc` default 2000; 5 `BuiltIn` bool `M` nullable default false. |
| Schedules | attribute | 0x0051 | list of `ScheduleStruct`, constraint `max numberOfSchedules` | `MSCH` | none in this group | none in catalog (`thermal.dimension.time_program` and `thermal.program.*`) | absent | no row | no source | no source | `:2013-2019`, `:85` access `RW` `VM`, non-volatile, atomic. Fields (`:627-633`): 0 `ScheduleHandle` octstr `M` nullable max 16; 1 `SystemMode` enum `M` constraint `desc`; 2 `Name` string `O` max 64; 3 `PresetHandle` octstr `O` max 16; 4 `Transitions` list of `ScheduleTransitionStruct` `M`, constraint `1 to numberOfScheduleTransitions`, default empty list; 5 `BuiltIn` bool `M` nullable default false. Transition fields (`:706-712`): 0 `DayOfWeek` `ScheduleDayOfWeekBitmap` `M` constraint `desc`; 1 `TransitionTime` uint16 `M` `max 1439`; 2 `PresetHandle` octstr `[PRES]` max 16; 3 `SystemMode` enum `O` constraint `desc`; 4 `CoolingSetpoint` `temperature` int16 `[COOL]` constraint `desc`; 5 `HeatingSetpoint` `temperature` int16 `[HEAT]` constraint `desc`. Day bits all `M`: Sunday 0 through Saturday 6, Away 7 (`:560-568`). Mode bits `HeatSetpointPresent` 0 `M`, `CoolSetpointPresent` 1 `M` (`:585-587`). |
| SetpointHoldExpiryTimestamp | attribute | 0x0052 | `epoch-s` uint32 | `O` | none in this group | none in catalog (`thermal.hold.expiry`) | absent | no row | no source | no source | `:2022-2027`, `:86` access `R` `V`, nullable, non-volatile, default null. |
| MaxThermostatSuggestions | attribute | 0x0053 | `uint8` | `TSUGGEST` | none in this group | none in catalog (`thermal.suggestion.maximum_count`) | absent | no row | no source | no source | `:2030-2035`, `:87` access `R` `V`, fixed, constraint `min 5`. |
| ThermostatSuggestions | attribute | 0x0054 | list of `ThermostatSuggestionStruct`, constraint `max maxThermostatSuggestions` | `TSUGGEST` | none in this group | none in catalog (`thermal.dimension.suggestion` and `thermal.suggestion.*`) | absent | no row | no source | no source | `:2038-2044`, `:88` access `R` `V`, non-volatile. Fields (`:945-949`): 0 `UniqueId` uint8 `M`; 1 `PresetHandle` octstr `M` max 16; 2 `EffectiveTime` `epoch-s` uint32 `M`; 3 `ExpirationTime` `epoch-s` uint32 `M`. |
| CurrentThermostatSuggestion | attribute | 0x0055 | `ThermostatSuggestionStruct` | `TSUGGEST` | none in this group | none in catalog (`thermal.suggestion.current`) | absent | no row | no source | no source | `:2047-2052`, `:89` access `R` `V`, nullable. Same four fields as the list entry. |
| ThermostatSuggestionNotFollowingReason | attribute | 0x0056 | `ThermostatSuggestionNotFollowingReasonBitmap` map16 | `TSUGGEST` | none in this group | none in catalog (`thermal.suggestion.not_following_reason`) | absent | no row | no source | no source | `:2055-2059`, `:90` access `R` `V`, nullable. Members all `M` (`:903-911`): `DemandResponseEvent` 0, `OngoingHold` 1, `Schedule` 2, `Occupancy` 3, `VacationMode` 4, `TimeOfUseCostSavings` 5, `PreCoolingOrPreHeating` 6, `ConflictingSuggestions` 7. |
| SetpointRaiseLower | command | 0x00 | request, response `status`; catalog canonical unit `thermal.setpoint.temperature_setpoint` `unit.kelvin` | `M` | Thermostat 0x0301; RoomAirConditioner 0x0072 | `thermal.operation.set_temperature` partial | present | unknown / matter.unmapped.v1 (extract line 209) | defined | command shape; enumeration | `:2064-2072`, `:95` access operate. The operation takes `thermal.setpoint.temperature_setpoint` only (pack `:240-242`, `:329-330`). That fact is not a relative amount and has no heat/cool/both selector. |
| SetpointRaiseLower.Mode | command field | 0 | `SetpointRaiseLowerModeEnum` enum8 | `M` | Thermostat 0x0301; RoomAirConditioner 0x0072 | none in catalog | absent | no row | no source | no source | `:2069`. Constraint `desc`. Values (`:808-811`): `Heat` 0 `HEAT`, `Cool` 1 `COOL`, `Both` 2 `HEAT \| COOL`. |
| SetpointRaiseLower.Amount | command field | 1 | `int8` | `M` | Thermostat 0x0301; RoomAirConditioner 0x0072 | none in catalog | absent | no row | no source | no source | `:2070`. No constraint on the Definition. |
| AddThermostatSuggestionResponse | command | 0x02 | response | `TSUGGEST` | none in this group | none in catalog | absent | no row | no source | no source | `:2075-2081`, `:96`. The id comment `:101` also says response under `TSUGGEST`. |
| AddThermostatSuggestionResponse.UniqueId | command field | 0 | `uint8` | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2079`. |
| SetActiveScheduleRequest | command | 0x05 | request, response `status` | `MSCH` | none in this group | none in catalog (`thermal.operation.set_active_program`) | absent | no row | no source | no source | `:2084-2090`, `:97` access operate. |
| SetActiveScheduleRequest.ScheduleHandle | command field | 0 | `octstr` | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2089`. Constraint `max 16`. |
| SetActivePresetRequest | command | 0x06 | request, response `status` | `PRES` | none in this group | none in catalog (`thermal.operation.set_active_preset`) | absent | no row | no source | no source | `:2094-2100`, `:98` access operate. |
| SetActivePresetRequest.PresetHandle | command field | 0 | `octstr` | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2099`. Nullable, constraint `max 16`. |
| AddThermostatSuggestion | command | 0x07 | request, response `AddThermostatSuggestionResponse` | `TSUGGEST` | none in this group | none in catalog (`thermal.operation.set_suggestion`) | absent | no row | no source | no source | `:2104-2113`, `:99` access manage. |
| AddThermostatSuggestion.PresetHandle | command field | 0 | `octstr` | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2109`. Constraint `max 16`. |
| AddThermostatSuggestion.EffectiveTime | command field | 1 | `epoch-s` uint32 | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2110`. Nullable, constraint `desc`. |
| AddThermostatSuggestion.ExpirationInMinutes | command field | 2 | `uint16` | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2111`. Constraint `30 to 1440`. |
| RemoveThermostatSuggestion | command | 0x08 | request, response `status` | `TSUGGEST` | none in this group | none in catalog (`thermal.operation.set_suggestion`) | absent | no row | no source | no source | `:2116-2123`, `:100` access manage. |
| RemoveThermostatSuggestion.UniqueId | command field | 0 | `uint8` | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2121`. |
| AtomicResponse | command | 0xFD | response | empty `Conformance` text | none in this group | none in catalog | absent | no row | no source | no source | `:2126-2127`. `Conformance` is the empty struct. The id comment `:101` says `O`. Those two declarations in the same file differ. |
| AtomicResponse.StatusCode | command field | 0 | `status` enum8 | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2130`. `StatusDef` values at `:1031-1064` are interaction status names from `Success` 0 through `InvalidTransportType` 209. |
| AtomicResponse.AttributeStatus | command field | 1 | list of `AtomicResponseAttributeStatusEntry` | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2131-2134`. Entry fields: 0 `AttributeId` `attrib-id` uint32 `M`; 1 `StatusCode` `status` enum8 `M`. |
| AtomicResponse.Timeout | command field | 2 | `uint16` | `O` | none in this group | none in catalog | absent | no row | no source | no source | `:2135`. |
| AtomicRequest | command | 0xFE | request, response `AtomicResponse` | `PRES \| MSCH` | none in this group | none in catalog (`thermal.operation.set_preset`, `thermal.operation.set_program_entry`) | absent | no row | no source | no source | `:2140-2149`, `:102` access operate. |
| AtomicRequest.RequestType | command field | 0 | `enum8` (kind uint, 8 bits) | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2145`. No named enum values on the Definition. |
| AtomicRequest.AttributeRequests | command field | 1 | list of `attrib-id` uint32 | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2146`. |
| AtomicRequest.Timeout | command field | 2 | `uint16` | `O` | none in this group | none in catalog | absent | no row | no source | no source | `:2147`. |
| SystemModeChange | event | 0x00 | info | `P, TEVT` | none in this group | none in catalog (`thermal.event.system_mode_changed`) | absent | no row | no source | no source | `:2154-2160`, `:107`. Provisional, otherwise `TEVT`. |
| SystemModeChange.PreviousSystemMode | event field | 0 | `SystemModeEnum` enum8 | `O` | none in this group | none in catalog | absent | no row | no source | no source | `:2158`. |
| SystemModeChange.CurrentSystemMode | event field | 1 | `SystemModeEnum` enum8 | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2159`. |
| LocalTemperatureChange | event | 0x01 | info | `P, TEVT & !LTNE` | none in this group | none in catalog (`thermal.event.local_temperature_changed`) | absent | no row | no source | no source | `:2164-2169`, `:108`. |
| LocalTemperatureChange.CurrentLocalTemperature | event field | 0 | `temperature` int16 | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2168`. Nullable. |
| OccupancyChange | event | 0x02 | info | `P, TEVT & OCC` | none in this group | none in catalog (`thermal.event.occupancy_changed`) | absent | no row | no source | no source | `:2173-2179`, `:109`. |
| OccupancyChange.PreviousOccupancy | event field | 0 | `OccupancyBitmap` map8 | `O` | none in this group | none in catalog | absent | no row | no source | no source | `:2177`. |
| OccupancyChange.CurrentOccupancy | event field | 1 | `OccupancyBitmap` map8 | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2178`. |
| SetpointChange | event | 0x03 | info | `P, TEVT` | none in this group | none in catalog (`thermal.event.setpoint_changed`) | absent | no row | no source | no source | `:2184-2191`, `:110`. |
| SetpointChange.SystemMode | event field | 0 | `SystemModeEnum` enum8 | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2187`. Constraint text `heat, cool`. |
| SetpointChange.Occupancy | event field | 1 | `OccupancyBitmap` map8 | `OCC` | none in this group | none in catalog | absent | no row | no source | no source | `:2188`. Default 1. |
| SetpointChange.PreviousSetpoint | event field | 2 | `temperature` int16 | `O` | none in this group | none in catalog | absent | no row | no source | no source | `:2189`. |
| SetpointChange.CurrentSetpoint | event field | 3 | `temperature` int16 | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2190`. |
| RunningStateChange | event | 0x04 | info | `P, TEVT` | none in this group | none in catalog (`thermal.event.running_state_changed`) | absent | no row | no source | no source | `:2195-2201`, `:111`. |
| RunningStateChange.PreviousRunningState | event field | 0 | `RelayStateBitmap` map16 | `O` | none in this group | none in catalog | absent | no row | no source | no source | `:2199`. |
| RunningStateChange.CurrentRunningState | event field | 1 | `RelayStateBitmap` map16 | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2200`. |
| RunningModeChange | event | 0x05 | info | `P, TEVT & AUTO` | none in this group | none in catalog (`thermal.event.running_mode_changed`) | absent | no row | no source | no source | `:2205-2211`, `:112`. |
| RunningModeChange.PreviousRunningMode | event field | 0 | `ThermostatRunningModeEnum` enum8 | `O` | none in this group | none in catalog | absent | no row | no source | no source | `:2209`. |
| RunningModeChange.CurrentRunningMode | event field | 1 | `ThermostatRunningModeEnum` enum8 | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2210`. |
| ActiveScheduleChange | event | 0x06 | info | `P, TEVT & MSCH` | none in this group | none in catalog (`thermal.event.active_program_changed`) | absent | no row | no source | no source | `:2215-2221`, `:113`. |
| ActiveScheduleChange.PreviousScheduleHandle | event field | 0 | `octstr` | `O` | none in this group | none in catalog | absent | no row | no source | no source | `:2219`. Nullable, `max 16`. |
| ActiveScheduleChange.CurrentScheduleHandle | event field | 1 | `octstr` | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2220`. Nullable, `max 16`. |
| ActivePresetChange | event | 0x07 | info | `P, TEVT & PRES` | none in this group | none in catalog (`thermal.event.active_preset_changed`) | absent | no row | no source | no source | `:2225-2231`, `:114`. |
| ActivePresetChange.PreviousPresetHandle | event field | 0 | `octstr` | `O` | none in this group | none in catalog | absent | no row | no source | no source | `:2229`. Nullable, `max 16`. |
| ActivePresetChange.CurrentPresetHandle | event field | 1 | `octstr` | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:2230`. Nullable, `max 16`. |

`Definition.Attributes` does not list ClusterRevision, FeatureMap, AttributeList, or the other global attributes. Cluster revision is the constant `Revision` = 11 (`:25`).

### Expiration of a suggestion

`thermal.operation.set_suggestion` takes an absolute expiration and `AddThermostatSuggestion` takes `ExpirationInMinutes`, 30 to 1440. `ExpirationInMinutes` is the minutes from the effective time, or from the time of sending when the effective time is null, rounded to whole minutes. A result outside 30 to 1440 is refused and never changed. This rule decides no mapping: the operation has no mapped Matter row.

## Cluster ThermostatUserInterfaceConfiguration

Id `0x0204`, revision 2 (`definition_gen.go:6-7`, `:19-22`). Package `thermostatuserinterfaceconfiguration`. No features, commands, or events in `Definition` (`:103-126`).

Optional server on Thermostat (`go-fabric@v0.22.2:device/thermostat_gen.go:52-55`) and on RoomAirConditioner (`go-fabric@v0.22.2:device/room_air_conditioner_gen.go:77-81`). The room-air-conditioner file marks attribute `KeypadLockout` `0x0001` as `PresenceOptional` while the cluster conformance of that attribute is `M`. Optional server also on TemperatureSensor in `go-fabric@v0.22.2:docs/reference/device-types.md:1099`, with the same KeypadLockout optional element note; that device type is outside this job's list. No device type in this job makes the cluster mandatory, so its `M` attributes are not mandatory for a device type of this group.

| element | kind | id | type / unit | conformance (as declared) | mandatory for which device types | SemReg element(s) that would feed it | catalog status at docs-semantic@de3a0b49535582ad51a0ec23011d3aebf9c04c76: | target row disposition (+reason) | source status | loss | notes / locator |
|---|---|---|---|---|---|---|---|---|---|---|---|
| TemperatureDisplayMode | attribute | 0x0000 | `TemperatureDisplayModeEnum` enum8 | `M` | none in this group | none in catalog (`thermal.configuration.display_unit`) | absent | no row | no source | no source | `:107-110`, `:27` access `RW` `VO`. Values `M`: `Celsius` 0, `Fahrenheit` 1 (`:97-99`). |
| KeypadLockout | attribute | 0x0001 | `KeypadLockoutEnum` enum8 | `M` | none in this group | none in catalog (`thermal.configuration.keypad_lockout`) | absent | no row | no source | no source | `:113-116`, `:28` access `RW` `VM`. Values `M`: `NoLockout` 0, `Lockout1` 1, `Lockout2` 2, `Lockout3` 3, `Lockout4` 4, `Lockout5` 5 (`:55-61`). RoomAirConditioner element requirement sets this attribute `PresenceOptional` (`go-fabric@v0.22.2:device/room_air_conditioner_gen.go:78-80`). |
| ScheduleProgrammingVisibility | attribute | 0x0002 | `ScheduleProgrammingVisibilityEnum` enum8 | `O` | none in this group | none in catalog (`thermal.configuration.schedule_programming`) | absent | no row | no source | no source | `:119-123`, `:29` access `RW` `VM`, default 0. Values `M`: `ScheduleProgrammingPermitted` 0, `ScheduleProgrammingDenied` 1 (`:78-80`). |

## Cluster FanControl

Id `0x0202`, revision 6 (`definition_gen.go:6-7`, `:22-25`). Package `fancontrol`. No events in `Definition`.

Mandatory server on Fan `0x002B` with no feature constraint (`go-fabric@v0.22.2:device/fan_gen.go:44-47`). Optional server on RoomAirConditioner (`go-fabric@v0.22.2:device/room_air_conditioner_gen.go:73-75`). Optional client on Thermostat (`go-fabric@v0.22.2:device/thermostat_gen.go:59-60`). Outside this job's list, `go-fabric@v0.22.2:docs/reference/device-types.md:33` and `:550` require FanControl as a mandatory server on AirPurifier `0x002D` revision 3 and ExtractorHood `0x007A` revision 1, with no feature constraint. Those two are not in the mandatory column.

| element | kind | id | type / unit | conformance (as declared) | mandatory for which device types | SemReg element(s) that would feed it | catalog status at docs-semantic@de3a0b49535582ad51a0ec23011d3aebf9c04c76: | target row disposition (+reason) | source status | loss | notes / locator |
|---|---|---|---|---|---|---|---|---|---|---|---|
| SPD | feature | bit 0 | FeatureMap bit, title MultiSpeed | `O` | none in this group | none in catalog (`thermal.fan.speed_step_maximum`) | absent | no row | no source | no source | `:229`, `:56`. |
| AUT | feature | bit 1 | FeatureMap bit, title Auto | `O` | none in this group | none in catalog | absent | no row | no source | no source | `:230`, `:57`. prior accounting status for this bit is absent with a derived-bit reason, not a proposed id. |
| RCK | feature | bit 2 | FeatureMap bit, title Rocking | `O` | none in this group | none in catalog (`thermal.fan.rock_support`) | absent | no row | no source | no source | `:231`, `:58`. |
| WND | feature | bit 3 | FeatureMap bit, title Wind | `O` | none in this group | none in catalog (`thermal.fan.wind_support`) | absent | no row | no source | no source | `:232`, `:59`. |
| STEP | feature | bit 4 | FeatureMap bit, title Step | `O` | none in this group | none in catalog | absent | no row | no source | no source | `:233`, `:60`. |
| DIR | feature | bit 5 | FeatureMap bit, title AirflowDirection | `O` | none in this group | none in catalog (`thermal.fan.airflow_direction`) | absent | no row | no source | no source | `:234`, `:61`. |
| FanMode | attribute | 0x0000 | `FanModeEnum` enum8; catalog canonical unit `thermal.mode.terminal_unit` none | `M` | Fan 0x002B | none in catalog (`thermal.fan.mode`) | absent | no row | no source | no source | `:238-243`, `:30` access `RW` `VO`, non-volatile, constraint `desc`. Values (`:102-109`): `Off` 0 `M`, `Low` 1 `O`, `Medium` 2 `O`, `High` 3 `M`, `On` 4 `D`, `Auto` 5 `AUT`, `Smart` 6 `D`. `thermal.mode.terminal_unit` includes `fan_only` among HVAC mode symbols (pack `:91`) and is not this enum. |
| FanModeSequence | attribute | 0x0001 | `FanModeSequenceEnum` enum8 | `M` | Fan 0x002B | none in catalog (`thermal.fan.mode_sequence`) | absent | no row | no source | no source | `:246-250`, `:31` access `R` `V`, fixed. Values (`:130-136`): `OffLowMedHigh` 0 `[!AUT].a`, `OffLowHigh` 1 `[!AUT].a`, `OffLowMedHighAuto` 2 `[AUT].b`, `OffLowHighAuto` 3 `[AUT].b`, `OffHighAuto` 4 `[AUT].b`, `OffHigh` 5 `[!AUT].a`. |
| PercentSetting | attribute | 0x0002 | `percent` uint8; catalog canonical unit `thermal.demand.level` `unit.ratio` | `M` | Fan 0x002B | `thermal.demand.level` partial | present | unknown / matter.unmapped.v1 (extract line 184) | defined | unit; resolution; nullability; subject | `:253-258`, `:32` access `RW` `VO`, nullable, constraint `max 100`. Pack `:34`: quantity, ventilation system, `unit.ratio`, 0 to 1. One catalog ratio is not both this attribute and `PercentCurrent`. |
| PercentCurrent | attribute | 0x0003 | `percent` uint8 | `M` | Fan 0x002B | none in catalog (`thermal.fan.speed_ratio`) | absent | no row | no source | no source | `:261-265`, `:33` access `R` `V`, constraint `max 100`. Not nullable. |
| SpeedMax | attribute | 0x0004 | `uint8` | `SPD` | none in this group | none in catalog (`thermal.fan.speed_step_maximum`) | absent | no row | no source | no source | `:268-273`, `:34` access `R` `V`, fixed, constraint `1 to 100`. |
| SpeedSetting | attribute | 0x0005 | `uint8` | `SPD` | none in this group | none in catalog (`thermal.fan.speed_step_setting`) | absent | no row | no source | no source | `:276-281`, `:35` access `RW` `VO`, nullable, constraint `max speedMax`. |
| SpeedCurrent | attribute | 0x0006 | `uint8` | `SPD` | none in this group | none in catalog (`thermal.fan.speed_step`) | absent | no row | no source | no source | `:284-288`, `:36` access `R` `V`, constraint `max speedMax`. |
| RockSupport | attribute | 0x0007 | `RockBitmap` map8 | `RCK` | none in this group | none in catalog (`thermal.fan.rock_support`) | absent | no row | no source | no source | `:291-296`, `:37` access `R` `V`, fixed, constraint `min 1`. Members all `M`: `RockLeftRight` 0, `RockUpDown` 1, `RockRound` 2 (`:154-157`). |
| RockSetting | attribute | 0x0008 | `RockBitmap` map8 | `RCK` | none in this group | none in catalog (`thermal.fan.rock_setting`) | absent | no row | no source | no source | `:299-303`, `:38` access `RW` `VO`, constraint `desc`. |
| WindSupport | attribute | 0x0009 | `WindBitmap` map8 | `WND` | none in this group | none in catalog (`thermal.fan.wind_support`) | absent | no row | no source | no source | `:306-311`, `:39` access `R` `V`, fixed, constraint `min 1`. Members all `M`: `SleepWind` 0, `NaturalWind` 1 (`:193-195`). |
| WindSetting | attribute | 0x000A | `WindBitmap` map8 | `WND` | none in this group | none in catalog (`thermal.fan.wind_setting`) | absent | no row | no source | no source | `:314-318`, `:40` access `RW` `VO`, constraint `desc`. |
| AirflowDirection | attribute | 0x000B | `AirflowDirectionEnum` enum8 | `DIR` | none in this group | none in catalog (`thermal.fan.airflow_direction`) | absent | no row | no source | no source | `:321-324`, `:41` access `RW` `VO`. Values `M`: `Forward` 0, `Reverse` 1 (`:78-80`). `thermal.relation.air_supply` is a supplies relation, medium air, not this enum (pack relation table; catalog compact line 368). |
| Step | command | 0x00 | request, response `status` | `STEP` | none in this group | none in catalog (`thermal.operation.set_fan_step`) | absent | no row | no source | no source | `:328-338`, `:46` access operate. |
| Step.Direction | command field | 0 | `StepDirectionEnum` enum8 | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:334`. Values `M`: `Increase` 0, `Decrease` 1 (`:174-176`). |
| Step.Wrap | command field | 1 | `bool` | `O` | none in this group | none in catalog | absent | no row | no source | no source | `:335`. Default false. |
| Step.LowestOff | command field | 2 | `bool` | `O` | none in this group | none in catalog | absent | no row | no source | no source | `:336`. Default true. |

## Cluster OccupancySensing

Id `0x0406`, revision 7 (`definition_gen.go:6-7`, `:22-25`). Package `occupancysensing`. No commands in `Definition`.

No device type in this job's list has OccupancySensing as a mandatory server. Thermostat has it as an optional client (`go-fabric@v0.22.2:device/thermostat_gen.go:68-69`). `go-fabric@v0.22.2:device/occupancy_sensor_gen.go:15-19` and `:38-40`, not in the assigned list, is OccupancySensor id `0x0107` revision 4 with OccupancySensing server conformance `M`, Mandatory true, and no feature constraint. `go-fabric@v0.22.2:docs/reference/device-types.md:765` matches. Many other device files name the cluster as optional; they are not repeated here. Because the cluster is not a mandatory server for this group, its `M` attributes are not mandatory for a device type of this group.

Feature bit 8 is not declared (`:57-66`).

| element | kind | id | type / unit | conformance (as declared) | mandatory for which device types | SemReg element(s) that would feed it | catalog status at docs-semantic@de3a0b49535582ad51a0ec23011d3aebf9c04c76: | target row disposition (+reason) | source status | loss | notes / locator |
|---|---|---|---|---|---|---|---|---|---|---|---|
| OTHER | feature | bit 0 | FeatureMap bit, title Other | `O.a+` | none in this group | none in catalog | absent | no row | no source | no source | `:195`. Choice `a`, one or more. |
| PIR | feature | bit 1 | FeatureMap bit, title PassiveInfrared | `O.a+` | none in this group | none in catalog | absent | no row | no source | no source | `:196`. |
| US | feature | bit 2 | FeatureMap bit, title Ultrasonic | `O.a+` | none in this group | none in catalog | absent | no row | no source | no source | `:197`. |
| PHY | feature | bit 3 | FeatureMap bit, title PhysicalContact | `O.a+` | none in this group | none in catalog | absent | no row | no source | no source | `:198`. |
| AIR | feature | bit 4 | FeatureMap bit, title ActiveInfrared | `O.a+` | none in this group | none in catalog | absent | no row | no source | no source | `:199`. |
| RAD | feature | bit 5 | FeatureMap bit, title Radar | `O.a+` | none in this group | none in catalog | absent | no row | no source | no source | `:200`. |
| RFS | feature | bit 6 | FeatureMap bit, title RfSensing | `O.a+` | none in this group | none in catalog | absent | no row | no source | no source | `:201`. |
| VIS | feature | bit 7 | FeatureMap bit, title Vision | `O.a+` | none in this group | none in catalog | absent | no row | no source | no source | `:202`. |
| OCCEVENT | feature | bit 9 | FeatureMap bit, title OccupancyEvent | `[Rev >= v7]` | none in this group | none in catalog | absent | no row | no source | no source | `:203`. Optional if revision is at least 7. |
| Occupancy | attribute | 0x0000 | `OccupancyBitmap` map8 | `M` | none in this group | none in catalog (`thermal.status.occupancy`) | absent | no row | no source | no source | `:207-211`, `:30` access `R` `V`, constraint `0 to 1`. Member `Occupied` bit 0 width 1 `M` (`:116-117`). |
| OccupancySensorType | attribute | 0x0001 | `OccupancySensorTypeEnum` enum8 | `M, D` | none in this group | none in catalog | absent | no row | no source | no source | `:214-219`, `:31` access `R` `V`, fixed, constraint `desc`. Conformance is mandatory otherwise deprecated (`ConfOtherwise`). Values all `M`: `Pir` 0, `Ultrasonic` 1, `PirAndUltrasonic` 2, `PhysicalContact` 3 (`:157-161`). |
| OccupancySensorTypeBitmap | attribute | 0x0002 | `OccupancySensorTypeBitmap` map8 | `M, D` | none in this group | none in catalog | absent | no row | no source | no source | `:222-227`, `:32` access `R` `V`, fixed, constraint `0 to 7`. Same otherwise-deprecated conformance. Members all `M`: `Pir` 0, `Ultrasonic` 1, `PhysicalContact` 2 (`:135-138`). |
| HoldTime | attribute | 0x0003 | `uint16` | `O` | none in this group | none in catalog | absent | no row | no source | no source | `:230-235`, `:33` access `RW` `VM`, non-volatile. Constraint text `holdTimeLimits.holdTimeMin to holdTimeLimits.holdTimeMax`. |
| HoldTimeLimits | attribute | 0x0004 | `HoldTimeLimitsStruct` | `HoldTime` | none in this group | none in catalog | absent | no row | no source | no source | `:238-243`, `:34` access `R` `V`, fixed. Fields all `M` uint16 (`:97-100`): 0 `HoldTimeMin` constraint `min 1`; 1 `HoldTimeMax` constraint `min maxOf(holdTimeMin, 10)`; 2 `HoldTimeDefault` constraint `holdTimeMin to holdTimeMax`. |
| PirOccupiedToUnoccupiedDelay | attribute | 0x0010 | `uint16` | `[HoldTime & (PIR \| !PIR & !US & !PHY)], D` | none in this group | none in catalog | absent | no row | no source | no source | `:246-251`, `:35` access `RW` `VM`, non-volatile, default 0. Otherwise deprecated. |
| PirUnoccupiedToOccupiedDelay | attribute | 0x0011 | `uint16` | `HoldTime & (PIR \| !PIR & !US & !PHY) & PirUnoccupiedToOccupiedThreshold, [HoldTime & (PIR \| !PIR & !US & !PHY)], D` | none in this group | none in catalog | absent | no row | no source | no source | `:254-259`, `:36` access `RW` `VM`, non-volatile, default 0. |
| PirUnoccupiedToOccupiedThreshold | attribute | 0x0012 | `uint8` | `HoldTime & (PIR \| !PIR & !US & !PHY) & PirUnoccupiedToOccupiedDelay, [HoldTime & (PIR \| !PIR & !US & !PHY)], D` | none in this group | none in catalog | absent | no row | no source | no source | `:262-268`, `:37` access `RW` `VM`, non-volatile, constraint `1 to 254`, default 1. |
| UltrasonicOccupiedToUnoccupiedDelay | attribute | 0x0020 | `uint16` | `[HoldTime & US], D` | none in this group | none in catalog | absent | no row | no source | no source | `:271-276`, `:38` access `RW` `VM`, non-volatile, default 0. |
| UltrasonicUnoccupiedToOccupiedDelay | attribute | 0x0021 | `uint16` | `HoldTime & US & UltrasonicUnoccupiedToOccupiedThreshold, [HoldTime & US], D` | none in this group | none in catalog | absent | no row | no source | no source | `:279-284`, `:39` access `RW` `VM`, non-volatile, default 0. |
| UltrasonicUnoccupiedToOccupiedThreshold | attribute | 0x0022 | `uint8` | `HoldTime & US & UltrasonicUnoccupiedToOccupiedDelay, [HoldTime & US], D` | none in this group | none in catalog | absent | no row | no source | no source | `:287-293`, `:40` access `RW` `VM`, non-volatile, constraint `1 to 254`, default 1. |
| PhysicalContactOccupiedToUnoccupiedDelay | attribute | 0x0030 | `uint16` | `[HoldTime & PHY], D` | none in this group | none in catalog | absent | no row | no source | no source | `:296-301`, `:41` access `RW` `VM`, non-volatile, default 0. |
| PhysicalContactUnoccupiedToOccupiedDelay | attribute | 0x0031 | `uint16` | `HoldTime & PHY & PhysicalContactUnoccupiedToOccupiedThreshold, [HoldTime & PHY], D` | none in this group | none in catalog | absent | no row | no source | no source | `:304-309`, `:42` access `RW` `VM`, non-volatile, default 0. |
| PhysicalContactUnoccupiedToOccupiedThreshold | attribute | 0x0032 | `uint8` | `HoldTime & PHY & PhysicalContactUnoccupiedToOccupiedDelay, [HoldTime & PHY], D` | none in this group | none in catalog | absent | no row | no source | no source | `:312-318`, `:43` access `RW` `VM`, non-volatile, constraint `1 to 254`, default 1. |
| OccupancyChanged | event | 0x00 | info | `OCCEVENT, O` | none in this group | none in catalog | absent | no row | no source | no source | `:322-329`, `:48`. Otherwise optional. prior accounting reason names `thermal.event.occupancy_changed`, which is not in the catalog. |
| OccupancyChanged.Occupancy | event field | 0 | `OccupancyBitmap` map8 | `M` | none in this group | none in catalog | absent | no row | no source | no source | `:327`. |

## Mandatory elements without a source

Unconditional `M` elements of a cluster that a device type of this group declares as a mandatory server, and for which the catalog has no element. Feature-gated thermostat elements are not in this list: neither Thermostat nor RoomAirConditioner sets a Thermostat feature (`go-fabric@v0.22.2:device/thermostat_gen.go:40-43`, `go-fabric@v0.22.2:device/room_air_conditioner_gen.go:52-55`).

| element | where | device types | catalog |
|---|---|---|---|
| ControlSequenceOfOperation 0x001B | Thermostat server | Thermostat 0x0301; RoomAirConditioner 0x0072 | none in catalog  |
| SetpointRaiseLower.Mode field 0 | Thermostat command 0x00, itself `M` | same | none in catalog. The command has a partial catalog element; the field does not. |
| SetpointRaiseLower.Amount field 1 | Thermostat command 0x00 | same | none in catalog |
| FanMode 0x0000 | FanControl server | Fan 0x002B | none in catalog  |
| FanModeSequence 0x0001 | FanControl server | Fan 0x002B | none in catalog  |
| PercentCurrent 0x0003 | FanControl server | Fan 0x002B | none in catalog  |

`LocalTemperature`, `SystemMode`, `SetpointRaiseLower`, and `PercentSetting` are unconditional `M` on those same device types and each has at least one partial catalog element, so they are not in this list. ThermostatUserInterfaceConfiguration and OccupancySensing are not mandatory servers for this group.

## Catalog elements of this domain without a Matter element

"This domain" here means the thermal pack facts, operations, capabilities, and the air-supply relation that a reader could place against thermostat, fan, or occupancy, and that are not used as a feed in the tables above. Circuit, store, generator, refrigerant, compressor, pump, humidity-as-its-own-cluster, flow, pressure, power, and energy facts have their field rows in `thermal-hvac-v1.md:29-47` and are not repeated; their Matter counterparts, where any, are clusters outside this job.

| catalog id | kind and subject | why it is not a feed above | target row |
|---|---|---|---|
| `thermal.setpoint.temperature_setpoint` | quantity, zone, `unit.kelvin`, 223.15 to 423.15 (pack `:24`) | Pack `:107` says this fact is distinct from the four occupied and unoccupied setpoints. `thermal.operation.set_temperature` takes this fact (pack `:240`). It is not a Matter attribute of these clusters. | unknown / matter.unmapped.v1 (extract line 239) |
| `thermal.setpoint.dhw_temperature_setpoint` | quantity, domestic hot water, `unit.kelvin`, 223.15 to 423.15 (pack `:33`) | No DHW setpoint attribute on these four clusters. | unknown / matter.unmapped.v1 (extract line 236) |
| `thermal.measurement.dhw_temperature` | quantity, domestic hot water, `unit.kelvin`, 173.15 to 473.15 (pack `:32`) | Not counted as `LocalTemperature`: the subject is domestic hot water, not zone air. | unknown / matter.unmapped.v1 (extract line 189) |
| `thermal.measurement.humidity` | quantity, zone, `unit.ratio`, 0 to 1 (pack `:23`) | Zone humidity. The humidity cluster is not in this group. | unknown / matter.unmapped.v1 (extract line 193) |
| `thermal.mode.zone` | symbol, zone (pack `:29`) | Symbols auto, comfort, eco, off (pack `:91`). `SystemModeEnum` has no comfort or eco, and has cool, heat, dry, emergency heat, fan only, precooling, sleep. | unknown / matter.unmapped.v1 (extract line 207); catalog canonical unit `thermal.mode.zone` none |
| `thermal.capability.set_temperature` | capability on the zone service (catalog compact line 305) | Constrains `thermal.setpoint.temperature_setpoint` (pack `:329-330`). Not a FeatureMap bit. | unknown / matter.unmapped.v1 (extract line 183); catalog canonical unit `thermal.setpoint.temperature_setpoint` `unit.kelvin` |
| `thermal.capability.set_mode` | capability on the system service (catalog compact line 304) | Constrains `thermal.mode.system` (pack `:330-331`). Not a FeatureMap bit. | unknown / matter.unmapped.v1 (extract line 182); catalog canonical unit `thermal.mode.system` none |
| `thermal.effect.set_temperature` | effect rule (catalog compact line 319) | Ties `set_temperature` to `temperature_setpoint`. No target line for this id in the extract (thermal lines 171-248). | no row |
| `thermal.effect.set_mode` | effect rule (catalog compact line 318) | Ties `set_mode` to `thermal.mode.system`. No extract line for this id. | no row; catalog canonical unit `thermal.mode.system` none |
| `thermal.capability.read.zone`, `thermal.capability.read.ventilation`, `thermal.capability.read.terminal_unit`, `thermal.capability.read.system` | read capabilities (catalog compact lines 299-303) | Read capabilities, not cluster elements. | unknown / matter.unmapped.v1 (extract lines 177, 180, 178, 181) |
| `thermal.status.operation`, `thermal.status.fault`, `thermal.status.maintenance` | symbols, thermal system (pack `:39-41`) | active/idle, clear/present, clear/due (pack `:92`). Not `RelayStateBitmap` and not `ACErrorCodeBitmap`. | unknown / matter.unmapped.v1 (extract lines 246, 242, 245); catalog canonical unit `thermal.status.operation` none, `thermal.status.fault` none, `thermal.status.maintenance` none |
| `thermal.status.heat_generator_operation`, `thermal.status.heat_generator_fault` | symbols, heat generator (pack `:57-58`) | Same active/idle and clear/present pattern. Not a thermostat relay or AC error bitmap. | unknown / matter.unmapped.v1 (extract lines 244, 243); catalog canonical unit `thermal.status.heat_generator_operation` none, `thermal.status.heat_generator_fault` none |
| `thermal.status.terminal_unit_operation` | symbol, terminal unit (pack `:61`) | active/idle. Not `ThermostatRunningState`. | unknown / matter.unmapped.v1 (extract line 248); catalog canonical unit `thermal.status.terminal_unit_operation` none |
| `thermal.overrun.one_day_away`, `thermal.overrun.one_day_at_home`, `thermal.overrun.party`, and the other seven `thermal.overrun.*` ids | symbols, thermal system (pack `:42-55`) | Pack `:93-96` gives each the symbols inactive, active, running, finished. Not `OccupancyBitmap` and not `TemperatureSetpointHoldEnum`. | unknown / matter.unmapped.v1 (extract lines 210-219); catalog canonical unit `thermal.overrun.one_day_away` none, `thermal.overrun.one_day_at_home` none, `thermal.overrun.party` none |
| `thermal.relation.air_supply` | relation, supplies, medium air (catalog compact line 368) | Topology from terminal unit or ventilation system to zone. Not `AirflowDirectionEnum` Forward/Reverse. | unknown / matter.relation_construct_not_adopted.v1 (extract line 220) |
| `resource.zone`, `resource.ventilation_system`, `resource.terminal_unit` | resource kinds (catalog compact lines 67, 66, 62) | Kinds, not cluster elements. No device-type id on these rows. | not a thermal target row; no device-type mapping in the catalog row |

`thermal.measurement.valve_position` (pack `:47`, `unit.ratio`, terminal unit) is not `AcLouverPosition` and is left with the other measurement facts outside this list.

## Disagreements with the prior accounting

1. Heat pump clusters. `a prior accounting` a prior claim says Heat Pump `0x0309` revision 1 has mandatory Power Source, electrical measurement clusters, Device Energy Management, and UserLabel, with Thermostat optional. `go-fabric@v0.22.2:device/heat_pump_gen.go:29-39` and `go-fabric@v0.22.2:docs/reference/device-types.md:594-598` declare one optional server, Identify `0x0003` `O`, and one optional client, Thermostat `0x0201` `O`.

2. Fan mandatory set. `a prior accounting` a prior claim says Fan `0x002B` revision 5 has mandatory Fan Control and optional OnOff. `go-fabric@v0.22.2:device/fan_gen.go:34-50` also declares Identify and Groups as mandatory servers.

3. Room air conditioner mandatory set. `a prior accounting` a prior claim says mandatory OnOff and Thermostat. `go-fabric@v0.22.2:device/room_air_conditioner_gen.go:41-44` also declares Identify as a mandatory server. The optional clusters named in a prior claim match the file.

4. AtomicResponse conformance. `a prior accounting:668` gives `resp.AtomicResponse` conformance `M`. `go-fabric@v0.22.2:cluster/spec/thermostat/definition_gen.go:2127` sets an empty `Conformance`. The id comment at `:101` says `O`. The prior accounting `M` matches neither declaration in that file.

5. Deprecated elements described as absent from Matter. `a prior accounting:599`, `:615-617`, `:633`, `:640-642` say the deprecated thermostat attributes are "deprecated or disallowed in Matter 1.6.1: no element". The same phrase is used for `OccupancySensorType`, `OccupancySensorTypeBitmap`, and the nine delay attributes (`a prior accounting:751-761`). `go-fabric@v0.22.2:cluster/spec/thermostat/definition_gen.go` still lists the thermostat attributes with conformance `D`. `go-fabric@v0.22.2:cluster/spec/occupancysensing/definition_gen.go:216` and `:224` give `OccupancySensorType` and `OccupancySensorTypeBitmap` conformance `M, D`. The delay attributes remain, with a deprecated alternative in the conformance text (`:248` and the following attribute blocks). Deprecated in this generated model is not the same as removed.

6. Occupancy event coverage. `a prior accounting:762` says `OccupancyChanged` is covered by `thermal.event.occupancy_changed`. The catalog's `thermal.*` ids (compact extract lines 293-396) include no `thermal.event.` id.

7. "Present" versus the target row. `a prior accounting:5` defines status `present` as the ticket completing the element's target row. Line 618 marks `OutdoorTemperature` present for `thermal.measurement.outdoor_air_temperature`. Line 648 marks `SetpointRaiseLower` present for `thermal.operation.set_temperature`. Both target rows are `unknown` / `matter.unmapped.v1` (extract lines 194 and 209; the air-temperature sample of that disposition is target JSON `:8285-8286`, and the outdoor and operation rows use the same reason in the extract).

8. MinSetpointDeadBand access. `a prior accounting:607` lists access `R`. `go-fabric@v0.22.2:cluster/spec/thermostat/definition_gen.go:1722` sets `RW` string `R[W]`, read privilege view, write privilege manage. The prior accounting access legend (`a prior accounting:5`) uses `R` for read and `W` for write.

9. HvacSystemTypeConfiguration access. `a prior accounting:599` lists access `R`. `go-fabric@v0.22.2:cluster/spec/thermostat/definition_gen.go:1636` sets `R[W]` with write privilege manage.

Claims in `a prior accounting` about a driver feeding or not feeding a catalog element are not scored. Those sources do not show driver feeds. a prior claim's statement that the nine system-mode symbols match the Matter enum agrees with pack `:90-91` and `SystemModeEnum` (`definition_gen.go:657-666`): the names correspond; the audit sentence does not claim subject or value ids.

## Uncertainty

- The two catalog files, docs-semantic `api/v1/element-catalog-v1.json` and semreg `fixtures/v1/element-catalog-v1.json`, were checked at one shared line for `thermal.measurement.air_temperature` (both line 12537). They were not compared as wholes.
- Catalog element attributes for the cited facts do not carry a unit. Units and symbol lists are taken from `thermal-hvac-v1.md` at the same SHA. A reader who uses only the catalog JSON will not see `unit.kelvin`.
- `values.go:11-16` names setpoints, limits, and Temperature Measurement as the int16 times 0.01 °C encoding. It does not name `LocalTemperature`, `OutdoorTemperature`, `AcCoilTemperature`, or the temperature fields of events and schedule transitions. Those attributes use the type name `temperature` and int16 (`definition_gen.go`). The scale for the unnamed attributes is not stated on those lines.
- `LocalTemperatureCalibration` and `EmergencyHeatDelta` have no constraint in `Definition`. `SetpointChangeAmount` has none either. The scale of `SignedTemperature`, `UnsignedTemperature`, and `TemperatureDifference` is not given as a unit key. `MinSetpointDeadBand` is the exception: constraint text `0 to 12.7°C` with integer max 127 (`:1724`).
- `AtomicRequest.RequestType` is typed `enum8` with no value list (`:2145`).
- `AtomicResponse` conformance text is empty (`:2127`) and the id comment says `O` (`:101`). Which of those the generator meant is not stated.
- `StartOfWeekEnum` and `WeeklyScheduleTransitionStruct` are generated and are not referenced by `Definition`. Why they remain is not in the file.
- Groups conformance `Active` on Thermostat (`go-fabric@v0.22.2:device/thermostat_gen.go:45`) is not defined in that file. `go-fabric@v0.22.2:docs/reference/device-types.md:1109` labels the cluster optional. What condition makes Groups present is not in the sources read here.
- HVACSystemTypeBitmap and ProgrammingOperationModeBitmap members have no conformance text on their defs (`:317-321`, `:484-487`).
- OccupancySensing `M` attributes would be mandatory server elements of OccupancySensor `0x0107`, and FanControl `M` attributes would be mandatory on AirPurifier and ExtractorHood, and WaterHeater requires Thermostat with feature `HEAT`. Those device types are outside the assigned list, so they are not in the mandatory column or in section 4. See the open questions.
- Global attributes (ClusterRevision, FeatureMap, and the list attributes the cluster package comment says the runtime derives) are not entries of these `Definition.Attributes` slices. Their ids are not copied from a table in the files read for this job.
- Feed from a driver is not visible in the catalog, the pack, the target, or go-fabric. Source status stays `defined` or `no source`.
