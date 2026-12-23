---
status: "unreleased change record"
---
The five mapping pages of the Modbus devices
([PV](../api/v1/mappings/huawei-sun2000-pv-v1.md),
[hybrid battery](../api/v1/mappings/huawei-luna2000-storage-v1.md),
[gateway meter](../api/v1/mappings/huawei-gateway-meter-infrastructure-v1.md),
[RS-485 battery](../api/v1/mappings/growatt-bms-rs485-v202-storage-v1.md) and
[charger](../api/v1/mappings/tesla-gen3-wc3-24443-evse-current-limit-v1.md))
keep their paths and point to the records that `helianthus-modbusreg` owns. The
older records and their validators are no longer here. The
[Gree VRF correspondence](../api/v1/mappings/gree-vrf-can-thermal-v1.md) states
one row for each managed read row, with the terminal-unit mode and operation,
the system, refrigerant-circuit and module-fault rows, and the reason for each
point without a fact. 27 rows of the
[scope table](../acceptance/scope/README.md) cite the published CAN
specification pages. No pack or contract version is raised.
