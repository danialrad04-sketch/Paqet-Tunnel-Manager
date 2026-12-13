package engine

import (
	"context"
	"testing"
	"time"
)

func TestStandbyBudgetAndCancellation(t *testing.T) {
	for i, secs := range []int{3, 6, 12, 24, 24, 24} {
		d := standbyDelay(i + 1)
		if d < time.Duration(secs)*time.Second || d >= time.Duration(secs+1)*time.Second {
			t.Fatal(i, d)
		}
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if standbyWait(ctx, time.Hour) {
		t.Fatal("ignored cancellation")
	}
}

func TestPreferStableRouteAndRespectCooldown(t *testing.T) {
	noisy := &route{rtt: 50 * time.Millisecond, jitter: 60 * time.Millisecond}
	stable := &route{rtt: 70 * time.Millisecond, jitter: 2 * time.Millisecond}
	n := &Node{routes: []*route{noisy, stable}}
	if n.choose(nil) != stable {
		t.Fatal("unstable route preferred")
	}
	stable.bad()
	if n.choose(nil) != noisy {
		t.Fatal("cooldown ignored")
	}
}
