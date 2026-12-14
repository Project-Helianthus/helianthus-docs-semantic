package can_test

import (
	"encoding/binary"
	"math/big"
	"os"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
	"testing"
	"time"

	"github.com/Project-Helianthus/helianthus-canbus"
	"github.com/Project-Helianthus/helianthus-canbusreg/driver/replay"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/runtime/tree"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/v1/driver"
	"golang.org/x/sys/unix"
)

// The ordinary-bank slot current of the standard PCS contract. The native owner
// (DecodePCSSlots, frame 0x326) subtracts 4000 counts from the big-endian word
// at byte offset 3 and divides by ten:
// https://github.com/Project-Helianthus/helianthus-canbusreg/blob/main/growatt_pcs_slots.go
// Its isolated selection test is in:
// https://github.com/Project-Helianthus/helianthus-canbusreg/blob/main/growatt_project_selection_vocabulary_test.go
const (
	pcsSlotInterface = "synthetic-pcs"
	pcsSlotCurrent   = "growatt.bms.pcs.standard.326.current"
	pcsSlotFrameID   = 0x326
	pcsSlotNative    = 1
	pcsSlotReceipt   = "1000000"

	ordinaryBase = 4000
	parallelBase = 10000
)

// pcsSlotCase is one synthetic 0x326 sample. The expected reading is written
// out here and is not derived from the driver or from the other host's output.
type pcsSlotCase struct {
	name   string
	counts uint16
	want   reading
}

var pcsSlotCases = []pcsSlotCase{
	// 4100 counts is 100 counts above the ordinary base: 10 A.
	{name: "above-base", counts: 4100, want: reading{Value: "10", Unit: "A", Validity: "good"}},
	// 3900 counts is 100 counts below the ordinary base: -10 A.
	{name: "below-base", counts: 3900, want: reading{Value: "-10", Unit: "A", Validity: "good"}},
}

func pcsSlotFrame(counts uint16) []byte {
	// Byte 0 is the configured native slot, bytes 1-2 a voltage word, bytes 3-4
	// the current word, byte 5 the low state-of-charge byte, bytes 6-7 padding.
	data := []byte{pcsSlotNative, 0x11, 0x70, 0, 0, 44, 0, 0}
	binary.BigEndian.PutUint16(data[3:5], counts)
	return data
}

func (c pcsSlotCase) script() replay.Script {
	return replay.Script{Name: "pcs-standard-slot-" + c.name, Interface: pcsSlotInterface, Index: 7, Frames: []replay.Frame{
		{ID: pcsSlotFrameID, Data: pcsSlotFrame(c.counts), Monotonic: time.Millisecond},
	}}
}

// wrongModels lists the readings a regression in the configured bank or in the
// decoder would publish for the same frame.
func (c pcsSlotCase) wrongModels() map[string]reading {
	amperes := func(counts, base int) string {
		return new(big.Rat).SetFrac64(int64(counts-base), 10).RatString()
	}
	counts := int(c.counts)
	models := map[string]reading{
		"raw word":            {Value: strconv.Itoa(counts), Unit: "", Validity: "good"},
		"raw word in amperes": {Value: strconv.Itoa(counts), Unit: "A", Validity: "good"},
		"parallel bank":       {Value: amperes(counts, parallelBase), Unit: "A", Validity: "good"},
		"no bank offset":      {Value: amperes(counts, 0), Unit: "A", Validity: "good"},
		"no scaling":          {Value: strconv.Itoa(counts - ordinaryBase), Unit: "A", Validity: "good"},
	}
	if counts < ordinaryBase {
		models["magnitude only"] = reading{Value: amperes(abs(counts-ordinaryBase), 0), Unit: "A", Validity: "good"}
	}
	return models
}

func abs(n int) int {
	if n < 0 {
		return -n
	}
	return n
}

func sameReadingValue(got, want reading) bool {
	g, gok := new(big.Rat).SetString(got.Value)
	w, wok := new(big.Rat).SetString(want.Value)
	return got.Unit == want.Unit && got.Validity == want.Validity && (got.Value == want.Value || (gok && wok && g.Cmp(w) == 0))
}

// assertPCSSlotReading requires the documented ordinary-bank reading and names
// the wrong model when the output matches one of them.
func assertPCSSlotReading(t *testing.T, label string, c pcsSlotCase, got reading) {
	t.Helper()
	for model, wrong := range c.wrongModels() {
		if sameReadingValue(got, wrong) && !sameReadingValue(got, c.want) {
			t.Fatalf("%s: %s published %+v, the %s reading, want %+v", label, c.name, got, model, c.want)
		}
	}
	if !sameReadingValue(got, c.want) {
		t.Fatalf("%s: %s published %+v, want %+v", label, c.name, got, c.want)
	}
}

// TestPCSSlotExpectationsAreIndependent keeps the written expectations tied to
// the documented rule and apart from every wrong model.
func TestPCSSlotExpectationsAreIndependent(t *testing.T) {
	for _, c := range pcsSlotCases {
		documented := new(big.Rat).SetFrac64(int64(int(c.counts)-ordinaryBase), 10)
		if documented.Sign() == 0 {
			t.Fatalf("%s: the expected current must be nonzero", c.name)
		}
		want, ok := new(big.Rat).SetString(c.want.Value)
		if !ok || want.Cmp(documented) != 0 || c.want.Unit != "A" || c.want.Validity != "good" {
			t.Fatalf("%s: expectation %+v does not follow the documented rule (%s A)", c.name, c.want, documented.FloatString(0))
		}
		frame := pcsSlotFrame(c.counts)
		if binary.BigEndian.Uint16(frame[3:5]) != c.counts || frame[0] != pcsSlotNative || frame[6] != 0 || frame[7] != 0 {
			t.Fatalf("%s: frame %x is not a valid slot sample", c.name, frame)
		}
		for model, wrong := range c.wrongModels() {
			if sameReadingValue(wrong, c.want) {
				t.Fatalf("%s: the %s reading %+v equals the expectation", c.name, model, wrong)
			}
		}
	}
}

func pcsStandardInstance(t *testing.T) namedInstance {
	t.Helper()
	instances, _ := configuredCANMatrix(t)
	for _, configured := range instances {
		if configured.Name == "pcs-standard" {
			var options struct {
				PCS struct {
					Flavor      string `json:"flavor"`
					ProjectCode string `json:"project_code"`
					Release     string `json:"release"`
					Bank        string `json:"bank"`
					Direction   string `json:"direction"`
					Slot        string `json:"slot"`
				} `json:"pcs"`
			}
			decode(t, configured.Instance.Options, &options)
			if options.PCS.Flavor != "pcs-standard" || options.PCS.Bank != "ordinary" || options.PCS.ProjectCode != "QAAA" ||
				options.PCS.Release != "0011" || options.PCS.Direction != "bms-to-pcs" || options.PCS.Slot != strconv.Itoa(pcsSlotNative) {
				t.Fatalf("pcs-standard instance is not the documented ordinary-bank configuration: %+v", options.PCS)
			}
			return configured
		}
	}
	t.Fatal("pcs-standard instance is missing from the independent host matrix")
	return namedInstance{}
}

// independentSlotReading opens a fresh independent host on the sample's
// frames and returns the native slot-current reading with its identity checked.
func independentSlotReading(t *testing.T, configured namedInstance, c pcsSlotCase) (tree.Ref, reading) {
	t.Helper()
	ctx, site, _ := openSite(t, configured.Instance, c.script())
	_, rows, _ := walk(t, ctx, site)
	entry, ok := rows[pcsSlotCurrent]
	if !ok || entry.Err != nil || entry.Value == nil {
		t.Fatalf("independent host did not expose %s for %s: %+v", pcsSlotCurrent, c.name, entry)
	}
	d := entry.Descriptor
	if d.Local != pcsSlotCurrent || d.Namespace != "canbusreg" || d.Instance.Instance != configured.Instance.Instance {
		t.Fatalf("independent host member identity: %+v", d)
	}
	var got reading
	decode(t, entry.Value.Encoded, &got)
	if got.ReceivedAt != pcsSlotReceipt {
		t.Fatalf("independent host receipt %q, want the replayed %s", got.ReceivedAt, pcsSlotReceipt)
	}
	assertReading(t, entry, reading{Value: c.want.Value, Unit: c.want.Unit, Validity: c.want.Validity, ReceivedAt: pcsSlotReceipt})
	assertPCSSlotReading(t, "independent host", c, got)
	return d.Ref, got
}

// TestPCSSlotIndependentHost needs no gateway: it exercises the native row of
// the standard PCS slot current in the independent SemReg host.
func TestPCSSlotIndependentHost(t *testing.T) {
	configured := pcsStandardInstance(t)
	for _, c := range pcsSlotCases {
		t.Run(c.name, func(t *testing.T) {
			independentSlotReading(t, configured, c)
		})
	}
}

func injectStandardFrame(t *testing.T, peer int, id uint32, data []byte) {
	t.Helper()
	var record [canbus.SocketCANRecordSize]byte
	binary.NativeEndian.PutUint32(record[:4], id)
	record[4] = byte(len(data))
	copy(record[8:], data)
	if n, err := unix.Write(peer, record[:]); err != nil || n != len(record) {
		t.Fatalf("inject frame %#x: wrote %d bytes, %v", id, n, err)
	}
}

// TestGatewayPCSOrdinarySlotVcan runs the unmodified gateway binary with the
// documented pcs-standard configuration and the ordinary bank against only the
// synthetic standard PCS link in the caller's isolated network namespace. It
// sends valid 0x326 slot frames and compares the gateway's public native member
// with the independent host's native row. The gateway sends no frame.
func TestGatewayPCSOrdinarySlotVcan(t *testing.T) {
	binaryPath := os.Getenv("QQ17_GATEWAY_BINARY")
	if binaryPath == "" {
		t.Skip("set QQ17_GATEWAY_BINARY in an isolated Linux namespace; see acceptance/can/README.md")
	}
	checkout := os.Getenv("QQ17_GATEWAY_CHECKOUT")
	if !filepath.IsAbs(checkout) || !filepath.IsAbs(binaryPath) {
		t.Fatal("set QQ17_GATEWAY_CHECKOUT and QQ17_GATEWAY_BINARY to absolute paths")
	}
	configured := pcsStandardInstance(t)
	instances, _ := configuredCANMatrix(t)
	options := gatewayInstanceOptions(t, checkout, instances)[configured.Name]
	index := vcanIndices(t, []string{pcsSlotInterface})[pcsSlotInterface]
	if index <= 0 {
		t.Fatal("isolated namespace is missing " + pcsSlotInterface)
	}
	flags := gatewayCANFlags(t, options, index)
	for _, required := range []string{
		"-growatt-bms-pcs-can-enabled=true",
		"-growatt-bms-pcs-can-interface=" + pcsSlotInterface,
		"-growatt-bms-pcs-can-native-profile=standard",
		"-growatt-bms-pcs-can-bank=ordinary",
		"-growatt-bms-pcs-can-project-code=QAAA",
		"-growatt-bms-pcs-can-release=0011",
	} {
		if !slices.Contains(flags, required) {
			t.Fatalf("gateway configuration lacks %s: %v", required, flags)
		}
	}
	for _, flag := range flags {
		if !strings.HasPrefix(flag, "-growatt-bms-pcs-can-") {
			t.Fatalf("gateway configuration reaches a route other than standard PCS: %s", flag)
		}
	}

	hostRefs := make(map[string]tree.Ref)
	hostReadings := make(map[string]reading)
	for _, c := range pcsSlotCases {
		hostRefs[c.name], hostReadings[c.name] = independentSlotReading(t, configured, c)
	}

	peer := bindVcan(t, index)
	// SocketCAN excludes the sending socket's own frames by default. Keep the
	// peer open through process shutdown so this check also covers shutdown.
	t.Cleanup(func() {
		assertVcanQuiet(t, peer)
		if !t.Failed() {
			t.Log("zero gateway frames on " + pcsSlotInterface + " through shutdown")
		}
	})
	gateway := startGateway(t, binaryPath, flags)
	var roster struct {
		Namespaces []struct {
			Owner, Namespace string
			Instances        []driver.InstanceKey
		}
	}
	gateway.ready(t, &roster)
	present := false
	for _, entry := range roster.Namespaces {
		if entry.Namespace == "canbusreg" {
			present = entry.Owner == string(configured.Instance.Kind) &&
				slices.Equal(entry.Instances, []driver.InstanceKey{configured.Instance.Instance})
		}
	}
	if !present {
		t.Fatalf("unexpected gateway CAN namespace: %+v", roster)
	}
	var identity struct {
		Installation string `json:"installation_key"`
	}
	decode(t, readFile(t, filepath.Join(gateway.state, "local-identity.json")), &identity)
	if identity.Installation == "" {
		t.Fatal("gateway has no installation identity")
	}
	assertVcanQuiet(t, peer)

	var previous uint64
	for _, c := range pcsSlotCases {
		key := gatewayMemberKey(t, hostRefs[c.name], pcsSlotCurrent, identity.Installation)
		if key.Namespace != "canbusreg" || key.Instance != configured.Instance.Instance || key.Local != pcsSlotCurrent {
			t.Fatalf("member key %+v is not the standard PCS slot current", key)
		}
		injectStandardFrame(t, peer, pcsSlotFrameID, pcsSlotFrame(c.counts))
		got := gateway.awaitReading(t, key, c.want)
		assertPCSSlotReading(t, "gateway", c, got)
		if !sameReadingValue(got, hostReadings[c.name]) {
			t.Fatalf("%s: gateway %+v differs from independent host %+v", c.name, got, hostReadings[c.name])
		}
		receipt, err := strconv.ParseUint(got.ReceivedAt, 10, 64)
		if err != nil || receipt <= previous {
			t.Fatalf("%s: receipt %q does not follow the previous sample's receipt %d", c.name, got.ReceivedAt, previous)
		}
		previous = receipt
		assertVcanQuiet(t, peer)
		t.Logf("%s: frame 0x326 current word %d -> %s %s %s through %s", c.name, c.counts, got.Value, got.Unit, got.Validity, pcsSlotCurrent)
	}
}
