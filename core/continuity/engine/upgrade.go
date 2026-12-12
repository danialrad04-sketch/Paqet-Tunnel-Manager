package engine

import (
	"errors"
	"fmt"
	"net"
	"os"
	"os/exec"
	ossignal "os/signal"
	"syscall"
	"time"
)

// TCP entries can transfer the listening FD. Accepted connections and their
// recovery state stay in the original worker until the last flow finishes.
func (n *Node) listen() (net.Listener, error) {
	if os.Getenv("RESUME_INHERIT") == "1" && n.c.Role == "entry" && n.dial == nil {
		fd := os.NewFile(3, "listener")
		defer fd.Close()
		ln, e := net.FileListener(fd)
		if e != nil {
			return nil, e
		}
		if ln.Addr().String() != local(n.c.Listen) {
			ln.Close()
			return nil, errors.New("mismatched inherited port")
		}
		return ln, nil
	}
	return net.Listen("tcp4", local(n.c.Listen))
}
func notify(message string) error {
	address := os.Getenv("NOTIFY_SOCKET")
	if address == "" {
		return nil
	}
	c, e := net.Dial("unixgram", address)
	if e != nil {
		return e
	}
	defer c.Close()
	_, e = c.Write([]byte(message))
	return e
}
func (n *Node) upgrades(ln *net.TCPListener) {
	ch := make(chan os.Signal, 1)
	ossignal.Notify(ch, syscall.SIGUSR2)
	defer ossignal.Stop(ch)
	for range ch {
		if err := handover(ln); err != nil {
			n.failure.Store("handover")
			continue
		}
		n.accepting.Store(false)
		ln.Close()
		return
	}
}
func handover(ln *net.TCPListener) error {
	listener, err := ln.File()
	if err != nil {
		return err
	}
	defer listener.Close()
	r, w, err := os.Pipe()
	if err != nil {
		return err
	}
	defer r.Close()
	defer w.Close()
	cmd := exec.Command(os.Args[0], os.Args[1:]...)
	cmd.Env = append(os.Environ(), "RESUME_INHERIT=1")
	cmd.ExtraFiles = []*os.File{listener, w}
	cmd.Stdout = os.Stdout
	cmd.Stderr = os.Stderr
	if err = cmd.Start(); err != nil {
		return err
	}
	w.Close()
	r.SetReadDeadline(time.Now().Add(8 * time.Second))
	var b [1]byte
	if _, err = r.Read(b[:]); err == nil {
		err = notify(fmt.Sprintf("MAINPID=%d\nREADY=1", cmd.Process.Pid))
	}
	if err != nil {
		cmd.Process.Kill()
		cmd.Wait()
		return err
	}
	return cmd.Process.Release()
}
