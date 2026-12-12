package engine

import (
	"sync"
	"time"
)

// Deficit round robin charged by payload bytes. Control frames never wait
// behind a token bucket. A flow has at most one outstanding packet request.
type slot struct {
	f     *flow
	size  int
	ready chan struct{}
	stop  <-chan struct{}
}
type scheduler struct {
	q    chan slot
	once sync.Once
}

func (s *scheduler) start() {
	s.once.Do(func() { s.q = make(chan slot, 512); go s.run() })
}
func (s *scheduler) run() {
	var next time.Time
	var queue []slot
	for {
		if len(queue) == 0 {
			queue = append(queue, <-s.q)
		}
		for len(s.q) > 0 {
			queue = append(queue, <-s.q)
		}
		req := queue[0]
		queue = queue[1:]
		select {
		case <-req.stop:
			continue
		default:
		}
		f := req.f
		if f.deficit < req.size {
			f.deficit += 4096
			queue = append(queue, req)
			continue
		}
		f.deficit -= req.size
		if rate := f.n.policy.Load().Rate; rate > 0 {
			if wait := time.Until(next); wait > 0 {
				time.Sleep(wait)
			}
			next = maxTime(next, time.Now()).Add(time.Duration(req.size) * 8 * time.Second / time.Duration(rate*1000000))
		}
		close(req.ready)
	}
}
func maxTime(a, b time.Time) time.Time {
	if a.After(b) {
		return a
	}
	return b
}
