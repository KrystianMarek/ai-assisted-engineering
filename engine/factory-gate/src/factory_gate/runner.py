"""Fail-closed command execution with missing-tool, empty-suite, timeout, and secret traps."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Final

from .models import (
    DEFAULT_COMMAND_TIMEOUT_S,
    EXCERPT_TAIL_LINES,
    MS_PER_SECOND,
    PYTEST_NO_TESTS_COLLECTED,
    SUMMARY_MAX_CHARS,
    AttemptRecord,
    Classification,
    CommandRunResult,
    ExitCode,
    GateStatus,
    MeasurementMap,
)
from .security import redact_text

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

COVERAGE_RE: Final[re.Pattern[str]] = re.compile(
    r"(?:total:\s*\(statements\)\s*|TOTAL\s+\d+\s+\d+\s+|all files\s*\|\s*|lines\s*:\s*)"
    r"(\d+(?:\.\d+)?)%?",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class _AttemptEvaluation:
    status: GateStatus
    exit_code: ExitCode
    classification: Classification
    detail: str
    measurements: MeasurementMap


def _executable_exists(executable: str, cwd: Path) -> bool:
    exec_path = Path(executable)
    resolved = exec_path if exec_path.is_absolute() else (cwd / exec_path)
    return resolved.is_file() or exec_path.is_file() or shutil.which(executable) is not None


def _evaluate_coverage_threshold(
    coverage_pct: float | None,
    min_coverage_pct: float,
    measurements: MeasurementMap,
) -> _AttemptEvaluation:
    if coverage_pct is None:
        return _AttemptEvaluation(
            status=GateStatus.BLOCKED,
            exit_code=ExitCode.BLOCKED,
            classification=Classification.MISSING_COVERAGE_METRIC,
            detail="Coverage threshold required but no coverage percentage found in output",
            measurements=measurements,
        )
    if coverage_pct < min_coverage_pct:
        return _AttemptEvaluation(
            status=GateStatus.FAIL,
            exit_code=ExitCode.REJECTED,
            classification=Classification.COVERAGE_BELOW_THRESHOLD,
            detail=f"Coverage {coverage_pct:.1f}% is below threshold {min_coverage_pct:.1f}%",
            measurements=measurements,
        )
    return _AttemptEvaluation(
        status=GateStatus.PASS,
        exit_code=ExitCode.ACCEPTED,
        classification=Classification.PASSED,
        detail=f"Passed (coverage {coverage_pct:.1f}% >= {min_coverage_pct:.1f}%)",
        measurements=measurements,
    )


def _evaluate_attempt(
    *,
    returncode: int,
    duration_ms: float,
    stdout_redacted: str,
    stderr_redacted: str,
    trap_pytest_empty: bool,
    min_coverage_pct: float | None,
    max_duration_ms: float | None,
) -> _AttemptEvaluation:
    measurements: MeasurementMap = {
        "raw_exit_code": returncode,
        "attempt_duration_ms": duration_ms,
    }

    if trap_pytest_empty and returncode == PYTEST_NO_TESTS_COLLECTED:
        return _AttemptEvaluation(
            status=GateStatus.BLOCKED,
            exit_code=ExitCode.BLOCKED,
            classification=Classification.VACUOUS_EMPTY_SUITE,
            detail=(
                f"Test runner reported exit code {PYTEST_NO_TESTS_COLLECTED} (no tests collected)"
            ),
            measurements=measurements,
        )

    if returncode != 0:
        excerpt = (stderr_redacted.strip() or stdout_redacted.strip()).splitlines()[
            -EXCERPT_TAIL_LINES:
        ]
        detail = " | ".join(excerpt) if excerpt else f"Exited with code {returncode}"
        return _AttemptEvaluation(
            status=GateStatus.FAIL,
            exit_code=ExitCode.REJECTED,
            classification=Classification.GATE_FAILED,
            detail=detail,
            measurements=measurements,
        )

    combined = f"{stdout_redacted}\n{stderr_redacted}"
    cov_match = COVERAGE_RE.search(combined)
    coverage_pct = float(cov_match.group(1)) if cov_match else None
    if coverage_pct is not None:
        measurements["coverage_pct"] = coverage_pct

    if min_coverage_pct is not None:
        return _evaluate_coverage_threshold(coverage_pct, min_coverage_pct, measurements)

    if max_duration_ms is not None and duration_ms > max_duration_ms:
        return _AttemptEvaluation(
            status=GateStatus.FAIL,
            exit_code=ExitCode.REJECTED,
            classification=Classification.PERFORMANCE_BUDGET_EXCEEDED,
            detail=f"Duration {duration_ms:.1f}ms exceeded budget {max_duration_ms:.1f}ms",
            measurements=measurements,
        )

    return _AttemptEvaluation(
        status=GateStatus.PASS,
        exit_code=ExitCode.ACCEPTED,
        classification=Classification.PASSED,
        detail=f"Passed in {duration_ms:.1f}ms",
        measurements=measurements,
    )


def _blocked_preflight_result(
    *,
    command: tuple[str, ...],
    started_at: str,
    duration_ms: float,
    classification: Classification,
    detail: str,
    attempts: tuple[AttemptRecord, ...] = (),
    measurements: MeasurementMap | None = None,
) -> CommandRunResult:
    return CommandRunResult(
        command=command,
        started_at=started_at,
        finished_at=datetime.now(UTC).isoformat(),
        duration_ms=duration_ms,
        retry_count=0,
        attempts=attempts,
        status=GateStatus.BLOCKED,
        exit_code=ExitCode.BLOCKED,
        classification=classification,
        detail=detail,
        stdout_redacted="",
        stderr_redacted="",
        redaction_count=0,
        measurements=measurements if measurements is not None else {},
    )


def run_fail_closed(
    command: Sequence[str],
    cwd: Path,
    *,
    timeout_s: int = DEFAULT_COMMAND_TIMEOUT_S,
    retries: int = 0,
    env_extra: Mapping[str, str] | None = None,
    trap_pytest_empty: bool = False,
    min_coverage_pct: float | None = None,
    max_duration_ms: float | None = None,
) -> CommandRunResult:
    """Execute a gate command with fail-closed semantics (missing tool/timeout/empty -> blocked)."""
    cmd_tuple = tuple(command)
    started_at = datetime.now(UTC).isoformat()
    t0 = time.monotonic()

    if not cmd_tuple:
        return _blocked_preflight_result(
            command=(),
            started_at=started_at,
            duration_ms=0.0,
            classification=Classification.MISSING_COMMAND,
            detail="No command configured for required gate",
        )

    executable = cmd_tuple[0]
    if not _executable_exists(executable, cwd):
        return _blocked_preflight_result(
            command=cmd_tuple,
            started_at=started_at,
            duration_ms=round((time.monotonic() - t0) * MS_PER_SECOND, 2),
            classification=Classification.MISSING_TOOL,
            detail=f"Required executable '{executable}' is not installed",
            attempts=(
                AttemptRecord(
                    attempt=1,
                    exit_code=None,
                    duration_ms=0.0,
                    status=GateStatus.BLOCKED.value,
                    summary=f"Required executable not found on PATH: {executable}",
                ),
            ),
            measurements={"missing_tool": executable},
        )

    env = os.environ.copy()
    env.pop("VIRTUAL_ENV", None)
    if env_extra:
        env.update(env_extra)

    attempts: list[AttemptRecord] = []
    last_stdout = ""
    last_stderr = ""
    total_redactions = 0
    final_eval = _AttemptEvaluation(
        status=GateStatus.FAIL,
        exit_code=ExitCode.REJECTED,
        classification=Classification.COMMAND_FAILED,
        detail="",
        measurements={},
    )

    for attempt_idx in range(1, retries + 2):
        attempt_t0 = time.monotonic()
        try:
            proc = subprocess.run(
                cmd_tuple,
                cwd=str(cwd),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                check=False,
            )
        except subprocess.TimeoutExpired:
            attempt_ms = round((time.monotonic() - attempt_t0) * MS_PER_SECOND, 2)
            timeout_detail = f"Timed out after {timeout_s}s"
            final_eval = _AttemptEvaluation(
                status=GateStatus.BLOCKED,
                exit_code=ExitCode.BLOCKED,
                classification=Classification.TIMEOUT,
                detail=timeout_detail,
                measurements={"timeout_s": timeout_s},
            )
            attempts.append(
                AttemptRecord(
                    attempt=attempt_idx,
                    exit_code=None,
                    duration_ms=attempt_ms,
                    status=GateStatus.BLOCKED.value,
                    summary=timeout_detail,
                )
            )
            break

        attempt_ms = round((time.monotonic() - attempt_t0) * MS_PER_SECOND, 2)
        out_redacted, out_count = redact_text(proc.stdout)
        err_redacted, err_count = redact_text(proc.stderr)
        last_stdout = out_redacted
        last_stderr = err_redacted
        total_redactions += out_count + err_count

        final_eval = _evaluate_attempt(
            returncode=proc.returncode,
            duration_ms=attempt_ms,
            stdout_redacted=out_redacted,
            stderr_redacted=err_redacted,
            trap_pytest_empty=trap_pytest_empty,
            min_coverage_pct=min_coverage_pct,
            max_duration_ms=max_duration_ms,
        )
        attempts.append(
            AttemptRecord(
                attempt=attempt_idx,
                exit_code=proc.returncode,
                duration_ms=attempt_ms,
                status=final_eval.status.value,
                summary=final_eval.detail[:SUMMARY_MAX_CHARS],
            )
        )
        if final_eval.status in (GateStatus.PASS, GateStatus.BLOCKED):
            break

    return CommandRunResult(
        command=cmd_tuple,
        started_at=started_at,
        finished_at=datetime.now(UTC).isoformat(),
        duration_ms=round((time.monotonic() - t0) * MS_PER_SECOND, 2),
        retry_count=max(0, len(attempts) - 1),
        attempts=tuple(attempts),
        status=final_eval.status,
        exit_code=final_eval.exit_code,
        classification=final_eval.classification,
        detail=final_eval.detail,
        stdout_redacted=last_stdout,
        stderr_redacted=last_stderr,
        redaction_count=total_redactions,
        measurements=final_eval.measurements,
    )
