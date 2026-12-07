"""Evidence Envelope & Policy Decision Record builder with packaged JSON Schema validation."""

from __future__ import annotations

import functools
import json
import os
import platform
import shutil
import subprocess
import uuid
from datetime import UTC, datetime
from importlib import resources
from typing import TYPE_CHECKING, Final

from jsonschema import Draft202012Validator

from .models import (
    DEFAULT_EXECUTOR_FALLBACK,
    GIT_TIMEOUT_S,
    SCHEMA_VERSION,
    SUMMARY_MAX_CHARS,
    TOOL_VERSION_TIMEOUT_S,
    UNTRACKED_GIT_REVISION,
    UTF8,
    ArtifactRef,
    AttemptRecord,
    CandidateInfo,
    Classification,
    CommandRunResult,
    Disposition,
    EnvelopeExecution,
    EnvelopeIdentity,
    EnvelopeIntegrity,
    EnvelopePolicy,
    EnvelopeResult,
    EnvelopeSubject,
    EnvironmentInfo,
    EnvVar,
    EvidenceEnvelope,
    ExceptionRecord,
    ExecutorInfo,
    ExitCode,
    ExposureInfo,
    GateStatus,
    IntentAndRiskInfo,
    LearningInfo,
    MeasurementMap,
    PolicyDecisionRecord,
    RiskTier,
    SchemaFile,
    StopAndRecoveryInfo,
)
from .security import sha256_bytes

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from .policy import GatePolicy, PolicyDocument

SCHEMAS_PACKAGE: Final[str] = "factory_gate.data.schemas"

TOOL_VERSION_PROBES: Final[tuple[tuple[str, tuple[str, ...]], ...]] = (
    ("mise", ("mise", "--version")),
    ("uv", ("uv", "--version")),
    ("python", ("python3", "--version")),
    ("go", ("go", "version")),
    ("rustc", ("rustc", "--version")),
    ("node", ("node", "--version")),
)


@functools.lru_cache(maxsize=8)
def load_schema_validator(schema_file: SchemaFile) -> Draft202012Validator:
    """Load and cache a compiled Draft 2020-12 JSON Schema validator from package data."""
    schema_text = resources.files(SCHEMAS_PACKAGE).joinpath(schema_file.value).read_text(
        encoding=UTF8
    )
    schema = json.loads(schema_text)
    return Draft202012Validator(schema)


def load_external_schema_validator(schema_path: Path) -> Draft202012Validator:
    """Compile a Draft 2020-12 validator from a project-supplied JSON Schema file."""
    schema = json.loads(schema_path.read_text(encoding=UTF8))
    return Draft202012Validator(schema)


def get_git_revision(cwd: Path) -> str:
    git_bin = shutil.which("git")
    if git_bin is None:
        return UNTRACKED_GIT_REVISION
    try:
        proc = subprocess.run(
            [git_bin, "rev-parse", "HEAD"],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return UNTRACKED_GIT_REVISION
    revision = proc.stdout.strip()
    return revision if (proc.returncode == 0 and revision) else UNTRACKED_GIT_REVISION


def detect_tool_versions() -> dict[str, str]:
    """Capture resolved versions of key host/mise tools for Evidence Environment provenance."""
    versions: dict[str, str] = {}
    for name, cmd in TOOL_VERSION_PROBES:
        if shutil.which(cmd[0]) is None:
            continue
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=TOOL_VERSION_TIMEOUT_S,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if proc.returncode != 0:
            continue
        output_lines = (proc.stdout.strip() or proc.stderr.strip()).splitlines()
        if output_lines:
            versions[name] = output_lines[0]
    return versions


def build_envelope(
    *,
    gate: GatePolicy,
    policy: PolicyDocument,
    tier: RiskTier,
    intent_id: str,
    git_revision: str,
    template_name: str,
    artifact_digests: Mapping[str, str],
    environment: EnvironmentInfo,
    executor: ExecutorInfo,
    run_result: CommandRunResult,
    artifacts: Sequence[ArtifactRef] | None = None,
    waiver_ref: str | None = None,
    run_id: str | None = None,
) -> EvidenceEnvelope:
    """Build and schema-validate one ADR-0001 Evidence Envelope."""
    identity = EnvelopeIdentity(
        schema_version=SCHEMA_VERSION,
        gate_id=gate.gate_id,
        stage=gate.stage.value,
        gate_type=gate.gate_type,
        run_id=run_id or str(uuid.uuid4()),
    )
    subject = EnvelopeSubject(
        intent_id=intent_id,
        git_revision=git_revision,
        template=template_name,
        artifact_digests=dict(artifact_digests),
    )
    envelope_policy = EnvelopePolicy(
        policy_version=policy.policy_version,
        risk_tier=tier.value,
        disposition=gate.disposition_for(tier).value,
        rationale=gate.rationale,
        thresholds=dict(gate.thresholds),
        non_waivable=gate.non_waivable,
        waiver_ref=waiver_ref,
    )
    execution = EnvelopeExecution(
        command=list(run_result.command),
        started_at=run_result.started_at,
        finished_at=run_result.finished_at,
        duration_ms=run_result.duration_ms,
        retry_count=run_result.retry_count,
        attempts=list(run_result.attempts),
    )
    result = EnvelopeResult(
        status=run_result.status.value,
        exit_code=int(run_result.exit_code),
        classification=run_result.classification.value,
        detail=run_result.detail,
    )
    artifact_list = list(artifacts) if artifacts is not None else []
    unsigned_body = {
        "identity": identity,
        "subject": subject,
        "policy": envelope_policy,
        "environment": environment,
        "executor": executor,
        "execution": execution,
        "measurements": dict(run_result.measurements),
        "artifacts": artifact_list,
        "result": result,
    }
    canonical = json.dumps(unsigned_body, sort_keys=True, separators=(",", ":")).encode(UTF8)
    envelope = EvidenceEnvelope(
        identity=identity,
        subject=subject,
        policy=envelope_policy,
        environment=environment,
        executor=executor,
        execution=execution,
        measurements=dict(run_result.measurements),
        artifacts=artifact_list,
        result=result,
        integrity=EnvelopeIntegrity(
            redacted=True,
            redaction_count=run_result.redaction_count,
            envelope_sha256=sha256_bytes(canonical),
        ),
    )

    validator = load_schema_validator(SchemaFile.EVIDENCE_ENVELOPE)
    errors = sorted(validator.iter_errors(envelope), key=lambda err: list(err.path))
    if errors:
        raise ValueError(f"Evidence Envelope schema violation: {errors[0].message}")
    return envelope


def build_synthetic_result(
    *,
    command: Sequence[str],
    status: GateStatus,
    exit_code: ExitCode,
    classification: Classification,
    detail: str,
    measurements: MeasurementMap | None = None,
    redaction_count: int = 0,
) -> CommandRunResult:
    """Create a normalized CommandRunResult for built-in (non-subprocess) gates."""
    now = datetime.now(UTC).isoformat()
    return CommandRunResult(
        command=tuple(command),
        started_at=now,
        finished_at=now,
        duration_ms=0.0,
        retry_count=0,
        attempts=(
            AttemptRecord(
                attempt=1,
                exit_code=int(exit_code),
                duration_ms=0.0,
                status=status.value,
                summary=detail[:SUMMARY_MAX_CHARS],
            ),
        ),
        status=status,
        exit_code=exit_code,
        classification=classification,
        detail=detail,
        stdout_redacted="",
        stderr_redacted="",
        redaction_count=redaction_count,
        measurements=measurements if measurements is not None else {},
    )


def _is_deployment_allowed(*, accepted: bool, tier: RiskTier, isolated: bool) -> bool:
    if not accepted:
        return False
    if tier is RiskTier.R3:
        return False
    return isolated if tier is RiskTier.R2 else True


def build_policy_decision_record(
    *,
    policy: PolicyDocument,
    tier: RiskTier,
    intent_id: str,
    git_revision: str,
    templates: Sequence[str],
    artifact_digests: Mapping[str, str],
    envelopes: Sequence[EvidenceEnvelope],
    isolated: bool,
    exceptions: Sequence[ExceptionRecord] | None = None,
) -> PolicyDecisionRecord:
    """Aggregate Evidence Envelopes into a fail-closed ADR-0001 Policy Decision Record."""
    rejected: list[str] = []
    blocked: list[str] = []

    for env in envelopes:
        disposition = Disposition(env["policy"]["disposition"])
        if disposition is not Disposition.REQUIRED:
            continue
        status = GateStatus(env["result"]["status"])
        label = f"{env['subject']['template']}:{env['identity']['gate_id']}"
        if status is GateStatus.BLOCKED:
            blocked.append(label)
        elif status is GateStatus.FAIL:
            rejected.append(label)

    if blocked:
        exit_code = ExitCode.BLOCKED
        overall_status = GateStatus.BLOCKED
        accepted = False
    elif rejected:
        exit_code = ExitCode.REJECTED
        overall_status = GateStatus.FAIL
        accepted = False
    else:
        exit_code = ExitCode.ACCEPTED
        overall_status = GateStatus.PASS
        accepted = True

    tier_cfg = policy.tiers[tier]
    pdr = PolicyDecisionRecord(
        schema_version=SCHEMA_VERSION,
        accepted=accepted,
        exit_code=int(exit_code),
        status=overall_status.value,
        candidate=CandidateInfo(
            git_revision=git_revision,
            templates=list(templates),
            artifact_digests=dict(artifact_digests),
        ),
        intent_and_risk=IntentAndRiskInfo(
            intent_id=intent_id,
            risk_tier=tier.value,
            policy_version=policy.policy_version,
        ),
        catalog_accounting=policy.accounting(tier),
        applicability=policy.applicability_records(tier),
        evidence=list(envelopes),
        rejected_checks=rejected,
        blocked_checks=blocked,
        exceptions=list(exceptions) if exceptions is not None else [],
        exposure=ExposureInfo(
            autonomy=tier_cfg.autonomy,
            isolated_executor=isolated,
            deployment_allowed=_is_deployment_allowed(
                accepted=accepted, tier=tier, isolated=isolated
            ),
        ),
        stop_and_recovery=StopAndRecoveryInfo(
            fail_closed=True,
            rollback_required=tier.is_high_risk,
            human_authorization_required=tier.requires_human_authorization,
        ),
        learning=LearningInfo(
            generated_at=datetime.now(UTC).isoformat(),
            host_os=platform.system().lower(),
            host_arch=platform.machine().lower(),
            executor_user=os.environ.get(
                EnvVar.FACTORY_EXECUTOR_ID.value, DEFAULT_EXECUTOR_FALLBACK
            ),
        ),
    )

    validator = load_schema_validator(SchemaFile.POLICY_DECISION_RECORD)
    errors = sorted(validator.iter_errors(pdr), key=lambda err: list(err.path))
    if errors:
        raise ValueError(f"Policy Decision Record schema violation: {errors[0].message}")
    return pdr
