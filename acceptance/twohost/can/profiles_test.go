package can_test

import (
	"context"
	"encoding/hex"
	"encoding/json"
	"strconv"
	"testing"
	"time"

	"github.com/Project-Helianthus/helianthus-canbus/periodic"
	"github.com/Project-Helianthus/helianthus-canbus/receiver"
	canreg "github.com/Project-Helianthus/helianthus-canbusreg"
	candriver "github.com/Project-Helianthus/helianthus-canbusreg/driver"
	"github.com/Project-Helianthus/helianthus-canbusreg/driver/replay"
	"github.com/Project-Helianthus/helianthus-canbusreg/driver/rows/growattlowvoltage"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/host"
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
			script := replay.Script{Name: tc.name, Interface: "synthetic-can", Index: 1, Frames: []replay.Frame{tc.frame}}
			var observer *peer
			if tc.name == "v104-inverter" {
				_, _, observer = openSite(t, profileInstance(`{"profile":"growatt-bms-can-v104","cache_age":1}`), replay.Script{
					Name: "v104-observer", Interface: "synthetic-can", Index: 1, Frames: []replay.Frame{
						tc.frame,
						{ID: 0x301, Data: []byte{11, 22, 33, 44, 55, 66, 77, 88}, Monotonic: 2 * time.Millisecond},
					},
				})
			}
			ctx, site, p := startSite(t, profileInstance(tc.options), script, func() time.Duration {
				return receiver.MonotonicAt(time.Now())
			})
			if observer == nil {
				assertQuietBus(t, p)
			}
			assertQuantity(t, ctx, site, "can/fixture/battery", tc.fact, tc.unit, tc.value)
			cut, _, methods := walk(t, ctx, site)
			switch tc.name {
			case "v104-inverter":
				if len(methods) != 1 {
					t.Fatalf("heartbeat inventory: %v", methods)
				}
				methodRef(t, methods, growattlowvoltage.V104InverterHeartbeatRowID)
				ticks := time.NewTicker(10 * time.Millisecond)
				defer ticks.Stop()
				for len(p.bus.Frames()) < 3 {
					select {
					case <-ticks.C:
					case <-ctx.Done():
						t.Fatalf("inverter heartbeat: %d submissions, want 3", len(p.bus.Frames()))
					}
				}
				assertCadence(t, p.bus.Frames(), 3, 0x301, "0b16212c37424d58")
				assertQuietBus(t, observer)
			case "v108":
				if len(methods) != 3 {
					t.Fatalf("V108 inventory: %v", methods)
				}
				const query = `{"battery_id":1}`
				assertSent(t, ctx, site, cut, p, methods, growattlowvoltage.SerialQueryRowID, query, 0x212, false, "0101000000000000", "")
				assertSent(t, ctx, site, cut, p, methods, growattlowvoltage.HistoryQueryRowID, query, 0x212, false, "0201000000000000", "")
				assertV108ResponseRows(t, ctx, site, p, script)
				out := invoke(t, ctx, site, cut, methodRef(t, methods, growattlowvoltage.ClockEventRowID),
					[]byte(`{"frequency_enable":true,"year":26,"month":11,"day":27,"hour":14,"minute":30,"second":45,"clear_fault_enable":true}`))
				assertNativeSubmission(t, growattlowvoltage.ClockEventRowID, out, "")
				assertCadence(t, p.bus.Frames()[2:], 5, 0x211, "011a0b1b0e1e2d01")
			default:
				if len(methods) != 0 {
					t.Fatalf("unexpected command inventory: %v", methods)
				}
			}
		})
	}
}

func assertCadence(t *testing.T, frames []periodic.Sent, count int, id uint32, data string) {
	t.Helper()
	if len(frames) != count {
		t.Fatalf("CAN %03x: %d submissions, want %d", id, len(frames), count)
	}
	for i, sent := range frames {
		if frame := sent.Frame; frame.ID().Value() != id || frame.ID().Extended() || hex.EncodeToString(frame.Data()) != data {
			t.Fatalf("submission %d: got %x extended=%v %x, want standard %x %s", i, frame.ID().Value(), frame.ID().Extended(), frame.Data(), id, data)
		}
		// Allow for live scheduler jitter around the exact one-second interval.
		if i > 0 {
			interval := sent.Monotonic - frames[i-1].Monotonic
			if interval < 750*time.Millisecond || interval > 1250*time.Millisecond {
				t.Fatalf("CAN %03x: submission %d followed the previous one after %s, want about 1s", id, i, interval)
			}
		}
	}
}

func assertV108ResponseRows(t *testing.T, ctx context.Context, site *host.Site, p *peer, script replay.Script) {
	t.Helper()
	// Native rows expose frame observations. Query correspondence remains
	// inside the driver and is covered by its owner tests.
	at := receiver.MonotonicAt(time.Now())
	script.Frames = []replay.Frame{
		{ID: 0x324, Data: []byte{0, 1, 0x41, 0x42, 0x43, 0x44, 0x45, 0x46}, Monotonic: at, Sequence: 2, HasSequence: true},
		{ID: 0x324, Data: []byte{1, 0x47, 0x48, 0x49, 0x50, 0x51, 0x52, 0x53}, Monotonic: at + time.Millisecond, Sequence: 3, HasSequence: true},
		{ID: 0x325, Data: []byte{0, 1, 0xb1, 0xb2, 0xb3, 0xb4, 0xb5, 0xb6}, Monotonic: at + 2*time.Millisecond, Sequence: 4, HasSequence: true},
	}
	source, err := replay.Open(script)
	if err != nil {
		t.Fatal(err)
	}
	defer source.Close()
	for range script.Frames {
		record, err := source.Receive(ctx)
		if err != nil {
			t.Fatal(err)
		}
		select {
		case p.reports <- record:
		case <-ctx.Done():
			t.Fatal(ctx.Err())
		}
		select {
		case <-p.reportHandled:
		case <-ctx.Done():
			t.Fatal(ctx.Err())
		}
	}
	_, readings, _ := walk(t, ctx, site)
	const prefix = "growatt.bms.low_voltage.can.v1_08."
	serialZero := strconv.FormatInt(script.Frames[0].Monotonic.Nanoseconds(), 10)
	serialLater := strconv.FormatInt(script.Frames[1].Monotonic.Nanoseconds(), 10)
	history := strconv.FormatInt(script.Frames[2].Monotonic.Nanoseconds(), 10)
	assertReading(t, readings[prefix+"serial_battery_id"], reading{"1", "native.index", "good", serialZero})
	assertReading(t, readings[prefix+"serial_frame_number"], reading{"1", "native.raw", "good", serialLater})
	assertReading(t, readings[prefix+"serial_fragment"], reading{strconv.FormatUint(0x53525150494847, 10), "native.raw", "good", serialLater})
	assertReading(t, readings[prefix+"frame_number"], reading{"0", "native.raw", "good", history})
	assertReading(t, readings[prefix+"battery_id"], reading{"1", "native.index", "good", history})
	assertReading(t, readings[prefix+"history_bytes"], reading{strconv.FormatUint(0xb6b5b4b3b2b1, 10), "native.raw", "good", history})
	if count := len(p.bus.Frames()); count != 2 {
		t.Fatalf("query responses caused further submissions: %d frames, want 2", count)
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
			options := `{"profile":"gree-vrf-can","cache_age":30000000000,"units":[{"anchor":"equipment-main","unit":32,"zones":[{"zone":"zone-main","basis":"supply-main","priority":1}]},{"anchor":"equipment-other","unit":33}]}`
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
	options := `{"profile":"gree-vrf-can","cache_age":30000000000,"units":[{"anchor":"equipment-main","unit":54}]}`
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
