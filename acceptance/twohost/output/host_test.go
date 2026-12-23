package output_test

import (
	"context"
	"encoding/json"
	"fmt"
	"net"
	"net/netip"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	candriver "github.com/Project-Helianthus/helianthus-canbusreg/driver"
	peers "github.com/Project-Helianthus/helianthus-docs-semantic/acceptance/peers/eebus"
	ebusdriver "github.com/Project-Helianthus/helianthus-ebusreg/driver"
	eebusruntime "github.com/Project-Helianthus/helianthus-eebusreg"
	eebusdriver "github.com/Project-Helianthus/helianthus-eebusreg/driver"
	matterdriver "github.com/Project-Helianthus/helianthus-matterreg/driver"
	modbusdriver "github.com/Project-Helianthus/helianthus-modbusreg/driver"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/host"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/runtime/life"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/runtime/tree"
	semreg "github.com/Project-Helianthus/helianthus-semreg/semreg/v1"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/v1/driver"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/v1/operation"
)

const installation = "installation.synthetic"

// testLimit only ends a test that hangs. The race detector makes a host start
// take many seconds.
const testLimit = 3 * time.Minute

// openHost starts a host that registers the public factory of every driver and
// runs the given instances.
func openHost(t *testing.T, ctx context.Context, stateDir string, instances ...host.InstanceConfig) *host.Site {
	t.Helper()
	return openHostWith(t, ctx, stateDir, ebusdriver.NewFactory(), instances...)
}

// openHostWith is openHost with a given eBUS factory, whose transport a test
// supplies.
func openHostWith(t *testing.T, ctx context.Context, stateDir string, ebus *ebusdriver.Factory, instances ...host.InstanceConfig) *host.Site {
	t.Helper()
	site := startHost(t, ctx, stateDir, ebus, instances...)
	for _, instance := range instances {
		status, err := site.Snapshot(life.Ref{Driver: instance.Kind, Instance: instance.Instance})
		if err != nil || status.ObservedState != "RUNNING" {
			t.Fatalf("instance %s is %s (%s): %v", instance.Instance, status.ObservedState, status.Reason, err)
		}
	}
	return site
}

// startHost starts a host and leaves the state of its instances to the caller.
func startHost(t *testing.T, ctx context.Context, stateDir string, ebus *ebusdriver.Factory, instances ...host.InstanceConfig) *host.Site {
	t.Helper()
	calendar := "UTC"
	site, err := host.Open(ctx, host.Config{
		InstallationKey: installation, BridgeID: "bridge.synthetic",
		StateDir: stateDir, Calendar: &calendar, Instances: instances,
	}, candriver.NewFactory(), ebus, eebusdriver.NewFactory(), matterdriver.NewFactory(), new(modbusdriver.Factory))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { closeHost(t, site) })
	if err := site.Start(ctx); err != nil {
		t.Fatal(err)
	}
	if err := site.WaitInitial(ctx); err != nil {
		t.Fatal(err)
	}
	if unmatched := site.Unmatched(); len(unmatched) != 0 {
		t.Fatalf("unmatched instances: %v", unmatched)
	}
	return site
}

func closeHost(t *testing.T, site *host.Site) {
	t.Helper()
	ctx, cancel := context.WithTimeout(context.Background(), time.Minute)
	defer cancel()
	if err := site.Close(ctx); err != nil {
		t.Error(err)
	}
}

// eebusNode is the configuration of the one eeBUS node of a host. The node
// listens on the loopback interface, and its discovery is bound to it too.
type eebusNode struct {
	endpoint netip.AddrPort
	root     string
	remotes  []eebusruntime.Remote
	fallback []eebusruntime.OutputPowerLimitFallback
}

// newEEBUSNode allows the given peers. Allowing a peer does not pair it.
func newEEBUSNode(t *testing.T, allowed ...*peers.Peer) *eebusNode {
	t.Helper()
	var remotes []eebusruntime.Remote
	for _, peer := range allowed {
		remotes = append(remotes, eebusruntime.Remote{SKI: peer.SKI()})
	}
	listener, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	endpoint := listener.Addr().(*net.TCPAddr).AddrPort()
	if err := listener.Close(); err != nil {
		t.Fatal(err)
	}
	// The node refuses a state directory reached through a symbolic link. It opens
	// a Unix socket there, whose path has a small maximum length, so the name of
	// the directory is short and does not contain the name of the test.
	created, err := os.MkdirTemp("", "eebus")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if err := os.RemoveAll(created); err != nil {
			t.Error(err)
		}
	})
	root, err := filepath.EvalSymlinks(created)
	if err != nil {
		t.Fatal(err)
	}
	return &eebusNode{endpoint: endpoint, root: filepath.Join(root, "state"), remotes: remotes}
}

func (n *eebusNode) instance(t *testing.T) host.InstanceConfig {
	t.Helper()
	interfaces, err := net.Interfaces()
	if err != nil {
		t.Fatal(err)
	}
	for _, candidate := range interfaces {
		if candidate.Flags&net.FlagLoopback == 0 {
			continue
		}
		return host.InstanceConfig{Kind: eebusdriver.Kind, Instance: "energy-manager", Enabled: true, Options: encode(t, eebusruntime.Config{
			Enabled: true, StateRoot: n.root, Interface: candidate.Name, ListenAddress: n.endpoint,
			DiscoveryEnabled: true, PairingPolicy: eebusruntime.PairingPolicyClosed, Remotes: n.remotes, OutputPowerLimitFallbacks: n.fallback,
		})}
	}
	t.Fatal("no loopback interface")
	return host.InstanceConfig{}
}

func encode(t *testing.T, value any) json.RawMessage {
	t.Helper()
	raw, err := json.Marshal(value)
	if err != nil {
		t.Fatal(err)
	}
	return raw
}

func decodeFile(t *testing.T, path string, target any) {
	t.Helper()
	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal(raw, target); err != nil {
		t.Fatalf("%s: %v", path, err)
	}
}

// until polls done, and fails the test when ctx ends first.
func until(t *testing.T, ctx context.Context, what string, done func() bool) {
	t.Helper()
	for !done() {
		select {
		case <-ctx.Done():
			t.Fatalf("%s: %v", what, ctx.Err())
		case <-time.After(20 * time.Millisecond):
		}
	}
}

// invoke runs one selected method through the public host path.
func invoke(t *testing.T, ctx context.Context, site *host.Site, cut *host.Cut, selection host.MethodSelection) tree.Outcome {
	t.Helper()
	prepared, err := cut.Prepare(ctx, selection)
	if err != nil {
		t.Fatal(err)
	}
	receipt, err := site.Invoke(ctx, prepared)
	if err != nil {
		t.Fatal(err)
	}
	outcome, err := site.WaitOutcome(ctx, receipt.ID)
	if err != nil {
		t.Fatal(err)
	}
	return outcome
}

func openCut(t *testing.T, ctx context.Context, site *host.Site) *host.Cut {
	t.Helper()
	cut, err := site.Cut(ctx)
	if err != nil {
		t.Fatal(err)
	}
	return cut
}

// callNode invokes one native method of the eeBUS node.
func callNode(t *testing.T, ctx context.Context, site *host.Site, name string, input any) (outcome, failure string) {
	t.Helper()
	cut := openCut(t, ctx, site)
	defer cut.Close()
	var methods []tree.MethodRef
	if _, err := cut.Walk(ctx, host.AllVisible(64), func(entry host.WalkEntry) error {
		if entry.Descriptor.Kind == tree.EntryMethod && entry.Descriptor.Domain == tree.KeywordNative && entry.Descriptor.Local == name {
			methods = append(methods, tree.MethodRef(entry.Descriptor.Ref))
		}
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	if len(methods) != 1 {
		t.Fatalf("host tree has %d methods named %s", len(methods), name)
	}
	result := invoke(t, ctx, site, cut, host.MethodSelection{Method: methods[0], Input: tree.Input{Encoded: encode(t, input)}})
	if result.Error != "" {
		return "", result.Error
	}
	var reply struct{ Outcome, Code string }
	if err := json.Unmarshal(result.Native, &reply); err != nil {
		t.Fatal(err)
	}
	return reply.Outcome, reply.Code
}

func capture(t *testing.T, ctx context.Context, site *host.Site) driver.SemanticCut {
	t.Helper()
	cut, err := site.Tree().SemanticInput(driver.Filter{}).Capture(ctx, driver.Filter{})
	if err != nil {
		t.Fatal(err)
	}
	return cut
}

// countKinds counts the current resources of the host graph by kind.
func countKinds(t *testing.T, ctx context.Context, site *host.Site) map[string]int {
	t.Helper()
	kinds := map[string]int{}
	for _, snapshot := range capture(t, ctx, site).Snapshots {
		for _, resource := range snapshot.Resources {
			if resource.State == semreg.ResourceCurrent {
				kinds[string(resource.Kind)]++
			}
		}
	}
	return kinds
}

// resourceOf returns the only current resource of kind in the host graph.
func resourceOf(t *testing.T, ctx context.Context, site *host.Site, kind string) semreg.ResourceID {
	t.Helper()
	var found []semreg.ResourceID
	for _, snapshot := range capture(t, ctx, site).Snapshots {
		for _, resource := range snapshot.Resources {
			if resource.State == semreg.ResourceCurrent && string(resource.Kind) == kind {
				found = append(found, resource.ResourceID)
			}
		}
	}
	if len(found) != 1 {
		t.Fatalf("host graph has %d resources of kind %s", len(found), kind)
	}
	return found[0]
}

// valueOf returns the current value of a fact of the host graph as text, or
// nothing.
func valueOf(t *testing.T, ctx context.Context, site *host.Site, fact string) string {
	t.Helper()
	for _, snapshot := range capture(t, ctx, site).Snapshots {
		for _, envelope := range snapshot.Facts {
			if string(envelope.Key.FactID) != fact {
				continue
			}
			for _, candidate := range envelope.Candidates {
				switch {
				case candidate.Value == nil:
				case candidate.Value.Symbol != nil:
					return candidate.Value.Symbol.Token
				case candidate.Value.Quantity != nil:
					amount := candidate.Value.Quantity
					return fmt.Sprintf("%se%d %s", amount.Number.Coefficient, amount.Number.Exponent10, amount.Unit)
				}
			}
		}
	}
	return ""
}

// The packs of the settings these tests change.
var (
	storagePack = semreg.PackRef{ID: "helianthus.pack.storage", Version: "1.1.0"}
	chargerPack = semreg.PackRef{ID: "helianthus.pack.evse", Version: "1.0.0"}
)

// setLimit requests one limit through the operation the driver advertised in
// the host graph. The host refuses a request that was made from an older graph
// than the present one, so such a request is made again.
func setLimit(t *testing.T, ctx context.Context, site *host.Site, pack semreg.PackRef, name, argument string, limit *semreg.Quantity) (result *driver.OperationResult) {
	t.Helper()
	until(t, ctx, "answer the request", func() bool {
		result = requestLimit(t, ctx, site, pack, name, argument, limit)
		return result.Delivery != operation.DeliveryNotSent || !strings.HasSuffix(string(result.Reason), "revision_conflict")
	})
	return result
}

// requestLimit makes one request. The names of a pack start with the last part
// of its identity.
func requestLimit(t *testing.T, ctx context.Context, site *host.Site, pack semreg.PackRef, name, argument string, limit *semreg.Quantity) *driver.OperationResult {
	t.Helper()
	domain := strings.TrimPrefix(string(pack.ID), "helianthus.pack.")
	reference := func(prefix string) semreg.DefinitionRef {
		return semreg.DefinitionRef{Pack: pack, ID: semreg.DefinitionID(domain + "." + prefix + "." + name), Version: pack.Version}
	}
	var request *driver.OperationRequest
	for _, snapshot := range capture(t, ctx, site).Snapshots {
		for _, capability := range snapshot.Capabilities {
			if capability.Definition != reference("capability") {
				continue
			}
			for _, binding := range snapshot.Bindings {
				if binding.BindingID == capability.BindingID {
					request = &driver.OperationRequest{
						AssetID: snapshot.AssetID, BindingID: binding.BindingID, CapabilityInstanceID: capability.InstanceID,
						Operation: reference("operation"),
						Arguments: []semreg.TypedField{{ID: semreg.DefinitionID(domain + ".limit." + argument), Value: semreg.Value{
							Kind: semreg.ValueQuantity, Quantity: limit}}},
						ExpectedSemanticRevision: snapshot.Revisions.Semantic, ExpectedCapabilityRevision: snapshot.Revisions.Capabilities,
						ExpectedCapabilityInstanceRevision: capability.Revision,
						ExpectedDriverGeneration:           binding.DriverGeneration, ExpectedSourceEpochID: binding.SourceEpochID,
						Preconditions: []operation.Precondition{}, Timeout: 30 * time.Second,
					}
				}
			}
		}
	}
	if request == nil {
		t.Fatalf("host graph does not advertise %s", name)
	}
	segment, err := tree.DefinitionSegment(request.Operation)
	if err != nil {
		t.Fatal(err)
	}
	method := tree.MethodRef(tree.Key{Node: tree.NodePath{Installation: installation}, Facet: tree.KeywordMethods, Domain: tree.KeywordSem, Segment: segment}.String())
	cut := openCut(t, ctx, site)
	defer cut.Close()
	outcome := invoke(t, ctx, site, cut, host.MethodSelection{Method: method, Input: tree.Input{Request: request}})
	if outcome.Operation == nil {
		t.Fatalf("operation has no result: %+v", outcome)
	}
	return outcome.Operation
}

func quantity(t *testing.T, amount int, unit semreg.DefinitionID) *semreg.Quantity {
	t.Helper()
	var number semreg.Decimal
	for amount != 0 && amount%10 == 0 {
		amount /= 10
		number.Exponent10++
	}
	raw, err := json.Marshal(amount)
	if err != nil {
		t.Fatal(err)
	}
	number.Coefficient = string(raw)
	return &semreg.Quantity{Number: number, Unit: unit}
}
