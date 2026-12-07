package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"os"

	"example.com/{{PROJECT_NAME}}/internal/core"
)

func run(args []string) ([]byte, error) {
	fs := flag.NewFlagSet("{{PROJECT_NAME}}", flag.ContinueOnError)
	valuesRaw := fs.String("values", "", "Comma-separated non-negative integers")
	if err := fs.Parse(args); err != nil {
		return nil, err
	}
	values, err := core.ParseValues(*valuesRaw)
	if err != nil {
		return nil, err
	}
	summary, err := core.Summarize("{{PROJECT_NAME}}", values)
	if err != nil {
		return nil, err
	}
	return json.Marshal(summary)
}

func main() {
	out, err := run(os.Args[1:])
	if err != nil {
		fmt.Fprintf(os.Stderr, "error: %v\n", err)
		os.Exit(2)
	}
	fmt.Println(string(out))
}
