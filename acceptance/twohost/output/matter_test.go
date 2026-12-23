package output_test

import (
	"bytes"
	"context"
	"errors"
	"net"
	"net/netip"
	"os"
	"path/filepath"
	"slices"
	"testing"
	"time"

	ebusdriver "github.com/Project-Helianthus/helianthus-ebusreg/driver"
	matterdriver "github.com/Project-Helianthus/helianthus-matterreg/driver"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/host"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/runtime/life"
	semreg "github.com/Project-Helianthus/helianthus-semreg/semreg/v1"
	"thingfabric.dev/go-fabric/client/exchange"
	"thingfabric.dev/go-fabric/client/interaction"
	"thingfabric.dev/go-fabric/cluster/spec"
	"thingfabric.dev/go-fabric/cluster/spec/descriptor"
	"thingfabric.dev/go-fabric/cluster/spec/thermostat"
	"thingfabric.dev/go-fabric/controller/client"
	"thingfabric.dev/go-fabric/im"
	"thingfabric.dev/go-fabric/tlv"

	eebuspeers "github.com/Project-Helianthus/helianthus-docs-semantic/acceptance/peers/eebus"
	peers "github.com/Project-Helianthus/helianthus-docs-semantic/acceptance/peers/matter"
)

// setupPasscode is the development passcode the bridge publishes.
const setupPasscode = 20202021

// Device types of Matter.
const (
	aggregatorDevice = 0x000E
	zoneDevice       = 0x0301
)

// matterBridge is the configuration of the one Matter bridge of a host. It
// listens on a loopback address and announces nothing.
type matterBridge struct {
	endpoint netip.AddrPort
	store    string
}

func newMatterBridge(t *testing.T) *matterBridge {
	t.Helper()
	socket, err := net.ListenUDP("udp4", &net.UDPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		t.Fatal(err)
	}
	endpoint := socket.LocalAddr().(*net.UDPAddr).AddrPort()
	if err := socket.Close(); err != nil {
		t.Fatal(err)
	}
	return &matterBridge{endpoint: netip.AddrPortFrom(endpoint.Addr().Unmap(), endpoint.Port()), store: filepath.Join(t.TempDir(), "matter")}
}

func (b *matterBridge) instance(t *testing.T) host.InstanceConfig {
	t.Helper()
	return host.InstanceConfig{Kind: matterdriver.Kind, Instance: "matter", Enabled: true, Options: encode(t, matterdriver.Options{
		EndpointStore: b.store, Listen: b.endpoint.String(), AnnounceOff: true,
	})}
}

func openCommissioner(t *testing.T, ctx context.Context, bridge *matterBridge) *peers.Commissioner {
	t.Helper()
	commissioner, err := peers.Open(ctx, filepath.Join(t.TempDir(), "commissioner.db"), bridge.endpoint)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		ctx, cancel := context.WithTimeout(context.Background(), time.Minute)
		defer cancel()
		if err := commissioner.Close(ctx); err != nil {
			t.Error(err)
		}
	})
	return commissioner
}

func readMatter(t *testing.T, ctx context.Context, node *client.Node, paths ...client.AttributePath) *client.Report {
	t.Helper()
	var request client.ReadRequest
	request.Attributes, request.IncludeKnownVersions = paths, true
	report, err := node.Read(ctx, request)
	if err != nil {
		t.Fatal(err)
	}
	return report
}

// endpointsOf reads the Descriptor of every endpoint and returns the endpoint
// numbers by device type.
func endpointsOf(t *testing.T, ctx context.Context, node *client.Node) map[uint32][]uint16 {
	t.Helper()
	found := map[uint32][]uint16{}
	state := func(endpoint uint16) descriptor.State {
		value, _ := descriptor.StateFrom(readMatter(t, ctx, node, client.ClusterAt(endpoint, descriptor.ClusterID)).Values(endpoint, descriptor.ClusterID))
		return value
	}
	for _, endpoint := range state(0).PartsList {
		for _, device := range state(uint16(endpoint)).DeviceTypeList {
			found[uint32(device.DeviceType)] = append(found[uint32(device.DeviceType)], uint16(endpoint))
		}
	}
	for _, numbers := range found {
		slices.Sort(numbers)
	}
	return found
}

// commission returns the bridge as a new commissioner sees it over CASE.
func commission(t *testing.T, ctx context.Context, bridge *matterBridge) *client.Node {
	t.Helper()
	node, err := openCommissioner(t, ctx, bridge).Commission(ctx, setupPasscode)
	if err != nil {
		t.Fatal(err)
	}
	return node
}

// heatedHouse is a host with an eeBUS node and a Matter bridge, and a simulated
// heat pump the node knows. The bridge serves the zone of that heat pump.
type heatedHouse struct {
	pump     *eebuspeers.HeatPump
	eebus    *eebusNode
	bridge   *matterBridge
	stateDir string
}

func newHeatedHouse(t *testing.T) *heatedHouse {
	t.Helper()
	pump := startHeatPump(t)
	pump.AddZone()
	return &heatedHouse{pump: pump, eebus: newEEBUSNode(t, pump.Peer), bridge: newMatterBridge(t), stateDir: t.TempDir()}
}

func (h *heatedHouse) open(t *testing.T, ctx context.Context) *host.Site {
	t.Helper()
	return openHost(t, ctx, h.stateDir, h.eebus.instance(t), h.bridge.instance(t))
}

// serveZone waits until the bridge serves the one zone of the heat pump and
// returns its endpoint. The host takes a value of a paired device as current for
// one second, and the bridge needs the setpoint and the mode at the same time,
// so the heat pump sends both again until the endpoint is there.
func (h *heatedHouse) serveZone(t *testing.T, ctx context.Context, node *client.Node) uint16 {
	t.Helper()
	var found []uint16
	until(t, ctx, "serve the zone", func() bool {
		h.pump.NotifyRoom(0)
		for range 10 {
			if found = endpointsOf(t, ctx, node)[zoneDevice]; len(found) != 0 {
				return true
			}
			time.Sleep(300 * time.Millisecond)
		}
		return false
	})
	if len(found) != 1 {
		t.Fatalf("the bridge serves %d zones", len(found))
	}
	return found[0]
}

// servedHouse is a heated house whose zone a commissioner sees.
func servedHouse(t *testing.T, ctx context.Context) (house *heatedHouse, site *host.Site, node *client.Node, zone uint16) {
	t.Helper()
	house = newHeatedHouse(t)
	site = house.open(t, ctx)
	pair(t, ctx, site, house.pump.Peer)
	readHeating(t, ctx, site, house.pump)
	node = commission(t, ctx, house.bridge)
	return house, site, node, house.serveZone(t, ctx, node)
}

func thermostatOf(t *testing.T, ctx context.Context, node *client.Node, endpoint uint16) thermostat.State {
	t.Helper()
	state, _ := thermostat.StateFrom(readMatter(t, ctx, node, client.ClusterAt(endpoint, thermostat.ClusterID)).Values(endpoint, thermostat.ClusterID))
	return state
}

// centi is a temperature of Matter, in hundredths of a degree Celsius.
func centi(tenths int64) int16 { return int16(tenths * 10) }

func TestMatterBridgeFollowsTheGraph(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), testLimit)
	defer cancel()
	house := newHeatedHouse(t)
	site := house.open(t, ctx)
	// The commissioner accepts nothing but the test certification of the SDK.
	node := commission(t, ctx, house.bridge)
	if kinds := countKinds(t, ctx, site); kinds["resource.zone"] != 0 {
		t.Fatalf("the graph has a zone before the heat pump is paired: %v", kinds)
	}
	if served := endpointsOf(t, ctx, node); len(served) != 1 || len(served[aggregatorDevice]) != 1 {
		t.Fatalf("the bridge of a graph without devices serves %v", served)
	}
	pair(t, ctx, site, house.pump.Peer)
	readHeating(t, ctx, site, house.pump)
	house.serveZone(t, ctx, node)
	if kinds := countKinds(t, ctx, site); kinds["resource.zone"] != 1 {
		t.Fatalf("the graph holds %v", kinds)
	}
}

func TestMatterCommissionerReadsEveryEndpoint(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), testLimit)
	defer cancel()
	_, _, node, zone := servedHouse(t, ctx)
	served := endpointsOf(t, ctx, node)
	for _, endpoints := range served {
		for _, endpoint := range endpoints {
			report := readMatter(t, ctx, node, client.AttributePath{Endpoint: endpoint, HasEndpoint: true})
			for _, status := range report.Statuses {
				t.Errorf("endpoint %d refuses a read: %+v", endpoint, status)
			}
			clusters := map[uint32]bool{}
			for _, attribute := range report.Attributes {
				clusters[attribute.Path.Cluster] = true
			}
			state, _ := descriptor.StateFrom(report.Values(endpoint, descriptor.ClusterID))
			if len(state.ServerList) == 0 {
				t.Errorf("endpoint %d has no server", endpoint)
			}
			for _, server := range state.ServerList {
				if !clusters[uint32(server)] {
					t.Errorf("endpoint %d names cluster %#x and returns nothing of it", endpoint, server)
				}
			}
		}
	}
	// A zone that is heated and in automatic mode, by the published Matter target.
	state := thermostatOf(t, ctx, node, zone)
	if state.OccupiedHeatingSetpoint != centi(eebuspeers.RoomSetpointTenths) || state.SystemMode != 4 || state.ControlSequenceOfOperation != 2 {
		t.Errorf("zone has setpoint %d, mode %d and sequence %d", state.OccupiedHeatingSetpoint, state.SystemMode, state.ControlSequenceOfOperation)
	}
}

// The host restarts with the state of the bridge and of the eeBUS node. SemReg
// starts empty: the eeBUS driver cannot publish a paired device into the SemReg
// state of an earlier run, so nothing of the zone would come back.
func TestMatterEndpointNumbersSurviveARestart(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), testLimit)
	defer cancel()
	house, site, node, first := servedHouse(t, ctx)
	numbers := map[semreg.ResourceID]uint16{resourceOf(t, ctx, site, "resource.zone"): first}
	closeHost(t, site)

	// The number of a zone that went away is not given to the next one. A bridge
	// that forgot its numbers would start from the first again.
	house.pump.RemoveZone()
	house.pump.AddZone()
	for restart := range 2 {
		house.stateDir = t.TempDir()
		site = house.open(t, ctx)
		readHeating(t, ctx, site, house.pump)
		endpoint, zone := house.serveZone(t, ctx, node), resourceOf(t, ctx, site, "resource.zone")
		if known, ok := numbers[zone]; ok != (restart == 1) || ok && known != endpoint {
			t.Fatalf("restart %d serves %s as endpoint %d; the numbers so far are %v", restart+1, zone, endpoint, numbers)
		}
		if endpoint == first {
			t.Fatalf("endpoint %d has a second resource", first)
		}
		numbers[zone] = endpoint
		closeHost(t, site)
	}
}

func TestMatterSubscriptionReportsAChange(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), testLimit)
	defer cancel()
	house, _, node, zone := servedHouse(t, ctx)
	const changed = eebuspeers.RoomTenths + 24
	path := client.AttributeAt(zone, thermostat.ClusterID, thermostat.AttrLocalTemperature)
	reports := make(chan *int16, 64)
	floor := time.Duration(0)
	subscription, err := node.Subscribe(ctx, client.SubscribeRequest{IncludeKnownVersions: true, SubscribeRequest: interaction.SubscribeRequest{
		Attributes: []im.ConcreteAttributePath{path}, MinIntervalFloor: &floor,
		Updated: func(report *client.Report) error {
			state, _ := thermostat.StateFrom(report.Values(zone, thermostat.ClusterID))
			reports <- state.LocalTemperature
			return nil
		},
	}})
	if err != nil {
		t.Fatal(err)
	}
	defer subscription.Close()
	if first := <-reports; first != nil && *first == centi(changed) {
		t.Fatal("the subscription starts with the value that is not set yet")
	}
	house.pump.SetRoom(changed)
	for {
		select {
		case got := <-reports:
			if got != nil && *got == centi(changed) {
				return
			}
		case <-ctx.Done():
			t.Fatal("no report carried the changed value")
		}
	}
}

func TestMatterWithdrawsAZone(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), testLimit)
	defer cancel()
	house, _, node, zone := servedHouse(t, ctx)
	house.pump.RemoveZone()
	until(t, ctx, "withdraw the endpoint", func() bool { return len(endpointsOf(t, ctx, node)[zoneDevice]) == 0 })
	report := readMatter(t, ctx, node, client.AttributeAt(zone, thermostat.ClusterID, thermostat.AttrSystemMode))
	if len(report.Attributes) != 0 || len(report.Statuses) != 1 || report.Statuses[0].Status != im.StatusUnsupportedEndpoint {
		t.Errorf("a read of the withdrawn endpoint gives %+v and %+v", report.Attributes, report.Statuses)
	}
}

// late is a value that a client takes a while to write.
type late struct {
	spec.Encodable
	delay time.Duration
}

func (v late) EncodeTLV(enc *tlv.Encoder, tag tlv.Tag) {
	time.Sleep(v.delay)
	v.Encodable.EncodeTLV(enc, tag)
}

// The same timed write is sent within its timeout and after it, so the status
// Timeout comes from the timeout. Neither write has a way to the heat pump: no
// driver offers an operation on the zone. That nothing is sent after a timeout
// is therefore not shown here, and the receipt keeps it open.
func TestMatterTimedWriteThatTimesOut(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), testLimit)
	defer cancel()
	house, _, node, zone := servedHouse(t, ctx)
	before := house.pump.Writes()
	write := func(timeout, delay time.Duration) (client.WriteStatuses, error) {
		return node.Write(ctx, []client.WriteRequest{{
			Path:  client.AttributeAt(zone, thermostat.ClusterID, thermostat.AttrOccupiedHeatingSetpoint),
			Value: late{spec.Int16(centi(eebuspeers.RoomSetpointTenths + 10)), delay},
		}}, client.WriteOptions{TimedTimeout: timeout})
	}
	inTime, err := write(30*time.Second, 0)
	if err != nil || len(inTime) != 1 || inTime[0].Status != im.StatusFailure {
		t.Fatalf("the write within its timeout ended with %+v and %v, want the status Failure", inTime, err)
	}
	const timeout = 200 * time.Millisecond
	_, err = write(timeout, 3*timeout)
	var status *client.StatusError
	if !errors.As(err, &status) || status.Status != im.StatusTimeout {
		t.Fatalf("the late write ended with %v, want the status Timeout", err)
	}
	// A write the host accepts reaches a device within the time of one report.
	time.Sleep(time.Second)
	if after := house.pump.Writes(); after != before {
		t.Errorf("the heat pump received %d writes", after-before)
	}
	if state := thermostatOf(t, ctx, node, zone); state.OccupiedHeatingSetpoint != centi(eebuspeers.RoomSetpointTenths) {
		t.Errorf("the setpoint is %d after the refused writes", state.OccupiedHeatingSetpoint)
	}
}

func TestMatterClosedCommissioningWindow(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), testLimit)
	defer cancel()
	bridge := newMatterBridge(t)
	openHost(t, ctx, t.TempDir(), bridge.instance(t))
	// The window of a new bridge is open, and the first commissioner closes it.
	first := commission(t, ctx, bridge)
	second := openCommissioner(t, ctx, bridge)
	_, err := second.Commission(ctx, setupPasscode)
	// The bridge itself refuses the session, so this is not a lost message.
	var refused *exchange.StatusReportError
	if !errors.As(err, &refused) {
		t.Fatalf("a second commissioner at the closed window ended with %v", err)
	}
	// The window is what stopped it: once the first administrator opens one, the
	// same commissioner gets in.
	window, err := first.OpenCommissioningWindow(ctx, 3*time.Minute, client.WindowOptions{})
	if err != nil {
		t.Fatal(err)
	}
	if _, err := second.Commission(ctx, window.Passcode); err != nil {
		t.Fatalf("the second commissioner at the open window: %v", err)
	}
}

func TestMatterCorruptStore(t *testing.T) {
	for _, damage := range []struct {
		name string
		do   func([]byte) []byte
	}{
		{"no database", func(raw []byte) []byte { return bytes.Repeat([]byte("synthetic"), len(raw)/9) }},
		{"damaged pages", func(raw []byte) []byte {
			// The first page holds the header of the database and stays whole.
			for i := 4096; i < len(raw); i++ {
				raw[i] ^= 0xa5
			}
			return raw
		}},
		{"cut off", func(raw []byte) []byte { return raw[:len(raw)/2] }},
	} {
		t.Run(damage.name, func(t *testing.T) {
			ctx, cancel := context.WithTimeout(context.Background(), testLimit)
			defer cancel()
			bridge, stateDir := newMatterBridge(t), t.TempDir()
			site := openHost(t, ctx, stateDir, bridge.instance(t))
			commission(t, ctx, bridge)
			closeHost(t, site)

			path := filepath.Join(bridge.store, "matter.sqlite")
			raw, err := os.ReadFile(path)
			if err != nil {
				t.Fatal(err)
			}
			damaged := damage.do(raw)
			if err := os.WriteFile(path, damaged, 0o600); err != nil {
				t.Fatal(err)
			}
			site = startHost(t, ctx, stateDir, ebusdriver.NewFactory(), bridge.instance(t))
			status, err := site.Snapshot(life.Ref{Driver: matterdriver.Kind, Instance: "matter"})
			if err != nil || status.ObservedState != "FAILED" {
				t.Errorf("the bridge with a damaged store is %s: %v", status.ObservedState, err)
			}
			// A new store in its place would give the endpoints new numbers.
			if after, err := os.ReadFile(path); err != nil || !bytes.Equal(after, damaged) {
				t.Errorf("the damaged store was changed: %v", err)
			}
			mustBeFree(t, bridge.endpoint)
		})
	}
}

// mustBeFree checks that nothing listens at the address of a bridge.
func mustBeFree(t *testing.T, endpoint netip.AddrPort) {
	t.Helper()
	socket, err := net.ListenUDP("udp4", net.UDPAddrFromAddrPort(endpoint))
	if err != nil {
		t.Fatalf("the address of the bridge is still in use: %v", err)
	}
	if err := socket.Close(); err != nil {
		t.Fatal(err)
	}
}

func TestMatterTeardown(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), testLimit)
	defer cancel()
	house, site, node, zone := servedHouse(t, ctx)
	closeHost(t, site)
	mustBeFree(t, house.bridge.endpoint)
	short, done := context.WithTimeout(ctx, 5*time.Second)
	defer done()
	var request client.ReadRequest
	request.Attributes, request.IncludeKnownVersions = []im.ConcreteAttributePath{client.ClusterAt(zone, thermostat.ClusterID)}, true
	if report, err := node.Read(short, request); err == nil {
		t.Errorf("the closed host still answers: %+v", report)
	}
}
