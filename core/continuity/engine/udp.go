package engine

import (
	"context"
	"net"
	"os"
	"sync"
	"time"
)

// A virtual UDP socket per local source. Do not close the shared listener
// when one peer goes away. Keep original packet boundaries and discard stale input.
type datagram struct {
	body []byte
	at   time.Time
}
type peer struct {
	*net.UDPConn
	addr     *net.UDPAddr
	queue    chan datagram
	deadline time.Time
	remove   func()
	once     sync.Once
	closed   chan struct{}
	n        *Node
}

func (p *peer) Close() error                      { p.once.Do(func() { close(p.closed); p.remove() }); return nil }
func (p *peer) SetReadDeadline(t time.Time) error { p.deadline = t; return nil }
func (p *peer) SetWriteDeadline(time.Time) error  { return nil }
func (p *peer) Write(b []byte) (int, error)       { return p.WriteToUDP(b, p.addr) }
func (p *peer) Read(b []byte) (int, error) {
	timer := time.NewTimer(time.Until(p.deadline))
	defer timer.Stop()
	for {
		select {
		case <-p.closed:
			return 0, net.ErrClosed
		case <-timer.C:
			return 0, os.ErrDeadlineExceeded
		case d := <-p.queue:
			if time.Since(d.at) > time.Duration(p.n.policy.Load().TTL)*time.Millisecond {
				p.n.expired.Add(1)
				continue
			}
			return copy(b, d.body), nil
		}
	}
}
func (n *Node) udp(ctx context.Context) error {
	c, e := net.ListenUDP("udp4", &net.UDPAddr{IP: net.IPv4(127, 0, 0, 1), Port: n.c.Listen})
	if e != nil {
		return e
	}
	defer c.Close()
	stop := context.AfterFunc(ctx, func() { c.Close() })
	defer stop()
	var mu sync.Mutex
	peers := map[string]*peer{}
	buf := make([]byte, 65535)
	n.ready()
	for {
		size, addr, err := c.ReadFromUDP(buf)
		if err != nil {
			return err
		}
		if size == 0 || size > 4096 {
			n.expired.Add(1)
			continue
		}
		key := addr.String()
		mu.Lock()
		p := peers[key]
		if p == nil && n.admit() {
			p = &peer{UDPConn: c, addr: addr, n: n, queue: make(chan datagram, 16), closed: make(chan struct{}), remove: func() { mu.Lock(); delete(peers, key); mu.Unlock() }}
			peers[key] = p
			go n.entry(ctx, p)
		}
		mu.Unlock()
		if p != nil {
			select {
			case p.queue <- datagram{append([]byte(nil), buf[:size]...), time.Now()}:
			default:
				n.expired.Add(1)
			}
		}
	}
}
