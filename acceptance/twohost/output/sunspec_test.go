package output_test

import (
	"encoding/binary"
	"errors"
	"fmt"
	"io"
	"net"
	"slices"
	"sync"
	"testing"
	"time"

	"github.com/Project-Helianthus/helianthus-modbusreg/sunspec"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/host"
)

// Register positions of the SunSpec models in the simulated image, relative to
// the base register.
const (
	sunSpecBase      = 40000
	sunSpecControls  = 69
	sunSpecStorage   = 95
	sunSpecInverter  = 121
	sunSpecSettings  = 173
	sunSpecImageSize = 207
)

// The rating and the rate scale of the reference cases for a storage limit.
const (
	ratedWatts = 8000
	rateScale  = -1
)

type registerRange struct {
	offset uint16
	words  []uint16
}

// productionWrite is the one contiguous range of an active power limit: the
// rate, the window, revert and ramp times the device held before, and enable.
func productionWrite(rate uint16) registerRange {
	return registerRange{sunSpecBase + sunSpecControls + 5, []uint16{rate, 3, 60, 7, 1}}
}

// sunSpecDevice is one simulated inverter with storage behind Modbus TCP. It
// keeps what it was told, so a later read returns the written words.
type sunSpecDevice struct {
	listener net.Listener
	// polled makes the host read the device every second. Without it the host
	// reads at the start and after a command.
	polled bool

	mu     sync.Mutex
	image  []uint16
	writes []registerRange
	// reads holds the ranges read since the last write.
	reads []registerRange
}

func startSunSpec(t *testing.T) *sunSpecDevice {
	t.Helper()
	listener, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	device := &sunSpecDevice{listener: listener, image: sunSpecImage(t)}
	var sessions sync.WaitGroup
	sessions.Go(func() {
		for {
			peer, err := listener.Accept()
			if err != nil {
				return
			}
			sessions.Go(func() {
				defer peer.Close()
				if err := serveModbusTCP(peer, device.answer); err != nil {
					t.Errorf("simulated inverter: %v", err)
				}
			})
		}
	})
	// Every host of the test is closed by now, which ends its sessions.
	t.Cleanup(func() {
		_ = listener.Close()
		sessions.Wait()
	})
	return device
}

func (d *sunSpecDevice) instance(t *testing.T) host.InstanceConfig {
	t.Helper()
	freshness := map[string]any{"policy_id": "policy.synthetic", "version": "1.0.0", "fresh_for_ns": "60000000000",
		"retain_for_ns": "300000000000", "max_wall_uncertainty_ns": "0"}
	options := map[string]any{"family": "sunspec", "label": "inverter", "units": []int{1},
		"pv": map[string]any{"system": "plant", "freshness": freshness},
		"storage": map[string]any{"battery": "battery", "freshness": freshness,
			"segments": []any{map[string]any{"position": 1, "pack": "pack"}}}}
	if d.polled {
		options["pacing"] = map[string]time.Duration{"cycle": time.Second, "backoff_floor": time.Second, "backoff_ceiling": time.Second}
	}
	return host.InstanceConfig{Kind: "modbusreg", Instance: "inverter", Enabled: true,
		Transport: encode(t, map[string]any{"endpoint": "tcp://" + d.listener.Addr().String(), "dial_timeout": time.Second}),
		Options:   encode(t, options)}
}

func (d *sunSpecDevice) answer(unit byte, pdu []byte) ([]byte, error) {
	d.mu.Lock()
	defer d.mu.Unlock()
	if unit != 1 || len(pdu) < 5 {
		return nil, fmt.Errorf("unexpected request on unit %d: %x", unit, pdu)
	}
	offset, count := binary.BigEndian.Uint16(pdu[1:3]), int(binary.BigEndian.Uint16(pdu[3:5]))
	start := int(offset) - sunSpecBase
	if start < 0 || count == 0 || count > 125 || start+count > len(d.image) {
		return []byte{pdu[0] | 0x80, 2}, nil
	}
	cells := d.image[start : start+count]
	switch {
	case pdu[0] == 3 && len(pdu) == 5:
		reply := []byte{3, byte(2 * count)}
		for _, word := range cells {
			reply = binary.BigEndian.AppendUint16(reply, word)
		}
		d.reads = append(d.reads, registerRange{offset, slices.Clone(cells)})
		return reply, nil
	case pdu[0] == 16 && len(pdu) == 6+2*count && int(pdu[5]) == 2*count:
		for i := range cells {
			cells[i] = binary.BigEndian.Uint16(pdu[6+2*i:])
		}
		d.writes, d.reads = append(d.writes, registerRange{offset, slices.Clone(cells)}), nil
		return slices.Clone(pdu[:5]), nil
	}
	return []byte{pdu[0] | 0x80, 1}, nil
}

// set changes one register, as the device itself does.
func (d *sunSpecDevice) set(position int, word uint16) {
	d.mu.Lock()
	defer d.mu.Unlock()
	d.image[position] = word
}

func (d *sunSpecDevice) forget() {
	d.mu.Lock()
	defer d.mu.Unlock()
	d.writes, d.reads = nil, nil
}

// confirmed reports whether write is the last write and was read back since.
func (d *sunSpecDevice) confirmed(write registerRange) bool {
	d.mu.Lock()
	defer d.mu.Unlock()
	return len(d.writes) != 0 && same(d.writes[len(d.writes)-1], write) && d.readBack(write)
}

func (d *sunSpecDevice) readBack(write registerRange) bool {
	return slices.ContainsFunc(d.reads, func(read registerRange) bool {
		from := int(write.offset) - int(read.offset)
		return from >= 0 && from+len(write.words) <= len(read.words) && slices.Equal(read.words[from:from+len(write.words)], write.words)
	})
}

func same(a, b registerRange) bool { return a.offset == b.offset && slices.Equal(a.words, b.words) }

// expect checks the exact writes since forget, and that each written range was
// read back after the last of them.
func (d *sunSpecDevice) expect(t *testing.T, writes ...registerRange) {
	t.Helper()
	d.mu.Lock()
	defer d.mu.Unlock()
	if !slices.EqualFunc(d.writes, writes, same) {
		t.Fatalf("register writes %v, want %v", d.writes, writes)
	}
	for _, write := range writes {
		if !d.readBack(write) {
			t.Errorf("no read after the last write returned %v", write)
		}
	}
}

// serveModbusTCP answers requests until the client ends the connection.
func serveModbusTCP(peer net.Conn, answer func(byte, []byte) ([]byte, error)) error {
	for {
		var header [7]byte
		if _, err := io.ReadFull(peer, header[:]); err != nil {
			return nil
		}
		length := int(binary.BigEndian.Uint16(header[4:6]))
		if header[2] != 0 || header[3] != 0 || length < 2 || length > 254 {
			return errors.New("invalid Modbus TCP header")
		}
		pdu := make([]byte, length-1)
		if _, err := io.ReadFull(peer, pdu); err != nil {
			return err
		}
		reply, err := answer(header[6], pdu)
		if err != nil {
			return err
		}
		binary.BigEndian.PutUint16(header[4:6], uint16(len(reply)+1))
		if _, err := peer.Write(append(header[:], reply...)); err != nil {
			return err
		}
	}
}

func sunSpecImage(t *testing.T) []uint16 {
	t.Helper()
	image := make([]uint16, sunSpecImageSize)
	copy(image, []uint16{0x5375, 0x6e53, 1, 65})
	putText(image[4:20], "Synthetic")
	putText(image[20:36], "Inverter")
	putText(image[44:52], "1.0.0")
	putText(image[52:68], "synthetic")
	image[68] = 1
	for at, value := range map[int]uint16{69: 123, 70: 24, 92: 0xffff, 95: 124, 96: 24, 121: 103, 122: 50, 173: 121, 174: 30, 205: 0xffff} {
		image[at] = value
	}
	// Window, revert and ramp time of the active power limit.
	copy(image[sunSpecControls+6:], []uint16{3, 60, 7})
	image[sunSpecStorage+25] = 0xffff // Scale of the storage rates.
	registry, err := sunspec.NewStandardSunSpecDecoderRegistry(sunspec.ModelsRevisionV1)
	if err != nil {
		t.Fatal(err)
	}
	put := func(at int, model, length uint16, points map[string][]uint16) {
		for name, words := range points {
			point, _, ok := registry.FixedPointLayout(sunspec.DecoderKey{ModelID: model, ModelLength: length, SchemaRevision: sunspec.ModelsRevisionV1}, name)
			if !ok {
				t.Fatalf("model %d has no point %s", model, name)
			}
			copy(image[at+int(point.WordOffset):], words)
		}
	}
	put(sunSpecStorage, 124, 24, map[string][]uint16{
		"storage.status.state_of_charge": {7500}, "storage.scale.state_of_charge": {0xfffe},
		"storage.control.max_charge_power": {ratedWatts}, "storage.scale.max_charge_power": {0},
	})
	put(sunSpecInverter, 103, 50, map[string][]uint16{
		"inverter.ac.power.active": {2500}, "inverter.ac.frequency": {5001}, "inverter.ac.current.total": {100},
		"inverter.ac.current.phase_a": {30}, "inverter.ac.current.phase_b": {40}, "inverter.ac.current.phase_c": {50},
		"inverter.ac.voltage.phase_a": {2300}, "inverter.ac.voltage.phase_b": {2310}, "inverter.ac.voltage.phase_c": {2320},
		"inverter.operating_state": {4}, "inverter.temperature.cabinet": {350},
		"inverter.scale.current": {0xffff}, "inverter.scale.voltage": {0xffff},
		"inverter.scale.frequency": {0xfffe}, "inverter.scale.temperature": {0xffff},
		"inverter.ac.energy_lifetime": {1, 57920},
	})
	put(sunSpecSettings, 121, 30, map[string][]uint16{"der.settings.max_active_power": {ratedWatts}})
	return image
}

func putText(words []uint16, text string) {
	raw := make([]byte, 2*len(words))
	copy(raw, text)
	for i := range words {
		words[i] = binary.BigEndian.Uint16(raw[2*i:])
	}
}
