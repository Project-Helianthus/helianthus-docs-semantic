package can_test

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"testing"
	"time"

	"github.com/Project-Helianthus/helianthus-canbus"
	"github.com/Project-Helianthus/helianthus-canbus/periodic"
	"github.com/Project-Helianthus/helianthus-canbus/receiver"
	candriver "github.com/Project-Helianthus/helianthus-canbusreg/driver"
	"github.com/Project-Helianthus/helianthus-canbusreg/driver/replay"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/host"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/runtime/tree"
)

type peer struct {
	*replay.Source
	bus           *replay.Bus
	count         int
	drained       chan struct{}
	reports       chan receiver.Record
	afterSubmit   func(periodic.Submission)
	reportPending bool
	reportHandled chan struct{}
}

// The next Receive means the driver's synchronous observation and publication
// of the preceding frame have finished.
func (p *peer) Receive(ctx context.Context) (receiver.Record, error) {
	if p.count > 0 {
		p.count--
		return p.Source.Receive(ctx)
	}
	if p.drained != nil {
		close(p.drained)
		p.drained = nil
	}
	if p.reportPending {
		p.reportPending = false
		p.reportHandled <- struct{}{}
	}
	select {
	case report := <-p.reports:
		p.reportPending = true
		return report, nil
	case <-ctx.Done():
		return receiver.Record{}, ctx.Err()
	}
}

func (p *peer) Submit(frame canbus.Frame) (periodic.Submission, error) {
	submission, err := p.bus.Submit(frame)
	if err == nil && submission.Accepted && p.afterSubmit != nil {
		p.afterSubmit(submission)
	}
	return submission, err
}

func openSite(t *testing.T, cfg host.InstanceConfig, script replay.Script) (context.Context, *host.Site, *peer) {
	t.Helper()
	ctx, site, p := startSite(t, cfg, script, func() time.Duration { return time.Millisecond })
	assertQuietBus(t, p)
	return ctx, site, p
}

func assertQuietBus(t *testing.T, p *peer) {
	t.Helper()
	if frames := p.bus.Frames(); len(frames) != 0 {
		t.Fatalf("acquisition submitted %d frames", len(frames))
	}
}

func startSite(t *testing.T, cfg host.InstanceConfig, script replay.Script, now func() time.Duration) (context.Context, *host.Site, *peer) {
	t.Helper()
	source, err := replay.Open(script)
	if err != nil {
		t.Fatal(err)
	}
	bus, err := replay.NewBus(now)
	if err != nil {
		t.Fatal(err)
	}
	drained := make(chan struct{})
	p := &peer{Source: source, bus: bus, count: len(script.Frames), drained: drained, reports: make(chan receiver.Record, 1), reportHandled: make(chan struct{}, 1)}
	factory, err := candriver.NewFactoryWithSource(func(name string) (receiver.Receiver, error) {
		if name != script.Interface {
			return nil, fmt.Errorf("unexpected interface %q", name)
		}
		return p, nil
	})
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 8*time.Second)
	t.Cleanup(cancel)
	calendar := "UTC"
	site, err := host.Open(ctx, host.Config{
		InstallationKey: "installation.synthetic", BridgeID: "bridge.synthetic",
		StateDir: t.TempDir(), Calendar: &calendar, Instances: []host.InstanceConfig{cfg},
	}, factory)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		closeCtx, done := context.WithTimeout(context.Background(), 3*time.Second)
		defer done()
		if err := site.Close(closeCtx); err != nil {
			t.Error(err)
		}
	})
	if err := site.Start(ctx); err != nil {
		t.Fatal(err)
	}
	if err := site.WaitInitial(ctx); err != nil {
		t.Fatal(err)
	}
	if unmatched := site.Unmatched(); len(unmatched) != 0 {
		t.Fatalf("unmatched instances: %v", unmatched)
	}
	select {
	case <-drained:
	case <-ctx.Done():
		t.Fatalf("receive loop: %v", ctx.Err())
	}
	return ctx, site, p
}

type namedInstance struct {
	Name           string                     `json:"name"`
	Instance       host.InstanceConfig        `json:"instance"`
	GatewayOptions map[string]json.RawMessage `json:"gateway_options"`
}

func readFile(t *testing.T, path string) []byte {
	t.Helper()
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	return data
}

func decode(t *testing.T, raw []byte, dst any) {
	t.Helper()
	if err := json.Unmarshal(raw, dst); err != nil {
		t.Fatal(err)
	}
}

func walk(t *testing.T, ctx context.Context, site *host.Site) (*host.Cut, map[string]host.WalkEntry, map[string]tree.MethodRef) {
	t.Helper()
	cut, err := site.Cut(ctx)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if err := cut.Close(); err != nil {
			t.Error(err)
		}
	})
	readings := map[string]host.WalkEntry{}
	methods := map[string]tree.MethodRef{}
	_, err = cut.Walk(ctx, host.AllVisible(64), func(entry host.WalkEntry) error {
		d := entry.Descriptor
		if d.Domain != tree.KeywordNative {
			return nil
		}
		switch d.Kind {
		case tree.EntryAttribute:
			if _, exists := readings[d.Local]; exists {
				return fmt.Errorf("duplicate native attribute %s", d.Local)
			}
			readings[d.Local] = entry
		case tree.EntryMethod:
			if _, exists := methods[d.Local]; exists {
				return fmt.Errorf("duplicate native method %s", d.Local)
			}
			methods[d.Local] = tree.MethodRef(d.Ref)
		}
		return nil
	})
	if err != nil {
		t.Fatal(err)
	}
	return cut, readings, methods
}

func invoke(t *testing.T, ctx context.Context, site *host.Site, cut *host.Cut, method tree.MethodRef, args []byte) tree.Outcome {
	t.Helper()
	prepared, err := cut.Prepare(ctx, host.MethodSelection{Method: method, Input: tree.Input{Encoded: args}})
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
	if outcome.Receipt != receipt.ID || receipt.Method != method {
		t.Fatalf("method or receipt mismatch: %+v %+v", receipt, outcome)
	}
	return outcome
}
