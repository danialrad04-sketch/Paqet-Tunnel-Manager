package engine

import (
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"crypto/tls"
	"crypto/x509"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"math/big"
	"net"
	"os"
	"path/filepath"
	"sync"
	"time"
)

// Each pair has its own Ed25519 CA. New short-lived leaves overlap by 24h.
// Standard TLS verification validates both the chain and the service name.
func (n *Node) serverTLS() error {
	signer := ed25519.NewKeyFromSeed(raw(n.c.Seed))
	root, err := x509.ParseCertificate(raw(n.c.Root))
	if err != nil {
		return err
	}
	pub, ok := root.PublicKey.(ed25519.PublicKey)
	if !ok || !signer.Public().(ed25519.PublicKey).Equal(pub) || !root.IsCA {
		return errors.New("wrong CA")
	}
	var mu sync.Mutex
	var current *tls.Certificate
	renew := func(*tls.ClientHelloInfo) (*tls.Certificate, error) {
		mu.Lock()
		defer mu.Unlock()
		now := time.Now()
		if current != nil && current.Leaf.NotAfter.After(now.Add(24*time.Hour)) {
			return current, nil
		}
		pub, key, e := ed25519.GenerateKey(rand.Reader)
		if e != nil {
			return nil, e
		}
		leaf := &x509.Certificate{SerialNumber: big.NewInt(now.UnixNano()), NotBefore: now.Add(-time.Hour), NotAfter: now.Add(7 * 24 * time.Hour), DNSNames: []string{"resume.paqet.local"}, KeyUsage: x509.KeyUsageDigitalSignature, ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth}}
		der, e := x509.CreateCertificate(rand.Reader, leaf, root, pub, signer)
		if e != nil {
			return nil, e
		}
		current = &tls.Certificate{Certificate: [][]byte{der}, PrivateKey: key, Leaf: leaf}
		return current, nil
	}
	if _, err = renew(nil); err != nil {
		return err
	}
	n.tls = &tls.Config{MinVersion: tls.VersionTLS13, NextProtos: []string{"paqet-resume/2"}, GetCertificate: renew}
	return nil
}
func (n *Node) clientTLS() error {
	root, e := x509.ParseCertificate(raw(n.c.Root))
	if e != nil {
		return e
	}
	pool := x509.NewCertPool()
	pool.AddCert(root)
	n.tls = &tls.Config{MinVersion: tls.VersionTLS13, RootCAs: pool, ServerName: "resume.paqet.local", NextProtos: []string{"paqet-resume/2"}}
	return nil
}

type hello struct {
	Min, Max, Version, Features  int
	Mode, Token, Key, Status, ID string
	Epoch, Ack                   uint64
}

func send(c net.Conn, h hello) error {
	data, e := json.Marshal(h)
	if e != nil {
		return e
	}
	_, e = c.Write(append(binary.BigEndian.AppendUint16(nil, uint16(len(data))), data...))
	return e
}
func recv(c net.Conn) (hello, error) {
	var h hello
	var size uint16
	if e := binary.Read(c, binary.BigEndian, &size); e != nil {
		return h, e
	}
	if size > 2048 {
		return h, errors.New("oversized control message")
	}
	b := make([]byte, size)
	if _, e := io.ReadFull(c, b); e != nil {
		return h, e
	}
	e := json.Unmarshal(b, &h)
	return h, e
}
func (n *Node) authorize(h hello) bool {
	if len(h.Key) != 64 || len(raw(h.Key)) != 32 {
		return false
	}
	digest := sha256.Sum256(raw(h.Key))
	fingerprint := hex.EncodeToString(digest[:])
	n.auth.Lock()
	defer n.auth.Unlock()
	if n.bound != "" {
		return subtle.ConstantTimeCompare([]byte(n.bound), []byte(fingerprint)) == 1
	}
	if n.c.Expires < time.Now().Unix() || subtle.ConstantTimeCompare([]byte(h.Token), []byte(n.c.Token)) != 1 {
		return false
	}
	dst := filepath.Join(n.c.State, "bound")
	if os.WriteFile(dst+".new", []byte(fingerprint), 0600) != nil || os.Rename(dst+".new", dst) != nil {
		return false
	}
	n.bound = fingerprint
	return true
}
func (n *Node) authenticate(c net.Conn) error {
	h, err := recv(c)
	if err != nil {
		return err
	}
	status := "ok"
	switch {
	case h.Min > 2 || h.Max < 2 || h.Features&1 == 0 || h.Mode != n.c.Mode || h.Mode == "udp" && h.Features&2 == 0:
		status = "version"
	case !n.authorize(h):
		status = "pair"
	}
	if e := send(c, hello{Version: 2, Features: h.Features & 3, Status: status}); e != nil {
		return e
	}
	if status != "ok" {
		return errors.New(status)
	}
	return nil
}
