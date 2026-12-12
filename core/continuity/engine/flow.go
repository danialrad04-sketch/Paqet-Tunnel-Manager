package engine

import (
	"context"
	"encoding/binary"
	"errors"
	"io"
	"net"
	"sync"
	"time"
)

const quantum = 16384
const header = 29

var fatal = errors.New("endpoint closed or invalid state")

type packet struct {
	body          []byte
	created, sent time.Time
	fin           bool
}
type flow struct {
	n      *Node
	app    net.Conn
	udp    bool
	id     string
	done   chan struct{}
	once   sync.Once
	attach sync.Mutex
	epoch  uint64
	link   net.Conn

	deficit                    int
	mu                         sync.Mutex
	wake, room                 chan struct{}
	pending                    []*packet
	base, next, received, high uint64
	eofIn, eofOut              bool
	bytes, window              int
	throughput                 float64
	latency                    time.Duration
	lastAck                    time.Time
}

func (n *Node) newFlow(c net.Conn, id string) *flow {
	f := &flow{app: c, n: n, id: id, udp: n.c.Mode == "udp", wake: make(chan struct{}, 1), room: make(chan struct{}, 1), done: make(chan struct{}), window: 512 << 10}
	go f.collect()
	return f
}
func signal(c chan struct{}) {
	select {
	case c <- struct{}{}:
	default:
	}
}
func (f *flow) close() {
	f.once.Do(func() {
		close(f.done)
		f.app.Close()
		f.mu.Lock()
		f.n.used.Add(-int64(f.bytes))
		f.bytes = 0
		f.pending = nil
		f.mu.Unlock()
		f.n.active.Add(-1)
	})
}
func (f *flow) collect() {
	size := quantum
	if f.udp {
		size = 65535
	}
	b := make([]byte, size)
	for {
		if f.udp {
			f.app.SetReadDeadline(time.Now().Add(90 * time.Second))
		}
		length, e := f.app.Read(b)
		if e != nil && e != io.EOF {
			f.close()
			return
		}
		if length == 0 && e == nil {
			continue
		}
		created := time.Now()
		// Coalesce only tiny writes, with a hard sub-millisecond wait.
		if !f.udp && e == nil && length < 512 {
			f.app.SetReadDeadline(created.Add(350 * time.Microsecond))
			extra, err := f.app.Read(b[length:])
			length += extra
			f.app.SetReadDeadline(time.Time{})
			if err == io.EOF {
				e = err
			} else if err != nil && !errors.Is(err, context.DeadlineExceeded) {
				if ne, ok := err.(net.Error); !ok || !ne.Timeout() {
					f.close()
					return
				}
			}
		}
		for {
			f.mu.Lock()
			select {
			case <-f.done:
				f.mu.Unlock()
				return
			default:
			}
			p := f.n.policy.Load()
			// Reserve one quantum per potential peer before lending unused space.
			limit := int64(p.Memory) << 20
			reserve := max(int64(0), int64(p.Sessions)-f.n.active.Load()) * quantum
			if f.bytes > 0 {
				limit -= min(reserve, limit/2)
			}
			used := f.n.used.Load()
			if f.bytes < f.window && len(f.pending) < 512 && used+int64(length) <= limit && f.n.used.CompareAndSwap(used, used+int64(length)) {
				f.pending = append(f.pending, &packet{body: append([]byte(nil), b[:length]...), created: created, fin: length == 0})
				f.bytes += length
				f.next++
				if length == 0 {
					f.eofOut = true
				}
				f.mu.Unlock()
				signal(f.wake)
				break
			}
			f.mu.Unlock()
			if f.udp {
				f.n.expired.Add(1)
				break
			}
			select {
			case <-f.done:
				return
			case <-f.room:
			case <-time.After(20 * time.Millisecond):
			}
		}
		if length == 0 {
			return
		}
	}
}
func (f *flow) ack(number uint64, r *route) error {
	f.mu.Lock()
	defer f.mu.Unlock()
	select {
	case <-f.done:
		return fatal
	default:
	}
	if number < f.base || number > f.high {
		return fatal
	}
	if number == f.base {
		return nil
	}
	now := time.Now()
	count := 0
	var delay time.Duration
	for f.base < number {
		p := f.pending[0]
		count += len(p.body)
		delay = now.Sub(p.sent)
		f.pending[0] = nil
		f.pending = f.pending[1:]
		f.base++
	}
	f.bytes -= count
	f.n.used.Add(-int64(count))
	f.n.delivered.Add(int64(count))
	if r != nil && delay > 0 {
		r.mu.Lock()
		r.acknowledged += int64(count)
		r.mu.Unlock()
		r.sample(delay, 0)
	}
	if f.latency == 0 {
		f.latency = delay
	}
	f.latency = (7*f.latency + delay) / 8
	if elapsed := now.Sub(f.lastAck); elapsed > 0 && !f.lastAck.IsZero() && count > 0 {
		// A minimum sampling interval avoids treating an ACK burst as link capacity.
		period := max(elapsed, 250*time.Microsecond)
		f.throughput = .9*f.throughput + .1*float64(count)/period.Seconds()
		if r != nil {
			r.sample(period, count)
		}
		bdp := int(2 * f.throughput * f.latency.Seconds())
		f.window = max(256<<10, min(8<<20, bdp))
		if len(f.pending) > 0 && time.Since(f.pending[0].created) > max(200*time.Millisecond, 3*f.latency) {
			f.window = max(128<<10, f.window/2)
		}
	}
	f.lastAck = now
	signal(f.room)
	signal(f.wake)
	return nil
}
func (f *flow) offset() uint64 { f.mu.Lock(); defer f.mu.Unlock(); return f.received }
func writeFrame(c net.Conn, buf []byte, kind byte, cursor, ack, epoch uint64, payload []byte, timeout time.Duration) error {
	buf[0] = kind
	binary.BigEndian.PutUint64(buf[1:], cursor)
	binary.BigEndian.PutUint64(buf[9:], ack)
	binary.BigEndian.PutUint32(buf[17:], uint32(len(payload)))
	binary.BigEndian.PutUint64(buf[21:], epoch)
	copy(buf[header:], payload)
	c.SetWriteDeadline(time.Now().Add(timeout))
	_, err := c.Write(buf[:header+len(payload)])
	return err
}
func (f *flow) transmit(c net.Conn, epoch uint64, timeout time.Duration, stop <-chan struct{}, r *route) error {
	f.mu.Lock()
	cursor, until := f.base, f.high
	f.mu.Unlock()
	lastAck := ^uint64(0)
	tick := time.NewTicker(time.Second)
	defer tick.Stop()
	buf := make([]byte, header+65535)
	for {
		f.mu.Lock()
		select {
		case <-f.done:
			f.mu.Unlock()
			return fatal
		default:
		}
		ack := f.received
		var pkt *packet
		if cursor < f.next {
			pkt = f.pending[cursor-f.base]
		}
		finish := f.eofIn && f.eofOut && f.base == f.next
		f.mu.Unlock()
		if pkt == nil && ack == lastAck && !finish {
			select {
			case <-f.done:
				return fatal
			case <-stop:
				return net.ErrClosed
			case <-f.wake:
				continue
			case <-tick.C:
			}
		}
		kind := byte('A')
		var payload []byte
		if pkt != nil {
			kind = 'D'
			payload = pkt.body
			if pkt.fin {
				kind = 'F'
			} else {
				ready := make(chan struct{})
				select {
				case f.n.limiter.q <- slot{f, len(payload), ready, stop}:
				case <-stop:
					return net.ErrClosed
				}
				// Reserve the control lane even when payload credit is exhausted.
			waiting:
				for {
					select {
					case <-stop:
						return net.ErrClosed
					case <-ready:
						break waiting
					case <-f.wake:
						if lastAck == f.offset() {
							continue
						}
					case <-tick.C:
					}
					lastAck = f.offset()
					if err := writeFrame(c, buf, 'A', cursor, lastAck, epoch, nil, timeout); err != nil {
						return err
					}
				}
				if cursor < until {
					if r != nil {
						r.mu.Lock()
						r.replayed += int64(len(payload))
						r.mu.Unlock()
					}
					time.Sleep(time.Duration(len(payload)) * time.Second / (16 << 20))
				}
				if f.udp && time.Since(pkt.created) > time.Duration(f.n.policy.Load().TTL)*time.Millisecond {
					kind = 'S'
					payload = nil
					f.n.expired.Add(1)
				}
			}
			f.mu.Lock()
			pkt.sent = time.Now()
			f.high = max(f.high, cursor+1)
			ack = f.received
			f.mu.Unlock()
		}
		if err := writeFrame(c, buf, kind, cursor, ack, epoch, payload, timeout); err != nil {
			return err
		}
		if pkt != nil {
			cursor++
		}
		lastAck = ack
		if finish {
			return fatal
		}
	}
}
func (f *flow) receive(c net.Conn, r *route, epoch uint64, timeout time.Duration) error {
	var h [header]byte
	buf := make([]byte, 65535)
	for {
		c.SetReadDeadline(time.Now().Add(timeout))
		if _, e := io.ReadFull(c, h[:]); e != nil {
			return e
		}
		number := binary.BigEndian.Uint64(h[1:])
		ack := binary.BigEndian.Uint64(h[9:])
		length := binary.BigEndian.Uint32(h[17:])
		if length > 65535 || binary.BigEndian.Uint64(h[21:]) != epoch || f.ack(ack, r) != nil {
			return fatal
		}
		if h[0] == 'A' && length == 0 {
			continue
		}
		if f.eofIn || number != f.offset() {
			return fatal
		}
		switch h[0] {
		case 'D':
			if length == 0 || (!f.udp && length > quantum) {
				return fatal
			}
			if _, e := io.ReadFull(c, buf[:length]); e != nil {
				return e
			}
			f.app.SetWriteDeadline(time.Now().Add(15 * time.Second))
			if written, e := f.app.Write(buf[:length]); e != nil || written != int(length) {
				return fatal
			}
		case 'F':
			tcp, ok := f.app.(*net.TCPConn)
			if length != 0 || !ok || tcp.CloseWrite() != nil {
				return fatal
			}
		case 'S':
			if !f.udp || length != 0 {
				return fatal
			}
		default:
			return fatal
		}
		f.mu.Lock()
		f.received++
		f.eofIn = h[0] == 'F'
		f.mu.Unlock()
		signal(f.wake)
	}
}

// Both loops must retire before the next epoch can access the application.
func (f *flow) carry(c net.Conn, r *route, epoch uint64) error {
	timeout := 24 * time.Second
	if r != nil {
		timeout = r.timeout()
		r.busy(1)
		defer r.busy(-1)
	}
	stop := make(chan struct{})
	result := make(chan error, 2)
	go func() { result <- f.transmit(c, epoch, timeout, stop, r) }()
	go func() { result <- f.receive(c, r, epoch, timeout) }()
	var first error
	select {
	case first = <-result:
	case <-f.done:
		c.Close()
		<-result
		first = fatal
	}
	close(stop)
	c.Close()
	second := <-result
	if first == fatal || second == fatal {
		return fatal
	}
	return first
}
