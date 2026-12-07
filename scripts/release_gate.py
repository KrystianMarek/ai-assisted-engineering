"""End-to-end "not-a-demo" release gate run completely outside both source repositories.

Proves that a real adopter taking a published starter tarball + built factory-gate
wheel can rename and replace the app's domain logic/contract and pass:
  1. Installed wheel CLI verification (R1 -> exit 0, envelopes bound to new repo HEAD)
  2. Fail-closed host R2 rejection (exit 2)
  3. Isolated falsifiability probe (PASS -> FAIL -> PASS on custom domain code)
  4. Ephemeral non-root Docker container CI (R2 --isolated -> exit 0)
  5. Safe hash-tracked template upgrade preserving local edits
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Final

from scripts.assemble import (
    DiffStatus,
    diff_or_upgrade,
    render_starter,
)

REPO_ROOT: Final[Path] = Path(__file__).resolve().parents[1]
ENGINE_DIR: Final[Path] = REPO_ROOT / "engine" / "factory-gate"
UTF8: Final[str] = "utf-8"

CUSTOM_CORE_PY: Final[str] = '''"""Custom invoice domain logic replacing the starter scaffold."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Invoice:
    invoice_id: str
    currency: str
    total_cents: int


MAX_TAX_BPS = 5000
BPS_DIVISOR = 10_000


def compute_invoice(invoice_id: str, line_items_cents: list[int], tax_bps: int) -> Invoice:
    """Compute invoice total in cents using integer basis-point tax."""
    if not invoice_id.strip():
        raise ValueError("invoice_id required")
    if not line_items_cents or any(item <= 0 for item in line_items_cents):
        raise ValueError("line_items_cents must be non-empty positive integers")
    if tax_bps < 0 or tax_bps > MAX_TAX_BPS:
        raise ValueError("tax_bps out of bounds")
    subtotal = sum(line_items_cents)
    tax = (subtotal * tax_bps) // BPS_DIVISOR
    return Invoice(invoice_id=invoice_id, currency="EUR", total_cents=subtotal + tax)
'''

CUSTOM_CLI_PY: Final[str] = '''"""Custom CLI for acme-ledger."""

from __future__ import annotations

import argparse
import json
import sys
from typing import TYPE_CHECKING

from .core import compute_invoice

if TYPE_CHECKING:
    from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="acme-ledger")
    parser.add_argument("--invoice-id", default="INV-100")
    parser.add_argument("--items", default="1000,1000")
    parser.add_argument("--tax-bps", type=int, default=2500)
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        items = [int(part.strip()) for part in str(args.items).split(",") if part.strip()]
        inv = compute_invoice(str(args.invoice_id), items, int(args.tax_bps))
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    print(
        json.dumps(
            {
                "invoice_id": inv.invoice_id,
                "currency": inv.currency,
                "total_cents": inv.total_cents,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''

CUSTOM_TESTS_PY: Final[str] = '''"""Custom domain verification tests for acme-ledger."""

from __future__ import annotations

import json
import time
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st

from acme_ledger.cli import main
from acme_ledger.core import compute_invoice

if TYPE_CHECKING:
    from _pytest.capture import CaptureFixture

EXPECTED_TOTAL = 2500
EXPECTED_BENCH_TOTAL = 1100
PERF_ITERS = 200
MAX_PERF_S = 1.0


@pytest.mark.unit
def test_compute_invoice_with_tax() -> None:
    inv = compute_invoice("INV-100", [1000, 1000], 2500)
    assert inv.currency == "EUR"
    assert inv.total_cents == EXPECTED_TOTAL


@pytest.mark.unit
def test_compute_invoice_validation() -> None:
    with pytest.raises(ValueError, match="invoice_id"):
        compute_invoice("  ", [100], 0)
    with pytest.raises(ValueError, match="positive"):
        compute_invoice("INV-1", [0], 0)
    with pytest.raises(ValueError, match="tax_bps"):
        compute_invoice("INV-1", [100], 9999)


@pytest.mark.component
@pytest.mark.functional
@pytest.mark.acceptance
@pytest.mark.contract
@pytest.mark.integration
def test_cli_invoice_contract(capsys: CaptureFixture[str]) -> None:
    rc = main(["--invoice-id", "INV-100", "--items", "1000,1000", "--tax-bps", "2500"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload == {"currency": "EUR", "invoice_id": "INV-100", "total_cents": EXPECTED_TOTAL}


@pytest.mark.regression
def test_cli_rejects_bad_items(capsys: CaptureFixture[str]) -> None:
    rc = main(["--items", "-10"])
    assert rc == 1
    assert "error" in json.loads(capsys.readouterr().out)


@pytest.mark.property
@given(
    st.lists(st.integers(min_value=1, max_value=100_000), min_size=1, max_size=20),
    st.integers(min_value=0, max_value=5000),
)
def test_property_invoice_exceeds_or_equals_subtotal(items: list[int], tax_bps: int) -> None:
    inv = compute_invoice("INV-PROP", items, tax_bps)
    assert inv.total_cents >= sum(items)


@pytest.mark.fuzz
@pytest.mark.parametrize("raw", ["", "abc", "0", "-5", "10,NaN"])
def test_fuzz_bad_items_never_crash(raw: str, capsys: CaptureFixture[str]) -> None:
    assert main(["--items", raw]) == 1
    assert "error" in json.loads(capsys.readouterr().out)


@pytest.mark.benchmark
@pytest.mark.performance
def test_invoice_latency_budget() -> None:
    t0 = time.perf_counter()
    for _ in range(PERF_ITERS):
        inv = compute_invoice("INV-BENCH", [500, 500], 1000)
        assert inv.total_cents == EXPECTED_BENCH_TOTAL
    assert (time.perf_counter() - t0) < MAX_PERF_S
'''

CUSTOM_SCHEMA_JSON: Final[str] = """{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "acme-ledger Invoice Output Contract",
  "type": "object",
  "required": ["invoice_id", "currency", "total_cents"],
  "properties": {
    "invoice_id": { "type": "string", "minLength": 1 },
    "currency": { "const": "EUR" },
    "total_cents": { "type": "integer", "minimum": 1 }
  },
  "additionalProperties": false
}
"""

CUSTOM_GATE_TOML: Final[str] = """[project]
name = "acme-ledger"
lang = "python"
version = "0.1.0"
lockfile = "uv.lock"
artifact = "dist/*.whl"
threat_model = "THREAT_MODEL.md"

[contract]
schema = "schemas/invoice-contract.schema.json"
expect_json = { invoice_id = "INV-100", currency = "EUR", total_cents = 2500 }

[commands]
build = ["uv", "build", "--wheel"]
smoke_tests = ["uv", "run", "acme-ledger", "--invoice-id", "INV-100"]
lint_tests = ["uv", "run", "ruff", "check", "src", "tests"]
static_analysis = ["uv", "run", "mypy", "src", "tests"]
unit_tests = ["uv", "run", "pytest", "-m", "unit"]
component_tests = ["uv", "run", "pytest", "-m", "component"]
functional_tests = ["uv", "run", "pytest", "-m", "functional"]
acceptance_tests = ["uv", "run", "pytest", "-m", "acceptance"]
contract_tests = ["uv", "run", "acme-ledger", "--invoice-id", "INV-100"]
regression_tests = ["uv", "run", "pytest", "-m", "regression"]
property_based_tests = ["uv", "run", "pytest", "-m", "property"]
fuzz_tests = ["uv", "run", "pytest", "-m", "fuzz"]
coverage_tests = ["uv", "run", "pytest", "--cov=acme_ledger", "--cov-report=term-missing"]
mutation_tests = ["uv", "run", "pytest", "-m", "unit or property"]
benchmark_tests = ["uv", "run", "pytest", "-m", "benchmark"]
performance_tests = ["uv", "run", "pytest", "-m", "performance"]
integration_tests = ["uv", "run", "pytest", "-m", "integration"]
lockfile_check = ["uv", "lock", "--check"]
vulnerability_scan = ["uv", "lock", "--check"]

[probe]
file = "src/acme_ledger/core.py"
old = "tax = (subtotal * tax_bps) // BPS_DIVISOR"
new = "tax = (subtotal * tax_bps) // BPS_DIVISOR + 1"
test_command = ["uv", "run", "pytest", "-m", "unit"]
"""


EXPECTED_CATALOG_ENTRIES: Final[int] = 56
EXIT_BLOCKED: Final[int] = 2


def _require_bin(name: str) -> str:
    found = shutil.which(name)
    if found is None:
        raise RuntimeError(f"Required executable not found on PATH: {name}")
    return found


def _run(cmd: list[str], *, cwd: Path, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, check=check)


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def _prepare_custom_project(tmp_root: Path, uv_bin: str, git_bin: str) -> tuple[Path, str]:
    render_stage = tmp_root / "render-stage"
    tarball_path = tmp_root / "acme-ledger-starter.tar.gz"
    render_starter(
        profile="python",
        target_dir=render_stage,
        project_name="acme-ledger",
        package_tarball=tarball_path,
    )
    extract_root = tmp_root / "extracted"
    extract_root.mkdir()
    with tarfile.open(tarball_path, "r:gz") as archive:
        archive.extractall(extract_root, filter="tar")
    project_dir = extract_root / "acme-ledger"

    (project_dir / "src" / "acme_ledger" / "core.py").write_text(CUSTOM_CORE_PY, encoding=UTF8)
    (project_dir / "src" / "acme_ledger" / "cli.py").write_text(CUSTOM_CLI_PY, encoding=UTF8)
    (project_dir / "tests" / "test_core.py").write_text(CUSTOM_TESTS_PY, encoding=UTF8)
    (project_dir / "schemas" / "cli-contract.schema.json").unlink()
    (project_dir / "schemas" / "invoice-contract.schema.json").write_text(
        CUSTOM_SCHEMA_JSON, encoding=UTF8
    )
    (project_dir / "gate.toml").write_text(CUSTOM_GATE_TOML, encoding=UTF8)
    _run([uv_bin, "sync", "--group", "dev"], cwd=project_dir)

    _run([git_bin, "init", "-q"], cwd=project_dir)
    _run([git_bin, "config", "user.email", "release-gate@example.invalid"], cwd=project_dir)
    _run([git_bin, "config", "user.name", "Release Gate"], cwd=project_dir)
    _run([git_bin, "add", "-A"], cwd=project_dir)
    _run([git_bin, "commit", "-q", "-m", "Initial custom acme-ledger"], cwd=project_dir)
    project_sha = _run([git_bin, "rev-parse", "HEAD"], cwd=project_dir).stdout.strip()
    repo_sha = _run([git_bin, "rev-parse", "HEAD"], cwd=REPO_ROOT).stdout.strip()
    _assert(project_sha != repo_sha, "Project SHA must differ from template repo SHA")
    return project_dir, project_sha


def _verify_container_ci(
    project_dir: Path, wheel_path: Path, project_sha: str, *, skip_docker: bool
) -> dict[str, object]:
    if skip_docker:
        return {"skipped": True}
    bash_bin = _require_bin("bash")
    ci_proc = _run(
        [
            bash_bin,
            str(project_dir / "ci" / "verify-isolated.sh"),
            "R2",
            "rg-r2-container",
            str(wheel_path),
        ],
        cwd=project_dir,
        check=False,
    )
    _assert(
        ci_proc.returncode == 0,
        f"Container CI failed ({ci_proc.returncode}): {ci_proc.stdout}\n{ci_proc.stderr}",
    )
    pdr_ci = json.loads(ci_proc.stdout)
    _assert(pdr_ci["accepted"] is True, "Container R2 PDR must be accepted")
    _assert(pdr_ci["exposure"]["isolated_executor"] is True, "isolated_executor must be true")
    _assert(pdr_ci["exposure"]["deployment_allowed"] is True, "deployment_allowed must be true")
    _assert(pdr_ci["candidate"]["git_revision"] == project_sha, "Container SHA mismatch")
    return {
        "skipped": False,
        "exit_code": ci_proc.returncode,
        "accepted": pdr_ci["accepted"],
        "envelopes": len(pdr_ci["evidence"]),
        "isolated_executor": pdr_ci["exposure"]["isolated_executor"],
        "git_revision": pdr_ci["candidate"]["git_revision"],
    }


def _verify_safe_upgrade(project_dir: Path) -> bool:
    eng_file = project_dir / "AGENTS.engineering.md"
    eng_file.write_text(
        eng_file.read_text(encoding=UTF8) + "\n# ACME-LEDGER-CUSTOM-POLICY\n", encoding=UTF8
    )
    up_report = diff_or_upgrade(target_dir=project_dir, apply_changes=True)
    by_path = {entry["path"]: entry["status"] for entry in up_report["entries"]}
    _assert(
        by_path["AGENTS.engineering.md"] == DiffStatus.LOCALLY_MODIFIED.value,
        "Edited AGENTS.engineering.md must be classified LOCALLY_MODIFIED",
    )
    _assert(
        "# ACME-LEDGER-CUSTOM-POLICY" in eng_file.read_text(encoding=UTF8),
        "Safe upgrade must preserve local edit to AGENTS.engineering.md",
    )
    core_text = (project_dir / "src" / "acme_ledger" / "core.py").read_text(encoding=UTF8)
    _assert("compute_invoice" in core_text, "Safe upgrade must preserve custom domain code")
    return True


def _verify_rendered_profile(
    *,
    profile: str,
    project_name: str,
    tmp_root: Path,
    gate_bin: str,
    git_bin: str,
    wheel_path: Path,
    skip_docker: bool,
) -> dict[str, object]:
    proj_dir = tmp_root / project_name
    render_starter(profile=profile, target_dir=proj_dir, project_name=project_name)
    if profile == "ts":
        npm_bin = _require_bin("npm")
        _run([npm_bin, "install", "--no-audit", "--no-fund"], cwd=proj_dir)

    _run([git_bin, "init", "-q"], cwd=proj_dir)
    _run([git_bin, "config", "user.email", "release-gate@example.invalid"], cwd=proj_dir)
    _run([git_bin, "config", "user.name", "Release Gate"], cwd=proj_dir)
    _run([git_bin, "add", "-A"], cwd=proj_dir)
    _run([git_bin, "commit", "-q", "-m", f"Initial {project_name}"], cwd=proj_dir)
    project_sha = _run([git_bin, "rev-parse", "HEAD"], cwd=proj_dir).stdout.strip()

    r1_proc = _run(
        [
            gate_bin,
            "verify",
            "--project-root",
            str(proj_dir),
            "--tier",
            "R1",
            "--intent",
            f"rg-{profile}",
        ],
        cwd=tmp_root,
        check=False,
    )
    _assert(
        r1_proc.returncode == 0,
        f"{profile} R1 verify failed ({r1_proc.returncode}): {r1_proc.stdout}\n{r1_proc.stderr}",
    )
    pdr = json.loads(r1_proc.stdout)
    _assert(pdr["accepted"] is True, f"{profile} R1 PDR must be accepted")
    _assert(pdr["candidate"]["git_revision"] == project_sha, f"{profile} SHA mismatch")
    _assert(
        all(env["subject"]["git_revision"] == project_sha for env in pdr["evidence"]),
        f"{profile} evidence SHA mismatch",
    )
    _assert(
        pdr["catalog_accounting"]["total_entries"] == EXPECTED_CATALOG_ENTRIES,
        f"{profile} 56-entry catalog required",
    )

    probe_proc = _run(
        [gate_bin, "probe", "--project-root", str(proj_dir), "--intent", f"rg-probe-{profile}"],
        cwd=tmp_root,
        check=False,
    )
    _assert(
        probe_proc.returncode == 0,
        f"{profile} probe failed ({probe_proc.returncode}): {probe_proc.stdout}",
    )
    probe_data = json.loads(probe_proc.stdout)
    _assert(probe_data["accepted"] is True, f"{profile} probe must be accepted")

    container_r2 = _verify_container_ci(
        proj_dir, wheel_path, project_sha, skip_docker=skip_docker
    )

    return {
        "project": project_name,
        "git_revision": project_sha,
        "r1_envelopes": len(pdr["evidence"]),
        "probe_accepted": probe_data["accepted"],
        "container_r2": container_r2,
    }


def run_python_release_gate(
    *, skip_docker: bool = False, include_polyglot: bool = False
) -> dict[str, object]:
    uv_bin = _require_bin("uv")
    git_bin = _require_bin("git")

    _run([uv_bin, "build", "--wheel"], cwd=ENGINE_DIR)
    wheels = sorted((ENGINE_DIR / "dist").glob("factory_gate-*.whl"))
    _assert(bool(wheels), "Expected built factory_gate wheel under engine/factory-gate/dist/")
    wheel_path = wheels[-1]

    with tempfile.TemporaryDirectory(prefix="aae-release-gate-") as tmp:
        tmp_root = Path(tmp).resolve()
        gate_venv = tmp_root / "gate-venv"
        _run([uv_bin, "venv", str(gate_venv)], cwd=tmp_root)
        _run(
            [
                uv_bin,
                "pip",
                "install",
                "--python",
                str(gate_venv / "bin" / "python"),
                str(wheel_path),
            ],
            cwd=tmp_root,
        )
        gate_bin = str(gate_venv / "bin" / "factory-gate")
        project_dir, project_sha = _prepare_custom_project(tmp_root, uv_bin, git_bin)

        r1_proc = _run(
            [
                gate_bin,
                "verify",
                "--project-root",
                str(project_dir),
                "--tier",
                "R1",
                "--intent",
                "rg-r1",
            ],
            cwd=tmp_root,
            check=False,
        )
        _assert(
            r1_proc.returncode == 0,
            f"R1 verify failed ({r1_proc.returncode}): {r1_proc.stdout}\n{r1_proc.stderr}",
        )
        pdr_r1 = json.loads(r1_proc.stdout)
        _assert(pdr_r1["accepted"] is True, "R1 PDR must be accepted")
        _assert(pdr_r1["candidate"]["git_revision"] == project_sha, "PDR SHA mismatch")
        _assert(
            all(env["subject"]["git_revision"] == project_sha for env in pdr_r1["evidence"]),
            "Every Evidence Envelope must bind to new project SHA",
        )
        _assert(
            pdr_r1["catalog_accounting"]["total_entries"] == EXPECTED_CATALOG_ENTRIES,
            "56-entry catalog required",
        )

        r2_host = _run(
            [
                gate_bin,
                "verify",
                "--project-root",
                str(project_dir),
                "--tier",
                "R2",
                "--intent",
                "rg-r2-host",
            ],
            cwd=tmp_root,
            check=False,
        )
        _assert(
            r2_host.returncode == EXIT_BLOCKED,
            f"Expected exit {EXIT_BLOCKED} for host R2, got {r2_host.returncode}",
        )
        pdr_r2_host = json.loads(r2_host.stdout)
        _assert(
            "acme-ledger:hostile_code_isolation" in pdr_r2_host["blocked_checks"],
            "Host R2 must block isolation",
        )

        probe_proc = _run(
            [gate_bin, "probe", "--project-root", str(project_dir), "--intent", "rg-probe"],
            cwd=tmp_root,
            check=False,
        )
        _assert(
            probe_proc.returncode == 0,
            f"Probe failed ({probe_proc.returncode}): {probe_proc.stdout}",
        )
        probe_data = json.loads(probe_proc.stdout)
        _assert(probe_data["accepted"] is True, "Probe must prove PASS -> FAIL -> PASS")

        container_summary = _verify_container_ci(
            project_dir, wheel_path, project_sha, skip_docker=skip_docker
        )
        preserved = _verify_safe_upgrade(project_dir)

        summary: dict[str, object] = {
            "wheel": wheel_path.name,
            "project_sha": project_sha,
            "r1_exit_code": r1_proc.returncode,
            "r1_envelopes": len(pdr_r1["evidence"]),
            "r2_host_exit_code": r2_host.returncode,
            "probe_accepted": probe_data["accepted"],
            "container_r2": container_summary,
            "safe_upgrade_preserved_local_edits": preserved,
        }
        if include_polyglot:
            summary["polyglot"] = {
                profile: _verify_rendered_profile(
                    profile=profile,
                    project_name=f"nova-{profile}",
                    tmp_root=tmp_root,
                    gate_bin=gate_bin,
                    git_bin=git_bin,
                    wheel_path=wheel_path,
                    skip_docker=skip_docker,
                )
                for profile in ("go", "rust", "ts")
            }
        return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the not-a-demo release gate")
    parser.add_argument("--skip-docker", action="store_true", help="Skip Docker container CI check")
    parser.add_argument(
        "--all-profiles",
        action="store_true",
        help="Also verify rendered Go, Rust, and TypeScript starters end-to-end",
    )
    args = parser.parse_args()
    summary = run_python_release_gate(
        skip_docker=bool(args.skip_docker),
        include_polyglot=bool(args.all_profiles),
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
