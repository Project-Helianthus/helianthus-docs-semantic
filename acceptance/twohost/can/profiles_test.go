package can_test

import (
	"encoding/json"
	"slices"
	"strings"
	"testing"
	"time"

	"github.com/Project-Helianthus/helianthus-canbus/periodic"
	"github.com/Project-Helianthus/helianthus-canbus/receiver"
	canreg "github.com/Project-Helianthus/helianthus-canbusreg"
	candriver "github.com/Project-Helianthus/helianthus-canbusreg/driver"
	"github.com/Project-Helianthus/helianthus-canbusreg/driver/replay"
	"github.com/Project-Helianthus/helianthus-canbusreg/driver/rows/growattlowvoltage"
)

func TestSecondHostLowVoltageProfiles(t *testing.T) {
	measurement := replay.Frame{ID: 0x313, Data: []byte{0, 1, 0, 2, 0, 0, 50, 90}, Monotonic: time.Millisecond}
	for _, tc := range []struct {
		name, options     string
		frame             replay.Frame
		fact, unit, value string
	}{
		{"v104-inverter", `{"profile":"growatt-bms-can-v104","cache_age":1,"v104_role":"inverter"}`,
			measurement, "storage.state.soc", "unit.ratio", "0.5"},
		{"v108", `{"profile":"growatt-bms-can-v108"}`, measurement, "storage.state.soh", "unit.ratio", "0.9"},
		{"common", `{"profile":"growatt-bms-can-common","selection":{"scope":"local","flavor":"pcs-standard","project_code":"QAAA","release":"0006","direction":"bms-to-pcs","bank":"ordinary","endpoint":"coordinator","epoch":1}}`,
			measurement, "storage.pack.current", "unit.ampere", "0.2"},
		{"monitor", `{"profile":"growatt-bms-can-monitor"}`, replay.Frame{ID: 0x04010001, Extended: true, Data: []byte{0x64, 0, 0x3a, 0x75, 0, 0, 0, 0}, Monotonic: time.Millisecond},
			"storage.pack.voltage", "unit.volt", "10"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			ctx, site, p := openSite(t, profileInstance(tc.options), replay.Script{Name: tc.name, Interface: "synthetic-can", Index: 1, Frames: []replay.Frame{tc.frame}})
			assertQuantity(t, ctx, site, "can/fixture/battery", tc.fact, tc.unit, tc.value)
			cut, _, methods := walk(t, ctx, site)
			switch tc.name {
			case "v104-inverter":
				var receipt struct {
					Open []string `json:"open"`
				}
				decode(t, readFile(t, "../../receipts/can.json"), &receipt)
				followUp := slices.IndexFunc(receipt.Open, func(item string) bool {
					return strings.HasPrefix(item, "V104 inverter heartbeat ") && strings.Contains(item, "update "+t.Name()+" ")
				})
				if followUp < 0 {
					t.Fatalf("CAN receipt must identify %s as the test to update when the heartbeat send path is bound", t.Name())
				}
				t.Log(receipt.Open[followUp])
				if len(methods) != 1 {
					t.Fatalf("heartbeat inventory: %v", methods)
				}
				assertBlocked(t, ctx, site, cut, p, methods, growattlowvoltage.V104InverterHeartbeatRowID, "{}", "command sends nothing")
			case "v108":
				if len(methods) != 3 {
					t.Fatalf("V108 inventory: %v", methods)
				}
				assertBlocked(t, ctx, site, cut, p, methods, growattlowvoltage.ClockEventRowID,
					`{"frequency_enable":true,"year":26,"month":11,"day":27,"hour":14,"minute":30,"second":45}`, "command sends nothing")
				assertBlocked(t, ctx, site, cut, p, methods, growattlowvoltage.SerialQueryRowID, `{"battery_id":1}`, "command sends nothing")
				assertBlocked(t, ctx, site, cut, p, methods, growattlowvoltage.HistoryQueryRowID, `{"battery_id":1}`, "command sends nothing")
			default:
				if len(methods) != 0 {
					t.Fatalf("unexpected command inventory: %v", methods)
				}
			}
		})
	}
}

func TestGreeNamedSettingReadback(t *testing.T) {
	const name = "setting.73:00"
	for _, tc := range []struct {
		name, iface string
		index       int
		id          uint32
		data        []byte
		offset      time.Duration
		want        string
	}{
		{"match", "synthetic-can", 1, 0x1effd073, []byte{0, 0xe6, 0}, 10 * time.Millisecond, "reported"},
		{"other-interface", "synthetic-alt", 1, 0x1effd073, []byte{0, 0xe6, 0}, 10 * time.Millisecond, "not reported"},
		{"other-index", "synthetic-can", 2, 0x1effd073, []byte{0, 0xe6, 0}, 10 * time.Millisecond, "not reported"},
		{"other-family", "synthetic-can", 1, 0x1cffd073, []byte{0, 0xe6, 0}, 10 * time.Millisecond, "not reported"},
		{"other-unit", "synthetic-can", 1, 0x1effd0f3, []byte{0, 0xe6, 0}, 10 * time.Millisecond, "not reported"},
		{"other-type", "synthetic-can", 1, 0x1effd072, []byte{0, 0xe6, 0}, 10 * time.Millisecond, "not reported"},
		{"other-coordinate", "synthetic-can", 1, 0x1effd073, []byte{2, 0xe6, 0}, 10 * time.Millisecond, "not reported"},
		{"other-value", "synthetic-can", 1, 0x1effd073, []byte{0, 0xe7, 0}, 10 * time.Millisecond, "not reported"},
		{"before-submit", "synthetic-can", 1, 0x1effd073, []byte{0, 0xe6, 0}, time.Millisecond, "not reported"},
		{"after-deadline", "synthetic-can", 1, 0x1effd073, []byte{0, 0xe6, 0}, 0, "not reported"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			options := `{"profile":"gree-vrf-can","units":[{"anchor":"equipment-main","unit":32,"zones":[{"zone":"zone-main","basis":"supply-main","priority":1}]},{"anchor":"equipment-other","unit":33}]}`
			ctx, site, p := openSite(t, profileInstance(options), replay.Script{Name: "gree", Interface: "synthetic-can", Index: 1, Frames: []replay.Frame{
				{ID: 0x1effd010, Extended: true, Data: []byte{0, 1, 0, 1, 0, 0x40, 0x60}, Monotonic: 100 * time.Microsecond},
				{ID: 0x1effd073, Extended: true, Data: []byte{0, 0xdc, 0}, Monotonic: 200 * time.Microsecond},
			}})
			cut, _, methods := walk(t, ctx, site)
			zone, err := candriver.ZoneKey("bridge.synthetic", "fixture", "zone-main").Ref()
			if err != nil {
				t.Fatal(err)
			}
			const setpoint = "thermal.setpoint.temperature_setpoint"
			assertQuantity(t, ctx, site, string(zone.ID), setpoint, "unit.kelvin", "295.15")
			assertBlocked(t, ctx, site, cut, p, methods, name, `{"unit":32,"class":3,"value":230}`, "gree VRF setting requires an explicit deadline")
			deadline := time.Now().Add(500 * time.Millisecond)
			offset := tc.offset
			if tc.name == "after-deadline" {
				offset = receiver.MonotonicAt(deadline) + 10*time.Millisecond
			}
			report, err := replay.Open(replay.Script{Name: tc.name, Interface: tc.iface, Index: tc.index, Frames: []replay.Frame{
				{ID: tc.id, Extended: true, Data: tc.data, Monotonic: offset, Sequence: 3, HasSequence: true},
			}})
			if err != nil {
				t.Fatal(err)
			}
			t.Cleanup(func() {
				if err := report.Close(); err != nil {
					t.Error(err)
				}
			})
			record, err := report.Receive(ctx)
			if err != nil {
				t.Fatal(err)
			}
			p.afterSubmit = func(_ periodic.Submission) { p.reports <- record }
			args, err := json.Marshal(map[string]any{"unit": 32, "class": uint8(canreg.GreeVRFIndoorUnit), "value": 230, "deadline": deadline})
			if err != nil {
				t.Fatal(err)
			}
			assertSent(t, ctx, site, cut, p, methods, name, string(args), 0x1cbfd073, true, "0003e600", tc.want)
			select {
			case <-p.reportHandled:
			case <-ctx.Done():
				t.Fatalf("readback record did not reach the receive loop: %v", ctx.Err())
			}
			if tc.want == "reported" {
				assertQuantity(t, ctx, site, string(zone.ID), setpoint, "unit.kelvin", "296.15")
			}
		})
	}
}

func TestGreeNamedClockAndProperty(t *testing.T) {
	options := `{"profile":"gree-vrf-can","units":[{"anchor":"equipment-main","unit":54}]}`
	ctx, site, p := openSite(t, profileInstance(options), replay.Script{Name: "gree", Interface: "synthetic-can", Index: 1})
	cut, _, methods := walk(t, ctx, site)
	assertSent(t, ctx, site, cut, p, methods, "time",
		`{"year":24,"month":12,"day":31,"hour":23,"minute":59,"second":58,"weekday":7}`,
		0x04820000, true, "2412312359580702", "")
	assertSent(t, ctx, site, cut, p, methods, "clock",
		`{"year":24,"month":12,"day":31,"hour":23,"minute":59,"second":58,"weekday":6}`,
		0x04820084, true, "2412312359580602", "")
	assertSent(t, ctx, site, cut, p, methods, "property.0b",
		`{"unit":54,"seed":478150656,"value":162}`, 0x1c9fdb71, true, "0001a2", "")
}
