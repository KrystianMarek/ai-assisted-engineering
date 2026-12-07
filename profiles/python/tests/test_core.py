"""Starter verification tests covering unit, contract, property, fuzz, and perf markers."""

from __future__ import annotations

import json
import time
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st

from {{PACKAGE_NAME}}.cli import main
from {{PACKAGE_NAME}}.core import summarize_values

if TYPE_CHECKING:
    from _pytest.capture import CaptureFixture

EXPECTED_SUM = 60
EXPECTED_COUNT = 3
EXPECTED_BENCH_SUM = 15
PERF_ITERATIONS = 200
MAX_PERF_ELAPSED_S = 1.0


@pytest.mark.unit
def test_summarize_values_basic() -> None:
    result = summarize_values([10, 20, 30])
    assert result.status == "ok"
    assert result.count == EXPECTED_COUNT
    assert result.total == EXPECTED_SUM


@pytest.mark.unit
def test_summarize_rejects_empty_and_negative() -> None:
    with pytest.raises(ValueError, match="empty"):
        summarize_values([])
    with pytest.raises(ValueError, match="non-negative"):
        summarize_values([5, -1])


@pytest.mark.component
@pytest.mark.functional
@pytest.mark.acceptance
@pytest.mark.contract
@pytest.mark.integration
def test_cli_json_contract(capsys: CaptureFixture[str]) -> None:
    rc = main(["--values", "10,20,30"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["project"] == "{{PROJECT_NAME}}"
    assert payload["status"] == "ok"
    assert payload["count"] == EXPECTED_COUNT
    assert payload["total"] == EXPECTED_SUM


@pytest.mark.regression
def test_cli_invalid_input_returns_nonzero(capsys: CaptureFixture[str]) -> None:
    rc = main(["--values", "-5"])
    assert rc == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "error"


@pytest.mark.property
@given(st.lists(st.integers(min_value=0, max_value=10_000), min_size=1, max_size=50))
def test_property_total_is_order_independent(values: list[int]) -> None:
    forward = summarize_values(values)
    backward = summarize_values(list(reversed(values)))
    assert forward.total == backward.total
    assert forward.count == len(values)


@pytest.mark.fuzz
@pytest.mark.parametrize("raw", ["", "abc", "-1", "10,NaN", ",,,"])
def test_fuzz_malformed_cli_values_never_crash(raw: str, capsys: CaptureFixture[str]) -> None:
    rc = main(["--values", raw])
    assert rc == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "error"


@pytest.mark.benchmark
@pytest.mark.performance
def test_summarize_latency_budget() -> None:
    t0 = time.perf_counter()
    for _ in range(PERF_ITERATIONS):
        res = summarize_values([1, 2, 3, 4, 5])
        assert res.total == EXPECTED_BENCH_SUM
    assert (time.perf_counter() - t0) < MAX_PERF_ELAPSED_S
