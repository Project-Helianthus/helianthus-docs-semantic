---
status: "unreleased change record"
---

# Results of the driver code move

The move manifests BB02, BB05, CC03, CC05, EE01, EE02 and EE03 now carry comparison results at the destination commits that are on main.
BB04 gains the case `bb04-growatt-prior-native-mcp`, whose output the gateway composes.
Cases that differ or could not be run have no new result; they are open comparisons.
`check` accepts a donor checkout whose HEAD is later than the donor commit, and `typed_replay.py` replays the typed-output vectors against ebusreg's publication owner.

## Open case `bb04-growatt-prior-native-mcp`

This assessment reads the gateway's replay test and its fixture on main.
The replay itself runs on Linux only and was not executed for this record.

The fixture maps every member of the earlier output to a member of the reply, including `profile`, `qualified` and `native_observation.unit_id`.

Reported as defects, because no approved difference records them for this case:

- Renamed tool: the earlier output names `modbus_v1_growatt_bms_rs485_status_get`; the gateway answers through `driver_method_call` with the method `observe-growatt-storage`.
- Additional values that the fixture lists as unrecorded: `Receipt`; `Diagnostic.ReportedGroupWord`; `Diagnostic.Windows[0]`, `[1]` and `[2]`, each with `.Offset` and `.Words`; `Diagnostic.Typed.Revision.Family`, `.FileRevision`, `.HeaderVersion` and `.CumulativeRevision`; `Diagnostic.Typed.BatteryID`, `.ReportedGroupID` and `.NativeBalanceStates`; `Diagnostic.Typed.CellVoltageGroups[0]` and `[1]`, each with `.Offset` and `.Millivolts`; `Status.StatusWords.BatteryID`, `.BatteryIDOK` and `.ExtensionWords`.
- Additional values that the fixture lists as approved: `Status.StatusWords.Conditions`, `.Flags`, `.RawBits` and `.RawWords`. This manifest has no approved difference for them.

`compare` cannot pass this case as the manifest and the test stand, on Linux either.
The manifest pins the earlier output as one field, `mcp.data`, while the test reports one field for each member, `mcp.data.<member>`, so `compare` reports `mcp.data` as missing and each reported member as unapproved.
The test also reports `native.calls`, `native.unit`, `native.read_count`, `native.write_count` and `source_key.tool`, which the manifest does not pin.
The test logs the additional values but does not report them as fields, so `compare` does not judge them.
