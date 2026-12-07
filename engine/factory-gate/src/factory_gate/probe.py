"""Isolated seeded-defect falsifiability probe (falsify-compatible).

Copies the target project into a fresh temporary workspace before mutating so
pure mtime-based build caches (Ninja/Make/etc.) on the host working tree can
never be poisoned when original bytes and timestamps are restored.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from .models import (
    EVIDENCE_PARENT_DIR_NAME,
    GATE_CONFIG_FILENAME,
    PROBE_MUTATION_MTIME_STEP_S,
    PROBE_REVERT_MTIME_STEP_S,
    PROBE_TIMEOUT_S,
    SRC_DIR_NAME,
    TRUTHY_ENV_FLAG,
    UTF8,
    EnvVar,
    ExitCode,
    GateStatus,
    ProbeCheckName,
    ProbeCheckResult,
    ProbeReport,
)
from .runner import run_fail_closed
from .security import sha256_file
from .verdict import log_progress

IGNORE_COPY_PATTERNS: Final[tuple[str, ...]] = (
    ".git",
    ".beads",
    ".venv",
    ".evidence",
    EVIDENCE_PARENT_DIR_NAME,
    ".doit.db*",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "__pycache__",
    "dist",
    "cover.out",
    ".coverage",
    ".stryker-tmp",
    "mutants.out*",
)

IGNORE_COPY = shutil.ignore_patterns(*IGNORE_COPY_PATTERNS)


@dataclass(frozen=True, slots=True)
class ProbeConfig:
    """Validated [probe] section parsed from a project's gate.toml."""

    relative_file: str
    old_text: str
    new_text: str
    test_command: tuple[str, ...]

    @classmethod
    def from_gate_toml(cls, gate_toml: Path) -> ProbeConfig | None:
        raw = tomllib.loads(gate_toml.read_text(encoding=UTF8))
        probe_section = raw.get("probe")
        if not isinstance(probe_section, dict):
            return None
        raw_cmd = probe_section.get("test_command")
        if not isinstance(raw_cmd, list):
            return None
        return cls(
            relative_file=str(probe_section["file"]),
            old_text=str(probe_section["old"]),
            new_text=str(probe_section["new"]),
            test_command=tuple(str(item) for item in raw_cmd),
        )


def _blocked_probe_report(
    target_name: str,
    detail: str,
    checks: list[ProbeCheckResult] | None = None,
) -> ProbeReport:
    return ProbeReport(
        template=target_name,
        accepted=False,
        exit_code=int(ExitCode.BLOCKED),
        status=GateStatus.BLOCKED.value,
        detail=detail,
        checks=checks if checks is not None else [],
    )


def _build_probe_env(isolated_dir: Path) -> dict[str, str]:
    probe_env: dict[str, str] = {EnvVar.PYTHONDONTWRITEBYTECODE.value: TRUTHY_ENV_FLAG}
    src_dir = isolated_dir / SRC_DIR_NAME
    if src_dir.is_dir():
        probe_env[EnvVar.PYTHONPATH.value] = str(src_dir)
    return probe_env


def run_falsifiability_probe(
    project_dir: Path,
    timeout_s: int = PROBE_TIMEOUT_S,
) -> ProbeReport:
    """Run PASS (clean) -> FAIL (mutated) -> PASS (reverted) inside an isolated copy."""
    gate_toml = project_dir / GATE_CONFIG_FILENAME
    if not gate_toml.is_file():
        return _blocked_probe_report(
            project_dir.name, f"Missing {GATE_CONFIG_FILENAME} in {project_dir}"
        )

    probe_cfg = ProbeConfig.from_gate_toml(gate_toml)
    if probe_cfg is None:
        return _blocked_probe_report(
            project_dir.name, f"{GATE_CONFIG_FILENAME} missing valid [probe] section"
        )

    host_target = project_dir / probe_cfg.relative_file
    if not host_target.is_file():
        return _blocked_probe_report(
            project_dir.name, f"Probe target file not found: {probe_cfg.relative_file}"
        )

    host_sha_before = sha256_file(host_target)
    checks: list[ProbeCheckResult] = []

    with tempfile.TemporaryDirectory(prefix=f"falsify-probe-{project_dir.name}-") as tmp:
        isolated_dir = Path(tmp) / project_dir.name
        shutil.copytree(project_dir, isolated_dir, ignore=IGNORE_COPY, symlinks=True)
        iso_target = isolated_dir / probe_cfg.relative_file
        original_content = iso_target.read_text(encoding=UTF8)

        if probe_cfg.old_text not in original_content:
            return _blocked_probe_report(
                project_dir.name,
                f"Seeded-defect pattern not found in {probe_cfg.relative_file}",
            )

        probe_env = _build_probe_env(isolated_dir)
        base_mtime = time.time()

        log_progress(f"  [probe:{project_dir.name}] step 1/3: clean baseline ...")
        baseline = run_fail_closed(
            probe_cfg.test_command, isolated_dir, timeout_s=timeout_s, env_extra=probe_env
        )
        checks.append(
            ProbeCheckResult(
                check=ProbeCheckName.CLEAN_BASELINE_PASSES.value,
                ok=baseline.status is GateStatus.PASS,
                detail=(
                    f"{baseline.status.value} ({baseline.duration_ms:.1f}ms): {baseline.detail}"
                ),
            )
        )
        if baseline.status is GateStatus.BLOCKED:
            return _blocked_probe_report(
                project_dir.name, f"Baseline probe blocked: {baseline.detail}", checks=checks
            )

        mutated_content = original_content.replace(probe_cfg.old_text, probe_cfg.new_text, 1)
        iso_target.write_text(mutated_content, encoding=UTF8)
        mutated_mtime = base_mtime + PROBE_MUTATION_MTIME_STEP_S
        os.utime(iso_target, (mutated_mtime, mutated_mtime))
        log_progress(f"  [probe:{project_dir.name}] step 2/3: seeded defect injected ...")
        mutated = run_fail_closed(
            probe_cfg.test_command, isolated_dir, timeout_s=timeout_s, env_extra=probe_env
        )
        defect_caught = mutated.status is GateStatus.FAIL
        checks.append(
            ProbeCheckResult(
                check=ProbeCheckName.SEEDED_DEFECT_CAUGHT.value,
                ok=defect_caught,
                detail=(
                    f"Gate rejected seeded defect ({mutated.duration_ms:.1f}ms)"
                    if defect_caught
                    else f"VACUOUS GATE: test suite passed despite defect ({mutated.detail})"
                ),
            )
        )

        iso_target.write_text(original_content, encoding=UTF8)
        reverted_mtime = base_mtime + PROBE_REVERT_MTIME_STEP_S
        os.utime(iso_target, (reverted_mtime, reverted_mtime))
        log_progress(f"  [probe:{project_dir.name}] step 3/3: reverted clean recovery ...")
        reverted = run_fail_closed(
            probe_cfg.test_command, isolated_dir, timeout_s=timeout_s, env_extra=probe_env
        )
        checks.append(
            ProbeCheckResult(
                check=ProbeCheckName.REVERTED_CLEAN_PASSES.value,
                ok=reverted.status is GateStatus.PASS,
                detail=(
                    f"{reverted.status.value} ({reverted.duration_ms:.1f}ms): {reverted.detail}"
                ),
            )
        )

    host_sha_after = sha256_file(host_target)
    checks.append(
        ProbeCheckResult(
            check=ProbeCheckName.HOST_WORKTREE_UNTOUCHED.value,
            ok=host_sha_before == host_sha_after,
            detail=f"sha256 unchanged ({host_sha_before})",
        )
    )

    accepted = all(check["ok"] for check in checks)
    return ProbeReport(
        template=project_dir.name,
        probe_file=probe_cfg.relative_file,
        isolated_workspace=True,
        accepted=accepted,
        exit_code=int(ExitCode.ACCEPTED if accepted else ExitCode.REJECTED),
        status=(GateStatus.PASS if accepted else GateStatus.FAIL).value,
        detail=(
            "Falsifiability proven: PASS (clean) -> FAIL (mutated) -> PASS (reverted)"
            if accepted
            else "Falsifiability probe failed"
        ),
        checks=checks,
    )
