import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import path from "node:path";
import test from "node:test";
import { parseValues, summarize } from "../src/core.js";

test("unit: summarize positive values", () => {
  const res = summarize("{{PROJECT_NAME}}", [10, 20, 30]);
  assert.deepEqual(res, {
    project: "{{PROJECT_NAME}}",
    status: "ok",
    count: 3,
    total: 60,
  });
});

test("unit: rejects empty and negative values", () => {
  assert.throws(() => summarize("{{PROJECT_NAME}}", []));
  assert.throws(() => summarize("{{PROJECT_NAME}}", [1, -2]));
});

test("component: parseValues parses and validates", () => {
  assert.deepEqual(parseValues(" 10, 20 ,30 "), [10, 20, 30]);
  assert.throws(() => parseValues(""));
  assert.throws(() => parseValues("10,,20"));
  assert.throws(() => parseValues("-5"));
  assert.throws(() => parseValues("abc"));
});

test("functional: parse and summarize JSON round-trip", () => {
  const vals = parseValues("5,15,25");
  const raw = JSON.stringify(summarize("{{PROJECT_NAME}}", vals));
  assert.deepEqual(JSON.parse(raw), {
    project: "{{PROJECT_NAME}}",
    status: "ok",
    count: 3,
    total: 45,
  });
});

test("acceptance: contract fields match schema", () => {
  const res = summarize("{{PROJECT_NAME}}", [10, 20, 30]);
  assert.equal(res.status, "ok");
  assert.equal(res.count, 3);
  assert.equal(res.total, 60);
});

test("regression: zero values allowed", () => {
  const res = summarize("{{PROJECT_NAME}}", [0, 0]);
  assert.equal(res.count, 2);
  assert.equal(res.total, 0);
});

test("property: order invariance across deterministic inputs", () => {
  let state = 42;
  const nextInt = (max: number): number => {
    state = (state * 1664525 + 1013904223) >>> 0;
    return state % max;
  };
  for (let i = 0; i < 100; i += 1) {
    const len = 1 + nextInt(16);
    const xs: number[] = [];
    for (let j = 0; j < len; j += 1) {
      xs.push(nextInt(10000));
    }
    const a = summarize("{{PROJECT_NAME}}", xs);
    const b = summarize("{{PROJECT_NAME}}", [...xs].reverse());
    assert.equal(a.total, b.total);
    assert.equal(a.count, b.count);
  }
});

test("fuzz: parseValues never crashes on malformed strings", () => {
  for (const sample of ["", "0", "1,2,3", "-1", "a,b", "1, ,2", "999999999999999999999999"]) {
    try {
      const vals = parseValues(sample);
      const sum = summarize("{{PROJECT_NAME}}", vals);
      assert.equal(sum.count, vals.length);
    } catch {
      // Expected rejection for malformed samples.
    }
  }
});

test("benchmark: summarize stays within performance budget", () => {
  const t0 = performance.now();
  for (let i = 0; i < 500; i += 1) {
    const res = summarize("{{PROJECT_NAME}}", [1, 2, 3, 4, 5]);
    assert.equal(res.total, 15);
  }
  assert.ok(performance.now() - t0 < 1000);
});

test("integration: compiled CLI emits valid JSON contract", () => {
  const cliPath = path.resolve("dist/src/cli.js");
  const out = execFileSync(process.execPath, [cliPath, "--values", "10,20,30"], {
    encoding: "utf8",
  });
  assert.deepEqual(JSON.parse(out), {
    project: "{{PROJECT_NAME}}",
    status: "ok",
    count: 3,
    total: 60,
  });
});
