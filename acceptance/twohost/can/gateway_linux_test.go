package can_test

import (
	"bytes"
	"context"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math/big"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"reflect"
	"slices"
	"strconv"
	"strings"
	"testing"
	"time"

	"github.com/Project-Helianthus/helianthus-canbus"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/runtime/tree"
	"github.com/Project-Helianthus/helianthus-semreg/semreg/v1/driver"
	"golang.org/x/sys/unix"
)

// TestGatewayCANVcan runs the unmodified gateway binary against only synthetic
// CAN links in the caller's isolated network namespace.
func TestGatewayCANVcan(t *testing.T) {
	binaryPath := os.Getenv("QQ17_GATEWAY_BINARY")
	if binaryPath == "" {
		t.Skip("set QQ17_GATEWAY_BINARY in an isolated Linux namespace; see acceptance/can/README.md")
	}
	instances, scripts := configuredCANMatrix(t)
	checkout := os.Getenv("QQ17_GATEWAY_CHECKOUT")
	if !filepath.IsAbs(checkout) || !filepath.IsAbs(binaryPath) {
		t.Fatal("set QQ17_GATEWAY_CHECKOUT and QQ17_GATEWAY_BINARY to absolute paths")
	}
	options := gatewayInstanceOptions(t, checkout, instances)
	index := vcanIndices(t, []string{"synthetic-v104", "synthetic-pcs", "synthetic-ext", "synthetic-link"})

	for _, configured := range instances {
		t.Run(configured.Name, func(t *testing.T) {
			script := scripts[configured.Name]
			ifindex, ok := index[script.Interface]
			if !ok {
				t.Fatalf("script targets an interface outside the vcan matrix: %s", script.Interface)
			}
			ctx, site, _ := openSite(t, configured.Instance, script)
			_, rows, methods := walk(t, ctx, site)
			peer := bindVcan(t, ifindex)
			flags := gatewayCANFlags(t, options[configured.Name], ifindex)
			gateway := startGateway(t, binaryPath, flags)
			var roster struct {
				Namespaces []struct {
					Owner, Namespace string
					Instances        []driver.InstanceKey
				}
			}
			gateway.ready(t, &roster)
			present := false
			for _, entry := range roster.Namespaces {
				if entry.Namespace == "canbusreg" {
					present = entry.Owner == string(configured.Instance.Kind) &&
						slices.Equal(entry.Instances, []driver.InstanceKey{configured.Instance.Instance})
				}
			}
			if !present {
				t.Fatalf("unexpected gateway CAN namespace: %+v", roster)
			}

			var identity struct {
				Installation string `json:"installation_key"`
			}
			decode(t, readFile(t, filepath.Join(gateway.state, "local-identity.json")), &identity)
			if identity.Installation == "" {
				t.Fatal("gateway has no installation identity")
			}

			var firstSoC string
			for i, frame := range script.Frames {
				record := [canbus.SocketCANRecordSize]byte{}
				id := frame.ID
				if frame.Extended {
					id |= unix.CAN_EFF_FLAG
				}
				binary.NativeEndian.PutUint32(record[:4], id)
				record[4] = byte(len(frame.Data))
				copy(record[8:], frame.Data)
				if n, err := unix.Write(peer, record[:]); err != nil || n != len(record) {
					t.Fatalf("inject frame %#x: wrote %d bytes, %v", frame.ID, n, err)
				}
				if configured.Name == "pcs-standard" && i == 0 {
					key := gatewayMemberKey(t, rows[pcsStandardSoC].Descriptor.Ref, pcsStandardSoC, identity.Installation)
					firstSoC = gateway.awaitReading(t, key, reading{Value: "85", Unit: "percent", Validity: "good"}).ReceivedAt
				}
			}
			for _, name := range gatewayRows[configured.Name] {
				row := rows[name]
				if row.Err != nil || row.Value == nil {
					t.Fatalf("independent host row %s unavailable: %+v", name, row)
				}
				var want reading
				decode(t, row.Value.Encoded, &want)
				key := gatewayMemberKey(t, row.Descriptor.Ref, name, identity.Installation)
				got := gateway.awaitReading(t, key, want)
				if name == pcsStandardSoC && got.ReceivedAt != firstSoC {
					t.Fatalf("invalid update changed the last-known SOC receipt: %s to %s", firstSoC, got.ReceivedAt)
				}
			}
			assertVcanQuiet(t, peer)
			for _, command := range configuredCommands(configured.Name) {
				ref := methodRef(t, methods, command.name)
				key := gatewayMemberKey(t, tree.Ref(ref), command.name, identity.Installation)
				var outcome struct {
					Native []byte
					Error  string
				}
				if err := gateway.call("driver_method_call", map[string]any{"key": key, "input": []byte(command.args)}, &outcome); err != nil {
					t.Fatalf("%s: %v", command.name, err)
				}
				if command.refused != "" {
					if outcome.Error != command.refused || len(outcome.Native) != 0 {
						t.Fatalf("%s: expected refusal %q, got %+v", command.name, command.refused, outcome)
					}
				} else {
					assertNativeSubmission(t, command.name, tree.Outcome{Native: outcome.Native, Error: outcome.Error}, "")
					got, ready := readVcan(t, peer, 1000)
					if !ready || got.ID().Value() != command.id || got.ID().Extended() != command.extended || hex.EncodeToString(got.Data()) != command.data {
						t.Fatalf("%s: vcan got present=%v id=%#x extended=%v data=%x, want %#x extended=%v data=%s",
							command.name, ready, got.ID().Value(), got.ID().Extended(), got.Data(), command.id, command.extended, command.data)
					}
				}
				assertVcanQuiet(t, peer)
			}
		})
	}
}

func gatewayCANFlags(t *testing.T, options map[string]json.RawMessage, index int) []string {
	t.Helper()
	var flags []string
	for name, raw := range options {
		value := string(raw)
		switch {
		case strings.HasSuffix(name, "-context"):
			var contexts []map[string]json.RawMessage
			decode(t, raw, &contexts)
			for _, entry := range contexts {
				entry["interface_index"] = json.RawMessage(strconv.Itoa(index))
			}
			body, err := json.Marshal(contexts)
			if err != nil {
				t.Fatal(err)
			}
			value = string(body)
		case raw[0] == '"':
			decode(t, raw, &value)
		}
		flags = append(flags, "-"+name+"="+value)
	}
	slices.Sort(flags)
	return flags
}

func vcanIndices(t *testing.T, interfaces []string) map[string]int {
	t.Helper()
	raw, err := exec.Command("ip", "-j", "-d", "link", "show").Output()
	if err != nil {
		t.Fatalf("inspect isolated namespace links: %v", err)
	}
	var links []struct {
		Name     string   `json:"ifname"`
		Index    int      `json:"ifindex"`
		Flags    []string `json:"flags"`
		LinkInfo struct {
			Kind string `json:"info_kind"`
		} `json:"linkinfo"`
	}
	decode(t, raw, &links)
	if len(links) != len(interfaces)+1 {
		t.Fatalf("isolated namespace needs only loopback and the fixture vcan links, found %d links", len(links))
	}
	indices := make(map[string]int)
	for _, link := range links {
		if !slices.Contains(link.Flags, "UP") {
			t.Fatalf("interface %s is down", link.Name)
		}
		if link.Name == "lo" && slices.Contains(link.Flags, "LOOPBACK") {
			continue
		}
		if !slices.Contains(interfaces, link.Name) || link.LinkInfo.Kind != "vcan" || link.Index <= 0 {
			t.Fatalf("unexpected link in isolated namespace: %+v", link)
		}
		indices[link.Name] = link.Index
	}
	return indices
}

func bindVcan(t *testing.T, index int) int {
	t.Helper()
	fd, err := unix.Socket(unix.AF_CAN, unix.SOCK_RAW|unix.SOCK_CLOEXEC|unix.SOCK_NONBLOCK, unix.CAN_RAW)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = unix.Close(fd) })
	if err := unix.Bind(fd, &unix.SockaddrCAN{Ifindex: index}); err != nil {
		t.Fatal(err)
	}
	return fd
}

func readVcan(t *testing.T, fd, milliseconds int) (canbus.Frame, bool) {
	t.Helper()
	events := []unix.PollFd{{Fd: int32(fd), Events: unix.POLLIN}}
	n, err := unix.Poll(events, milliseconds)
	if err != nil {
		t.Fatal(err)
	}
	if n == 0 {
		return canbus.Frame{}, false
	}
	var data [canbus.SocketCANRecordSize]byte
	n, err = unix.Read(fd, data[:])
	if err != nil {
		t.Fatal(err)
	}
	frame, err := canbus.DecodeSocketCANRecord(data[:n])
	if err != nil {
		t.Fatal(err)
	}
	return frame, true
}

func assertVcanQuiet(t *testing.T, fd int) {
	t.Helper()
	if frame, ready := readVcan(t, fd, 50); ready {
		t.Fatalf("unexpected vcan frame id=%#x data=%x", frame.ID().Value(), frame.Data())
	}
}

type gatewayProcess struct {
	state, url string
	client     *http.Client
	exited     chan struct{}
}

func startGateway(t *testing.T, path string, flags []string) gatewayProcess {
	t.Helper()
	root, err := filepath.Abs("../../../.tmp/codex-fix-r3")
	if err != nil {
		t.Fatal(err)
	}
	if err := os.MkdirAll(root, 0o700); err != nil {
		t.Fatal(err)
	}
	state, err := os.MkdirTemp(root, "gateway-state-")
	if err != nil {
		t.Fatal(err)
	}
	// Reserve two distinct ports before releasing them in the isolated namespace.
	reserve := func() net.Listener {
		l, err := net.Listen("tcp4", "127.0.0.1:0")
		if err != nil {
			t.Fatal(err)
		}
		t.Cleanup(func() { _ = l.Close() })
		return l
	}
	api, disconnectedEBus := reserve(), reserve()
	apiAddr, ebusAddr := api.Addr().String(), disconnectedEBus.Addr().String()
	_ = api.Close()
	_ = disconnectedEBus.Close()
	args := append([]string{
		"-http-addr=" + apiAddr, "-mcp-path=/mcp", "-mdns=false", "-scan=false", "-broadcast=false",
		"-proxy-listen=", "-transport=tcp-plain", "-network=tcp", "-address=" + ebusAddr, "-dial-timeout=100ms",
		"-runtime-state-path=" + filepath.Join(state, "runtime_state.json"), "-portal-config-root=" + state,
	}, flags...)
	log, err := os.Create(filepath.Join(state, "gateway.log"))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = log.Close() })
	ctx, cancel := context.WithTimeout(context.Background(), 25*time.Second)
	t.Cleanup(cancel)
	cmd := exec.CommandContext(ctx, path, args...)
	cmd.Dir, cmd.Env = state, []string{"TZ=UTC"}
	cmd.Stdout, cmd.Stderr = log, log
	cmd.Cancel = func() error { return cmd.Process.Signal(os.Interrupt) }
	cmd.WaitDelay = 3 * time.Second
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	exited := make(chan struct{})
	var waitErr error
	go func() {
		waitErr = cmd.Wait()
		close(exited)
	}()
	client := &http.Client{
		Transport: &http.Transport{},
		Timeout:   time.Second,
		CheckRedirect: func(*http.Request, []*http.Request) error {
			return http.ErrUseLastResponse
		},
	}
	t.Cleanup(func() {
		cancel()
		<-exited
		client.CloseIdleConnections()
		if t.Failed() {
			if tail, err := os.ReadFile(log.Name()); err == nil {
				t.Logf("gateway log at %s, process result %v\n%s", log.Name(), waitErr, tail)
			}
		}
	})
	return gatewayProcess{state: state, url: "http://" + apiAddr + "/mcp", client: client, exited: exited}
}

func (g gatewayProcess) call(name string, args map[string]any, dst any) error {
	request, err := json.Marshal(map[string]any{
		"jsonrpc": "2.0", "id": 1, "method": "tools/call",
		"params": map[string]any{"name": name, "arguments": args},
	})
	if err != nil {
		return err
	}
	resp, err := g.client.Post(g.url, "application/json", bytes.NewReader(request))
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("%s returned HTTP %d", name, resp.StatusCode)
	}
	var wire struct {
		ID     int
		Error  json.RawMessage
		Result struct {
			IsError bool
			Content []struct{ Type, Text string }
		}
	}
	if err := json.NewDecoder(resp.Body).Decode(&wire); err != nil {
		return err
	}
	if wire.ID != 1 || len(wire.Error) != 0 || len(wire.Result.Content) != 1 || wire.Result.Content[0].Type != "text" {
		return fmt.Errorf("%s invalid JSON-RPC reply: %+v", name, wire)
	}
	var envelope struct {
		Data  json.RawMessage
		Error json.RawMessage
	}
	content := wire.Result.Content[0].Text
	if err := json.Unmarshal([]byte(content), &envelope); err != nil {
		return err
	}
	if wire.Result.IsError || len(envelope.Data) == 0 || string(envelope.Data) == "null" {
		return fmt.Errorf("%s rejected: %s", name, envelope.Error)
	}
	return json.Unmarshal(envelope.Data, dst)
}

func (g gatewayProcess) ready(t *testing.T, roster any) {
	t.Helper()
	g.await(t, "gateway MCP readiness", 8*time.Second, func() error {
		return g.call("driver_namespaces_list", map[string]any{}, roster)
	})
}

func (g gatewayProcess) await(t *testing.T, operation string, timeout time.Duration, poll func() error) {
	t.Helper()
	deadline := time.Now().Add(timeout)
	ticker := time.NewTicker(20 * time.Millisecond)
	defer ticker.Stop()
	for {
		err := poll()
		if err == nil {
			return
		}
		if time.Now().After(deadline) {
			t.Fatalf("%s: %v", operation, err)
		}
		select {
		case <-g.exited:
			t.Fatalf("gateway exited during %s: %v", operation, err)
		case <-ticker.C:
		}
	}
}

func gatewayMemberKey(t *testing.T, ref tree.Ref, local, installation string) driver.MemberKey {
	t.Helper()
	key, err := tree.ParseKey(string(ref))
	if err != nil {
		t.Fatal(err)
	}
	key.Node.Installation = installation
	return driver.MemberKey{
		Namespace: "canbusreg", Instance: key.Node.Instance, Node: driver.NodeID(key.Node.NodeID()), Local: driver.MemberID(local),
	}
}

func (g gatewayProcess) awaitReading(t *testing.T, key driver.MemberKey, want reading) reading {
	t.Helper()
	var got reading
	g.await(t, string(key.Local), 3*time.Second, func() error {
		var result struct {
			Descriptor tree.Descriptor
			Value      tree.Value
		}
		if err := g.call("driver_member_get", map[string]any{"key": key}, &result); err != nil {
			return err
		}
		descriptor := result.Descriptor
		ref, err := tree.ParseKey(string(descriptor.Ref))
		if err != nil || descriptor.Local != string(key.Local) || descriptor.Namespace != key.Namespace ||
			descriptor.Instance.Instance != key.Instance || driver.NodeID(ref.Node.NodeID()) != key.Node ||
			string(descriptor.Ref) != string(result.Value.Ref) {
			return fmt.Errorf("wrong member identity: %+v", descriptor)
		}
		if result.Value.Status != tree.StatusLiveOnly && result.Value.Status != tree.StatusCurrent {
			return fmt.Errorf("member status %s", result.Value.Status)
		}
		got = reading{}
		if err := json.Unmarshal(result.Value.Encoded, &got); err != nil {
			return err
		}
		gotNumber, gotOK := new(big.Rat).SetString(got.Value)
		wantNumber, wantOK := new(big.Rat).SetString(want.Value)
		if gotOK && wantOK && gotNumber.Cmp(wantNumber) == 0 {
			want.Value = got.Value
		}
		receipt, err := strconv.ParseUint(got.ReceivedAt, 10, 64)
		// Live SocketCAN and the replay peer have different receipt clocks.
		want.ReceivedAt = got.ReceivedAt
		if err != nil || receipt == 0 || !reflect.DeepEqual(got, want) {
			return fmt.Errorf("got %+v, want %+v with a positive receipt", got, want)
		}
		return nil
	})
	return got
}
