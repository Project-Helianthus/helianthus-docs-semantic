// Package eebus holds simulated eeBUS peers: a grid guard, an energy manager and
// a heat pump.
// A peer accepts one SHIP connection on a loopback port and speaks SPINE over
// it. None of its traffic can leave this machine.
package eebus

import (
	"bytes"
	"context"
	"crypto/tls"
	"crypto/x509"
	"errors"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"slices"
	"sync"
	"time"

	shipapi "github.com/Project-Helianthus/helianthus-ship-go/api"
	"github.com/Project-Helianthus/helianthus-ship-go/cert"
	shipmodel "github.com/Project-Helianthus/helianthus-ship-go/model"
	"github.com/Project-Helianthus/helianthus-ship-go/ship"
	"github.com/Project-Helianthus/helianthus-ship-go/ws"
	spineapi "github.com/Project-Helianthus/helianthus-spine-go/api"
	"github.com/Project-Helianthus/helianthus-spine-go/model"
	"github.com/Project-Helianthus/helianthus-spine-go/spine"
	"github.com/gorilla/websocket"
	"github.com/miekg/dns"
	"golang.org/x/net/ipv4"
)

// Peer is one simulated device and its connection to the host.
type Peer struct {
	name     string
	kind     model.DeviceTypeType
	ski      string
	shipID   string
	port     int
	listener net.Listener
	server   *http.Server
	served   sync.WaitGroup
	device   *spine.DeviceLocal

	approved    chan struct{}
	approveOnce sync.Once

	mu         sync.Mutex
	hostSKI    string
	connection shipapi.ShipConnectionInterface
	states     []shipmodel.ShipMessageExchangeState
	writes     int
	changed    chan struct{}
}

// newPeer prepares a peer on a loopback port. Its SHIP certificate is created
// for this peer and is not kept.
func newPeer(name string, kind model.DeviceTypeType) (*Peer, error) {
	certificate, err := cert.CreateCertificate("Synthetic", "Synthetic", "XX", name)
	if err != nil {
		return nil, err
	}
	ski, err := keyIdentifier(certificate.Certificate)
	if err != nil {
		return nil, err
	}
	listener, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		return nil, err
	}
	peer := &Peer{name: name, kind: kind, ski: ski, shipID: "synthetic-" + ski, changed: make(chan struct{}),
		approved: make(chan struct{}), listener: listener, port: listener.Addr().(*net.TCPAddr).Port}
	peer.device = spine.NewDeviceLocal("Synthetic", name, "synthetic", peer.shipID,
		"d:_n:Synthetic_"+ski, kind, model.NetworkManagementFeatureSetTypeSmart)
	peer.server = &http.Server{
		Handler: http.HandlerFunc(peer.accept), ReadHeaderTimeout: 5 * time.Second,
		TLSConfig: &tls.Config{
			Certificates: []tls.Certificate{certificate}, ClientAuth: tls.RequireAnyClientCert,
			CipherSuites: cert.CipherSuites, MinVersion: tls.VersionTLS12,
			// The host decides on trust from the key identifier, as the peer does.
			VerifyPeerCertificate: verifyClient,
		},
		ErrorLog: log.New(io.Discard, "", 0),
	}
	return peer, nil
}

// serve accepts the host. The host connects once the peer is announced, so the
// entities the peer starts with are added before that.
func (p *Peer) serve() {
	p.served.Add(1)
	go func() {
		defer p.served.Done()
		_ = p.server.ServeTLS(p.listener, "", "")
	}()
}

func verifyClient(raw [][]byte, _ [][]*x509.Certificate) error {
	_, err := keyIdentifier(raw)
	return err
}

func keyIdentifier(chain [][]byte) (string, error) {
	if len(chain) == 0 {
		return "", errors.New("certificate is absent")
	}
	leaf, err := x509.ParseCertificate(chain[0])
	if err != nil {
		return "", err
	}
	return cert.SkiFromCertificate(leaf)
}

// SKI is the subject key identifier of the peer certificate.
func (p *Peer) SKI() string { return p.ski }

func (p *Peer) accept(w http.ResponseWriter, r *http.Request) {
	upgrader := websocket.Upgrader{Subprotocols: []string{shipapi.ShipWebsocketSubProtocol}}
	socket, err := upgrader.Upgrade(w, r, nil)
	if err != nil {
		return
	}
	ski, err := cert.SkiFromCertificate(r.TLS.PeerCertificates[0])
	if err != nil || socket.Subprotocol() != shipapi.ShipWebsocketSubProtocol {
		_ = socket.Close()
		return
	}
	connection := ship.NewConnectionHandler(p, ws.NewWebsocketConnection(socket, ski), ship.ShipRoleServer, p.shipID, ski, "")
	p.record(func() { p.hostSKI, p.connection, p.states = ski, connection, nil })
	connection.Run()
}

// Announce sends one DNS-SD announcement of the peer on the loopback
// interface. Its hop limit is zero, so the datagram cannot leave this machine.
func (p *Peer) Announce() error {
	loopback, err := loopbackInterface()
	if err != nil {
		return err
	}
	socket, err := net.ListenUDP("udp4", &net.UDPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		return err
	}
	defer socket.Close()
	multicast := ipv4.NewPacketConn(socket)
	for _, err := range []error{multicast.SetMulticastInterface(loopback), multicast.SetMulticastTTL(0), multicast.SetMulticastLoopback(true)} {
		if err != nil {
			return err
		}
	}
	const service = "_ship._tcp.local."
	name, target := p.name+"."+service, p.name+".local."
	header := func(name string, kind uint16) dns.RR_Header {
		return dns.RR_Header{Name: name, Rrtype: kind, Class: dns.ClassINET, Ttl: 120}
	}
	message := dns.Msg{MsgHdr: dns.MsgHdr{Response: true, Authoritative: true}, Answer: []dns.RR{
		&dns.PTR{Hdr: header(service, dns.TypePTR), Ptr: name},
		&dns.SRV{Hdr: header(name, dns.TypeSRV), Port: uint16(p.port), Target: target},
		&dns.TXT{Hdr: header(name, dns.TypeTXT), Txt: []string{"txtvers=1", "id=" + p.shipID, "path=/ship/",
			"ski=" + p.ski, "register=true", "brand=Synthetic", "type=" + string(p.kind), "model=" + p.name}},
		&dns.A{Hdr: header(target, dns.TypeA), A: net.IPv4(127, 0, 0, 1)},
	}}
	raw, err := message.Pack()
	if err != nil {
		return err
	}
	_, err = multicast.WriteTo(raw, nil, &net.UDPAddr{IP: net.IPv4(224, 0, 0, 251), Port: 5353})
	return err
}

func loopbackInterface() (*net.Interface, error) {
	interfaces, err := net.Interfaces()
	if err != nil {
		return nil, err
	}
	for _, candidate := range interfaces {
		if candidate.Flags&net.FlagLoopback != 0 {
			return &candidate, nil
		}
	}
	return nil, errors.New("no loopback interface")
}

// Close ends the connection and the listener.
func (p *Peer) Close() {
	p.mu.Lock()
	connection, ski := p.connection, p.hostSKI
	p.mu.Unlock()
	if connection != nil {
		connection.CloseConnection(false, 0, "simulated peer closed")
		p.device.RemoveRemoteDeviceConnection(ski)
	}
	_ = p.server.Close()
	p.served.Wait()
}

// Disconnect ends the connection. The host connects again when the peer is
// announced.
func (p *Peer) Disconnect() {
	p.mu.Lock()
	connection, ski := p.connection, p.hostSKI
	p.connection, p.states = nil, nil
	p.mu.Unlock()
	if connection != nil {
		connection.CloseConnection(true, 0, "simulated peer restarts")
		p.device.RemoveRemoteDeviceConnection(ski)
	}
}

// Connected waits until the handshake of the current connection completed.
func (p *Peer) Connected(ctx context.Context) error {
	for {
		p.mu.Lock()
		complete, changed := slices.Contains(p.states, shipmodel.SmeStateComplete), p.changed
		p.mu.Unlock()
		if complete {
			return nil
		}
		select {
		case <-changed:
		case <-ctx.Done():
			p.mu.Lock()
			defer p.mu.Unlock()
			return fmt.Errorf("handshake states %v: %w", p.states, ctx.Err())
		}
	}
}

func (p *Peer) hostKey() string {
	p.mu.Lock()
	defer p.mu.Unlock()
	return p.hostSKI
}

// Entities lists the entities the host announced to this peer.
func (p *Peer) Entities() []spineapi.EntityRemoteInterface {
	device := p.device.RemoteDeviceForSki(p.hostKey())
	if device == nil {
		return nil
	}
	return device.Entities()
}

// The methods below are the SHIP callbacks of the connection.

func (*Peer) IsRemoteServiceForSKIPaired(string) bool { return true }
func (*Peer) IsAutoAcceptEnabled() bool               { return true }
func (*Peer) ReportServiceShipID(string, string)      {}
func (*Peer) AllowWaitingForTrust(string) bool        { return true }

// SetupRemoteDevice attaches the SPINE device after the handshake.
func (p *Peer) SetupRemoteDevice(ski string, writer shipapi.ShipConnectionDataWriterInterface) shipapi.ShipConnectionDataReaderInterface {
	reader := p.device.SetupRemoteDevice(ski, &heldWriter{ShipConnectionDataWriterInterface: writer, open: p.approved})
	return &countingReader{ShipConnectionDataReaderInterface: reader, peer: p}
}

// countingReader counts the SPINE messages of the host that write a value.
type countingReader struct {
	shipapi.ShipConnectionDataReaderInterface
	peer *Peer
}

func (r *countingReader) HandleShipPayloadMessage(message []byte) {
	if bytes.Contains(message, []byte(`"cmdClassifier":"write"`)) {
		r.peer.record(func() { r.peer.writes++ })
	}
	r.ShipConnectionDataReaderInterface.HandleShipPayloadMessage(message)
}

// Writes is the number of values the host has written to this peer.
func (p *Peer) Writes() int {
	p.mu.Lock()
	defer p.mu.Unlock()
	return p.writes
}

// heldWriter keeps SPINE messages back until the host operator approved the
// pairing. The host closes a connection that carries SPINE data before that.
type heldWriter struct {
	shipapi.ShipConnectionDataWriterInterface
	open <-chan struct{}
	mu   sync.Mutex
	held [][]byte
	run  sync.Once
}

func (w *heldWriter) WriteShipMessageWithPayload(message []byte) {
	w.mu.Lock()
	defer w.mu.Unlock()
	select {
	case <-w.open:
		w.flush()
		w.ShipConnectionDataWriterInterface.WriteShipMessageWithPayload(message)
	default:
		w.held = append(w.held, message)
		w.run.Do(func() {
			go func() {
				<-w.open
				w.mu.Lock()
				defer w.mu.Unlock()
				w.flush()
			}()
		})
	}
}

func (w *heldWriter) flush() {
	for _, message := range w.held {
		w.ShipConnectionDataWriterInterface.WriteShipMessageWithPayload(message)
	}
	w.held = nil
}

// Approve tells the peer that the host operator approved the pairing.
func (p *Peer) Approve() { p.approveOnce.Do(func() { close(p.approved) }) }

// HandleConnectionClosed needs no action, the handshake states stay readable.
func (p *Peer) HandleConnectionClosed(shipapi.ShipConnectionInterface, bool) {}

// HandleShipHandshakeStateUpdate records one handshake state.
func (p *Peer) HandleShipHandshakeStateUpdate(_ string, state shipmodel.ShipState) {
	p.record(func() { p.states = append(p.states, state.State) })
}

func (p *Peer) record(change func()) {
	p.mu.Lock()
	defer p.mu.Unlock()
	change()
	close(p.changed)
	p.changed = make(chan struct{})
}
