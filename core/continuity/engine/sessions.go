package engine

import (
	"context"
	"crypto/rand"
	"crypto/tls"
	"encoding/hex"
	jitter "math/rand"
	"net"
	"time"
)

func (n *Node) entry(ctx context.Context, app net.Conn) {
	var id [16]byte
	rand.Read(id[:])
	f := n.newFlow(app, hex.EncodeToString(id[:]))
	defer f.close()
	var previous *route
	var epoch uint64
	var lost time.Duration
	var recovery time.Time
	defer func() {
		if !recovery.IsZero() {
			n.recovering.Add(-1)
		}
	}()
	start := time.Now()
	for attempt := 0; ; attempt++ {
		grace := time.Duration(n.policy.Load().Grace) * time.Second
		if time.Since(start) > grace || lost+time.Since(start) > 3*grace {
			n.failure.Store("budget")
			return
		}
		select {
		case <-f.done:
			return
		case <-ctx.Done():
			return
		default:
		}
		r := n.choose(previous)
		var c net.Conn
		var err error
		select {
		case c = <-r.standby:
			// Verify an idle carrier before committing the new session identifier.
			c.SetDeadline(time.Now().Add(2 * time.Second))
			if err = send(c, hello{Status: "ready"}); err == nil {
				var status hello
				status, err = recv(c)
				if err == nil && status.Status != "ready" {
					err = net.ErrClosed
				}
			}
			if err != nil {
				c.Close()
			}
		default:
			c, err = n.connect(ctx, r)
		}
		if err == nil {
			c.SetDeadline(time.Now().Add(7 * time.Second))
			n.paired.Store(true)
			epoch++
			err = send(c, hello{ID: f.id, Epoch: epoch, Ack: f.offset()})
			if err == nil {
				var h hello
				h, err = recv(c)
				if err == nil {
					if h.Status != "ok" {
						n.failure.Store(h.Status)
						c.Close()
						return
					}
					if f.ack(h.Ack, nil) != nil {
						c.Close()
						return
					}
					if !recovery.IsZero() {
						lost += time.Since(recovery)
						recovery = time.Time{}
						n.recovering.Add(-1)
						n.restored.Add(1)
					}
					n.failure.Store("")
					if f.carry(c, r, epoch) == fatal {
						return
					}
					recovery = time.Now()
					start = recovery
					n.recovering.Add(1)
					previous = r
					attempt = -1
				}
			}
			c.Close()
		}
		r.bad()
		previous = r
		if err != nil && n.failure.Load() != "pair" {
			n.failure.Store("transport")
		}
		if attempt < 0 {
			continue
		}
		select {
		case <-ctx.Done():
			return
		case <-f.done:
			return
		case <-time.After(time.Duration(60+jitter.Intn(100<<min(attempt, 5))) * time.Millisecond):
		}
	}
}
func (n *Node) forget(f *flow) {
	n.mu.Lock()
	if n.sessions[f.id] == f {
		delete(n.sessions, f.id)
	}
	n.mu.Unlock()
	f.close()
}
func (n *Node) acquire(h hello) (*flow, string) {
	if len(h.ID) != 32 || len(raw(h.ID)) != 16 || h.Epoch == 0 {
		return nil, "invalid"
	}
	n.mu.Lock()
	f, exists := n.sessions[h.ID]
	if h.Epoch > 1 {
		n.mu.Unlock()
		if f == nil {
			return nil, "lost"
		}
		return f, "ok"
	}
	if exists || h.Ack != 0 || !n.admit() {
		n.mu.Unlock()
		return nil, "capacity"
	}
	n.sessions[h.ID] = nil
	n.mu.Unlock()
	endpoint, e := net.DialTimeout(n.c.Mode+"4", local(n.c.Target), 4*time.Second)
	n.mu.Lock()
	defer n.mu.Unlock()
	if e != nil {
		delete(n.sessions, h.ID)
		n.active.Add(-1)
		return nil, "target"
	}
	f = n.newFlow(endpoint, h.ID)
	n.sessions[h.ID] = f
	return f, "ok"
}

// Serve accepts either a native Paqet stream or a loopback carrier.
func (n *Node) Serve(rawConn net.Conn) {
	defer rawConn.Close()
	if n.c.Role != "exit" {
		return
	}
	// Bound unauthenticated and standby handshakes independently from flows.
	if n.handshakes.Add(1) > int64(n.policy.Load().Sessions)+16 {
		n.handshakes.Add(-1)
		return
	}
	waiting := true
	defer func() {
		if waiting {
			n.handshakes.Add(-1)
		}
	}()
	c := tls.Server(rawConn, n.tls)
	c.SetDeadline(time.Now().Add(6 * time.Second))
	if n.authenticate(c) != nil {
		return
	}
	c.SetDeadline(time.Now().Add(28 * time.Second))
	h, e := recv(c)
	if e != nil {
		return
	}
	c.SetDeadline(time.Now().Add(6 * time.Second))
	if h.Status == "ready" {
		if send(c, hello{Status: "ready"}) != nil {
			return
		}
		h, e = recv(c)
		if e != nil {
			return
		}
	}
	waiting = false
	n.handshakes.Add(-1)
	f, status := n.acquire(h)
	if f == nil {
		send(c, hello{Status: status})
		return
	}
	// Fence a stale link before reading its committed offset.
	f.mu.Lock()
	if h.Epoch <= f.epoch {
		f.mu.Unlock()
		return
	}
	f.epoch = h.Epoch
	old := f.link
	f.mu.Unlock()
	if old != nil {
		old.Close()
	}
	f.attach.Lock()
	defer f.attach.Unlock()
	f.mu.Lock()
	if h.Epoch != f.epoch {
		f.mu.Unlock()
		return
	}
	f.link = c
	f.mu.Unlock()
	if f.ack(h.Ack, nil) != nil {
		n.forget(f)
		return
	}
	if h.Epoch > 1 {
		n.restored.Add(1)
	}
	err := send(c, hello{Status: "ok", Ack: f.offset()})
	if err == nil {
		err = f.carry(c, nil, h.Epoch)
	}
	if err == fatal {
		n.forget(f)
		return
	}
	f.mu.Lock()
	f.link = nil
	f.mu.Unlock()
	time.AfterFunc(time.Duration(n.policy.Load().Grace)*time.Second, func() {
		f.mu.Lock()
		stale := f.epoch != h.Epoch
		f.mu.Unlock()
		if stale {
			return
		}
		f.attach.Lock()
		defer f.attach.Unlock()
		f.mu.Lock()
		expired := f.epoch == h.Epoch
		f.mu.Unlock()
		if expired {
			n.forget(f)
		}
	})
}
