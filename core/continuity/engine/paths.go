package engine

import (
	"context"
	"crypto/tls"
	"errors"
	"math/rand"
	"net"
	"sort"
	"sync"
	"time"
)

type route struct {
	index                  int
	path                   Path
	standby                chan net.Conn
	mu                     sync.Mutex
	failed                 time.Time
	failures               int
	rtt, jitter            time.Duration
	speed                  float64
	acknowledged, replayed int64
	load                   int
}

func (r *route) bad() {
	r.mu.Lock()
	defer r.mu.Unlock()
	r.failed = time.Now()
	r.failures++
}
func (r *route) sample(d time.Duration, bytes int) {
	r.mu.Lock()
	defer r.mu.Unlock()
	if bytes > 0 {
		if d > 0 {
			r.speed = .8*r.speed + .2*float64(bytes)/d.Seconds()
		}
		return
	}
	if r.rtt == 0 {
		r.rtt = d
	}
	r.jitter = (3*r.jitter + (r.rtt - d).Abs()) / 4
	r.rtt = (7*r.rtt + d) / 8
}
func (r *route) timeout() time.Duration {
	r.mu.Lock()
	defer r.mu.Unlock()
	return max(5*time.Second, min(24*time.Second, 4*time.Second+6*r.rtt+10*r.jitter))
}
func (r *route) busy(delta int) { r.mu.Lock(); r.load += delta; r.mu.Unlock() }
func (r *route) snapshot() any {
	r.mu.Lock()
	defer r.mu.Unlock()
	return map[string]any{"port": r.path.Port, "ms": r.rtt.Milliseconds(), "jitter_ms": r.jitter.Milliseconds(), "bps": int64(r.speed), "replay": r.replayed, "failures": r.failures, "warm": len(r.standby) > 0, "load": r.load, "cooling": time.Since(r.failed) < 20*time.Second}
}

// Snapshot scores once per decision. A recovering route receives a gradual
// fraction of new flows. A distinct failure domain wins on migration.
func (n *Node) choose(previous *route) *route {
	type option struct {
		r     *route
		score float64
	}
	var options []option
	turn := n.serial.Add(1)
	for _, r := range n.routes {
		r.mu.Lock()
		cost := (1 + float64(r.replayed)/float64(1+r.acknowledged)) * (1 + float64(r.load)) * (1 + r.rtt.Seconds() + 2*r.jitter.Seconds()) / (1 + r.speed/1e6)
		if elapsed := time.Since(r.failed); elapsed < 20*time.Second {
			cost += 10000
		} else if elapsed < 80*time.Second && int(turn%60) > int(elapsed.Seconds())-20 {
			cost += 500
		}
		if previous != nil {
			if r == previous {
				cost += 5000
			} else if r.path.Domain != "" && r.path.Domain == previous.path.Domain {
				cost += 1000
			}
		}
		r.mu.Unlock()
		options = append(options, option{r, cost})
	}
	sort.SliceStable(options, func(i, j int) bool { return options[i].score < options[j].score })
	return options[0].r
}
func (n *Node) connect(ctx context.Context, r *route) (net.Conn, error) {
	start := time.Now()
	ctx, cancel := context.WithTimeout(ctx, 6*time.Second)
	defer cancel()
	var c net.Conn
	var err error
	if r.path.Port == 0 {
		c, err = n.dial(ctx, r.index)
	} else {
		c, err = (&net.Dialer{}).DialContext(ctx, "tcp4", local(r.path.Port))
	}
	if err != nil {
		return nil, err
	}
	c.SetDeadline(start.Add(6 * time.Second))
	t := tls.Client(c, n.tls)
	if err = send(t, hello{Min: 2, Max: 2, Features: 3, Mode: n.c.Mode, Token: n.c.Token, Key: n.c.Key}); err != nil {
		c.Close()
		return nil, err
	}
	reply, err := recv(t)
	if err != nil {
		c.Close()
		return nil, err
	}
	if reply.Status != "ok" || reply.Version != 2 || reply.Features&1 == 0 || n.c.Mode == "udp" && reply.Features&2 == 0 {
		c.Close()
		n.failure.Store("pair")
		return nil, errors.New("pair or protocol rejected")
	}
	t.SetDeadline(time.Time{})
	r.sample(time.Since(start), 0)
	return t, nil
}

// Standby retries have a separate budget from live stream recovery.
func standbyDelay(failures int) time.Duration {
	base := min(24, 3<<min(3, max(0, failures-1)))
	return time.Duration(base)*time.Second + time.Duration(rand.Intn(1000))*time.Millisecond
}

func standbyWait(ctx context.Context, d time.Duration) bool {
	timer := time.NewTimer(d)
	defer timer.Stop()
	select {
	case <-ctx.Done():
		return false
	case <-timer.C:
		return true
	}
}

func (n *Node) warm(ctx context.Context, r *route) {
	failures := 0
	for ctx.Err() == nil {
		p := n.policy.Load()
		if p.Drain || !p.Warm && n.c.Expires < time.Now().Unix() {
			standbyWait(ctx, time.Second)
			continue
		}
		c, err := n.connect(ctx, r)
		if err != nil {
			if ctx.Err() != nil {
				return
			}
			r.bad()
			failures++
			standbyWait(ctx, standbyDelay(failures))
			continue
		}
		failures = 0
		n.paired.Store(true)
		if !n.policy.Load().Warm {
			c.Close()
			standbyWait(ctx, 30*time.Second)
			continue
		}
		select {
		case <-ctx.Done():
			c.Close()
			return
		case r.standby <- c:
		}
		for i := 0; i < 80 && len(r.standby) > 0; i++ {
			policy := n.policy.Load()
			if policy.Drain || !policy.Warm || !standbyWait(ctx, 250*time.Millisecond) {
				break
			}
		}
		select {
		case stale := <-r.standby:
			stale.Close()
		default:
		}
	}
}
