package can_test

import (
	"encoding/json"
	"os"
	"path/filepath"
	"reflect"
	"testing"
)

const pcsStandardSoC = "growatt.bms.pcs.standard.313.soc"

var gatewayRows = map[string][]string{
	"v104":             {"growatt.bms.low_voltage.can.v1_04.soc"},
	"pcs-standard":     {"growatt.bms.pcs.standard.313.current", pcsStandardSoC},
	"pcs-extended":     {"growatt.bms.pcs.extended19.1902.pack_voltage"},
	"link-two-sources": {"growatt.bms.link.1805.current.02", "growatt.bms.link.remaining_capacity.01", "growatt.bms.link.remaining_capacity.02"},
}

func TestGatewayCANReferenceRows(t *testing.T) {
	instances, scripts := configuredCANMatrix(t)
	for _, configured := range instances {
		t.Run(configured.Name, func(t *testing.T) {
			ctx, site, _ := openSite(t, configured.Instance, scripts[configured.Name])
			_, rows, _ := walk(t, ctx, site)
			vectors := gatewayRows[configured.Name]
			if len(vectors) == 0 {
				t.Fatal("gateway profile has no comparison rows")
			}
			for _, name := range vectors {
				entry, ok := rows[name]
				if !ok || entry.Err != nil || entry.Value == nil {
					t.Fatalf("independent host did not expose %s: %+v", name, entry)
				}
				var want reading
				decode(t, entry.Value.Encoded, &want)
				if want.Value == "" || want.ReceivedAt == "" {
					t.Fatalf("comparison row %s has no reading: %+v", name, want)
				}
				if configured.Name == "v104" {
					want = reading{"50", "native.percent", "good", "1000000"}
				}
				assertReading(t, entry, want)
			}
		})
	}
}

func TestGatewayCANFixtureMatchesCheckout(t *testing.T) {
	checkout := os.Getenv("QQ17_GATEWAY_CHECKOUT")
	if checkout == "" {
		t.Skip("set QQ17_GATEWAY_CHECKOUT to compare the gateway fixture")
	}
	instances, _ := configuredCANMatrix(t)
	gatewayInstanceOptions(t, checkout, instances)
}

func gatewayInstanceOptions(t *testing.T, checkout string, instances []namedInstance) map[string]map[string]json.RawMessage {
	t.Helper()
	path := filepath.Join(checkout, "cmd/gateway/testdata/fieldbus-host-instances-v1.json")
	var gateway []namedInstance
	decode(t, readFile(t, path), &gateway)
	if len(gateway) != len(instances) {
		t.Fatalf("gateway fixture has %d instances, independent host has %d", len(gateway), len(instances))
	}
	options := make(map[string]map[string]json.RawMessage)
	for i, want := range instances {
		got := gateway[i]
		var gotOptions, wantOptions, gotTransport, wantTransport any
		decode(t, got.Instance.Options, &gotOptions)
		decode(t, want.Instance.Options, &wantOptions)
		decode(t, got.Instance.Transport, &gotTransport)
		decode(t, want.Instance.Transport, &wantTransport)
		if got.Name != want.Name || got.Instance.Kind != want.Instance.Kind ||
			got.Instance.Instance != want.Instance.Instance || got.Instance.Enabled != want.Instance.Enabled ||
			!reflect.DeepEqual(gotOptions, wantOptions) || !reflect.DeepEqual(gotTransport, wantTransport) {
			t.Fatalf("gateway fixture instance %q differs from independent host instance %q", got.Name, want.Name)
		}
		if len(got.GatewayOptions) == 0 || options[got.Name] != nil {
			t.Fatalf("missing or duplicate gateway options for %s", got.Name)
		}
		options[got.Name] = got.GatewayOptions
	}
	return options
}
