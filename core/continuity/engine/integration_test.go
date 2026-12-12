package engine

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/hex"
	"encoding/json"
	"io"
	"math/big"
	"net"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func engineAt(t *testing.T, c Config, d Dial) *Node {
	t.Helper()
	c.State = t.TempDir()
	data, _ := json.Marshal(c)
	path := filepath.Join(c.State, "config")
	if e := os.WriteFile(path, data, 0600); e != nil {
		t.Fatal(e)
	}
	n, e := Open(path, d)
	if e != nil {
		t.Fatal(e)
	}
	return n
}
func fixture(t *testing.T, mode string, target int) (*Node, *Node, chan net.Conn) {
	t.Helper()
	pub, key, _ := ed25519.GenerateKey(rand.Reader)
	root := &x509.Certificate{SerialNumber: big.NewInt(1), Subject: pkix.Name{CommonName: "Resume"}, NotBefore: time.Now().Add(-time.Hour), NotAfter: time.Now().Add(time.Hour), KeyUsage: x509.KeyUsageCertSign, IsCA: true, BasicConstraintsValid: true}
	der, e := x509.CreateCertificate(rand.Reader, root, root, pub, key)
	if e != nil {
		t.Fatal(e)
	}
	c := Config{Mode: mode, Role: "exit", Target: target, Listen: 18080, Root: hex.EncodeToString(der), Seed: hex.EncodeToString(key.Seed()), Token: hex.EncodeToString(make([]byte, 32)), Expires: time.Now().Unix() + 60}
	exit := engineAt(t, c, nil)
	c.Role = "entry"
	c.Key = c.Seed
	c.Seed = ""
	c.Paths = []Path{{Domain: "a"}, {Domain: "b"}}
	links := make(chan net.Conn, 8)
	dial := func(ctx context.Context, index int) (net.Conn, error) {
		a, b := net.Pipe()
		links <- a
		go exit.Serve(b)
		return a, nil
	}
	return engineAt(t, c, dial), exit, links
}
func TestContinuation(t *testing.T) {
	for _, mode := range []string{"tcp", "udp"} {
		t.Run(mode, func(t *testing.T) {
			listener, e := net.Listen("tcp4", "127.0.0.1:0")
			if e != nil {
				t.Fatal(e)
			}
			defer listener.Close()
			addr := listener.Addr().String()
			var target int
			if mode == "udp" {
				dst, e := net.ListenUDP("udp4", &net.UDPAddr{IP: net.IPv4(127, 0, 0, 1)})
				if e != nil {
					t.Fatal(e)
				}
				defer dst.Close()
				target = dst.LocalAddr().(*net.UDPAddr).Port
				go func() {
					b := make([]byte, 4096)
					for {
						l, a, e := dst.ReadFromUDP(b)
						if e != nil {
							return
						}
						dst.WriteToUDP(b[:l], a)
					}
				}()
			} else {
				dst, e := net.Listen("tcp4", "127.0.0.1:0")
				if e != nil {
					t.Fatal(e)
				}
				defer dst.Close()
				target = dst.Addr().(*net.TCPAddr).Port
				go func() {
					c, e := dst.Accept()
					if e != nil {
						return
					}
					defer c.Close()
					io.Copy(c, c)
				}()
			}
			entry, exit, links := fixture(t, mode, target)
			ctx, cancel := context.WithTimeout(context.Background(), 12*time.Second)
			defer cancel()
			var app net.Conn
			if mode == "udp" {
				entry.c.Listen = listener.Addr().(*net.TCPAddr).Port
				go entry.udp(ctx)
				for !entry.accepting.Load() {
					if ctx.Err() != nil {
						t.Fatal(ctx.Err())
					}
					time.Sleep(time.Millisecond)
				}
				app, e = net.Dial("udp4", addr)
			} else {
				app, e = net.Dial("tcp4", addr)
				if e == nil {
					conn, _ := listener.Accept()
					entry.admit()
					go entry.entry(ctx, conn)
				}
			}
			if e != nil {
				t.Fatal(e)
			}
			defer app.Close()
			app.SetDeadline(time.Now().Add(10 * time.Second))
			check := func(size int) {
				t.Helper()
				expected := make([]byte, size)
				rand.Read(expected)
				go app.Write(expected)
				got := make([]byte, size)
				if _, err := io.ReadFull(app, got); err != nil || !bytes.Equal(got, expected) {
					t.Fatalf("payload size %d: %v", size, err)
				}
			}
			check(128)
			carrier := <-links
			if mode == "tcp" {
				time.AfterFunc(time.Millisecond, func() { carrier.Close() })
				check(4 << 20)
			} else {
				carrier.Close()
				select {
				case <-links:
				case <-ctx.Done():
					t.Fatal("failed to restore UDP")
				}
				check(1024)
			}
			if entry.restored.Load() == 0 || exit.restored.Load() == 0 {
				t.Fatal("session was not restored")
			}
			if exit.authorize(hello{Key: entry.c.Token, Token: entry.c.Token}) {
				t.Fatal("reused invitation")
			}
			if mode == "tcp" {
				app.(*net.TCPConn).CloseWrite()
				if b, err := io.ReadAll(app); err != nil || len(b) != 0 {
					t.Fatal("half close", err, len(b))
				}
			}
		})
	}
}
