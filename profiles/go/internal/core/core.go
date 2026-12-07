package core

import (
	"errors"
	"fmt"
	"strconv"
	"strings"
)

// Summary is the structured CLI contract payload.
type Summary struct {
	Project string `json:"project"`
	Status  string `json:"status"`
	Count   int    `json:"count"`
	Total   int    `json:"total"`
}

// ParseValues parses a comma-separated list of non-negative integers.
func ParseValues(raw string) ([]int, error) {
	trimmed := strings.TrimSpace(raw)
	if trimmed == "" {
		return nil, errors.New("values must be non-empty")
	}
	parts := strings.Split(trimmed, ",")
	values := make([]int, 0, len(parts))
	for _, part := range parts {
		token := strings.TrimSpace(part)
		if token == "" {
			return nil, errors.New("empty value token")
		}
		n, err := strconv.Atoi(token)
		if err != nil {
			return nil, fmt.Errorf("invalid integer %q: %w", token, err)
		}
		if n < 0 {
			return nil, fmt.Errorf("negative value not allowed: %d", n)
		}
		values = append(values, n)
	}
	return values, nil
}

// Summarize computes count and sum for non-empty non-negative integer slices.
func Summarize(project string, values []int) (Summary, error) {
	if len(values) == 0 {
		return Summary{}, errors.New("values must be non-empty")
	}
	total := 0
	for _, v := range values {
		if v < 0 {
			return Summary{}, fmt.Errorf("negative value not allowed: %d", v)
		}
		total += v
	}
	return Summary{
		Project: project,
		Status:  "ok",
		Count:   len(values),
		Total:   total,
	}, nil
}
