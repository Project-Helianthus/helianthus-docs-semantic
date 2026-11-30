package can_test

import (
	"context"
	"encoding/hex"
	"encoding/json"
	"math/big"
	"slices"
	"strings"
	"testing"
	"time"

	candriver "github.com/Project-Helianthus/helianthus-canbusreg/driver"
	"github.com/Project-Helianthus/helianthus-canbusreg/driver/replay"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/host"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/runtime/tree"
)

const dataDir = "../../can/testdata/"

type reading struct {
	Value      string `json:"value"`
	Unit       string `json:"unit"`
	Validity   string `json:"validity"`
	ReceivedAt string `json:"received_at"`
}

func assertReading(t *testing.T, entry host.WalkEntry, want reading) {
	t.Helper()
	if entry.Err != nil || entry.Value == nil || (entry.Value.Status != tree.StatusLiveOnly && entry.Value.Status != tree.StatusCurrent) {
		t.Fatalf("reading unavailable: %s %+v %v", entry.Descriptor.Local, entry.Value, entry.Err)
	}
	var got reading
	decode(t, entry.Value.Encoded, &got)
	gotValue, gotNumeric := new(big.Rat).SetString(got.Value)
	wantValue, wantNumeric := new(big.Rat).SetString(want.Value)
	sameValue := got.Value == want.Value || (gotNumeric && wantNumeric && gotValue.Cmp(wantValue) == 0)
	if !sameValue || got.Unit != want.Unit || got.Validity != want.Validity || got.ReceivedAt != want.ReceivedAt {
		t.Errorf("%s got %+v, want %+v", entry.Descriptor.Local, got, want)
	}
}

func receiptReadings(t *testing.T, row, name string) map[string]reading {
	t.Helper()
	var manifest struct {
		Receipts []struct {
			Kind string `json:"kind"`
			Case string `json:"case"`
			Old  string `json:"old_output"`
			New  string `json:"new_output"`
		} `json:"receipts"`
	}
	decode(t, readFile(t, "../../manifests/"+row+".json"), &manifest)
	for _, receipt := range manifest.Receipts {
		if receipt.Kind != "whole-session" || receipt.Case != name {
			continue
		}
		if receipt.Old != receipt.New {
			t.Fatal("gateway and destination receipt differ")
		}
		for _, line := range strings.Split(receipt.New, "\n") {
			if raw, ok := strings.CutPrefix(line, "lifecycle_1.native_readings="); ok {
				var out map[string]reading
				decode(t, []byte(raw), &out)
				if len(out) == 0 {
					t.Fatal("empty native readings")
				}
				return out
			}
		}
	}
	t.Fatalf("missing %s/%s receipt readings", row, name)
	return nil
}

func TestGB02ConfiguredCAN(t *testing.T) {
	instances, scripts := configuredCANMatrix(t)
	var names []string
	for _, configured := range instances {
		names = append(names, configured.Name)
		t.Run(configured.Name, func(t *testing.T) {
			ctx, site, p := openSite(t, configured.Instance, scripts[configured.Name])
			cut, readings, methods := walk(t, ctx, site)
			switch configured.Name {
			case "v104":
				assertQuantity(t, ctx, site, "can/growatt-bms-can-v104/battery", "storage.state.soc", "unit.ratio", "0.5")
			case "pcs-standard":
				assertQuantity(t, ctx, site, "can/growatt-bms-can-pcs/pack", "storage.pack.current", "unit.ampere", "-1")
				assertReading(t, readings["growatt.bms.pcs.standard.313.soc"], reading{"85", "percent", "invalid", "1000000"})
				assertReading(t, readings["growatt.bms.pcs.standard.313.current"], reading{"-1", "A", "good", "2000000"})
			case "pcs-extended":
				assertQuantity(t, ctx, site, "can/growatt-bms-can-pcs/pack", "storage.pack.voltage", "unit.volt", "466")
				for name, want := range receiptReadings(t, "CC05", configured.Name) {
					assertReading(t, readings[name], want)
				}
			case "link-two-sources":
				assertQuantity(t, ctx, site, "can/growatt-bms-can-link/pack.02", "storage.pack.current", "unit.ampere", "1")
				for name, want := range receiptReadings(t, "CC03", configured.Name) {
					assertReading(t, readings[name], want)
				}
			default:
				t.Fatal("unexpected CAN instance")
			}
			for _, command := range configuredCommands(configured.Name) {
				if command.refused != "" {
					assertBlocked(t, ctx, site, cut, p, methods, command.name, command.args, command.refused)
				} else {
					assertSent(t, ctx, site, cut, p, methods, command.name, command.args, command.id, command.extended, command.data, "")
				}
			}
		})
	}
	slices.Sort(names)
	if !slices.Equal(names, []string{"link-two-sources", "pcs-extended", "pcs-standard", "v104"}) {
		t.Fatalf("GB02 CAN matrix %v", names)
	}
}

func configuredCANMatrix(t *testing.T) ([]namedInstance, map[string]replay.Script) {
	t.Helper()
	var instances []namedInstance
	decode(t, readFile(t, dataDir+"instances.json"), &instances)
	project, err := replay.Parse(readFile(t, dataDir+"project-frames.json"))
	if err != nil {
		t.Fatal(err)
	}
	scripts := map[string]replay.Script{
		"v104": {Name: "v104", Interface: "synthetic-v104", Index: 6, Frames: []replay.Frame{
			{ID: 0x313, Data: []byte{0, 1, 0, 2, 0, 0, 50, 90}, Monotonic: time.Millisecond},
		}},
		"pcs-standard": {Name: "pcs-standard", Interface: "synthetic-pcs", Index: 7, Frames: []replay.Frame{
			{ID: 0x313, Data: []byte{0x14, 0xbe, 0xff, 0xf6, 0xff, 0xf6, 0x55, 0x63}, Monotonic: time.Millisecond},
			{ID: 0x313, Data: []byte{0x14, 0xbe, 0xff, 0xf6, 0xff, 0xf6, 0xff, 0x63}, Monotonic: 2 * time.Millisecond},
		}},
	}
	for _, script := range project.Scripts {
		scripts[script.Name] = script
	}
	return instances, scripts
}

type namedCommand struct {
	name, args string
	id         uint32
	extended   bool
	data       string
	refused    string
}

func configuredCommands(profile string) []namedCommand {
	switch profile {
	case "v104":
		return []namedCommand{{name: "growatt.bms.low_voltage.can.v1_04.command.301", args: "{}", refused: "command sends nothing"}}
	case "link-two-sources":
		return []namedCommand{{
			name: "growatt.bms.link.command.188A",
			args: `{"destination":245,"source":1,"year":2026,"month":11,"day":26,"hour":13,"minute":45,"second":30,"extra":7}`,
			id:   0x188af501, extended: true, data: "ea070b1a0d2d1e07",
		}}
	}
	const prefix = "growatt.bms.pcs.command."
	const refused = "extended command is not the configured selection"
	const clock = `{"year":26,"month":11,"day":26,"hour":13,"minute":45,"second":30}`
	const extendedClock = `{"contract":"legacy-extended-19","year":26,"month":11,"day":26,"hour":13,"minute":45,"second":30}`
	extended := namedCommand{name: prefix + "190B", args: extendedClock, refused: refused}
	if profile == "pcs-extended" {
		extended = namedCommand{prefix + "190B", extendedClock, 0x190bdff2, true, "1a0b1a0d2d1e0000", ""}
	}
	return []namedCommand{
		{prefix + "211", clock, 0x211, false, "001a0b1a0d2d1e00", ""},
		{prefix + "6F0", `{"phase":3,"parameter":9}`, 0x6f0, false, "0309000000000000", ""},
		extended,
		{name: prefix + "191A", args: `{"contract":"legacy-extended-19","current_code":1027,"state_of_charge":1541}`, refused: refused},
		{name: prefix + "191C", args: `{"contract":"legacy-extended-19","percentage":513,"byte_four":9}`, refused: refused},
		{name: prefix + "191E", args: `{"contract":"legacy-extended-19","parameter":4}`, refused: refused},
	}
}

func methodRef(t *testing.T, methods map[string]tree.MethodRef, name string) tree.MethodRef {
	t.Helper()
	method, ok := methods[name]
	if !ok {
		t.Fatalf("method %s is absent from host inventory, available %v", name, methods)
	}
	return method
}

func assertBlocked(t *testing.T, ctx context.Context, site *host.Site, cut *host.Cut, p *peer, methods map[string]tree.MethodRef, name, args, reason string) {
	t.Helper()
	before := len(p.bus.Frames())
	out := invoke(t, ctx, site, cut, methodRef(t, methods, name), []byte(args))
	if out.Error != reason || len(out.Native) != 0 || len(p.bus.Frames()) != before {
		t.Fatalf("%s: expected %q and no submission, got %+v", name, reason, out)
	}
}

func assertSent(t *testing.T, ctx context.Context, site *host.Site, cut *host.Cut, p *peer, methods map[string]tree.MethodRef, name, args string, id uint32, extended bool, data, status string) {
	t.Helper()
	before := len(p.bus.Frames())
	out := invoke(t, ctx, site, cut, methodRef(t, methods, name), []byte(args))
	assertNativeSubmission(t, name, out, status)
	frames := p.bus.Frames()
	if len(frames) != before+1 {
		t.Fatalf("%s: %d new frames, want 1", name, len(frames)-before)
	}
	got := frames[before].Frame
	if got.ID().Value() != id || got.ID().Extended() != extended || hex.EncodeToString(got.Data()) != data {
		t.Fatalf("%s: got %x extended=%v %x, want %x extended=%v %s", name, got.ID().Value(), got.ID().Extended(), got.Data(), id, extended, data)
	}
}

func assertNativeSubmission(t *testing.T, name string, out tree.Outcome, status string) {
	t.Helper()
	if out.Error != "" {
		t.Fatalf("%s: %s", name, out.Error)
	}
	var result struct {
		Accepted bool   `json:"accepted"`
		Status   string `json:"status"`
	}
	decode(t, out.Native, &result)
	if !result.Accepted || result.Status != status {
		t.Fatalf("%s: submission result %+v, want accepted with status %q", name, result, status)
	}
}

func profileInstance(options string) host.InstanceConfig {
	return host.InstanceConfig{Kind: candriver.Kind, Instance: "fixture", Enabled: true,
		Transport: json.RawMessage(`{"interface":"synthetic-can"}`), Options: json.RawMessage(options)}
}
