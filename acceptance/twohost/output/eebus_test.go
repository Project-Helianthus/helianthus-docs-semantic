package output_test

import (
	"context"
	"encoding/json"
	"fmt"
	"math"
	"slices"
	"strings"
	"testing"
	"time"

	peers "github.com/Project-Helianthus/helianthus-docs-semantic/acceptance/peers/eebus"
	eebusruntime "github.com/Project-Helianthus/helianthus-eebusreg"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/host"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/runtime/tree"
	spineapi "github.com/Project-Helianthus/helianthus-spine-go/api"
	"github.com/Project-Helianthus/helianthus-spine-go/model"
)

func startGridGuard(t *testing.T) *peers.GridGuard {
	t.Helper()
	peer, err := peers.ListenGridGuard()
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(peer.Close)
	return peer
}

func startEnergyManager(t *testing.T) *peers.EnergyManager {
	t.Helper()
	peer, err := peers.ListenEnergyManager()
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(peer.Close)
	return peer
}

func startHeatPump(t *testing.T) *peers.HeatPump {
	t.Helper()
	pump, err := peers.ListenHeatPump()
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(pump.Close)
	return pump
}

// readHeating lets the host read the heating values of a heat pump. The host
// adds the features it reads them with after the first discovery, and a peer
// refuses a feature it does not know, so the heat pump connects once more when
// the host has its zone.
func readHeating(t *testing.T, ctx context.Context, site *host.Site, pump *peers.HeatPump) {
	t.Helper()
	connect := func() {
		stop := make(chan struct{})
		defer close(stop)
		go func() {
			for pump.Announce() == nil {
				select {
				case <-stop:
					return
				case <-time.After(200 * time.Millisecond):
				}
			}
		}()
		if err := pump.Connected(ctx); err != nil {
			t.Fatal(err)
		}
	}
	connect()
	until(t, ctx, "discover the zone", func() bool { return countKinds(t, ctx, site)["resource.zone"] != 0 })
	pump.Disconnect()
	connect()
}

// pair lets the host discover, select, connect and confirm peer through the
// public methods of its eeBUS node.
func pair(t *testing.T, ctx context.Context, site *host.Site, peer *peers.Peer) {
	t.Helper()
	// Until the peer is discovered and its handshake has reached the trust
	// decision, the host answers that there is nothing to act on. A discovery
	// that was replaced by a newer one is stale, and the peer is selected again.
	pending := []string{"discovered partner is absent", "candidate is absent", "candidate_expired", "observation_stale"}
	accept := func(name string, input any, want string) func() bool {
		return func() bool {
			got, failure := callNode(t, ctx, site, name, input)
			if got != "" && got != want {
				t.Fatalf("%s answered %s, want %s", name, got, want)
			}
			if got == "" && !slices.Contains(pending, failure) {
				t.Fatalf("%s: %s", name, failure)
			}
			return got == want
		}
	}
	remote := map[string]any{"ski": peer.SKI()}
	until(t, ctx, "open the pairing window", accept("open_pairing_window", map[string]any{"duration_ns": testLimit}, "open_empty"))
	until(t, ctx, "select and connect the discovered peer", func() bool {
		if err := peer.Announce(); err != nil {
			t.Fatal(err)
		}
		return accept("select", remote, "candidate_selected")() && accept("connect", remote, "connection_started")()
	})
	if err := peer.Connected(ctx); err != nil {
		t.Fatal(err)
	}
	if entities := peer.Entities(); len(entities) > 1 {
		t.Fatalf("host served %d entities before the pairing was confirmed", len(entities))
	}
	until(t, ctx, "confirm the peer", accept("confirm", remote, "transient_trusted"))
	// The host refuses SPINE data until it has stored its trust in the peer.
	until(t, ctx, "store the trust", func() bool { return pairingState(t, ctx, site, peer.SKI()) == "paired" })
	peer.Approve()
}

// pairingState reads the pairing state the host reports for one peer.
func pairingState(t *testing.T, ctx context.Context, site *host.Site, ski string) string {
	t.Helper()
	cut := openCut(t, ctx, site)
	defer cut.Close()
	members := map[string]map[string]string{}
	if _, err := cut.Walk(ctx, host.AllVisible(64), func(entry host.WalkEntry) error {
		local := string(entry.Descriptor.Local)
		if entry.Descriptor.Domain != tree.KeywordNative || entry.Value == nil || (local != "ski" && local != "pairing_state") {
			return nil
		}
		node, _, _ := strings.Cut(string(entry.Descriptor.Ref), "/attributes/")
		if members[node] == nil {
			members[node] = map[string]string{}
		}
		var text string
		err := json.Unmarshal(entry.Value.Encoded, &text)
		members[node][local] = text
		return err
	}); err != nil {
		t.Fatal(err)
	}
	for _, member := range members {
		if member["ski"] == ski {
			return member["pairing_state"]
		}
	}
	return ""
}

func entityOf(t *testing.T, ctx context.Context, peer *peers.Peer, kind model.EntityTypeType) spineapi.EntityRemoteInterface {
	t.Helper()
	var found spineapi.EntityRemoteInterface
	until(t, ctx, "discover entity "+string(kind), func() bool {
		for _, entity := range peer.Entities() {
			if entity.EntityType() == kind {
				found = entity
			}
		}
		return found != nil
	})
	return found
}

func TestEEBUSPairing(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), testLimit)
	defer cancel()
	peer := startEnergyManager(t)
	node := newEEBUSNode(t, peer.Peer)
	site := openHost(t, ctx, t.TempDir(), node.instance(t))
	if _, failure := callNode(t, ctx, site, "confirm", map[string]any{"ski": peer.SKI()}); failure != "candidate is absent" {
		t.Fatalf("host confirmed a peer that never connected: %q", failure)
	}
	pair(t, ctx, site, peer.Peer)
	entityOf(t, ctx, peer.Peer, model.EntityTypeTypeCEM)
}

// limitedInverter is a paired peer and the inverter entity the host serves for
// the simulated device.
func limitedInverter(t *testing.T, ctx context.Context) (*sunSpecDevice, *peers.GridGuard, spineapi.EntityRemoteInterface) {
	t.Helper()
	device, peer, state := startSunSpec(t), startGridGuard(t), t.TempDir()
	node := newEEBUSNode(t, peer.Peer)

	// The fallback names the resource, and its identity is stable for one state
	// directory, so an earlier lifecycle supplies it.
	first := openHost(t, ctx, state, device.instance(t), node.instance(t))
	inverter := resourceOf(t, ctx, first, "resource.inverter")
	closeHost(t, first)
	node.fallback = []eebusruntime.OutputPowerLimitFallback{{
		Resource: inverter, Direction: eebusruntime.PowerLimitDirectionProduction, Power: *quantity(t, ratedWatts, "unit.watt"),
	}}

	site := openHost(t, ctx, state, device.instance(t), node.instance(t))
	// Without a grid operator the host holds the inverter at its failsafe limit.
	until(t, ctx, "initial failsafe limit", func() bool { return device.confirmed(productionWrite(1000)) })
	pair(t, ctx, site, peer.Peer)
	entity := entityOf(t, ctx, peer.Peer, model.EntityTypeTypeInverter)
	until(t, ctx, "read the served limit", func() bool {
		_, err := peer.ProductionLimit(entity)
		return err == nil
	})
	device.forget()
	return device, peer, entity
}

// limitProduction has the peer limit the inverter. The host refuses limits until
// it has seen a heartbeat of the peer, so the peer repeats the write until it is
// accepted.
func limitProduction(t *testing.T, ctx context.Context, peer *peers.GridGuard, inverter spineapi.EntityRemoteInterface, watts float64) {
	t.Helper()
	until(t, ctx, "accept the limit", func() bool {
		result, err := peer.LimitProduction(ctx, inverter, -watts, true)
		if err != nil {
			t.Fatal(err)
		}
		return result == model.ErrorNumberTypeNoError
	})
}

func TestEEBUSProductionLimit(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), testLimit)
	defer cancel()
	device, peer, inverter := limitedInverter(t, ctx)
	// 4000 W of 8000 W is 50 %, which is raw 500 at scale -1. 3333 W is 41.66 %,
	// between raw 416 and 417, and a limit is never raised.
	for _, limit := range []struct {
		watts float64
		rate  uint16
	}{{ratedWatts / 2, 500}, {3333, 416}} {
		device.forget()
		limitProduction(t, ctx, peer, inverter, limit.watts)
		device.expect(t, productionWrite(limit.rate))
	}
}

func TestEEBUSRefusedLimitSendsNothing(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), testLimit)
	defer cancel()
	device, peer, inverter := limitedInverter(t, ctx)
	limitProduction(t, ctx, peer, inverter, ratedWatts/2)
	device.forget()
	// The sign of a production limit is negative, so this value has no meaning.
	result, err := peer.LimitProduction(ctx, inverter, ratedWatts/2, true)
	if err != nil || result == model.ErrorNumberTypeNoError {
		t.Fatalf("host answered the refused limit with %d: %v", result, err)
	}
	device.expect(t)
}

// monitoredPlant is a paired energy manager and the inverter and battery the
// host serves for the simulated device, whose values and settings it has read.
func monitoredPlant(t *testing.T, ctx context.Context, polled bool) (device *sunSpecDevice, peer *peers.EnergyManager, inverter, battery spineapi.EntityRemoteInterface) {
	t.Helper()
	device, peer = startSunSpec(t), startEnergyManager(t)
	device.polled = polled
	node := newEEBUSNode(t, peer.Peer)
	site := openHost(t, ctx, t.TempDir(), device.instance(t), node.instance(t))
	pair(t, ctx, site, peer.Peer)
	inverter = entityOf(t, ctx, peer.Peer, model.EntityTypeTypeInverter)
	battery = entityOf(t, ctx, peer.Peer, model.EntityTypeTypeBattery)
	for _, entity := range []spineapi.EntityRemoteInterface{inverter, battery} {
		if err := peer.Monitor(entity); err != nil {
			t.Fatal(err)
		}
	}
	return device, peer, inverter, battery
}

func TestEEBUSMonitoring(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), testLimit)
	defer cancel()
	device, peer, inverter, battery := monitoredPlant(t, ctx, true)
	for _, value := range []struct {
		name           string
		entity         spineapi.EntityRemoteInterface
		scope          model.ScopeTypeType
		register       int
		raw            uint16
		before, change float64
	}{
		{"grid frequency in Hz", inverter, model.ScopeTypeTypeACFrequency, sunSpecInverter + 16, 4998, 50.01, 49.98},
		{"cabinet temperature in degree Celsius", inverter, model.ScopeTypeTypeComponentTemperature, sunSpecInverter + 33, 412, 35, 41.2},
		{"state of charge in percent", battery, model.ScopeTypeTypeStateOfCharge, sunSpecStorage + 8, 6250, 75, 62.5},
	} {
		shows := func(want float64) func() bool {
			return func() bool {
				got := peer.Measurements(value.entity, value.scope)
				return len(got) == 1 && math.Abs(got[0]-want) < 1e-9
			}
		}
		until(t, ctx, "read the "+value.name, shows(value.before))
		// The peer only listens now. The new value comes from the subscription.
		device.set(value.register, value.raw)
		until(t, ctx, "report the "+value.name, shows(value.change))
	}
}

func TestEEBUSBatteryLimits(t *testing.T) {
	for _, limit := range []struct {
		name string
		key  model.DeviceConfigurationKeyNameType
		// mode is the direction bit of StorCtl_Mod, the control mode point.
		mode uint16
	}{
		{"charge", "maxDcChargePower", 1},
		{"discharge", "maxDcDischargePower", 2},
	} {
		t.Run(limit.name, func(t *testing.T) {
			ctx, cancel := context.WithTimeout(context.Background(), testLimit)
			defer cancel()
			vector, exceeded := readStorageVector(t, limit.name+"-qualified"), readStorageVector(t, limit.name+"-bounds-exceeded")
			device, peer, inverter, _ := monitoredPlant(t, ctx, false)
			until(t, ctx, "read the limit", func() bool {
				_, err := peer.BatteryLimit(inverter, limit.key)
				return err == nil
			})
			device.forget()
			// The host refuses a write that met a newer reading of the device and
			// sends nothing. The peer repeats it, and the writes are counted below.
			write := func(watts int) (result model.ErrorNumberType, reason string) {
				until(t, ctx, "answer the limit", func() bool {
					var err error
					if result, reason, err = peer.LimitBattery(ctx, inverter, limit.key, int64(watts)); err != nil {
						t.Fatal(err)
					}
					return !strings.HasSuffix(reason, "setting target") && !strings.HasSuffix(reason, "revision_conflict")
				})
				return result, reason
			}
			if result, reason := write(vector.Context.Requested); result != model.ErrorNumberTypeNoError {
				t.Fatalf("host answered the limit with %d %q", result, reason)
			}
			device.expect(t,
				registerRange{sunSpecBase + sunSpecStorage + vector.Selectors.Rate, []uint16{vector.Fields.Rate}},
				registerRange{sunSpecBase + sunSpecStorage + vector.Selectors.Mode, []uint16{limit.mode}})
			// The peer is told what the device holds, not what it asked for.
			held := float64(vector.Fields.Rate) / 1000 * ratedWatts
			until(t, ctx, "report the limit", func() bool {
				got, err := peer.BatteryLimit(inverter, limit.key)
				return err == nil && math.Abs(got-held) < 1e-9
			})
			device.forget()
			if result, reason := write(exceeded.Context.Requested); result == model.ErrorNumberTypeNoError || !strings.Contains(reason, "outside_limit") {
				t.Errorf("host answered a limit above the rating with %d %q", result, reason)
			}
			device.expect(t)
		})
	}
}

func TestEEBUSHeatingValues(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), testLimit)
	defer cancel()
	pump := startHeatPump(t)
	pump.AddHotWater()
	pump.AddOutdoor()
	pump.AddZone()
	node := newEEBUSNode(t, pump.Peer)
	site := openHost(t, ctx, t.TempDir(), node.instance(t))
	pair(t, ctx, site, pump.Peer)
	readHeating(t, ctx, site, pump)
	// The peer gives tenths of a degree Celsius, and 0 degree Celsius is 273.15 K.
	kelvin := func(tenths int64) string { return fmt.Sprintf("%de-2 unit.kelvin", tenths*10+27315) }
	for _, value := range []struct{ fact, want string }{
		{"thermal.measurement.dhw_temperature", kelvin(peers.HotWaterTenths)},
		{"thermal.setpoint.dhw_temperature_setpoint", kelvin(peers.HotWaterSetpointTenths)},
		{"thermal.mode.dhw", "on"},
		{"thermal.measurement.air_temperature", kelvin(peers.RoomTenths)},
		{"thermal.setpoint.temperature_setpoint", kelvin(peers.RoomSetpointTenths)},
		{"thermal.mode.zone", "auto"},
		{"thermal.measurement.outdoor_air_temperature", kelvin(peers.OutdoorTenths)},
	} {
		until(t, ctx, "read "+value.fact+" as "+value.want, func() bool { return valueOf(t, ctx, site, value.fact) == value.want })
	}
	pump.SetRoom(peers.RoomTenths + 24)
	until(t, ctx, "follow the zone", func() bool {
		return valueOf(t, ctx, site, "thermal.measurement.air_temperature") == kelvin(peers.RoomTenths+24)
	})
}
