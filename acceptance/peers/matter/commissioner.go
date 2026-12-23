// Package matter is an isolated Matter commissioner. It commissions one bridge
// at a loopback address and then talks to it over CASE. It opens no multicast
// socket: the DNS-SD questions of its controller are answered in memory with the
// address of that one bridge.
package matter

import (
	"context"
	"database/sql"
	"errors"
	"log/slog"
	"net"
	"net/netip"
	"strings"
	"sync"

	"github.com/miekg/dns"
	"thingfabric.dev/go-fabric/client/discovery"
	"thingfabric.dev/go-fabric/controller"
	"thingfabric.dev/go-fabric/controller/attestation"
	"thingfabric.dev/go-fabric/controller/client"
	"thingfabric.dev/go-fabric/mdns"
)

// Commissioner is one administrator with a fabric of its own.
type Commissioner struct {
	bridge     *net.UDPAddr
	db         *sql.DB
	controller *controller.Controller
}

// Open starts a commissioner for the bridge at a loopback address. The database
// at path keeps its fabric. It trusts the test attestation roots of the SDK.
func Open(ctx context.Context, path string, bridge netip.AddrPort) (*Commissioner, error) {
	if !bridge.Addr().IsLoopback() {
		return nil, errors.New("the bridge address is not a loopback address")
	}
	db, err := controller.OpenDB(path)
	if err != nil {
		return nil, err
	}
	log := slog.New(slog.DiscardHandler)
	started, err := controller.New(ctx, controller.Config{
		DB: db, Attestation: attestation.TestStore(), Listen: "127.0.0.1:0", Label: "synthetic", Logger: log,
		Names: func(log *slog.Logger) (*discovery.Names, error) {
			return discovery.NewNames(&resolver{bridge: bridge, answers: make(chan mdns.QueryResponse, 64)}, log), nil
		},
		Advertiser: mdns.NewNoop(), DCL: controller.DCLConfig{Offline: true},
	})
	if err != nil {
		return nil, errors.Join(err, db.Close())
	}
	return &Commissioner{bridge: net.UDPAddrFromAddrPort(bridge), db: db, controller: started}, nil
}

// Commission commissions the bridge with its setup passcode and returns its
// node, which is reached over CASE. The node has no subscription of its own.
func (c *Commissioner) Commission(ctx context.Context, passcode uint32) (*client.Node, error) {
	device, err := controller.DeviceAt(c.bridge)
	if err != nil {
		return nil, err
	}
	subscribe := false
	return c.controller.PairDiscovered(ctx, device, passcode, controller.PairOptions{AutoSubscribe: &subscribe, OnAttestationFailure: attestation.Policy{Decide: development}})
}

// development accepts a bridge with the test certification of the SDK. Any other
// finding refuses it.
func development(findings []attestation.Finding) (bool, string, error) {
	for _, finding := range findings {
		if finding.Check != attestation.CertificationTypeTest {
			return false, finding.Message, nil
		}
	}
	return true, "", nil
}

// Close ends the commissioner.
func (c *Commissioner) Close(ctx context.Context) error {
	return errors.Join(c.controller.Close(ctx), c.db.Close())
}

// resolver answers the operational DNS-SD questions of the controller with the
// address of the bridge. Nothing it is sent leaves the process.
type resolver struct {
	bridge  netip.AddrPort
	mu      sync.Mutex
	closed  bool
	answers chan mdns.QueryResponse
}

func (r *resolver) Send(message []byte) error {
	var query dns.Msg
	if err := query.Unpack(message); err != nil {
		return err
	}
	const service, host = "._matter._tcp.local.", "synthetic-bridge.local."
	reply := dns.Msg{MsgHdr: dns.MsgHdr{Response: true, Authoritative: true}}
	header := func(name string, kind uint16) dns.RR_Header {
		return dns.RR_Header{Name: name, Rrtype: kind, Class: dns.ClassINET, Ttl: 120}
	}
	for _, question := range query.Question {
		if query.Response || !strings.HasSuffix(strings.ToLower(question.Name), service) {
			continue
		}
		reply.Answer = append(reply.Answer,
			&dns.SRV{Hdr: header(question.Name, dns.TypeSRV), Port: r.bridge.Port(), Target: host},
			&dns.TXT{Hdr: header(question.Name, dns.TypeTXT), Txt: []string{""}},
			&dns.A{Hdr: header(host, dns.TypeA), A: net.IP(r.bridge.Addr().AsSlice())})
	}
	if len(reply.Answer) == 0 {
		return nil
	}
	raw, err := reply.Pack()
	if err != nil {
		return err
	}
	r.mu.Lock()
	defer r.mu.Unlock()
	if r.closed {
		return nil
	}
	select {
	case r.answers <- mdns.QueryResponse{Msg: raw}:
	default: // The controller asks again.
	}
	return nil
}

func (r *resolver) Responses() <-chan mdns.QueryResponse { return r.answers }

func (r *resolver) Close() error {
	r.mu.Lock()
	defer r.mu.Unlock()
	r.closed = true
	return nil
}
