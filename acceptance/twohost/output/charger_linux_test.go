package output_test

import (
	"context"
	"encoding/binary"
	"errors"
	"fmt"
	"io"
	"os"
	"slices"
	"sync"
	"syscall"
	"testing"
	"time"
	"unsafe"

	"github.com/Project-Helianthus/helianthus-semreg/semreg/host"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/v1/operation"
	"github.com/Project-Helianthus/helianthus-spine-go/model"
)

// These tests use a serial line, which is a pseudo-terminal of Linux. The eeBUS
// node beside it needs a machine identity and a loopback interface that takes
// multicast.

// The station address and the serial function that carries its messages.
const (
	chargerNode     = 16
	chargerFunction = 100
)

// Message tags of the charger. A reply has the tag after its request, and a new
// limit is answered with its own tag.
const (
	chargerVitals   = 1
	chargerLifetime = 3
	chargerConfig   = 5
	chargerSetLimit = 25
	chargerGetLimit = 27
)

// The published behaviour without a limit, and the installed supply circuit.
const (
	chargerDefaultAmps   = 32
	chargerInstalledAmps = 16
)

// charger is one simulated wall charger on a pseudo-terminal, by the published
// serial protocol. It keeps the limit it was told until it gets another one.
type charger struct {
	line *os.File
	path string

	mu      sync.Mutex
	vehicle bool
	limit   *chargerLimit
	// limits holds every limit received, and readBack says whether the last of
	// them was read since.
	limits   []chargerLimit
	readBack bool
}

// chargerLimit is a temporary current limit in amperes and seconds.
type chargerLimit struct {
	amps, seconds uint64
	inhibit       bool
}

// encode leaves out a member with its default value, as the charger does.
func (l chargerLimit) encode() []byte {
	var body []byte
	if l.amps != 0 {
		body = append(body, number(1, l.amps)...)
	}
	if l.seconds != 0 {
		body = append(body, number(2, l.seconds)...)
	}
	if l.inhibit {
		body = append(body, number(3, 1)...)
	}
	return body
}

func decodeLimit(body []byte) (limit chargerLimit, err error) {
	for len(body) != 0 {
		key, used := binary.Uvarint(body)
		value, more := binary.Uvarint(body[max(used, 0):])
		if used <= 0 || more <= 0 {
			return limit, fmt.Errorf("unexpected limit %x", body)
		}
		switch key {
		case 1 << 3:
			limit.amps = value
		case 2 << 3:
			limit.seconds = value
		case 3 << 3:
			limit.inhibit = value != 0
		default:
			return limit, fmt.Errorf("unexpected limit %x", body)
		}
		body = body[used+more:]
	}
	return limit, nil
}

func startCharger(t *testing.T, ctx context.Context) *charger {
	t.Helper()
	line, path := openTerminal(t)
	device := &charger{line: line, path: path}
	served := make(chan error, 1)
	ctx, stop := context.WithCancel(ctx)
	go func() { served <- device.serve(ctx) }()
	t.Cleanup(func() {
		stop()
		_ = line.SetReadDeadline(time.Now())
		if err := <-served; err != nil {
			t.Errorf("simulated charger: %v", err)
		}
	})
	return device
}

func (c *charger) instance(t *testing.T) host.InstanceConfig {
	t.Helper()
	operations := []string{"wc.get_provisional", "wc.get_vitals", "wc.get_lifetime_stats"}
	windows := map[string]map[string]time.Duration{}
	for _, operation := range operations {
		windows[operation] = map[string]time.Duration{"Freshness": 2 * time.Second, "Retention": time.Minute}
	}
	return host.InstanceConfig{Kind: "modbusreg", Instance: "charger", Enabled: true,
		Transport: encode(t, map[string]string{"serial_path": c.path}),
		Options: encode(t, map[string]any{"tesla_gen3_hsc": map[string]any{
			"evse": "evse", "connector": "connector",
			"freshness": map[string]any{"policy_id": "policy.synthetic", "version": "1.0.0", "fresh_for_ns": "60000000000",
				"retain_for_ns": "300000000000", "max_wall_uncertainty_ns": "0"},
			"graph":      map[string]any{"station": "station", "evse": "evse", "connectors": []any{map[string]string{"label": "connector", "slot": "1"}}},
			"activation": map[string]any{"max_echoes": 2, "turnaround_budget": 30 * time.Millisecond, "max_capture": 100},
			"charger": map[string]any{"Endpoint": "charger", "Node": chargerNode, "Version": "26.34.0",
				"ResponseTimeout": time.Second, "MaxResponseDelay": 20 * time.Millisecond, "MaxQuiescence": 250 * time.Millisecond,
				"PollInterval": time.Second, "AcquisitionDeadline": 3 * time.Second, "ActivationTimeout": 5 * time.Second, "MaxAttempts": 1,
				"Operations": operations, "Windows": windows},
		}})}
}

// serve runs the start-up exchange and then answers one request at a time.
func (c *charger) serve(ctx context.Context) error {
	if err := awaitRawTerminal(ctx, c.line); err != nil {
		return ignoreEnd(ctx, err)
	}
	if _, err := io.WriteString(c.line, "TESLA\x00"); err != nil {
		return ignoreEnd(ctx, err)
	}
	echo := make([]byte, 6)
	if _, err := io.ReadFull(c.line, echo); err != nil {
		return ignoreEnd(ctx, err)
	}
	if string(echo) != "TESLA\x00" {
		return fmt.Errorf("the host echoes %x", echo)
	}
	if _, err := io.WriteString(c.line, "PASS\x00"); err != nil {
		return ignoreEnd(ctx, err)
	}
	for {
		head := make([]byte, 3)
		if _, err := io.ReadFull(c.line, head); err != nil {
			return ignoreEnd(ctx, err)
		}
		rest := make([]byte, int(head[2])+2)
		if _, err := io.ReadFull(c.line, rest); err != nil {
			return ignoreEnd(ctx, err)
		}
		frame := append(head, rest...)
		body, check := frame[:len(frame)-2], binary.LittleEndian.Uint16(frame[len(frame)-2:])
		if body[0] != chargerNode || body[1] != chargerFunction || serialCheck(body) != check {
			return fmt.Errorf("unexpected frame %x", frame)
		}
		reply, err := c.answer(body[3:])
		if err != nil {
			return err
		}
		answer := append([]byte{chargerNode, chargerFunction, byte(len(reply))}, reply...)
		if _, err := c.line.Write(binary.LittleEndian.AppendUint16(answer, serialCheck(answer))); err != nil {
			return ignoreEnd(ctx, err)
		}
	}
}

// ignoreEnd drops the error of a line that the test has closed.
func ignoreEnd(ctx context.Context, err error) error {
	if ctx.Err() != nil || errors.Is(err, syscall.EIO) {
		return nil
	}
	return err
}

func (c *charger) answer(message []byte) ([]byte, error) {
	family, rest, err := member(message)
	if err != nil || family != 6 {
		return nil, fmt.Errorf("unexpected message %x", message)
	}
	tag, content, err := member(rest)
	if err != nil {
		return nil, fmt.Errorf("unexpected message %x: %w", message, err)
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	reply := func(tag int, body ...[]byte) []byte { return field(6, field(tag, slices.Concat(body...))) }
	switch tag {
	case chargerVitals:
		vitals := number(1, 3600)
		if c.vehicle {
			vitals = append(vitals, number(4, 1)...)
		}
		return reply(tag+1, field(1, vitals)), nil
	case chargerLifetime:
		// 1024 Wh, accumulated over the life of the station.
		energy := append([]byte{1<<3 | 5}, binary.LittleEndian.AppendUint32(nil, 0x44800000)...)
		return reply(tag+1, field(3, field(10, append(energy, number(2, 1)...)))), nil
	case chargerConfig:
		return reply(tag+1, field(1, number(1, chargerInstalledAmps))), nil
	case chargerSetLimit:
		_, body, err := member(content)
		if err != nil {
			return nil, err
		}
		limit, err := decodeLimit(body)
		if err != nil {
			return nil, err
		}
		c.limit, c.limits, c.readBack = &limit, append(c.limits, limit), false
		return reply(tag, field(1, limit.encode())), nil
	case chargerGetLimit:
		limit := chargerLimit{amps: chargerDefaultAmps}
		if c.limit != nil {
			limit, c.readBack = *c.limit, true
		}
		return reply(tag+1, field(1, limit.encode()), number(2, chargerDefaultAmps)), nil
	}
	return nil, fmt.Errorf("unexpected message tag %d", tag)
}

// member splits a message that has one length-delimited member.
func member(message []byte) (tag int, content []byte, err error) {
	key, used := binary.Uvarint(message)
	if used <= 0 || key&7 != 2 {
		return 0, nil, fmt.Errorf("no member in %x", message)
	}
	size, more := binary.Uvarint(message[used:])
	if more <= 0 || int(size) != len(message)-used-more {
		return 0, nil, fmt.Errorf("wrong length in %x", message)
	}
	return int(key >> 3), message[used+more:], nil
}

func field(tag int, content []byte) []byte {
	head := binary.AppendUvarint(binary.AppendUvarint(nil, uint64(tag)<<3|2), uint64(len(content)))
	return append(head, content...)
}

func number(tag int, value uint64) []byte {
	return binary.AppendUvarint(binary.AppendUvarint(nil, uint64(tag)<<3), value)
}

// serialCheck is the check value of a Modbus RTU frame.
func serialCheck(data []byte) uint16 {
	check := uint16(0xffff)
	for _, b := range data {
		check ^= uint16(b)
		for range 8 {
			if check&1 != 0 {
				check = check>>1 ^ 0xa001
			} else {
				check >>= 1
			}
		}
	}
	return check
}

// The driver puts the values of the charger into the graph, and the host serves
// the charger to a peer. The peer gets no value yet: the eeBUS output maps
// none of the values that the driver publishes.
func TestChargerMonitoring(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), testLimit)
	defer cancel()
	device, peer := startCharger(t, ctx), startEnergyManager(t)
	node := newEEBUSNode(t, peer.Peer)
	site := openHost(t, ctx, t.TempDir(), device.instance(t), node.instance(t))
	pair(t, ctx, site, peer.Peer)
	until(t, ctx, "serve the charger", func() bool {
		for _, entity := range peer.Entities() {
			if entity.EntityType() == model.EntityTypeTypeEVSE {
				return true
			}
		}
		return false
	})
	// 1024 Wh is 3686400 J.
	until(t, ctx, "read the energy", func() bool {
		return valueOf(t, ctx, site, "evse.energy.station_lifetime_charged") == "36864e2 unit.joule"
	})
	until(t, ctx, "read the connection", func() bool { return valueOf(t, ctx, site, "evse.status.connection") == "disconnected" })
	device.mu.Lock()
	device.vehicle = true
	device.mu.Unlock()
	until(t, ctx, "see the vehicle", func() bool { return valueOf(t, ctx, site, "evse.status.connection") == "connected" })
}

// The current limit reaches the charger from the graph and is read back. No
// peer can ask for it yet: the eeBUS output announces no consumption limit for
// a charger.
func TestChargerCurrentLimit(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), testLimit)
	defer cancel()
	device := startCharger(t, ctx)
	site := openHost(t, ctx, t.TempDir(), device.instance(t))
	// A limit reaches the charger only after the start-up exchange.
	until(t, ctx, "read the charger", func() bool { return valueOf(t, ctx, site, "evse.status.connection") != "" })
	result := setLimit(t, ctx, site, chargerPack, "set_allocated_current", "allocated_current", quantity(t, 10, "unit.ampere"))
	if result.Delivery != operation.DeliverySent || result.Acknowledgement != operation.AckAccepted || result.ReadbackRelation != operation.ReadbackConfirms {
		t.Fatalf("limit of 10 A ended with %+v", result)
	}
	device.mu.Lock()
	limits, readBack := slices.Clone(device.limits), device.readBack
	device.mu.Unlock()
	if want := []chargerLimit{{amps: 10, seconds: 900}}; !slices.Equal(limits, want) || !readBack {
		t.Fatalf("the charger received %+v and was read back: %t", limits, readBack)
	}
	// The installed circuit carries 16 A.
	refused := setLimit(t, ctx, site, chargerPack, "set_allocated_current", "allocated_current", quantity(t, chargerInstalledAmps+1, "unit.ampere"))
	device.mu.Lock()
	defer device.mu.Unlock()
	if refused.Delivery != operation.DeliveryNotSent || len(device.limits) != 1 {
		t.Errorf("a limit above the installed current ended with %+v; the charger received %+v", refused, device.limits)
	}
}

func openTerminal(t *testing.T) (*os.File, string) {
	t.Helper()
	fd, err := syscall.Open("/dev/ptmx", syscall.O_RDWR|syscall.O_NOCTTY|syscall.O_NONBLOCK|syscall.O_CLOEXEC, 0)
	if err != nil {
		t.Fatal(err)
	}
	line := os.NewFile(uintptr(fd), "charger-line")
	t.Cleanup(func() { _ = line.Close() })
	var locked, index uint32
	if _, _, err := syscall.Syscall(syscall.SYS_IOCTL, uintptr(fd), syscall.TIOCSPTLCK, uintptr(unsafe.Pointer(&locked))); err != 0 {
		t.Fatal(err)
	}
	if _, _, err := syscall.Syscall(syscall.SYS_IOCTL, uintptr(fd), syscall.TIOCGPTN, uintptr(unsafe.Pointer(&index))); err != 0 {
		t.Fatal(err)
	}
	path := fmt.Sprintf("/dev/pts/%d", index)
	// An open terminal side keeps the line up before and after the host uses it.
	terminal, err := os.OpenFile(path, os.O_RDWR|syscall.O_NOCTTY, 0)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = terminal.Close() })
	return line, path
}

// awaitRawTerminal returns once the host has set up its side of the line.
// Before that the terminal sends every byte back.
func awaitRawTerminal(ctx context.Context, line *os.File) error {
	raw, err := line.SyscallConn()
	if err != nil {
		return err
	}
	for {
		var settings syscall.Termios
		var failure syscall.Errno
		if err := raw.Control(func(fd uintptr) {
			_, _, failure = syscall.Syscall(syscall.SYS_IOCTL, fd, uintptr(syscall.TCGETS), uintptr(unsafe.Pointer(&settings)))
		}); err != nil {
			return err
		}
		if failure != 0 {
			return failure
		}
		if settings.Lflag&(syscall.ECHO|syscall.ICANON) == 0 {
			return nil
		}
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-time.After(time.Millisecond):
		}
	}
}
