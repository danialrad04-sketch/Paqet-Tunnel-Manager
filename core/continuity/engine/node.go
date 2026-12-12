// Package engine keeps fixed-destination application sockets independent of
// the carrier. Each process owns one customer and one resource budget.
package engine

import (
	"context"
	"crypto/ed25519"
	"crypto/tls"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"os"
	"path/filepath"
	"sync"
	"sync/atomic"
	"time"
)

type Config struct {
	Role, Mode, State, Policy, Seed, Root, Token, Key string
	Expires                                           int64
	Listen, Target                                    int
	Paths                                             []Path
}
type Path struct {
	Port   int
	Domain string
}
type Policy struct {
	Sessions, Memory, Grace, Rate, TTL int
	Warm, Drain                        bool
}
type Dial func(context.Context, int) (net.Conn, error)
type Node struct {
	handshakes                                         atomic.Int64
	c                                                  Config
	dial                                               Dial
	tls                                                *tls.Config
	policy                                             atomic.Pointer[Policy]
	mu                                                 sync.Mutex
	sessions                                           map[string]*flow
	routes                                             []*route
	active, used, serial, restored, expired, delivered atomic.Int64
	failure                                            atomic.Value
	auth                                               sync.Mutex
	bound                                              string
	limiter                                            scheduler
	recovering                                         atomic.Int64
	accepting, paired                                  atomic.Bool
}

func local(port int) string { return fmt.Sprintf("127.0.0.1:%d", port) }
func read(path string, v any) error {
	data, err := os.ReadFile(path)
	if err != nil {
		return err
	}
	return json.Unmarshal(data, v)
}
func raw(s string) []byte { b, _ := hex.DecodeString(s); return b }
func Open(path string, dial Dial) (*Node, error) {
	n := &Node{sessions: map[string]*flow{}, dial: dial}
	if err := read(path, &n.c); err != nil {
		return nil, err
	}
	c := n.c
	if (c.Role != "exit" && c.Role != "entry") || (c.Mode != "tcp" && c.Mode != "udp") || len(raw(c.Token)) != 32 || c.Listen < 1024 || c.Listen > 65535 || !filepath.IsAbs(c.State) {
		return nil, errors.New("invalid Resume config")
	}
	if err := os.MkdirAll(c.State, 0700); err != nil {
		return nil, err
	}
	if err := n.reload(); err != nil {
		return nil, err
	}
	if c.Role == "exit" {
		if len(raw(c.Seed)) != ed25519.SeedSize || c.Target < 1 || c.Target > 65535 || c.Target == c.Listen {
			return nil, errors.New("invalid target or identity")
		}
		if err := n.serverTLS(); err != nil {
			return nil, err
		}
		b, err := os.ReadFile(filepath.Join(c.State, "bound"))
		if err != nil && !os.IsNotExist(err) {
			return nil, err
		}
		n.bound = string(b)
	} else {
		if len(raw(c.Key)) != 32 || len(c.Paths) < 1 || len(c.Paths) > 4 {
			return nil, errors.New("invalid paths or key")
		}
		if err := n.clientTLS(); err != nil {
			return nil, err
		}
		for i, p := range c.Paths {
			if p.Port == c.Listen || p.Port > 65535 || p.Port < 0 || (p.Port == 0 && dial == nil) {
				return nil, errors.New("invalid path")
			}
			n.routes = append(n.routes, &route{index: i, path: p, standby: make(chan net.Conn, 1)})
		}
	}
	n.failure.Store("")
	n.limiter.start()
	return n, nil
}
func (n *Node) reload() error {
	p := Policy{Sessions: 64, Memory: 128, Grace: 60, TTL: 200, Warm: true}
	if n.c.Policy != "" {
		if err := read(n.c.Policy, &p); err != nil {
			return err
		}
	}
	if p.Sessions < 1 || p.Sessions > 512 || p.Memory < 8 || p.Memory > 1024 || p.Grace < 10 || p.Grace > 300 || p.Rate < 0 || p.Rate > 10000 || p.TTL < 20 || p.TTL > 2000 {
		return errors.New("invalid limits")
	}
	n.policy.Store(&p)
	return nil
}
func (n *Node) admit() bool {
	p := n.policy.Load()
	if p.Drain || n.recovering.Load() > 0 && n.active.Load() >= int64(p.Sessions*3/4) {
		return false
	}
	if n.active.Add(1) > int64(p.Sessions) {
		n.active.Add(-1)
		return false
	}
	return true
}
func (n *Node) saveStatus() {
	paths := []any{}
	for _, r := range n.routes {
		paths = append(paths, r.snapshot())
	}
	n.auth.Lock()
	paired := n.bound != "" || n.paired.Load()
	n.auth.Unlock()
	data, _ := json.Marshal(map[string]any{"live": n.active.Load(), "memory": n.used.Load(), "recovered": n.restored.Load(), "expired": n.expired.Load(), "bytes": n.delivered.Load(), "error": n.failure.Load(), "paths": paths, "paired": paired, "time": time.Now().Unix(), "ready": n.accepting.Load(), "pid": os.Getpid()})
	dst := filepath.Join(n.c.State, "status.json")
	tmp := fmt.Sprintf("%s.%d", dst, os.Getpid())
	if os.WriteFile(tmp, data, 0600) == nil {
		os.Rename(tmp, dst)
	}
}
func (n *Node) monitor(ctx context.Context) {
	tick := time.NewTicker(time.Second)
	defer tick.Stop()
	for {
		select {
		case <-ctx.Done():
			return
		case <-tick.C:
			if !n.accepting.Load() {
				continue
			}
			if n.reload() != nil {
				n.failure.Store("policy")
			}
			n.saveStatus()
		}
	}
}
func (n *Node) ready() {
	n.accepting.Store(true)
	n.saveStatus()
	if os.Getenv("RESUME_INHERIT") == "1" {
		os.Unsetenv("RESUME_INHERIT")
		fd := os.NewFile(4, "ready")
		fd.Write([]byte{1})
		fd.Close()
	} else if n.dial == nil {
		notify("READY=1")
	}
}
func (n *Node) Run(ctx context.Context) error {
	go n.monitor(ctx)
	if n.c.Role == "entry" {
		for _, r := range n.routes {
			go n.warm(ctx, r)
		}
		if n.c.Mode == "udp" {
			return n.udp(ctx)
		}
	}
	ln, err := n.listen()
	if err != nil {
		return err
	}
	defer ln.Close()
	stop := context.AfterFunc(ctx, func() { ln.Close() })
	defer stop()
	if n.c.Role == "entry" && n.dial == nil {
		go n.upgrades(ln.(*net.TCPListener))
	}
	n.ready()
	for {
		conn, err := ln.Accept()
		if err != nil && !n.accepting.Load() {
			for n.active.Load() > 0 {
				time.Sleep(time.Second)
			}
			return nil
		}
		if err != nil {
			return err
		}
		if n.c.Role == "exit" {
			go n.Serve(conn)
			continue
		}
		if !n.admit() {
			conn.Close()
			continue
		}
		go n.entry(ctx, conn)
	}
}
