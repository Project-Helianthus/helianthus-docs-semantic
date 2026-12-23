package output_test

import (
	"context"
	"encoding/binary"
	"math"
	"slices"
	"strings"
	"sync"
	"testing"
	"time"

	ebuserrors "github.com/Project-Helianthus/helianthus-ebusgo/errors"
	"github.com/Project-Helianthus/helianthus-ebusgo/protocol"
	ebusdriver "github.com/Project-Helianthus/helianthus-ebusreg/driver"
	"github.com/Project-Helianthus/helianthus-ebusreg/driver/vaillant/owner"
	"github.com/Project-Helianthus/helianthus-ebusreg/registry"
	"github.com/Project-Helianthus/helianthus-ebusreg/vaillant/productids"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/host"
)

const (
	regulatorAddress = 0x15
	hostAddress      = 0xf0
)

// regulatorKey selects one register of the simulated regulator.
type regulatorKey struct {
	opcode, group, instance byte
	register                uint16
}

// Zone registers, as the published register map of the regulator names them.
func zoneRegister(zone byte, register uint16) regulatorKey {
	return regulatorKey{0x02, 0x03, zone, register}
}

const (
	zoneOperatingMode = 0x0006
	zoneRoomTemp      = 0x000F
	zoneEffective     = 0x0014
	zoneCircuit       = 0x001C
	zoneManualTemp    = 0x0022
)

// registerWrite is one register write the regulator received.
type registerWrite struct {
	key   regulatorKey
	value []byte
}

// regulator is a simulated heating regulator behind an eBUS wire. It keeps what
// it was told, so a later read returns the written bytes.
type regulator struct {
	serial string
	zones  byte

	mu        sync.Mutex
	registers map[regulatorKey][]byte
	writes    []registerWrite
	// reads holds the values read since the last write.
	reads []registerWrite
}

func startRegulator(t *testing.T, zones byte) *regulator {
	t.Helper()
	device := &regulator{serial: regulatorSerial(t), zones: zones, registers: map[regulatorKey][]byte{}}
	device.fill()
	return device
}

// regulatorSerial builds an identifier that no device has. The driver takes a
// regulator only with the part number of a regulator in it.
func regulatorSerial(t *testing.T) string {
	t.Helper()
	catalog, err := productids.LoadCatalog()
	if err != nil {
		t.Fatal(err)
	}
	for _, record := range catalog.All {
		part := strings.TrimSpace(record.PartNumber)
		if strings.EqualFold(strings.TrimSpace(record.Role), "Regulator") && len(part) == 10 &&
			strings.Trim(part, "0123456789") == "" && catalog.ControllerCapability(part) == productids.ControllerPresent {
			return "00-00-00-" + part + "-0000-000000-N0"
		}
	}
	t.Fatal("the product catalogue has no regulator")
	return ""
}

func float32Bytes(value float64) []byte {
	return binary.LittleEndian.AppendUint32(nil, math.Float32bits(float32(value)))
}

func uint16Bytes(value uint16) []byte { return binary.LittleEndian.AppendUint16(nil, value) }

func (r *regulator) fill() {
	set := func(group, instance byte, register uint16, value []byte) {
		r.registers[regulatorKey{0x02, group, instance, register}] = value
	}
	// System: outdoor temperature, hydraulic scheme, module configuration.
	set(0x00, 0, 0x0001, float32Bytes(-2))
	set(0x00, 0, 0x0073, float32Bytes(7.25))
	set(0x00, 0, 0x0036, uint16Bytes(1))
	set(0x00, 0, 0x002F, uint16Bytes(1))
	// Hot water: circuit type, mode, set point, temperature.
	set(0x01, 0, 0x0001, uint16Bytes(1))
	set(0x01, 0, 0x0003, uint16Bytes(1))
	set(0x01, 0, 0x0004, float32Bytes(50))
	set(0x01, 0, 0x0005, float32Bytes(48.5))
	set(0x01, 0, 0x000D, []byte{0})
	for zone := byte(0); zone <= 0x0A; zone++ {
		if zone >= r.zones {
			set(0x03, zone, zoneCircuit, []byte{0xFF})
			continue
		}
		set(0x03, zone, zoneCircuit, []byte{0})
		set(0x03, zone, zoneOperatingMode, uint16Bytes(1))
		set(0x03, zone, zoneRoomTemp, float32Bytes(20.5))
		set(0x03, zone, zoneEffective, float32Bytes(21))
		set(0x03, zone, zoneManualTemp, float32Bytes(21))
		set(0x03, zone, 0x000E, uint16Bytes(0))
		set(0x03, zone, 0x0012, uint16Bytes(1))
		set(0x03, zone, 0x0013, uint16Bytes(1))
		set(0x03, zone, 0x0016, append([]byte{'Z', 'o', 'n', 'e', ' ', '1' + zone}, 0))
	}
	// One mixed heating circuit.
	set(0x02, 0, 0x0002, uint16Bytes(1))
	set(0x02, 0, 0x0007, float32Bytes(40))
	set(0x02, 0, 0x0008, float32Bytes(38.5))
}

// set changes one register at the device, as its operator would.
func (r *regulator) set(key regulatorKey, value []byte) {
	r.mu.Lock()
	defer r.mu.Unlock()
	r.registers[key] = value
}

func (r *regulator) forget() {
	r.mu.Lock()
	defer r.mu.Unlock()
	r.writes, r.reads = nil, nil
}

// expect checks the exact writes since forget, and that each written register
// was read back after the last of them.
func (r *regulator) expect(t *testing.T, writes ...registerWrite) {
	t.Helper()
	r.mu.Lock()
	defer r.mu.Unlock()
	equal := func(a, b registerWrite) bool { return a.key == b.key && slices.Equal(a.value, b.value) }
	if !slices.EqualFunc(r.writes, writes, equal) {
		t.Fatalf("register writes %v, want %v", r.writes, writes)
	}
	for _, write := range writes {
		if !slices.ContainsFunc(r.reads, func(read registerWrite) bool { return equal(read, write) }) {
			t.Errorf("no read after the last write returned %v", write)
		}
	}
}

// answer replies to one telegram. A read of a register the device does not have
// is answered with one zero byte.
func (r *regulator) answer(frame protocol.Frame) ([]byte, bool) {
	data := frame.Data
	if frame.Target == regulatorAddress && frame.Primary == 0x07 && frame.Secondary == 0x04 {
		// Manufacturer, name, software and hardware version.
		return slices.Concat([]byte{0xB5}, []byte("CTLV2"), []byte{5, 7, 17, 4}), true
	}
	if frame.Target != regulatorAddress || frame.Primary != 0xB5 || frame.Secondary != 0x24 {
		return nil, false
	}
	r.mu.Lock()
	defer r.mu.Unlock()
	if len(data) == 5 && data[0] == 0x01 && data[2] < r.zones && data[1] == 0x03 && binary.LittleEndian.Uint16(data[3:]) == zoneManualTemp {
		// The range of the zone set point: 15 to 30 in steps of 0.5.
		return slices.Concat([]byte{0x03, data[3], data[4]}, float32Bytes(15), float32Bytes(30), float32Bytes(0.5)), true
	}
	if len(data) < 6 {
		return []byte{0}, true
	}
	key := regulatorKey{data[0], data[2], data[3], binary.LittleEndian.Uint16(data[4:])}
	if data[1] == 0x01 {
		value := slices.Clone(data[6:])
		r.registers[key] = value
		r.writes, r.reads = append(r.writes, registerWrite{key, value}), nil
		return []byte{1}, true
	}
	value, known := r.registers[key]
	if !known {
		return []byte{0}, true
	}
	r.reads = append(r.reads, registerWrite{key, slices.Clone(value)})
	return append([]byte{0x01, key.instance, key.group, data[4], data[5]}, value...), true
}

// connect is the transport the eBUS factory opens for this device.
func (r *regulator) connect(_ context.Context, _ owner.Config) (owner.Substrate, error) {
	wire := &simulatedWire{answer: r.answer, ready: make(chan struct{}, 1)}
	devices := registry.NewDeviceRegistry(nil)
	devices.Register(registry.DeviceInfo{Address: regulatorAddress, Manufacturer: "Vaillant", DeviceID: "CTLV2", SerialNumber: r.serial})
	return owner.Substrate{Registry: devices, Bus: protocol.NewBus(wire, protocol.BusConfig{}, 0), Transport: wire}, nil
}

func (r *regulator) instance(t *testing.T, stateDir string) host.InstanceConfig {
	t.Helper()
	return host.InstanceConfig{Kind: ebusdriver.Kind, Instance: "regulator", Enabled: true,
		Transport: encode(t, map[string]any{"scan_source": hostAddress, "protocol": "adapter-direct"}),
		Options: encode(t, map[string]any{
			"semantic_cache_path": stateDir + "/regulator-cache.json",
			"state_interval":      "1s", "discovery_interval": "1m", "config_interval": "1s", "energy_interval": "1m",
			"request_timeout": "2s", "dhw_stale_ttl": "15m", "zone_presence_miss_threshold": 3, "zone_presence_hit_threshold": 1,
			"regulator_recheck_interval": "60s", "regulator_absence_grace": "5m",
			"read_breaker_failure_budget": 2, "read_breaker_open_cooldown": "15s", "read_breaker_half_open_probe_limit": 1,
		})}
}

// simulatedWire carries the symbols of one eBUS line. Every symbol sent comes
// back, and a complete telegram is followed by the answer of the device.
type simulatedWire struct {
	answer func(protocol.Frame) ([]byte, bool)
	ready  chan struct{}

	mu       sync.Mutex
	pending  []byte
	telegram []byte
	escaped  bool
	answered bool
}

func (w *simulatedWire) take() (byte, bool) {
	w.mu.Lock()
	defer w.mu.Unlock()
	if len(w.pending) == 0 {
		return 0, false
	}
	symbol := w.pending[0]
	w.pending = w.pending[1:]
	return symbol, true
}

func (w *simulatedWire) ReadByte() (byte, error) {
	if symbol, ok := w.take(); ok {
		return symbol, nil
	}
	select {
	case <-w.ready:
	case <-time.After(5 * time.Millisecond):
	}
	if symbol, ok := w.take(); ok {
		return symbol, nil
	}
	return 0, ebuserrors.ErrTimeout
}

func (w *simulatedWire) Write(symbols []byte) (int, error) {
	w.mu.Lock()
	for _, symbol := range symbols {
		w.pending = append(w.pending, symbol)
		w.accept(symbol)
	}
	w.mu.Unlock()
	select {
	case w.ready <- struct{}{}:
	default:
	}
	return len(symbols), nil
}

func (*simulatedWire) Close() error { return nil }

func (w *simulatedWire) reset() { w.telegram, w.escaped, w.answered = nil, false, false }

// accept collects one telegram: source, target, two command bytes, length, data
// and checksum. SYN ends the exchange.
func (w *simulatedWire) accept(symbol byte) {
	if symbol == protocol.SymbolSyn {
		w.reset()
		return
	}
	if w.answered {
		return
	}
	if symbol == protocol.SymbolEscape {
		w.escaped = true
		return
	}
	if w.escaped {
		w.escaped = false
		symbol += protocol.SymbolEscape
	}
	w.telegram = append(w.telegram, symbol)
	if len(w.telegram) < 5 || len(w.telegram) < 6+int(w.telegram[4]) {
		return
	}
	w.answered = true
	reply, ok := w.answer(protocol.Frame{Source: w.telegram[0], Target: w.telegram[1], Primary: w.telegram[2],
		Secondary: w.telegram[3], Data: slices.Clone(w.telegram[5 : len(w.telegram)-1])})
	if !ok {
		w.pending = append(w.pending, protocol.SymbolSyn)
		w.reset()
		return
	}
	segment, err := protocol.EncodeSlaveResponse(reply)
	if err != nil {
		panic(err)
	}
	w.pending = append(append(w.pending, protocol.SymbolAck), segment...)
}
