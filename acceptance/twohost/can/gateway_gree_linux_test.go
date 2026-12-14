package can_test

import (
	"encoding/binary"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"slices"
	"strconv"
	"testing"
	"time"

	"github.com/Project-Helianthus/helianthus-canbus"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/runtime/tree"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/v1/driver"
	"golang.org/x/sys/unix"
)

const (
	greeInterface = "synthetic-gree"
	greeNamespace = "canbusreg"
	greeInstance  = "gree-vrf-can"
	greeRuntimeID = "fieldbus.profile." + greeInstance
	greePoint     = "point.data.20.20.0000.byte"
)

func TestGatewayGreeVcan(t *testing.T) {
	binaryPath := os.Getenv("QQ17_GATEWAY_BINARY")
	if binaryPath == "" {
		t.Skip("set QQ17_GATEWAY_BINARY in an isolated Linux namespace; see acceptance/can/README.md")
	}
	if !filepath.IsAbs(binaryPath) {
		t.Fatal("set QQ17_GATEWAY_BINARY to an absolute path")
	}
	index := vcanIndices(t, []string{greeInterface})[greeInterface]
	if index <= 0 {
		t.Fatal("isolated namespace is missing " + greeInterface)
	}
	peer := bindVcan(t, index)
	// SocketCAN excludes the sending socket's own frames by default. Keep the
	// peer open through process shutdown so this check also covers shutdown.
	t.Cleanup(func() {
		assertVcanQuiet(t, peer)
		if !t.Failed() {
			t.Log("zero gateway frames on synthetic-gree through shutdown")
		}
	})

	declaration := `[{"interface":"synthetic-gree","options":{"profile":"gree-vrf-can","cache_age":30000000000,"units":[{"anchor":"synthetic-indoor","unit":32}]}}]`
	gateway := startGateway(t, binaryPath, []string{"-fieldbus-instances=" + declaration})
	type namespaceEntry struct {
		Owner     driver.DriverKind
		Namespace driver.NamespaceID
		Instances []driver.InstanceKey
	}
	var roster struct {
		Root       driver.NodeID
		Namespaces []namespaceEntry
	}
	gateway.ready(t, &roster)
	if !slices.ContainsFunc(roster.Namespaces, func(entry namespaceEntry) bool {
		return entry.Owner == greeNamespace && entry.Namespace == greeNamespace &&
			slices.Equal(entry.Instances, []driver.InstanceKey{greeInstance})
	}) {
		t.Fatalf("declared CAN instance missing from namespace roster: %+v", roster)
	}
	root, err := tree.ParseNodePath("/" + string(roster.Root))
	if err != nil {
		t.Fatalf("invalid installation root %q: %v", roster.Root, err)
	}
	if level, err := root.Level(); err != nil || level != tree.LevelInstallation {
		t.Fatalf("namespace root %q is not an installation root", roster.Root)
	}
	node := tree.NodePath{
		Installation: root.Installation, Driver: greeNamespace, Instance: greeInstance,
		Transport: greeInterface, Devices: []driver.NodeID{"native"},
	}
	running := awaitGreeRuntime(t, gateway, "RUNNING", "")
	if !running.Enabled {
		t.Fatalf("declared instance is disabled: %+v", running)
	}

	// Type 10 identifies the configured unit. Type 20 supplies its byte at 00.
	sendIdentity := func() { injectGreeFrame(t, peer, 0x1effd010, []byte{0, 1, 0, 1, 0, 0x40, 0x60}) }
	sendTemperature := func(raw byte) { injectGreeFrame(t, peer, 0x1effd020, []byte{0, raw}) }
	sendIdentity()
	sendTemperature(122)
	first, firstGeneration := awaitGreePoint(t, gateway, node, 122, "22", 0)
	if generation := greeReceiveCount(t, gateway, node, "2"); generation != firstGeneration {
		t.Fatalf("initial receive counter generation %d differs from point generation %d", generation, firstGeneration)
	}

	stopped := changeGreeRuntime(t, gateway, "helianthus_runtime_stop", "STOPPED", running.DesiredRevision)
	assertGreePointInactive(t, gateway, node, first)
	sendTemperature(127)
	assertVcanQuiet(t, peer)
	assertGreePointInactive(t, gateway, node, first)

	started := changeGreeRuntime(t, gateway, "helianthus_runtime_start", "RUNNING", stopped.DesiredRevision)
	assertGreePointInactive(t, gateway, node, first)
	// The desired revisions correlate the stop and start with observed runtime
	// states. Member generations scope reads within each receive lifetime.
	restartedGeneration := greeReceiveCount(t, gateway, node, "0")
	sendIdentity()
	sendTemperature(124)
	// Both receipts use the same gateway process's SocketCAN receive clock.
	firstReceipt, _ := strconv.ParseUint(first.ReceivedAt, 10, 64)
	fresh, freshGeneration := awaitGreePoint(t, gateway, node, 124, "24", firstReceipt)
	if countGeneration := greeReceiveCount(t, gateway, node, "2"); freshGeneration != restartedGeneration || countGeneration != restartedGeneration {
		t.Fatalf("after start, point generation %d and counter generation %d must match %d", freshGeneration, countGeneration, restartedGeneration)
	}
	t.Logf("runtime RUNNING at revision %s, STOPPED at %s, RUNNING at %s; receive counts 2, 0, 2",
		running.DesiredRevision, stopped.DesiredRevision, started.DesiredRevision)
	t.Logf("%s first %s ℃, generation %d, receipt %s; fresh %s ℃, generation %d, receipt %s",
		greePoint, first.Value, firstGeneration, first.ReceivedAt, fresh.Value, freshGeneration, fresh.ReceivedAt)
}

type greeRuntimeDecision struct {
	DesiredState    string `json:"desired_state"`
	DesiredRevision string `json:"desired_revision"`
}

type greeRuntimeStatus struct {
	greeRuntimeDecision
	ID       string `json:"driver_id"`
	Enabled  bool   `json:"enabled"`
	Observed string `json:"observed_state"`
}

func awaitGreeRuntime(t *testing.T, gateway gatewayProcess, state, revision string) greeRuntimeStatus {
	t.Helper()
	var got greeRuntimeStatus
	gateway.await(t, "Gree runtime "+state, 3*time.Second, func() error {
		var result struct{ Driver greeRuntimeStatus }
		if err := gateway.call("helianthus_runtime_get", map[string]any{"DriverID": greeRuntimeID}, &result); err != nil {
			return err
		}
		got = result.Driver
		n, err := strconv.ParseUint(got.DesiredRevision, 10, 64)
		if got.ID != greeRuntimeID || got.DesiredState != state || got.Observed != state || err != nil || n == 0 ||
			(revision != "" && got.DesiredRevision != revision) {
			return fmt.Errorf("got %+v, want %s at desired revision %q", got, state, revision)
		}
		return nil
	})
	return got
}

func changeGreeRuntime(t *testing.T, gateway gatewayProcess, tool, state, revision string) greeRuntimeStatus {
	t.Helper()
	var desired greeRuntimeDecision
	args := map[string]any{"DriverID": greeRuntimeID, "ExpectedRevision": revision}
	if err := gateway.call(tool, args, &desired); err != nil {
		t.Fatal(err)
	}
	before, _ := strconv.ParseUint(revision, 10, 64)
	after, err := strconv.ParseUint(desired.DesiredRevision, 10, 64)
	if err != nil || after <= before || desired.DesiredState != state {
		t.Fatalf("%s at revision %s returned %+v, want %s at a newer revision", tool, revision, desired, state)
	}
	return awaitGreeRuntime(t, gateway, state, desired.DesiredRevision)
}

func injectGreeFrame(t *testing.T, peer int, id uint32, data []byte) {
	t.Helper()
	var record [canbus.SocketCANRecordSize]byte
	binary.NativeEndian.PutUint32(record[:4], id|unix.CAN_EFF_FLAG)
	record[4] = byte(len(data))
	copy(record[8:], data)
	if n, err := unix.Write(peer, record[:]); err != nil || n != len(record) {
		t.Fatalf("inject Gree frame %#x: wrote %d bytes, %v", id, n, err)
	}
}

type greeNativeRead struct {
	Descriptor tree.Descriptor
	Value      tree.Value
}

type greePointReading struct {
	reading
	Raw         []int  `json:"raw"`
	DeviceClass string `json:"device_class"`
}

func readGreeMember(gateway gatewayProcess, node tree.NodePath, local driver.MemberID) (greeNativeRead, error) {
	var got greeNativeRead
	key := driver.MemberKey{Namespace: greeNamespace, Instance: greeInstance, Node: driver.NodeID(node.NodeID()), Local: local}
	if err := gateway.call("driver_member_get", map[string]any{"key": key}, &got); err != nil {
		return got, err
	}
	segment, err := tree.NativeSegment(key.Namespace, local)
	if err != nil {
		return got, err
	}
	want := tree.Key{Node: node, Facet: tree.KeywordAttributes, Domain: tree.KeywordNative, Segment: segment}.String()
	d := got.Descriptor
	if string(d.Ref) != want || got.Value.Ref != d.Ref || d.Namespace != key.Namespace ||
		d.Instance.Driver != node.Driver || d.Instance.Instance != key.Instance || d.Local != string(local) {
		return got, fmt.Errorf("wrong native member identity: descriptor %q, value %q, want %q (%+v)", d.Ref, got.Value.Ref, want, d)
	}
	return got, nil
}

func (r greeNativeRead) current() bool {
	return !r.Descriptor.Withdrawn && (r.Value.Status == tree.StatusCurrent || r.Value.Status == tree.StatusLiveOnly)
}

func awaitGreePoint(t *testing.T, gateway gatewayProcess, node tree.NodePath, raw int, want string, after uint64) (greePointReading, uint64) {
	t.Helper()
	var point greePointReading
	var generation uint64
	gateway.await(t, "Gree native point "+want, 3*time.Second, func() error {
		got, err := readGreeMember(gateway, node, greePoint)
		if err != nil {
			return err
		}
		if !got.current() || got.Descriptor.State == nil || got.Descriptor.State.Generation == 0 {
			return fmt.Errorf("point %s has status %s and lifecycle state %+v", greePoint, got.Value.Status, got.Descriptor.State)
		}
		point = greePointReading{}
		if err := json.Unmarshal(got.Value.Encoded, &point); err != nil {
			return err
		}
		receipt, err := strconv.ParseUint(point.ReceivedAt, 10, 64)
		if point.Value != want || point.Unit != "℃" || point.Validity != "good" || point.DeviceClass != "indoor" ||
			!slices.Equal(point.Raw, []int{raw}) || err != nil || receipt <= after {
			return fmt.Errorf("got %+v, want indoor %s ℃ (raw %d) with receipt after %d", point, want, raw, after)
		}
		generation = got.Descriptor.State.Generation
		return nil
	})
	return point, generation
}

func assertGreePointInactive(t *testing.T, gateway gatewayProcess, node tree.NodePath, first greePointReading) {
	t.Helper()
	got, err := readGreeMember(gateway, node, greePoint)
	if err != nil {
		t.Fatal(err)
	}
	if len(got.Value.Encoded) == 0 {
		switch got.Value.Status {
		case tree.StatusUnavailable, tree.StatusStale, tree.StatusAbsent:
			return
		default:
			t.Fatalf("inactive point has unexpected empty value: %+v", got.Value)
		}
	}
	var retained greePointReading
	decode(t, got.Value.Encoded, &retained)
	if retained.Validity != "stale" || retained.ReceivedAt != first.ReceivedAt || retained.Value != first.Value ||
		retained.Unit != first.Unit || retained.DeviceClass != first.DeviceClass || !slices.Equal(retained.Raw, first.Raw) {
		t.Fatalf("inactive point exposed %+v, want only the initial observation marked stale", retained)
	}
}

func greeReceiveCount(t *testing.T, gateway gatewayProcess, node tree.NodePath, want string) uint64 {
	t.Helper()
	got, err := readGreeMember(gateway, node, "diagnostic.received")
	if err != nil {
		t.Fatal(err)
	}
	if !got.current() || got.Descriptor.State == nil {
		t.Fatalf("receive counter is not current: %+v, status %s", got.Descriptor, got.Value.Status)
	}
	var count reading
	decode(t, got.Value.Encoded, &count)
	if count.Value != want || count.Unit != "native.count" || count.Validity != "good" {
		t.Fatalf("generation %d receive counter = %+v, want %s frames", got.Descriptor.State.Generation, count, want)
	}
	return got.Descriptor.State.Generation
}
