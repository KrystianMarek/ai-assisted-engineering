"""Unit & integration tests for the generalized installable factory-gate engine."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from typing import TYPE_CHECKING

from factory_gate.cli import discover_targets, main
from factory_gate.envelope import load_schema_validator
from factory_gate.models import (
    EXPECTED_FACTORY_EXTENSIONS,
    EXPECTED_POTETO_ENTRIES,
    EXPECTED_TOTAL_ENTRIES,
    Classification,
    ExitCode,
    GateStatus,
    RiskTier,
    SchemaFile,
)
from factory_gate.policy import load_bundled_policy, load_policy
from factory_gate.probe import run_falsifiability_probe
from factory_gate.runner import run_fail_closed
from factory_gate.security import redact_text, scan_directory_for_secrets, validate_configs
from factory_gate.verifier import resolve_artifact_path, validate_project_contract

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_bundled_policy_has_complete_56_entry_catalog() -> None:
    policy = load_bundled_policy()
    acct = policy.accounting(RiskTier.R1)
    assert acct["total_entries"] == EXPECTED_TOTAL_ENTRIES
    assert acct["poteto_diagram_entries"] == EXPECTED_POTETO_ENTRIES
    assert acct["factory_extensions"] == EXPECTED_FACTORY_EXTENSIONS
    assert (
        acct["required_count"] + acct["advisory_count"] + acct["not_applicable_count"]
        == EXPECTED_TOTAL_ENTRIES
    )


def test_bundled_schemas_load_from_package_resources() -> None:
    for schema_file in SchemaFile:
        validator = load_schema_validator(schema_file)
        assert isinstance(validator.schema, dict)
        assert validator.schema["type"] == "object"


def test_missing_tool_fails_closed_as_blocked(tmp_path: Path) -> None:
    res = run_fail_closed(["definitely-not-installed-binary-xyz"], tmp_path)
    assert res.status is GateStatus.BLOCKED
    assert res.exit_code is ExitCode.BLOCKED
    assert res.classification is Classification.MISSING_TOOL


def test_pytest_empty_suite_fails_closed_as_blocked(tmp_path: Path) -> None:
    res = run_fail_closed(
        [sys.executable, "-c", "import sys; sys.exit(5)"],
        tmp_path,
        trap_pytest_empty=True,
    )
    assert res.status is GateStatus.BLOCKED
    assert res.exit_code is ExitCode.BLOCKED
    assert res.classification is Classification.VACUOUS_EMPTY_SUITE


def test_secret_redaction_and_directory_scan(tmp_path: Path) -> None:
    fake_aws = "AKIA" + "0123456789ABCDEF"
    redacted, count = redact_text(f"token={fake_aws}")
    assert count == 1
    assert fake_aws not in redacted

    (tmp_path / "leak.txt").write_text(f"key = {fake_aws}\n", encoding="utf-8")
    findings = scan_directory_for_secrets(tmp_path)
    assert len(findings) == 1
    assert findings[0]["rule"] == "aws_access_key"


def test_resolve_artifact_path_supports_exact_and_glob(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    wheel = dist / "acme_widget-0.3.0-py3-none-any.whl"
    wheel.write_bytes(b"wheel-bytes")

    assert resolve_artifact_path(tmp_path, "dist/*.whl") == wheel
    assert resolve_artifact_path(tmp_path, "dist/acme_widget-0.3.0-py3-none-any.whl") == wheel
    assert resolve_artifact_path(tmp_path, "dist/*.tar.gz") is None


def test_project_driven_contract_validation_without_budgetcalc(tmp_path: Path) -> None:
    # 1. Pure exit-0 contract (no [contract] schema or expect_json)
    ok, msg = validate_project_contract(
        payload_text="plain text ok\n",
        project_dir=tmp_path,
        schema_rel=None,
        expect_json={},
    )
    assert ok is True
    assert "0" in msg

    # 2. Custom project JSON schema + expect_json for a completely different domain
    schema_path = tmp_path / "widget.schema.json"
    schema_path.write_text(
        json.dumps(
            {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "type": "object",
                "required": ["widget", "count"],
                "properties": {
                    "widget": {"type": "string"},
                    "count": {"type": "integer", "minimum": 1},
                },
            }
        ),
        encoding="utf-8",
    )
    ok_custom, _ = validate_project_contract(
        payload_text='{"widget": "sprocket", "count": 42}\n',
        project_dir=tmp_path,
        schema_rel="widget.schema.json",
        expect_json={"widget": "sprocket", "count": 42},
    )
    assert ok_custom is True

    bad_custom, bad_msg = validate_project_contract(
        payload_text='{"widget": "sprocket", "count": 99}\n',
        project_dir=tmp_path,
        schema_rel="widget.schema.json",
        expect_json={"widget": "sprocket", "count": 42},
    )
    assert bad_custom is False
    assert "count" in bad_msg


def _make_standalone_project(project_dir: Path) -> str:
    """Create a minimal git-tracked standalone project unrelated to budgetcalc."""
    project_dir.mkdir(parents=True, exist_ok=True)
    (project_dir / "src").mkdir()
    (project_dir / "src" / "widget.py").write_text(
        "def double(x: int) -> int:\n    return x * 2\n",
        encoding="utf-8",
    )
    (project_dir / "test_widget.py").write_text(
        "from src.widget import double\nassert double(21) == 42\nprint('TOTAL 10 0 100%')\n",
        encoding="utf-8",
    )
    (project_dir / "uv.lock").write_text(
        'version = 1\n[[package]]\nname = "acme-widget"\nversion = "0.5.0"\n',
        encoding="utf-8",
    )
    (project_dir / "THREAT_MODEL.md").write_text(
        "# Threat Model\n\n" + ("Detailed threat model boundaries and mitigations. " * 6) + "\n",
        encoding="utf-8",
    )
    py = sys.executable
    build_script = (
        "import pathlib; d = pathlib.Path('dist'); d.mkdir(exist_ok=True); "
        "(d / 'acme_widget-0.5.0-py3-none-any.whl').write_bytes(b'acme-wheel')"
    )
    contract_script = 'import json; print(json.dumps({"service": "acme-widget", "healthy": True}))'
    ok_cmd = [py, "test_widget.py"]
    gate_toml = f"""
[project]
name = "acme-widget"
lang = "python"
version = "0.5.0"
lockfile = "uv.lock"
artifact = "dist/*.whl"
threat_model = "THREAT_MODEL.md"

[contract]
expect_json = {{ service = "acme-widget", healthy = true }}

[commands]
build = [{py!r}, "-c", {build_script!r}]
smoke_tests = [{py!r}, "-c", {contract_script!r}]
lint_tests = {ok_cmd!r}
static_analysis = {ok_cmd!r}
unit_tests = {ok_cmd!r}
component_tests = {ok_cmd!r}
functional_tests = {ok_cmd!r}
acceptance_tests = {ok_cmd!r}
contract_tests = [{py!r}, "-c", {contract_script!r}]
regression_tests = {ok_cmd!r}
property_based_tests = {ok_cmd!r}
fuzz_tests = {ok_cmd!r}
coverage_tests = {ok_cmd!r}
mutation_tests = {ok_cmd!r}
benchmark_tests = {ok_cmd!r}
performance_tests = {ok_cmd!r}
integration_tests = {ok_cmd!r}
lockfile_check = [{py!r}, "-c", "print('lock ok')"]
vulnerability_scan = [{py!r}, "-c", "print('vuln ok')"]

[probe]
file = "src/widget.py"
old = "return x * 2"
new = "return x * 3"
test_command = {ok_cmd!r}
"""
    (project_dir / "gate.toml").write_text(gate_toml.strip() + "\n", encoding="utf-8")

    git_bin = shutil.which("git")
    assert git_bin is not None
    subprocess.run([git_bin, "init", "-q"], cwd=project_dir, check=True)
    subprocess.run(
        [git_bin, "config", "user.email", "test@example.invalid"], cwd=project_dir, check=True
    )
    subprocess.run([git_bin, "config", "user.name", "Test User"], cwd=project_dir, check=True)
    subprocess.run([git_bin, "add", "-A"], cwd=project_dir, check=True)
    subprocess.run([git_bin, "commit", "-q", "-m", "initial widget"], cwd=project_dir, check=True)
    rev = subprocess.run(
        [git_bin, "rev-parse", "HEAD"],
        cwd=project_dir,
        check=True,
        capture_output=True,
        text=True,
    )
    return rev.stdout.strip()


def test_standalone_project_verify_binds_own_git_revision_and_probe(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project_dir = tmp_path / "acme-widget"
    expected_sha = _make_standalone_project(project_dir)

    assert discover_targets(project_dir, "all") == [project_dir.resolve()]
    acct = load_policy(project_root=project_dir).accounting(RiskTier.R1)
    assert acct["total_entries"] == EXPECTED_TOTAL_ENTRIES
    ok_cfg, errs, checked = validate_configs(project_dir)
    assert ok_cfg is True
    assert errs == []
    assert checked >= 1

    # R1 verify binds envelopes & PDR to acme-widget's own git revision
    rc = main(["verify", "--project-root", str(project_dir), "--tier", "R1", "--intent", "test-1"])
    assert rc == int(ExitCode.ACCEPTED)
    pdr = json.loads(capsys.readouterr().out)
    assert pdr["accepted"] is True
    assert pdr["candidate"]["git_revision"] == expected_sha
    assert pdr["candidate"]["templates"] == ["acme-widget"]
    assert all(env["subject"]["git_revision"] == expected_sha for env in pdr["evidence"])

    # R2 without --isolated fails closed with exit 2
    rc_r2 = main(
        ["verify", "--project-root", str(project_dir), "--tier", "R2", "--intent", "test-2"]
    )
    assert rc_r2 == int(ExitCode.BLOCKED)
    pdr_r2 = json.loads(capsys.readouterr().out)
    assert pdr_r2["accepted"] is False
    assert "acme-widget:hostile_code_isolation" in pdr_r2["blocked_checks"]

    # Isolated falsifiability probe catches defect and leaves host file untouched
    probe = run_falsifiability_probe(project_dir)
    assert probe["accepted"] is True
    assert probe["exit_code"] == int(ExitCode.ACCEPTED)
    assert all(check["ok"] for check in probe["checks"])
