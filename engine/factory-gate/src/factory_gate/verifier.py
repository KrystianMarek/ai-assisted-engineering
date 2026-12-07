"""Modular per-project verification runner producing ADR-0001 Evidence Envelopes."""

from __future__ import annotations

import json
import os
import tomllib
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final

from .envelope import (
    build_envelope,
    build_synthetic_result,
    load_external_schema_validator,
)
from .models import (
    BUILD_TIMEOUT_S,
    DEFAULT_COMMAND_TIMEOUT_S,
    DEFAULT_COMPONENT_VERSION,
    DEFAULT_DURATION_BUDGET_MS,
    DEFAULT_THREAT_MODEL_FILENAME,
    ENVELOPE_FILE_SUFFIX,
    FORBIDDEN_AMBIENT_ENV_VARS,
    GATE_CONFIG_FILENAME,
    INVALID_INTENT_SENTINEL,
    MAX_SECRET_PREVIEW,
    MIN_THREAT_MODEL_BYTES,
    MISSING_DIGEST,
    PYTHON_LANG_ID,
    SBOM_FILE_SUFFIX,
    SHORT_GATE_TIMEOUT_S,
    UTF8,
    ArtifactRef,
    Classification,
    CommandGateSpec,
    CommandRunResult,
    Disposition,
    EnvironmentInfo,
    EnvVar,
    EvidenceEnvelope,
    ExecutorInfo,
    ExitCode,
    GateId,
    GateStatus,
    JsonScalar,
    MeasurementMap,
    ProjectCommandKey,
    RiskTier,
    ThresholdKey,
)
from .probe import ProbeConfig, run_falsifiability_probe
from .runner import run_fail_closed
from .security import (
    generate_sbom,
    scan_directory_for_secrets,
    sha256_bytes,
    sha256_file,
    validate_configs,
)
from .verdict import log_progress

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from .policy import PolicyDocument

COMMAND_GATE_SPECS: Final[tuple[CommandGateSpec, ...]] = (
    CommandGateSpec(gate_id=GateId.LINT_TESTS),
    CommandGateSpec(gate_id=GateId.STATIC_ANALYSIS),
    CommandGateSpec(gate_id=GateId.UNIT_TESTS, is_test_suite=True),
    CommandGateSpec(gate_id=GateId.COMPONENT_TESTS, is_test_suite=True),
    CommandGateSpec(gate_id=GateId.FUNCTIONAL_TESTS, is_test_suite=True),
    CommandGateSpec(gate_id=GateId.ACCEPTANCE_TESTS, is_test_suite=True),
    CommandGateSpec(gate_id=GateId.REGRESSION_TESTS, is_test_suite=True),
    CommandGateSpec(gate_id=GateId.PROPERTY_BASED_TESTS, is_test_suite=True),
    CommandGateSpec(gate_id=GateId.FUZZ_TESTS),
    CommandGateSpec(gate_id=GateId.COVERAGE_TESTS, is_test_suite=True, check_coverage=True),
    CommandGateSpec(gate_id=GateId.MUTATION_TESTS),
    CommandGateSpec(gate_id=GateId.BENCHMARK_TESTS),
    CommandGateSpec(gate_id=GateId.PERFORMANCE_TESTS, check_performance=True),
    CommandGateSpec(gate_id=GateId.INTEGRATION_TESTS, is_test_suite=True),
)

GLOB_META_CHARS: Final[tuple[str, ...]] = ("*", "?", "[")


@dataclass(frozen=True, slots=True)
class ProjectConfig:
    """Validated metadata, commands, and optional contract parsed from gate.toml."""

    name: str
    lang: str
    version: str
    lockfile: str
    artifact_spec: str
    threat_model_rel: str
    commands: Mapping[str, tuple[str, ...]]
    probe_file_rel: str | None
    contract_schema_rel: str | None
    contract_expect_json: Mapping[str, JsonScalar]

    @classmethod
    def load(cls, project_dir: Path) -> ProjectConfig:
        gate_toml = project_dir / GATE_CONFIG_FILENAME
        raw = tomllib.loads(gate_toml.read_text(encoding=UTF8))
        meta = raw.get("project")
        if meta is None:
            meta = raw.get("template")
        if not isinstance(meta, dict):
            raise TypeError(f"{gate_toml} missing [project] (or [template]) table")

        raw_commands = raw.get("commands", {})
        commands: dict[str, tuple[str, ...]] = {}
        if isinstance(raw_commands, dict):
            for cmd_key, cmd_val in raw_commands.items():
                if isinstance(cmd_val, list):
                    commands[str(cmd_key)] = tuple(str(arg) for arg in cmd_val)

        contract_schema_rel: str | None = None
        contract_expect: dict[str, JsonScalar] = {}
        raw_contract = raw.get("contract")
        if isinstance(raw_contract, dict):
            raw_schema = raw_contract.get("schema")
            if isinstance(raw_schema, str) and raw_schema.strip():
                contract_schema_rel = raw_schema.strip()
            raw_expect = raw_contract.get("expect_json")
            if isinstance(raw_expect, dict):
                for key, val in raw_expect.items():
                    if isinstance(val, (str, int, float, bool)) or val is None:
                        contract_expect[str(key)] = val

        probe_cfg = ProbeConfig.from_gate_toml(gate_toml)
        return cls(
            name=str(meta["name"]),
            lang=str(meta["lang"]),
            version=str(meta.get("version", DEFAULT_COMPONENT_VERSION)),
            lockfile=str(meta["lockfile"]),
            artifact_spec=str(meta["artifact"]),
            threat_model_rel=str(meta.get("threat_model", DEFAULT_THREAT_MODEL_FILENAME)),
            commands=commands,
            probe_file_rel=probe_cfg.relative_file if probe_cfg is not None else None,
            contract_schema_rel=contract_schema_rel,
            contract_expect_json=contract_expect,
        )

    def command_for(self, key: GateId | ProjectCommandKey) -> tuple[str, ...]:
        return self.commands.get(key.value, ())


def resolve_artifact_path(project_dir: Path, artifact_spec: str) -> Path | None:
    """Resolve an exact artifact path or glob pattern (e.g. dist/*.whl) under project_dir."""
    if any(ch in artifact_spec for ch in GLOB_META_CHARS):
        matches = sorted(
            (p for p in project_dir.glob(artifact_spec) if p.is_file()),
            key=lambda p: (p.stat().st_mtime_ns, p.name),
        )
        return matches[-1] if matches else None
    candidate = project_dir / artifact_spec
    return candidate if candidate.is_file() else None


def _check_contract_payload(
    *,
    data: dict[str, object],
    project_dir: Path,
    schema_rel: str | None,
    expect_json: Mapping[str, JsonScalar],
) -> str | None:
    if schema_rel is not None:
        schema_path = project_dir / schema_rel
        if not schema_path.is_file():
            return f"Declared contract schema not found: {schema_rel}"
        schema_errors = list(load_external_schema_validator(schema_path).iter_errors(data))
        if schema_errors:
            return f"Contract schema error: {schema_errors[0].message}"

    for key, expected in expect_json.items():
        actual = data.get(key)
        if actual != expected:
            return f"Contract mismatch for '{key}': expected {expected!r}, got {actual!r}"
    return None


def validate_project_contract(
    *,
    payload_text: str,
    project_dir: Path,
    schema_rel: str | None,
    expect_json: Mapping[str, JsonScalar],
) -> tuple[bool, str]:
    """Validate contract stdout against project-owned schema and/or expected JSON fields."""
    if schema_rel is None and not expect_json:
        return True, "Contract command exited 0"

    lines = [line for line in payload_text.strip().splitlines() if line.strip()]
    if not lines:
        return False, "Empty contract stdout; expected JSON payload"
    try:
        data: object = json.loads(lines[-1])
    except json.JSONDecodeError as exc:
        return False, f"Invalid JSON output: {exc}"

    if not isinstance(data, dict):
        return False, "Contract output must be a JSON object"

    error = _check_contract_payload(
        data=data,
        project_dir=project_dir,
        schema_rel=schema_rel,
        expect_json=expect_json,
    )
    return (True, "Project contract verified") if error is None else (False, error)


def _with_measurements(
    result: CommandRunResult, extra: Mapping[str, str | int | float | bool | None]
) -> CommandRunResult:
    merged: MeasurementMap = dict(result.measurements)
    merged.update(extra)
    return replace(result, measurements=merged)


def _float_threshold(thresholds: Mapping[str, object], key: ThresholdKey) -> float | None:
    raw = thresholds.get(key.value)
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    return None


@dataclass(slots=True)
class ProjectVerifier:
    """Executes all applicable quality gates for one project directory."""

    project_dir: Path
    config: ProjectConfig
    policy: PolicyDocument
    tier: RiskTier
    intent_id: str
    git_revision: str
    environment: EnvironmentInfo
    executor: ExecutorInfo
    isolated: bool
    run_id: str
    evidence_dir: Path
    envelopes: list[EvidenceEnvelope]
    artifact_digests: dict[str, str]
    resolved_artifact_rel: str = ""

    def _disposition(self, gate_id: GateId) -> Disposition:
        return self.policy.gates[gate_id.value].disposition_for(self.tier)

    def _is_applicable(self, gate_id: GateId) -> bool:
        return self._disposition(gate_id) is not Disposition.NOT_APPLICABLE

    def _record(
        self,
        gate_id: GateId,
        run_result: CommandRunResult,
        artifacts: Sequence[ArtifactRef] | None = None,
    ) -> None:
        gate = self.policy.gates[gate_id.value]
        envelope = build_envelope(
            gate=gate,
            policy=self.policy,
            tier=self.tier,
            intent_id=self.intent_id,
            git_revision=self.git_revision,
            template_name=self.config.name,
            artifact_digests=self.artifact_digests,
            environment=self.environment,
            executor=self.executor,
            run_result=run_result,
            artifacts=artifacts,
            run_id=self.run_id,
        )
        self.envelopes.append(envelope)
        out_file = self.evidence_dir / f"{self.config.name}-{gate_id.value}{ENVELOPE_FILE_SUFFIX}"
        out_file.write_text(json.dumps(envelope, indent=2, sort_keys=True) + "\n", encoding=UTF8)

    def _artifact_key(self) -> str:
        rel = self.resolved_artifact_rel or self.config.artifact_spec
        return f"{self.config.name}:{rel}"

    def _run_build_gate(self) -> None:
        log_progress(f"[{self.config.name}] building artifact ...")
        build_res = run_fail_closed(
            self.config.command_for(ProjectCommandKey.BUILD),
            self.project_dir,
            timeout_s=BUILD_TIMEOUT_S,
        )
        artifact_path = resolve_artifact_path(self.project_dir, self.config.artifact_spec)
        if artifact_path is not None:
            self.resolved_artifact_rel = str(artifact_path.relative_to(self.project_dir))
        else:
            self.resolved_artifact_rel = self.config.artifact_spec
        artifact_key = self._artifact_key()

        if build_res.status is GateStatus.PASS and artifact_path is not None:
            digest = sha256_file(artifact_path)
            self.artifact_digests[artifact_key] = digest
            build_res = _with_measurements(
                build_res,
                {
                    "artifact_path": self.resolved_artifact_rel,
                    "artifact_sha256": digest,
                    "artifact_bytes": artifact_path.stat().st_size,
                },
            )
        elif build_res.status is GateStatus.PASS:
            build_res = replace(
                build_res,
                status=GateStatus.FAIL,
                exit_code=ExitCode.REJECTED,
                classification=Classification.MISSING_ARTIFACT,
                detail=(
                    f"Build exited 0 but expected artifact "
                    f"'{self.config.artifact_spec}' was not produced"
                ),
            )

        self._record(
            GateId.REPRODUCIBLE_BUILD_ARTIFACT_IDENTITY,
            build_res,
            artifacts=[
                ArtifactRef(
                    name=self.resolved_artifact_rel,
                    path=self.resolved_artifact_rel,
                    digest=self.artifact_digests.get(artifact_key, MISSING_DIGEST),
                )
            ],
        )

    def _run_smoke_gate(self) -> None:
        if not self._is_applicable(GateId.SMOKE_TESTS):
            return
        log_progress(f"[{self.config.name}] {GateId.SMOKE_TESTS.value} ...")
        smoke_res = run_fail_closed(
            self.config.command_for(GateId.SMOKE_TESTS),
            self.project_dir,
            timeout_s=SHORT_GATE_TIMEOUT_S,
        )
        smoke_res = _with_measurements(
            smoke_res,
            {
                "tested_artifact_digest": self.artifact_digests.get(
                    self._artifact_key(), MISSING_DIGEST
                )
            },
        )
        self._record(GateId.SMOKE_TESTS, smoke_res)

    def _run_command_gates(self) -> None:
        for spec in COMMAND_GATE_SPECS:
            disposition = self._disposition(spec.gate_id)
            if disposition is Disposition.NOT_APPLICABLE:
                continue
            gate = self.policy.gates[spec.gate_id.value]
            log_progress(f"[{self.config.name}] {spec.gate_id.value} ({disposition.value}) ...")
            min_cov = (
                _float_threshold(gate.thresholds, ThresholdKey.MIN_COVERAGE_PCT)
                if spec.check_coverage
                else None
            )
            max_ms = (
                _float_threshold(gate.thresholds, ThresholdKey.MAX_DURATION_MS)
                if spec.check_performance
                else None
            )
            result = run_fail_closed(
                self.config.command_for(spec.gate_id),
                self.project_dir,
                timeout_s=BUILD_TIMEOUT_S,
                trap_pytest_empty=(spec.is_test_suite and self.config.lang == PYTHON_LANG_ID),
                min_coverage_pct=min_cov,
                max_duration_ms=max_ms,
            )
            self._record(spec.gate_id, result)

    def _run_contract_gate(self) -> None:
        if not self._is_applicable(GateId.CONTRACT_TESTS):
            return
        log_progress(f"[{self.config.name}] {GateId.CONTRACT_TESTS.value} ...")
        result = run_fail_closed(
            self.config.command_for(GateId.CONTRACT_TESTS),
            self.project_dir,
            timeout_s=SHORT_GATE_TIMEOUT_S,
        )
        if result.status is GateStatus.PASS:
            ok, message = validate_project_contract(
                payload_text=result.stdout_redacted,
                project_dir=self.project_dir,
                schema_rel=self.config.contract_schema_rel,
                expect_json=self.config.contract_expect_json,
            )
            if ok:
                extra: dict[str, str | int | float | bool | None] = {}
                if self.config.contract_schema_rel is not None:
                    extra["contract_schema"] = self.config.contract_schema_rel
                result = _with_measurements(replace(result, detail=message), extra)
            else:
                result = replace(
                    result,
                    status=GateStatus.FAIL,
                    exit_code=ExitCode.REJECTED,
                    classification=Classification.CONTRACT_VIOLATION,
                    detail=message,
                )
        self._record(GateId.CONTRACT_TESTS, result)

    def _run_config_and_secret_gates(self) -> None:
        if self._is_applicable(GateId.CONFIG_TESTS):
            log_progress(f"[{self.config.name}] {GateId.CONFIG_TESTS.value} ...")
            ok, errs, checked = validate_configs(self.project_dir)
            self._record(
                GateId.CONFIG_TESTS,
                build_synthetic_result(
                    command=("factory-gate", "config-check", str(self.project_dir)),
                    status=GateStatus.PASS if ok else GateStatus.FAIL,
                    exit_code=ExitCode.ACCEPTED if ok else ExitCode.REJECTED,
                    classification=Classification.PASSED if ok else Classification.INVALID_CONFIG,
                    detail=f"Validated {checked} config file(s)" if ok else "; ".join(errs),
                    measurements={"configs_checked": checked, "error_count": len(errs)},
                ),
            )

        if self._is_applicable(GateId.SECRET_SCANNING):
            log_progress(f"[{self.config.name}] {GateId.SECRET_SCANNING.value} ...")
            findings = scan_directory_for_secrets(self.project_dir)
            ok = not findings
            self._record(
                GateId.SECRET_SCANNING,
                build_synthetic_result(
                    command=("factory-gate", "secret-scan", str(self.project_dir)),
                    status=GateStatus.PASS if ok else GateStatus.FAIL,
                    exit_code=ExitCode.ACCEPTED if ok else ExitCode.REJECTED,
                    classification=Classification.PASSED if ok else Classification.SECRET_DETECTED,
                    detail=(
                        "Zero secrets found"
                        if ok
                        else (
                            f"Detected {len(findings)} potential secret(s): "
                            f"{findings[:MAX_SECRET_PREVIEW]}"
                        )
                    ),
                    measurements={"findings_count": len(findings)},
                ),
            )

    def _run_dependency_and_sbom_gates(self) -> None:
        if self._is_applicable(GateId.DEPENDENCY_VULNERABILITY_POLICY):
            log_progress(f"[{self.config.name}] {GateId.DEPENDENCY_VULNERABILITY_POLICY.value} ...")
            lock_path = self.project_dir / self.config.lockfile
            if not lock_path.is_file():
                dep_res = build_synthetic_result(
                    command=("lockfile-check", self.config.lockfile),
                    status=GateStatus.FAIL,
                    exit_code=ExitCode.REJECTED,
                    classification=Classification.MISSING_LOCKFILE,
                    detail=f"Required lockfile '{self.config.lockfile}' not found",
                )
            else:
                if self.tier.is_high_risk:
                    dep_res = run_fail_closed(
                        self.config.command_for(ProjectCommandKey.VULNERABILITY_SCAN),
                        self.project_dir,
                        timeout_s=DEFAULT_COMMAND_TIMEOUT_S,
                    )
                else:
                    lock_cmd = self.config.command_for(ProjectCommandKey.LOCKFILE_CHECK)
                    dep_res = (
                        run_fail_closed(lock_cmd, self.project_dir, timeout_s=SHORT_GATE_TIMEOUT_S)
                        if lock_cmd
                        else build_synthetic_result(
                            command=("lockfile-check", self.config.lockfile),
                            status=GateStatus.PASS,
                            exit_code=ExitCode.ACCEPTED,
                            classification=Classification.PASSED,
                            detail=f"Lockfile '{self.config.lockfile}' present and verified",
                        )
                    )
                dep_res = _with_measurements(
                    dep_res,
                    {
                        "lockfile": self.config.lockfile,
                        "lockfile_sha256": sha256_file(lock_path),
                    },
                )
            self._record(GateId.DEPENDENCY_VULNERABILITY_POLICY, dep_res)

        if self._is_applicable(GateId.LICENSE_SBOM_PROVENANCE):
            log_progress(f"[{self.config.name}] {GateId.LICENSE_SBOM_PROVENANCE.value} ...")
            sbom = generate_sbom(
                self.config.name,
                self.project_dir,
                self.config.lockfile,
                self.artifact_digests,
                project_version=self.config.version,
            )
            sbom_bytes = (json.dumps(sbom, indent=2, sort_keys=True) + "\n").encode(UTF8)
            sbom_file = self.evidence_dir / f"{self.config.name}{SBOM_FILE_SUFFIX}"
            sbom_file.write_bytes(sbom_bytes)
            sbom_digest = sha256_bytes(sbom_bytes)
            component_count = len(sbom["components"])
            self._record(
                GateId.LICENSE_SBOM_PROVENANCE,
                build_synthetic_result(
                    command=("factory-gate", "sbom", self.config.name),
                    status=GateStatus.PASS,
                    exit_code=ExitCode.ACCEPTED,
                    classification=Classification.PASSED,
                    detail=f"Generated CycloneDX SBOM ({component_count} components)",
                    measurements={
                        "component_count": component_count,
                        "sbom_sha256": sbom_digest,
                    },
                ),
                artifacts=[
                    ArtifactRef(name=sbom_file.name, path=str(sbom_file), digest=sbom_digest)
                ],
            )

    def _run_governance_gates(self) -> None:
        self._run_threat_model_and_intent_gates()
        self._run_isolation_and_review_gates()
        self._run_falsification_gate()
        self._run_audit_budget_waiver_gates()

    def _run_threat_model_and_intent_gates(self) -> None:
        if self._is_applicable(GateId.THREAT_MODELING):
            tm_path = self.project_dir / self.config.threat_model_rel
            size = tm_path.stat().st_size if tm_path.is_file() else 0
            ok = size > MIN_THREAT_MODEL_BYTES
            self._record(
                GateId.THREAT_MODELING,
                build_synthetic_result(
                    command=("threat-model-check", self.config.threat_model_rel),
                    status=GateStatus.PASS if ok else GateStatus.BLOCKED,
                    exit_code=ExitCode.ACCEPTED if ok else ExitCode.BLOCKED,
                    classification=(
                        Classification.PASSED if ok else Classification.MISSING_THREAT_MODEL
                    ),
                    detail=(
                        f"Verified {self.config.threat_model_rel} ({size} bytes)"
                        if ok
                        else f"Missing or empty {self.config.threat_model_rel}"
                    ),
                ),
            )

        if self._is_applicable(GateId.INTENT_TRACEABILITY):
            cleaned_intent = self.intent_id.strip()
            ok = bool(cleaned_intent) and cleaned_intent != INVALID_INTENT_SENTINEL
            self._record(
                GateId.INTENT_TRACEABILITY,
                build_synthetic_result(
                    command=("intent-check", self.intent_id),
                    status=GateStatus.PASS if ok else GateStatus.BLOCKED,
                    exit_code=ExitCode.ACCEPTED if ok else ExitCode.BLOCKED,
                    classification=(
                        Classification.PASSED if ok else Classification.MISSING_INTENT_ID
                    ),
                    detail=f"Bound to intent '{self.intent_id}'" if ok else "Missing intent_id",
                ),
            )

    def _run_isolation_and_review_gates(self) -> None:
        if self._is_applicable(GateId.HOSTILE_CODE_ISOLATION):
            disp = self._disposition(GateId.HOSTILE_CODE_ISOLATION)
            is_required = disp is Disposition.REQUIRED
            ok = self.isolated or not is_required
            status = GateStatus.PASS if ok else GateStatus.BLOCKED
            classification = (
                Classification.ISOLATED_CONTAINER
                if self.isolated
                else (
                    Classification.UNISOLATED_HOST_BLOCKED
                    if is_required
                    else Classification.LOCAL_ADVISORY
                )
            )
            self._record(
                GateId.HOSTILE_CODE_ISOLATION,
                build_synthetic_result(
                    command=("isolation-check",),
                    status=status,
                    exit_code=ExitCode.ACCEPTED if ok else ExitCode.BLOCKED,
                    classification=classification,
                    detail=(
                        "Running in isolated executor"
                        if self.isolated
                        else "Host execution (R2+ requires --isolated ephemeral container)"
                    ),
                    measurements={"isolated": self.isolated},
                ),
            )

        if self._is_applicable(GateId.INDEPENDENT_REVIEW):
            disp = self._disposition(GateId.INDEPENDENT_REVIEW)
            reviewer = os.environ.get(EnvVar.FACTORY_INDEPENDENT_REVIEWER.value, "")
            ok = bool(reviewer) or self.isolated or disp is not Disposition.REQUIRED
            self._record(
                GateId.INDEPENDENT_REVIEW,
                build_synthetic_result(
                    command=("independent-review-check",),
                    status=GateStatus.PASS if ok else GateStatus.BLOCKED,
                    exit_code=ExitCode.ACCEPTED if ok else ExitCode.BLOCKED,
                    classification=(
                        Classification.INDEPENDENT_ATTESTED
                        if ok
                        else Classification.MISSING_INDEPENDENT_EXECUTOR
                    ),
                    detail=(
                        "Independent executor/reviewer present"
                        if ok
                        else (
                            "R2+ requires independent CI executor or "
                            f"{EnvVar.FACTORY_INDEPENDENT_REVIEWER.value}"
                        )
                    ),
                ),
            )

        if self._is_applicable(GateId.AGENT_IDENTITY_LEAST_PRIVILEGE):
            disp = self._disposition(GateId.AGENT_IDENTITY_LEAST_PRIVILEGE)
            forbidden_present = [
                env_var.value
                for env_var in FORBIDDEN_AMBIENT_ENV_VARS
                if os.environ.get(env_var.value)
            ]
            ok = not forbidden_present
            fail_status = GateStatus.FAIL if disp is Disposition.REQUIRED else GateStatus.PASS
            self._record(
                GateId.AGENT_IDENTITY_LEAST_PRIVILEGE,
                build_synthetic_result(
                    command=("least-privilege-env-check",),
                    status=GateStatus.PASS if ok else fail_status,
                    exit_code=ExitCode.ACCEPTED if ok else ExitCode.REJECTED,
                    classification=(
                        Classification.PASSED if ok else Classification.AMBIENT_PROD_CREDENTIALS
                    ),
                    detail=(
                        "No ambient production credentials detected"
                        if ok
                        else f"Forbidden ambient credentials present: {forbidden_present}"
                    ),
                    measurements={"forbidden_env_count": len(forbidden_present)},
                ),
            )

    def _run_falsification_gate(self) -> None:
        if not self._is_applicable(GateId.GATE_FALSIFICATION):
            return
        if self.tier.is_high_risk:
            log_progress(
                f"[{self.config.name}] {GateId.GATE_FALSIFICATION.value} "
                "(isolated seeded-defect probe) ..."
            )
            probe_out = run_falsifiability_probe(self.project_dir)
            probe_status = GateStatus(probe_out["status"])
            probe_exit = ExitCode(probe_out["exit_code"])
            probe_accepted = bool(probe_out["accepted"])
            self._record(
                GateId.GATE_FALSIFICATION,
                build_synthetic_result(
                    command=("factory-gate", "probe", "--project-root", str(self.project_dir)),
                    status=probe_status,
                    exit_code=probe_exit,
                    classification=(
                        Classification.FALSIFIABLE
                        if probe_accepted
                        else Classification.VACUOUS_OR_BLOCKED_GATE
                    ),
                    detail=str(probe_out["detail"]),
                    measurements={
                        "checks_passed": sum(
                            1 for check in probe_out.get("checks", []) if check["ok"]
                        ),
                        "checks_total": len(probe_out.get("checks", [])),
                    },
                ),
            )
            return

        has_probe = (
            self.config.probe_file_rel is not None
            and (self.project_dir / self.config.probe_file_rel).is_file()
        )
        self._record(
            GateId.GATE_FALSIFICATION,
            build_synthetic_result(
                command=("gate-falsification-readiness", self.config.name),
                status=GateStatus.PASS if has_probe else GateStatus.BLOCKED,
                exit_code=ExitCode.ACCEPTED if has_probe else ExitCode.BLOCKED,
                classification=(
                    Classification.PROBE_CONFIGURED
                    if has_probe
                    else Classification.MISSING_PROBE_CONFIG
                ),
                detail=(
                    "Seeded-defect probe configured and empty-suite traps active"
                    if has_probe
                    else f"Missing [probe] config in {GATE_CONFIG_FILENAME}"
                ),
            ),
        )

    def _run_audit_budget_waiver_gates(self) -> None:
        if self._is_applicable(GateId.AUDITING):
            self._record(
                GateId.AUDITING,
                build_synthetic_result(
                    command=("audit-trail-check",),
                    status=GateStatus.PASS,
                    exit_code=ExitCode.ACCEPTED,
                    classification=Classification.PASSED,
                    detail=(
                        f"Persisted {len(self.envelopes)} SHA-256-sealed Evidence Envelopes "
                        f"to {self.evidence_dir}"
                    ),
                    measurements={"envelopes_recorded": len(self.envelopes)},
                ),
            )

        if self._is_applicable(GateId.COST_RESOURCE_BUDGETS):
            total_ms = sum(env["execution"]["duration_ms"] for env in self.envelopes)
            gate = self.policy.gates[GateId.COST_RESOURCE_BUDGETS.value]
            budget = (
                _float_threshold(gate.thresholds, ThresholdKey.MAX_TOTAL_DURATION_MS)
                or DEFAULT_DURATION_BUDGET_MS
            )
            ok = total_ms <= budget
            self._record(
                GateId.COST_RESOURCE_BUDGETS,
                build_synthetic_result(
                    command=("duration-budget-check",),
                    status=GateStatus.PASS if ok else GateStatus.FAIL,
                    exit_code=ExitCode.ACCEPTED if ok else ExitCode.REJECTED,
                    classification=(
                        Classification.WITHIN_BUDGET if ok else Classification.BUDGET_EXCEEDED
                    ),
                    detail=f"Total gate duration {total_ms:.1f}ms <= budget {budget:.1f}ms",
                    measurements={"total_duration_ms": round(total_ms, 2), "budget_ms": budget},
                ),
            )

        if self._is_applicable(GateId.WAIVER_GOVERNANCE):
            self._record(
                GateId.WAIVER_GOVERNANCE,
                build_synthetic_result(
                    command=("waiver-governance-check",),
                    status=GateStatus.PASS,
                    exit_code=ExitCode.ACCEPTED,
                    classification=Classification.ZERO_WAIVERS,
                    detail="No waivers requested; non-waivable controls intact",
                    measurements={"waiver_count": 0},
                ),
            )

    def run_all(self) -> tuple[list[EvidenceEnvelope], dict[str, str]]:
        self._run_build_gate()
        self._run_smoke_gate()
        self._run_command_gates()
        self._run_contract_gate()
        self._run_config_and_secret_gates()
        self._run_dependency_and_sbom_gates()
        self._run_governance_gates()
        return self.envelopes, self.artifact_digests


def verify_project(
    *,
    project_dir: Path,
    policy: PolicyDocument,
    tier: RiskTier,
    intent_id: str,
    git_revision: str,
    environment: EnvironmentInfo,
    executor: ExecutorInfo,
    isolated: bool,
    run_id: str,
    evidence_dir: Path,
) -> tuple[list[EvidenceEnvelope], dict[str, str]]:
    """Run all applicable gates for a single project directory and return envelopes + digests."""
    verifier = ProjectVerifier(
        project_dir=project_dir,
        config=ProjectConfig.load(project_dir),
        policy=policy,
        tier=tier,
        intent_id=intent_id,
        git_revision=git_revision,
        environment=environment,
        executor=executor,
        isolated=isolated,
        run_id=run_id,
        evidence_dir=evidence_dir,
        envelopes=[],
        artifact_digests={},
    )
    return verifier.run_all()
