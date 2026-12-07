"""Shared domain enums, constants, and typed payload models for factory_gate."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum, StrEnum
from typing import Final, Literal, TypeAlias, TypedDict

from . import __version__

# ---------------------------------------------------------------------------
# Scalar constants (no magic numbers or repeated protocol strings)
# ---------------------------------------------------------------------------
SCHEMA_VERSION: Final[str] = "1.0"
ENGINE_NAME: Final[str] = f"factory-gate/{__version__}"
UTF8: Final[str] = "utf-8"

DEFAULT_POLICY_FILENAME: Final[str] = "policy.toml"
GATE_CONFIG_FILENAME: Final[str] = "gate.toml"
DEFAULT_THREAT_MODEL_FILENAME: Final[str] = "THREAT_MODEL.md"
EVIDENCE_PARENT_DIR_NAME: Final[str] = ".factory-gate"
EVIDENCE_DIR_NAME: Final[str] = "evidence"
SRC_DIR_NAME: Final[str] = "src"
PDR_FILENAME: Final[str] = "policy-decision-record.json"
ENVELOPE_FILE_SUFFIX: Final[str] = ".envelope.json"
SBOM_FILE_SUFFIX: Final[str] = ".sbom.cdx.json"

ALL_TARGETS_SELECTOR: Final[str] = "all"
DEFAULT_INTENT_LOCAL: Final[str] = "local-dev"
DEFAULT_INTENT_PROBE: Final[str] = "falsify-probe"
INVALID_INTENT_SENTINEL: Final[str] = "none"
UNTRACKED_GIT_REVISION: Final[str] = "untracked-local"
MISSING_DIGEST: Final[str] = "missing"
DEFAULT_EXECUTOR_LOCAL: Final[str] = "local-mise"
DEFAULT_EXECUTOR_CONTAINER: Final[str] = "container-ci"
DEFAULT_EXECUTOR_FALLBACK: Final[str] = "local-runner"
DEFAULT_AUTONOMY: Final[str] = "manual"
TRUTHY_ENV_FLAG: Final[str] = "1"

EXPECTED_POTETO_ENTRIES: Final[int] = 42
EXPECTED_FACTORY_EXTENSIONS: Final[int] = 14
EXPECTED_TOTAL_ENTRIES: Final[int] = EXPECTED_POTETO_ENTRIES + EXPECTED_FACTORY_EXTENSIONS

PYTEST_NO_TESTS_COLLECTED: Final[int] = 5
SUMMARY_MAX_CHARS: Final[int] = 240
EXCERPT_TAIL_LINES: Final[int] = 3
MAX_SECRET_PREVIEW: Final[int] = 3
MIN_THREAT_MODEL_BYTES: Final[int] = 100
SHA256_CHUNK_SIZE: Final[int] = 65_536
SHA256_PREFIX: Final[str] = "sha256:"
RUN_ID_HEX_LENGTH: Final[int] = 12
PYTHON_LANG_ID: Final[str] = "python"

MS_PER_SECOND: Final[float] = 1000.0
DEFAULT_COMMAND_TIMEOUT_S: Final[int] = 120
BUILD_TIMEOUT_S: Final[int] = 180
SHORT_GATE_TIMEOUT_S: Final[int] = 60
GIT_TIMEOUT_S: Final[int] = 10
TOOL_VERSION_TIMEOUT_S: Final[int] = 5
PROBE_TIMEOUT_S: Final[int] = 180
PROBE_MUTATION_MTIME_STEP_S: Final[float] = 2.0
PROBE_REVERT_MTIME_STEP_S: Final[float] = 4.0
DEFAULT_DURATION_BUDGET_MS: Final[float] = 300_000.0

CYCLONEDX_FORMAT: Final[str] = "CycloneDX"
CYCLONEDX_SPEC_VERSION: Final[str] = "1.5"
CYCLONEDX_BOM_VERSION: Final[int] = 1
DEFAULT_COMPONENT_VERSION: Final[str] = "0.1.0"
DEFAULT_PACKAGE_VERSION: Final[str] = "0.0.0"
UNKNOWN_LICENSE: Final[str] = "UNKNOWN"
COMPONENT_TYPE_LIBRARY: Final[str] = "library"
COMPONENT_TYPE_APPLICATION: Final[str] = "application"


# ---------------------------------------------------------------------------
# Domain Enums
# ---------------------------------------------------------------------------
class ExitCode(IntEnum):
    """falsify-compatible contract exit codes."""

    ACCEPTED = 0
    REJECTED = 1
    BLOCKED = 2


class GateStatus(StrEnum):
    """Normalized gate and Policy Decision Record statuses."""

    PASS = "pass"  # noqa: S105
    FAIL = "fail"
    BLOCKED = "blocked"


class RiskTier(StrEnum):
    """ADR-0001 risk tiers."""

    R0 = "R0"
    R1 = "R1"
    R2 = "R2"
    R3 = "R3"

    @property
    def is_high_risk(self) -> bool:
        return self in (RiskTier.R2, RiskTier.R3)

    @property
    def requires_human_authorization(self) -> bool:
        return self is RiskTier.R3


class Disposition(StrEnum):
    """Policy disposition for a gate at a given risk tier."""

    REQUIRED = "required"
    ADVISORY = "advisory"
    NOT_APPLICABLE = "not_applicable"


class GateStage(StrEnum):
    """Lifecycle stage from the @poteto catalog + factory extensions."""

    PRE_PRODUCTION = "pre-production"
    DEPLOY = "deploy"
    RELEASE = "release"
    POST_RELEASE = "post-release"
    FACTORY_EXTENSION = "factory-extension"


class CatalogSource(StrEnum):
    """Provenance of a policy catalog entry."""

    POTETO_DIAGRAM = "poteto-diagram"
    FACTORY_EXTENSION = "factory-extension"


class GateId(StrEnum):
    """Canonical gate identifiers referenced by policy.toml and the verifier."""

    REPRODUCIBLE_BUILD_ARTIFACT_IDENTITY = "reproducible_build_artifact_identity"
    SMOKE_TESTS = "smoke_tests"
    LINT_TESTS = "lint_tests"
    STATIC_ANALYSIS = "static_analysis"
    UNIT_TESTS = "unit_tests"
    COMPONENT_TESTS = "component_tests"
    FUNCTIONAL_TESTS = "functional_tests"
    ACCEPTANCE_TESTS = "acceptance_tests"
    CONTRACT_TESTS = "contract_tests"
    REGRESSION_TESTS = "regression_tests"
    PROPERTY_BASED_TESTS = "property_based_tests"
    FUZZ_TESTS = "fuzz_tests"
    COVERAGE_TESTS = "coverage_tests"
    MUTATION_TESTS = "mutation_tests"
    BENCHMARK_TESTS = "benchmark_tests"
    PERFORMANCE_TESTS = "performance_tests"
    INTEGRATION_TESTS = "integration_tests"
    CONFIG_TESTS = "config_tests"
    SECRET_SCANNING = "secret_scanning"  # noqa: S105
    DEPENDENCY_VULNERABILITY_POLICY = "dependency_vulnerability_policy"
    LICENSE_SBOM_PROVENANCE = "license_sbom_provenance"
    THREAT_MODELING = "threat_modeling"
    INTENT_TRACEABILITY = "intent_traceability"
    HOSTILE_CODE_ISOLATION = "hostile_code_isolation"
    INDEPENDENT_REVIEW = "independent_review"
    AGENT_IDENTITY_LEAST_PRIVILEGE = "agent_identity_least_privilege"
    GATE_FALSIFICATION = "gate_falsification"
    AUDITING = "auditing"
    COST_RESOURCE_BUDGETS = "cost_resource_budgets"
    WAIVER_GOVERNANCE = "waiver_governance"


class ProjectCommandKey(StrEnum):
    """Additional command keys in project gate.toml beyond GateId values."""

    BUILD = "build"
    LOCKFILE_CHECK = "lockfile_check"
    VULNERABILITY_SCAN = "vulnerability_scan"


class Classification(StrEnum):
    """Machine-readable result classifications recorded in Evidence Envelopes."""

    PASSED = "passed"
    COMMAND_FAILED = "command_failed"
    MISSING_COMMAND = "missing_command"
    MISSING_TOOL = "missing_tool"
    VACUOUS_EMPTY_SUITE = "vacuous_empty_suite"
    GATE_FAILED = "gate_failed"
    MISSING_COVERAGE_METRIC = "missing_coverage_metric"
    COVERAGE_BELOW_THRESHOLD = "coverage_below_threshold"
    PERFORMANCE_BUDGET_EXCEEDED = "performance_budget_exceeded"
    TIMEOUT = "timeout"
    MISSING_ARTIFACT = "missing_artifact"
    CONTRACT_VIOLATION = "contract_violation"
    INVALID_CONFIG = "invalid_config"
    SECRET_DETECTED = "secret_detected"  # noqa: S105
    MISSING_LOCKFILE = "missing_lockfile"
    MISSING_THREAT_MODEL = "missing_threat_model"
    MISSING_INTENT_ID = "missing_intent_id"
    ISOLATED_CONTAINER = "isolated_container"
    UNISOLATED_HOST_BLOCKED = "unisolated_host_blocked"
    LOCAL_ADVISORY = "local_advisory"
    INDEPENDENT_ATTESTED = "independent_attested"
    MISSING_INDEPENDENT_EXECUTOR = "missing_independent_executor"
    AMBIENT_PROD_CREDENTIALS = "ambient_prod_credentials"
    FALSIFIABLE = "falsifiable"
    VACUOUS_OR_BLOCKED_GATE = "vacuous_or_blocked_gate"
    PROBE_CONFIGURED = "probe_configured"
    MISSING_PROBE_CONFIG = "missing_probe_config"
    WITHIN_BUDGET = "within_budget"
    BUDGET_EXCEEDED = "budget_exceeded"
    ZERO_WAIVERS = "zero_waivers"


class ProbeCheckName(StrEnum):
    """Assertions checked during an isolated falsifiability probe."""

    CLEAN_BASELINE_PASSES = "clean_baseline_passes"
    SEEDED_DEFECT_CAUGHT = "seeded_defect_caught"
    REVERTED_CLEAN_PASSES = "reverted_clean_passes"
    HOST_WORKTREE_UNTOUCHED = "host_worktree_untouched"


class SecretRule(StrEnum):
    """Secret-detection rule names."""

    AWS_ACCESS_KEY = "aws_access_key"
    GITHUB_PAT = "github_pat"
    GENERIC_SK_TOKEN = "generic_sk_token"  # noqa: S105
    PRIVATE_KEY_BLOCK = "private_key_block"
    INLINE_SECRET_ASSIGNMENT = "inline_secret_assignment"  # noqa: S105


class LockfileName(StrEnum):
    """Supported language lockfile names for CycloneDX SBOM generation."""

    GO_SUM = "go.sum"
    CARGO_LOCK = "Cargo.lock"
    PACKAGE_LOCK_JSON = "package-lock.json"
    UV_LOCK = "uv.lock"


class SchemaFile(StrEnum):
    """Bundled JSON Schema files packaged inside factory_gate.data.schemas."""

    EVIDENCE_ENVELOPE = "evidence-envelope.schema.json"
    POLICY_DECISION_RECORD = "policy-decision-record.schema.json"


class EnvVar(StrEnum):
    """Environment variable names inspected or set by the verification engine."""

    FACTORY_ISOLATED = "FACTORY_ISOLATED"
    FACTORY_EXECUTOR_ID = "FACTORY_EXECUTOR_ID"
    FACTORY_INDEPENDENT_REVIEWER = "FACTORY_INDEPENDENT_REVIEWER"
    PYTHONDONTWRITEBYTECODE = "PYTHONDONTWRITEBYTECODE"
    PYTHONPATH = "PYTHONPATH"
    AWS_SECRET_ACCESS_KEY = "AWS_SECRET_ACCESS_KEY"  # noqa: S105
    PROD_DB_PASSWORD = "PROD_DB_PASSWORD"  # noqa: S105
    GITHUB_ADMIN_TOKEN = "GITHUB_ADMIN_TOKEN"  # noqa: S105


class Subcommand(StrEnum):
    """CLI subcommands exposed by factory-gate."""

    VERIFY = "verify"
    PROBE = "probe"
    POLICY_REPORT = "policy-report"


class ThresholdKey(StrEnum):
    """Known numeric threshold keys in policy.toml."""

    MIN_COVERAGE_PCT = "min_coverage_pct"
    MAX_DURATION_MS = "max_duration_ms"
    MAX_TOTAL_DURATION_MS = "max_total_duration_ms"


FORBIDDEN_AMBIENT_ENV_VARS: Final[tuple[EnvVar, ...]] = (
    EnvVar.AWS_SECRET_ACCESS_KEY,
    EnvVar.PROD_DB_PASSWORD,
    EnvVar.GITHUB_ADMIN_TOKEN,
)

# ---------------------------------------------------------------------------
# JSON-compatible recursive value type and structured TypedDicts
# ---------------------------------------------------------------------------
JsonScalar: TypeAlias = str | int | float | bool | None
JsonValue: TypeAlias = JsonScalar | list["JsonValue"] | dict[str, "JsonValue"]
MeasurementMap: TypeAlias = dict[str, JsonValue]
ThresholdMap: TypeAlias = dict[str, JsonScalar]


class AttemptRecord(TypedDict):
    attempt: int
    exit_code: int | None
    duration_ms: float
    status: str
    summary: str


class ArtifactRef(TypedDict):
    name: str
    path: str
    digest: str


class EnvironmentInfo(TypedDict):
    os: str
    arch: str
    tool_versions: dict[str, str]


class ExecutorInfo(TypedDict):
    identity: str
    isolated: bool
    engine: str


class CatalogAccounting(TypedDict):
    total_entries: int
    poteto_diagram_entries: int
    factory_extensions: int
    required_count: int
    advisory_count: int
    not_applicable_count: int


class ApplicabilityRecord(TypedDict):
    gate_id: str
    stage: str
    source: str
    disposition: str
    rationale: str


class SecretFinding(TypedDict):
    file: str
    line: int
    rule: str


class SbomProperty(TypedDict):
    name: str
    value: str


class SbomComponent(TypedDict, total=False):
    type: str
    name: str
    version: str
    license: str


class SbomMetadata(TypedDict):
    timestamp: str
    component: SbomComponent
    properties: list[SbomProperty]


class SbomDocument(TypedDict):
    bomFormat: str
    specVersion: str
    version: int
    metadata: SbomMetadata
    components: list[SbomComponent]


class ProbeCheckResult(TypedDict):
    check: str
    ok: bool
    detail: str


class ProbeReport(TypedDict, total=False):
    template: str
    probe_file: str
    isolated_workspace: bool
    accepted: bool
    exit_code: int
    status: str
    detail: str
    checks: list[ProbeCheckResult]


class EnvelopeIdentity(TypedDict):
    schema_version: str
    gate_id: str
    stage: str
    gate_type: str
    run_id: str


class EnvelopeSubject(TypedDict):
    intent_id: str
    git_revision: str
    template: str
    artifact_digests: dict[str, str]


class EnvelopePolicy(TypedDict):
    policy_version: str
    risk_tier: str
    disposition: str
    rationale: str
    thresholds: ThresholdMap
    non_waivable: bool
    waiver_ref: str | None


class EnvelopeExecution(TypedDict):
    command: list[str]
    started_at: str
    finished_at: str
    duration_ms: float
    retry_count: int
    attempts: list[AttemptRecord]


class EnvelopeResult(TypedDict):
    status: str
    exit_code: int
    classification: str
    detail: str


class EnvelopeIntegrity(TypedDict):
    redacted: bool
    redaction_count: int
    envelope_sha256: str


class EvidenceEnvelope(TypedDict):
    identity: EnvelopeIdentity
    subject: EnvelopeSubject
    policy: EnvelopePolicy
    environment: EnvironmentInfo
    executor: ExecutorInfo
    execution: EnvelopeExecution
    measurements: MeasurementMap
    artifacts: list[ArtifactRef]
    result: EnvelopeResult
    integrity: EnvelopeIntegrity


class CandidateInfo(TypedDict):
    git_revision: str
    templates: list[str]
    artifact_digests: dict[str, str]


class IntentAndRiskInfo(TypedDict):
    intent_id: str
    risk_tier: str
    policy_version: str


class ExposureInfo(TypedDict):
    autonomy: str
    isolated_executor: bool
    deployment_allowed: bool


class StopAndRecoveryInfo(TypedDict):
    fail_closed: bool
    rollback_required: bool
    human_authorization_required: bool


class LearningInfo(TypedDict):
    generated_at: str
    host_os: str
    host_arch: str
    executor_user: str


class ExceptionRecord(TypedDict):
    gate_id: str
    reason: str
    approver: str
    expires_at: str


class PolicyDecisionRecord(TypedDict):
    schema_version: str
    accepted: bool
    exit_code: int
    status: str
    candidate: CandidateInfo
    intent_and_risk: IntentAndRiskInfo
    catalog_accounting: CatalogAccounting
    applicability: list[ApplicabilityRecord]
    evidence: list[EvidenceEnvelope]
    rejected_checks: list[str]
    blocked_checks: list[str]
    exceptions: list[ExceptionRecord]
    exposure: ExposureInfo
    stop_and_recovery: StopAndRecoveryInfo
    learning: LearningInfo


class ProbeSummaryPayload(TypedDict):
    schema_version: str
    intent_id: str
    accepted: bool
    exit_code: int
    status: str
    rejected_checks: list[str]
    blocked_checks: list[str]
    probes: list[ProbeReport]


class PolicyReportPayload(TypedDict):
    policy_version: str
    risk_tier: str
    catalog_accounting: CatalogAccounting
    applicability: list[ApplicabilityRecord]


class ErrorPayload(TypedDict):
    accepted: Literal[False]
    exit_code: int
    status: str
    detail: str


# ---------------------------------------------------------------------------
# Immutable runtime dataclasses
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class CommandRunResult:
    """Immutable outcome of executing (or synthesizing) a single verification gate."""

    command: tuple[str, ...]
    started_at: str
    finished_at: str
    duration_ms: float
    retry_count: int
    attempts: tuple[AttemptRecord, ...]
    status: GateStatus
    exit_code: ExitCode
    classification: Classification
    detail: str
    stdout_redacted: str
    stderr_redacted: str
    redaction_count: int
    measurements: MeasurementMap = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class CommandGateSpec:
    """Declarative execution descriptor for a standard command-backed gate."""

    gate_id: GateId
    is_test_suite: bool = False
    check_coverage: bool = False
    check_performance: bool = False
