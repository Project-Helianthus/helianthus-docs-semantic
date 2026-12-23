package output_test

import (
	"context"
	"encoding/json"
	"reflect"
	"slices"
	"testing"
	"time"

	ebusdriver "github.com/Project-Helianthus/helianthus-ebusreg/driver"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/host"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/runtime/tree"
	semreg "github.com/Project-Helianthus/helianthus-semreg/semreg/v1"
	"thingfabric.dev/go-fabric/controller/client"
)

// graphOf lists what the host graph currently says. Times, revisions and epochs
// belong to one lifecycle, and so do the withdrawn capabilities the graph keeps
// from the bindings of an earlier one. No peer is paired here, so a remote node
// is another program that announces itself on the loopback interface.
func graphOf(t *testing.T, ctx context.Context, site *host.Site) []string {
	t.Helper()
	var lines []string
	add := func(kind string, parts ...any) {
		raw, err := json.Marshal(append([]any{kind}, parts...))
		if err != nil {
			t.Fatal(err)
		}
		lines = append(lines, string(raw))
	}
	for _, snapshot := range capture(t, ctx, site).Snapshots {
		for _, resource := range snapshot.Resources {
			add("resource", snapshot.AssetID, resource.ResourceID, resource.Kind, resource.State)
		}
		for _, relation := range snapshot.Relations {
			add("relation", snapshot.AssetID, relation.Definition, relation.From, relation.To, relation.State)
		}
		for _, capability := range snapshot.Capabilities {
			if capability.Availability == semreg.AvailabilityWithdrawn {
				continue
			}
			add("capability", snapshot.AssetID, capability.Definition, capability.Qualification, capability.Availability)
		}
		for _, envelope := range snapshot.Facts {
			for _, candidate := range envelope.Candidates {
				add("fact", snapshot.AssetID, envelope.Key, candidate.Value, candidate.Origin.Kind, candidate.Origin.SourceID, candidate.Quality)
			}
		}
	}
	cut := openCut(t, ctx, site)
	defer cut.Close()
	if _, err := cut.Walk(ctx, host.AllVisible(64), func(entry host.WalkEntry) error {
		if link := entry.RetainedLink; link != nil {
			var publishers []any
			for _, claim := range link.Claims {
				publishers = append(publishers, claim.Publisher)
			}
			add("link", link.Key, publishers)
		} else if entry.Link == nil && entry.Descriptor.Kind == tree.EntryNode && !entry.Descriptor.Withdrawn && entry.Descriptor.NodeKind != "resource.remote" {
			add("node", entry.Descriptor.Ref, entry.Descriptor.NodeKind)
		}
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	slices.Sort(lines)
	return lines
}

// completeGraph is the graph once every driver has published what it reads. The
// regulator is read in several rounds, up to ten seconds apart, and its heating
// circuit comes in the last one.
func completeGraph(t *testing.T, ctx context.Context, site *host.Site) []string {
	t.Helper()
	until(t, ctx, "read the whole regulator", func() bool {
		return valueOf(t, ctx, site, "thermal.measurement.circuit_flow_temperature") != ""
	})
	graph, since := graphOf(t, ctx, site), time.Now()
	until(t, ctx, "complete the graph", func() bool {
		if next := graphOf(t, ctx, site); !slices.Equal(next, graph) {
			graph, since = next, time.Now()
		}
		return time.Since(since) > 10*time.Second
	})
	return graph
}

func TestTwoLifecyclesGiveTheSameGraph(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), testLimit)
	defer cancel()
	device, regulator, node, bridge, state := startSunSpec(t), startRegulator(t, 2), newEEBUSNode(t), newMatterBridge(t), t.TempDir()
	cache := t.TempDir()
	var graphs [2][]string
	var endpoints [2]map[uint32][]uint16
	var matter *client.Node
	for i := range graphs {
		site := openHostWith(t, ctx, state, ebusdriver.NewFactoryWithTransport(regulator.connect),
			device.instance(t), regulator.instance(t, cache), node.instance(t), bridge.instance(t))
		if matter == nil {
			matter = commission(t, ctx, bridge)
		}
		graphs[i], endpoints[i] = completeGraph(t, ctx, site), endpointsOf(t, ctx, matter)
		if kinds := countKinds(t, ctx, site); kinds["resource.inverter"] != 1 || kinds["resource.battery"] != 1 || kinds["resource.zone"] != 2 {
			t.Fatalf("lifecycle %d has %v", i+1, kinds)
		}
		closeHost(t, site)
	}
	if !reflect.DeepEqual(endpoints[0], endpoints[1]) {
		t.Errorf("the bridge serves %v and then %v", endpoints[0], endpoints[1])
	}
	for i, graph := range graphs {
		for _, line := range graph {
			if !slices.Contains(graphs[1-i], line) {
				t.Errorf("only lifecycle %d has %s", i+1, line)
			}
		}
	}
	if len(graphs[0]) != len(graphs[1]) {
		t.Errorf("lifecycles have %d and %d entries", len(graphs[0]), len(graphs[1]))
	}
}
