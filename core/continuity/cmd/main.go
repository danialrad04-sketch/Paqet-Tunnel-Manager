package main

import (
	"context"
	"log"
	"os"
	"paqet-resume/engine"
)

func main() {
	if len(os.Args) == 2 && os.Args[1] == "--version" {
		os.Stdout.WriteString("Paqet Resume 2\n")
		return
	}
	if len(os.Args) != 2 {
		log.Fatal("usage: paqet-resume CONFIG")
	}
	n, err := engine.Open(os.Args[1], nil)
	if err != nil {
		log.Fatal(err)
	}
	if err = n.Run(context.Background()); err != nil {
		log.Fatal(err)
	}
}
