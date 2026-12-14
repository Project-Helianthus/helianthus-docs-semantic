---
status: "simulated acceptance passed"
---

# QQ17 CAN acceptance

The receipt records the gateway and independent host results with simulated CAN traffic and the remaining coverage limits. [CAN receipt](../receipts/can.json) · [Issue #298](https://github.com/Project-Helianthus/helianthus-docs-semantic/issues/298)

The independent test opens the enabled GB02 CAN instance documents one at a time with the CAN factory and SemReg host selected by the acceptance module. The module uses the merged CAN registry low-voltage driver. A replay peer supplies frames and records submissions. Consumers read the host's semantic cut and native tree and invoke methods through Prepare, Invoke and WaitOutcome. [Acceptance module](../go.mod) · [CAN registry PR #262](https://github.com/Project-Helianthus/helianthus-canbusreg/pull/262)

## Configured GB02 instances

| Instance | Independent host observations | Named command results |
| --- | --- | --- |
| V104 | Battery state of charge is available as an exact ratio of 0.5 | The configured observer sends nothing. The explicit inverter role starts a periodic heartbeat |
| PCS standard | Pack current is available as −1 A. A partial update refreshes the current while the invalid state-of-charge field retains its prior value and receipt | Clock and discovery submit. Extended commands are denied |
| PCS extended | Pack voltage is available as 466 V. Native readings match the CC05 receipt after exact numeric comparison | Clock, discovery and extended time submit. The named stack state, secondary quantity and update coordination commands are denied |
| LINK, two sources | Pack 02 current is available as 1 A. The source-specific native readings match the CC03 receipt | The LINK clock submits |

[Independent GB02 matrix test](../twohost/can/matrix_test.go) · [CC03 receipt](../manifests/CC03.json) · [CC05 receipt](../manifests/CC05.json) · [GB02 gateway PR](https://github.com/Project-Helianthus/helianthus-gateway/pull/1847)

The gateway's `TestDriversHostInstanceDocuments` checks option translation and planning. `TestGatewayHostRegistrationAdmitsConfiguredInstances` checks the enabled/unmatched and disabled/planned partition with no CAN factory selected. GB02 selects `NewFactory()` for its process path. The CC03 LINK and CC05 PCS whole-session receipts compare acquisitions, native readings and withdrawal across two lifecycles with empty sends. The CC05 Gree comparison is an opaque candidate snapshot.

[Gateway option translation and planning](https://github.com/Project-Helianthus/helianthus-gateway/blob/main/cmd/gateway/drivers_test.go) · [Gateway registration partition](https://github.com/Project-Helianthus/helianthus-gateway/blob/main/cmd/gateway/gateway_host_assembly_test.go) · [Gateway factory selection](https://github.com/Project-Helianthus/helianthus-gateway/blob/main/cmd/gateway/drivers.go)

## Linux gateway replay

`TestGatewayCANVcan` starts the unmodified gateway once per fixture configuration. It compares the gateway fixture with the independent host fixture and substitutes the Linux interface index in each explicit route context. A peer injects the existing frames on vcan. The test compares the MCP member identity, availability, exact value, unit and validity with the independent host's native rows. It checks source-specific LINK rows and that the PCS partial update retains the prior state-of-charge receipt. Each host uses its own receipt clock. The test invokes the same named methods through MCP and checks the exact bus frames for submissions and silence after refusals. [Gateway vcan test](../twohost/can/gateway_linux_test.go) · [Independent host vectors](../twohost/can/matrix_test.go)

The orchestrator ran `TestGatewayCANVcan` against the GB04 Linux ARM64 candidate in a private network namespace with only loopback and four Linux vcan interfaces. The candidate's CAN registry module matched the acceptance module pin. The test exited 0 in 4.43 s. All four configured cases passed (`v104` in 1.15 s, `pcs-standard` in 1.35 s, `pcs-extended` in 1.10 s, and `link-two-sources` in 0.82 s). The independent host and cumulative SemReg probes also passed. [Acceptance module](../go.mod) · [Cumulative probes](../probes/README.md)

The execution record pairs the SHA-256 of the retained gateway executable with the test results. The binary's build metadata carries no source revision. [Gateway vcan execution record](gateway-vcan-run.json)

QQ17 merge remains pending until GB04 lands in gateway main and its CAN registry module matches the tested pin. The gateway run covers the four configured instances. The independent host covers the Gree deadline and qualified report. Physical verification was outside the run.

Use a disposable Linux environment with SocketCAN and vcan available, iproute2, permission to create an isolated network namespace, and both source trees and their Go modules available locally. Run from the semantic repository root. Set `QQ17_GATEWAY_CHECKOUT` to the absolute path of the GB04 gateway checkout or its merged equivalent, with the same CAN and SemReg modules as the acceptance module.

```sh
(
set -eu
mkdir -p .tmp/codex-fix-r3
export QQ17_GATEWAY_BINARY="$PWD/.tmp/codex-fix-r3/gateway"
export QQ17_GATEWAY_CHECKOUT
(
  cd "$QQ17_GATEWAY_CHECKOUT"
  GOWORK=off GOPROXY=off go build -mod=readonly -buildvcs=false -o "$QQ17_GATEWAY_BINARY" ./cmd/gateway
)
sha256sum "$QQ17_GATEWAY_BINARY"
cd acceptance
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  for iface in synthetic-v104 synthetic-pcs synthetic-ext synthetic-link; do
    ip link add dev "$iface" type vcan
    ip link set "$iface" up
  done
  GOWORK=off GOPROXY=off go test -mod=readonly -count=1 -timeout=2m -run "^TestGatewayCANVcan$" -v ./twohost/can
'
)
```

The test accepts only loopback and the four vcan links. It creates a fresh state directory per gateway process under `.tmp/codex-fix-r3` and keeps the process logs there.

## Declared Gree receive lifecycle on Linux

`TestGatewayGreeVcan` starts an unmodified gateway with one `gree-vrf-can` instance declared through `-fieldbus-instances`. It checks the `canbusreg` namespace and reads the native indoor ambient temperature point for unit `0x20`. The initial observation is 22 °C. The test waits for STOPPED at the accepted revision and injects 27 °C while the instance is stopped. Before and after the revisioned start, any retained sample must have the initial value and receipt with stale validity. The test requires zero received frames at the new RUNNING revision, then verifies a fresh 24 °C observation with the same native identity and exactly two received frames.

The test checks member generation agreement between the point and receive counter within each lifetime. It orders the two receipts on the same gateway process's SocketCAN receive clock. The vcan peer checks for zero gateway transmissions through process shutdown. [Gree lifecycle test](../twohost/can/gateway_gree_linux_test.go) · [Native point members](https://github.com/Project-Helianthus/helianthus-docs-canbus/blob/main/protocols/gree/gree-vrf-receive-provider.md#managed-driver-native-point-members) · [Declared runtime controls](https://github.com/Project-Helianthus/helianthus-gateway/blob/main/docs/architecture/managed-sidecar-composition.md#declared-fieldbus-instances)

Use a Linux checkout of the gateway with declared fieldbus lifecycle control and the managed Gree native members. Set `QQ17_GATEWAY_CHECKOUT` to its absolute path for the build and `QQ17_GATEWAY_BINARY` to an absolute output path in an existing writable directory. Run from the semantic repository root in a disposable Linux environment with SocketCAN, vcan, iproute2 and network namespace permissions. The test consumes the binary path directly.

```sh
(
set -eu
export QQ17_GATEWAY_BINARY
(
  cd "$QQ17_GATEWAY_CHECKOUT"
  GOWORK=off GOPROXY=off go build -mod=readonly -buildvcs=false -o "$QQ17_GATEWAY_BINARY" ./cmd/gateway
)
cd acceptance
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  ip link add dev synthetic-gree type vcan
  ip link set synthetic-gree up
  GOWORK=off GOPROXY=off go test -mod=readonly -count=1 -timeout=2m -run "^TestGatewayGreeVcan$" -v ./twohost/can
'
)
```

For a compile-only check from `acceptance`, set `LINUX_TEST_BINARY` to an absolute output path and run:

```sh
GOWORK=off GOOS=linux GOARCH=arm64 CGO_ENABLED=0 GOPROXY=off go test -mod=readonly -c -o "$LINUX_TEST_BINARY" ./twohost/can
```

Cross-compilation checks the Linux test build. With `QQ17_GATEWAY_BINARY` unset, selecting the test on Linux reports a skip. Isolated execution and platform coverage are pending in the gateway issue, along with its remaining acceptance. The test uses synthetic receive traffic and calls no protocol command. [Gateway issue #1468](https://github.com/Project-Helianthus/helianthus-gateway/issues/1468)

## Standard PCS slot current on Linux

`TestGatewayPCSOrdinarySlotVcan` is a separate case from `TestGatewayCANVcan`. It starts the unmodified gateway with only the documented `pcs-standard` options and the ordinary bank, taken from the gateway fixture the matrix test already compares. No option for the other CAN routes is passed. A peer injects valid standard-identifier 0x326 slot frames on the verified synthetic PCS link. The synthetic frame carries the configured native slot, a voltage word, the current word at byte offset 3, a low state-of-charge byte and zero padding. The measurement context is the one in the existing instance.

The ordinary bank subtracts 4000 counts from the big-endian current word and divides by ten. The 4000-count sample is therefore zero amperes and cannot tell the banks apart. The case sends 4100 counts, expected as 10 A, then 3900 counts, expected as −10 A. The expectations are written in the test and checked against that rule, not copied from either output. For each sample the test reads the native member `growatt.bms.pcs.standard.326.current` from the independent host row and from the gateway's public `driver_member_get`. It checks the member identity, the live or current status, validity `good`, unit `A` and the exact signed value on both outputs. The driver may print the number as an exponent (`1e1`), so the comparison is numeric. A raw word, a decoder without the offset or scaling, the parallel bank (−590 A for 4100 counts) and a magnitude-only decoder each fail with the wrong model named. Receipts come from different clocks and are compared only for being positive and, in the gateway, increasing. The vcan peer requires zero gateway frames after each sample and through process shutdown. The case invokes no method and sends no request on CAN.

`TestPCSSlotIndependentHost` runs the independent-host half alone, without a gateway or any socket, and `TestPCSSlotExpectationsAreIndependent` checks the written expectations against the rule. Neither reads a gateway binary.

[Slot current test](../twohost/can/gateway_pcs_slot_linux_test.go) · [Native slot decoder](https://github.com/Project-Helianthus/helianthus-canbusreg/blob/main/growatt_pcs_slots.go) · [Native selection test](https://github.com/Project-Helianthus/helianthus-canbusreg/blob/main/growatt_project_selection_vocabulary_test.go) · [Native protocol page](https://github.com/Project-Helianthus/helianthus-docs-canbus/tree/main/protocols/growatt) · [Native owner issue](https://github.com/Project-Helianthus/helianthus-canbusreg/issues/80)

Use the same Linux checkout, binary and permissions as the matrix test, but create only loopback and `synthetic-pcs` in the namespace. The test refuses any other link. Run from the semantic repository root:

```sh
(
set -eu
export QQ17_GATEWAY_BINARY QQ17_GATEWAY_CHECKOUT
cd acceptance
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  ip link add dev synthetic-pcs type vcan
  ip link set synthetic-pcs up
  GOWORK=off GOPROXY=off go test -mod=readonly -count=1 -timeout=2m -run "^TestGatewayPCSOrdinarySlotVcan$" -v ./twohost/can
'
)
```

`QQ17_GATEWAY_BINARY` is the absolute path of the gateway executable under test and `QQ17_GATEWAY_CHECKOUT` the absolute path of the checkout that supplies the fixture options. Without the binary the case reports a skip, never a pass. The existing matrix, fixtures and CAN receipt are unchanged.

Evidence limits:

- Cross-compilation only builds the focused Linux test binary with the command in the compile-only check above. It executes nothing.
- The independent-host half runs against the acceptance module's pinned CAN registry driver. The gateway half runs only when the invocation above is executed with an actual gateway binary, and its result belongs to that run. The gateway's own CAN registry module can differ from the acceptance pin, and both must publish the row named above.
- Virtual execution on vcan shows the gateway selection and decoder path for synthetic frames. It does not qualify the Growatt PCS on a physical bus and says nothing about the parallel bank, the other slot frames or the other PCS routes.
- The native test and decoder remain owned by the CAN registry. This case checks which bank the configured gateway selection reaches and does not close the native owner issue.

## Additional CAN profiles

- `TestSecondHostLowVoltageProfiles/v104-inverter` discovers the heartbeat name and observes three standard heartbeat frames at one-second cadence from the explicitly configured inverter, using the public factory and its live scheduler. The observer receives a replayed heartbeat and sends nothing over the same interval. The inverter proof exercises lifecycle-driven publication.
- `TestSecondHostLowVoltageProfiles/v108` invokes the discovered clock event, serial query and history query methods through the host. The replay bus records five clock event frames one second apart and one frame for each query. The named outcomes report local submission. The test replays serial and history responses and checks the native frame and battery rows and the raw fragment and history bytes. The owner test below verifies query correlation.
- Common projection and monitor have no documented commands for these profiles. Their independent host method inventories are empty.
- Gree exposes native time and clock methods and a property method that submit to the simulated bus. The manual setpoint method requires an explicit deadline. Before submission the cut shows 295.15 K. A matching report changes the cut to 296.15 K and returns `reported`. A different interface name, interface index, family, unit, type, coordinate, or value, a receipt tied with submission, and a receipt after the deadline leave the call at `not reported` despite local submission. The test observes a simulated report and the host value. Hardware application is outside this receipt.

[Independent profile and Gree tests](../twohost/can/profiles_test.go) · [Growatt native contracts](https://github.com/Project-Helianthus/helianthus-docs-canbus/tree/main/protocols/growatt) · [Gree command contract](https://github.com/Project-Helianthus/helianthus-docs-canbus/blob/main/protocols/gree/gree-vrf-can-command-contract.md)

## Component evidence and follow-up

- `TestHostRunsConfiguredInverterHeartbeat` uses a deterministic clock to verify startup and exact cadence, observer and common silence, and no heartbeat after close. `TestHostDispatchesLowVoltageNativeCommands` checks named V108 dispatch, exact clock event timing, cancellation and receive-loop correspondence. The owner test checks that the interface and battery match. A matching serial frame zero establishes the documented response and the driver retains later fragments. Wire ordering and the end marker are unspecified. A matching history frame zero establishes correspondence and its body stays `pending/raw`. [Owner low-voltage host tests](https://github.com/Project-Helianthus/helianthus-canbusreg/blob/main/driver/can_factory_low_voltage_host_test.go)
- `TestSecondHostReplaysConfiguredProfiles` compares the semantic capture of two driver-owned host runs for Growatt profiles. `TestSecondHostCommandsMatchAcrossRuns` compares traces from a package-local typed send path. [Owner host replay and typed send tests](https://github.com/Project-Helianthus/helianthus-canbusreg/blob/main/driver/can_factory_host_test.go)
- `TestGreeHostedSettingObservesMatchingReport` checks the running instance's package-local named dispatch and matching report. `TestEverySettingAndPropertyRowSendsExactlyOneFrameThroughTheRecordingSender` checks the broader Gree command inventory at the typed sender. `TestGreeVRFWriteOutcomeReceiptFences` covers the generation field at the public outcome function. The independent host exercises one property, both clocks and the manual setpoint. Other named settings and properties, plus generation replacement through the real host, remain open. [Instance readback test](https://github.com/Project-Helianthus/helianthus-canbusreg/blob/main/driver/can_factory_gree_instance_test.go) · [Command inventory tests](https://github.com/Project-Helianthus/helianthus-canbusreg/blob/main/driver/rows/gree/sendproof_test.go) · [Receipt fences](https://github.com/Project-Helianthus/helianthus-canbusreg/blob/main/gree_vrf_write_outcome_test.go)
- `TestGatewayCANWholeSessionReplay` is the donor comparison. `TestCANSessionFactoryReplaysBothLifecycles` checks the driver replay path. The Gree candidate leg in the donor comparison covers classifier output. The driver-only replay uses package-local namespace insertion for that leg. The gateway's `configuredFieldbusInstances` composes V104, PCS and LINK. V108, Common, Monitor and Gree have independent-host coverage and no configured route in that gateway composition. [Whole-session tests](https://github.com/Project-Helianthus/helianthus-canbusreg/blob/main/driver/can_factory_migration_session_test.go) · [Gateway configuration and composition](https://github.com/Project-Helianthus/helianthus-gateway/blob/main/cmd/gateway/drivers.go)
- PCS registers the extended clock change. The typed sender exercises the other legacy frame layouts. Named stack state, secondary quantity and update coordination calls are already refused. `TestLegacyIdentitiesRefuseTheOtherExtendedWrites` verifies those refusals and an empty transmit trace. [CAN registry PR #242](https://github.com/Project-Helianthus/helianthus-canbusreg/pull/242) · [CAN registry PR #245](https://github.com/Project-Helianthus/helianthus-canbusreg/pull/245) · [Named refusal test](https://github.com/Project-Helianthus/helianthus-canbusreg/blob/main/driver/can_factory_project_test.go)
