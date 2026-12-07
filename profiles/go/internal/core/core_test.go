package core_test

import (
	"encoding/json"
	"math/rand"
	"os/exec"
	"path/filepath"
	"testing"
	"time"

	"example.com/{{PROJECT_NAME}}/internal/core"
)

func TestUnit_SummarizePositive(t *testing.T) {
	got, err := core.Summarize("{{PROJECT_NAME}}", []int{10, 20, 30})
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if got.Project != "{{PROJECT_NAME}}" || got.Status != "ok" || got.Count != 3 || got.Total != 60 {
		t.Fatalf("unexpected summary: %+v", got)
	}
}

func TestUnit_RejectsEmptyAndNegative(t *testing.T) {
	if _, err := core.Summarize("{{PROJECT_NAME}}", nil); err == nil {
		t.Fatal("expected error for empty slice")
	}
	if _, err := core.Summarize("{{PROJECT_NAME}}", []int{1, -2}); err == nil {
		t.Fatal("expected error for negative value")
	}
}

func TestComponent_ParseValues(t *testing.T) {
	vals, err := core.ParseValues(" 10, 20 ,30 ")
	if err != nil {
		t.Fatalf("unexpected parse error: %v", err)
	}
	if len(vals) != 3 || vals[0] != 10 || vals[1] != 20 || vals[2] != 30 {
		t.Fatalf("unexpected parsed values: %v", vals)
	}
	if _, err := core.ParseValues(""); err == nil {
		t.Fatal("expected error for empty input")
	}
	if _, err := core.ParseValues("10,,20"); err == nil {
		t.Fatal("expected error for empty token")
	}
	if _, err := core.ParseValues("abc"); err == nil {
		t.Fatal("expected error for non-integer")
	}
	if _, err := core.ParseValues("-5"); err == nil {
		t.Fatal("expected error for negative integer")
	}
}

func TestFunctional_RoundTripJSON(t *testing.T) {
	vals, err := core.ParseValues("5,15,25")
	if err != nil {
		t.Fatalf("parse error: %v", err)
	}
	sum, err := core.Summarize("{{PROJECT_NAME}}", vals)
	if err != nil {
		t.Fatalf("summarize error: %v", err)
	}
	raw, err := json.Marshal(sum)
	if err != nil {
		t.Fatalf("marshal error: %v", err)
	}
	var decoded core.Summary
	if err := json.Unmarshal(raw, &decoded); err != nil {
		t.Fatalf("unmarshal error: %v", err)
	}
	if decoded != sum {
		t.Fatalf("round-trip mismatch: %+v vs %+v", decoded, sum)
	}
}

func TestAcceptance_ContractFields(t *testing.T) {
	sum, err := core.Summarize("{{PROJECT_NAME}}", []int{10, 20, 30})
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if sum.Status != "ok" || sum.Count != 3 || sum.Total != 60 {
		t.Fatalf("contract mismatch: %+v", sum)
	}
}

func TestRegression_ZeroValuesAllowed(t *testing.T) {
	sum, err := core.Summarize("{{PROJECT_NAME}}", []int{0, 0})
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if sum.Total != 0 || sum.Count != 2 {
		t.Fatalf("unexpected summary: %+v", sum)
	}
}

func TestProperty_OrderInvariance(t *testing.T) {
	rng := rand.New(rand.NewSource(42))
	for i := 0; i < 100; i++ {
		n := 1 + rng.Intn(20)
		xs := make([]int, n)
		rev := make([]int, n)
		for j := 0; j < n; j++ {
			v := rng.Intn(10000)
			xs[j] = v
			rev[n-1-j] = v
		}
		a, err := core.Summarize("{{PROJECT_NAME}}", xs)
		if err != nil {
			t.Fatalf("unexpected error: %v", err)
		}
		b, err := core.Summarize("{{PROJECT_NAME}}", rev)
		if err != nil {
			t.Fatalf("unexpected error: %v", err)
		}
		if a.Total != b.Total || a.Count != b.Count {
			t.Fatalf("order invariance violated: %+v vs %+v", a, b)
		}
	}
}

func FuzzParseAndSummarize(f *testing.F) {
	f.Add("10,20,30")
	f.Add("0")
	f.Add("-1")
	f.Add("invalid")
	f.Fuzz(func(t *testing.T, raw string) {
		vals, err := core.ParseValues(raw)
		if err != nil {
			return
		}
		sum, err := core.Summarize("{{PROJECT_NAME}}", vals)
		if err != nil {
			t.Fatalf("Summarize failed on parsed values %v: %v", vals, err)
		}
		if sum.Count != len(vals) || sum.Total < 0 {
			t.Fatalf("invalid summary: %+v", sum)
		}
	})
}

func BenchmarkSummarize(b *testing.B) {
	vals := []int{1, 2, 3, 4, 5, 6, 7, 8, 9, 10}
	for i := 0; i < b.N; i++ {
		sum, err := core.Summarize("{{PROJECT_NAME}}", vals)
		if err != nil || sum.Total != 55 {
			b.Fatalf("unexpected result: %+v %v", sum, err)
		}
	}
}

func TestPerformance_SummarizeBudget(t *testing.T) {
	start := time.Now()
	for i := 0; i < 500; i++ {
		sum, err := core.Summarize("{{PROJECT_NAME}}", []int{1, 2, 3, 4, 5})
		if err != nil || sum.Total != 15 {
			t.Fatalf("unexpected result: %+v %v", sum, err)
		}
	}
	if elapsed := time.Since(start); elapsed > time.Second {
		t.Fatalf("performance budget exceeded: %v", elapsed)
	}
}

func TestIntegration_CompiledBinary(t *testing.T) {
	binPath := filepath.Join("..", "..", "dist", "{{PROJECT_NAME}}")
	cmd := exec.Command(binPath, "--values", "10,20,30")
	out, err := cmd.Output()
	if err != nil {
		t.Fatalf("binary execution failed: %v", err)
	}
	var got core.Summary
	if err := json.Unmarshal(out, &got); err != nil {
		t.Fatalf("invalid JSON from binary: %v (%s)", err, string(out))
	}
	if got.Project != "{{PROJECT_NAME}}" || got.Status != "ok" || got.Count != 3 || got.Total != 60 {
		t.Fatalf("unexpected CLI output: %+v", got)
	}
}
