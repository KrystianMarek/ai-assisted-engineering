"""CLI entrypoint for the installable factory-gate verification and falsifiability engine."""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import tomllib
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Final

from .envelope import (
    build_policy_decision_record,
    detect_tool_versions,
    get_git_revision,
)
from .models import (
    ALL_TARGETS_SELECTOR,
    DEFAULT_EXECUTOR_CONTAINER,
    DEFAULT_EXECUTOR_LOCAL,
    DEFAULT_INTENT_LOCAL,
    DEFAULT_INTENT_PROBE,
    DEFAULT_POLICY_FILENAME,
    ENGINE_NAME,
    EVIDENCE_DIR_NAME,
    EVIDENCE_PARENT_DIR_NAME,
    GATE_CONFIG_FILENAME,
    PDR_FILENAME,
    RUN_ID_HEX_LENGTH,
    SCHEMA_VERSION,
    TRUTHY_ENV_FLAG,
    UTF8,
    EnvironmentInfo,
    EnvVar,
    ErrorPayload,
    EvidenceEnvelope,
    ExecutorInfo,
    ExitCode,
    GateStatus,
    PolicyReportPayload,
    ProbeSummaryPayload,
    RiskTier,
    Subcommand,
)
from .policy import RISK_TIER_CHOICES, load_policy
from .probe import run_falsifiability_probe
from .verdict import emit_json, log_progress
from .verifier import ProjectConfig, verify_project

CLI_PROG: Final[str] = "factory-gate"
WORKSPACE_SUBDIRS: Final[tuple[str, ...]] = ("profiles", "packages", "services", "languages")


def _collect_workspace_candidates(root: Path) -> list[Path]:
    direct = [
        child
        for child in sorted(root.iterdir())
        if child.is_dir() and (child / GATE_CONFIG_FILENAME).is_file()
    ]
    if direct:
        return direct
    for subdir_name in WORKSPACE_SUBDIRS:
        container = root / subdir_name
        if not container.is_dir():
            continue
        found = [
            child
            for child in sorted(container.iterdir())
            if child.is_dir() and (child / GATE_CONFIG_FILENAME).is_file()
        ]
        if found:
            return found
    return []


def discover_targets(project_root: Path, selection: str) -> list[Path]:
    """Discover a standalone project (project_root/gate.toml) or workspace sub-projects."""
    root = project_root.resolve()
    if not root.is_dir():
        raise ValueError(f"Project root is not a directory: {root}")

    if (root / GATE_CONFIG_FILENAME).is_file():
        cfg = ProjectConfig.load(root)
        wanted = [item.strip() for item in selection.split(",") if item.strip()]
        if selection == ALL_TARGETS_SELECTOR or cfg.name in wanted or root.name in wanted:
            return [root]
        raise ValueError(
            f"Unknown target selection '{selection}' for standalone project '{cfg.name}'"
        )

    candidates = _collect_workspace_candidates(root)
    if selection == ALL_TARGETS_SELECTOR:
        return candidates

    by_name: dict[str, Path] = {}
    for path in candidates:
        by_name[path.name] = path
        by_name[ProjectConfig.load(path).name] = path

    selected: list[Path] = []
    for name in (item.strip() for item in selection.split(",") if item.strip()):
        if name not in by_name:
            raise ValueError(f"Unknown target '{name}'. Available: {sorted(by_name)}")
        target = by_name[name]
        if target not in selected:
            selected.append(target)
    return selected


def _blocked_error(detail: str) -> ExitCode:
    payload = ErrorPayload(
        accepted=False,
        exit_code=int(ExitCode.BLOCKED),
        status=GateStatus.BLOCKED.value,
        detail=detail,
    )
    return emit_json(payload, ExitCode.BLOCKED)


def _resolve_project_root(args: argparse.Namespace) -> Path:
    raw_root = getattr(args, "project_root", None)
    return Path(str(raw_root)).resolve() if raw_root is not None else Path.cwd().resolve()


def _resolve_policy_path(args: argparse.Namespace) -> Path | None:
    raw_policy = getattr(args, "policy", None)
    return Path(str(raw_policy)).resolve() if raw_policy is not None else None


def cmd_verify(args: argparse.Namespace) -> ExitCode:
    project_root = _resolve_project_root(args)
    policy = load_policy(_resolve_policy_path(args), project_root=project_root)
    tier = RiskTier(str(args.tier))
    intent_id = str(args.intent)
    targets = discover_targets(project_root, str(args.target))
    if not targets:
        return _blocked_error(f"No {GATE_CONFIG_FILENAME} projects found under {project_root}")

    isolated = bool(
        args.isolated or os.environ.get(EnvVar.FACTORY_ISOLATED.value) == TRUTHY_ENV_FLAG
    )
    run_id = uuid.uuid4().hex[:RUN_ID_HEX_LENGTH]
    raw_ev_dir = getattr(args, "evidence_dir", None)
    evidence_dir = (
        Path(str(raw_ev_dir)).resolve()
        if raw_ev_dir is not None
        else project_root / EVIDENCE_PARENT_DIR_NAME / EVIDENCE_DIR_NAME / run_id
    )
    evidence_dir.mkdir(parents=True, exist_ok=True)

    git_rev = get_git_revision(project_root)
    environment = EnvironmentInfo(
        os=platform.system().lower(),
        arch=platform.machine().lower(),
        tool_versions=detect_tool_versions(),
    )
    default_executor = DEFAULT_EXECUTOR_CONTAINER if isolated else DEFAULT_EXECUTOR_LOCAL
    executor = ExecutorInfo(
        identity=os.environ.get(EnvVar.FACTORY_EXECUTOR_ID.value, default_executor),
        isolated=isolated,
        engine=ENGINE_NAME,
    )

    all_envelopes: list[EvidenceEnvelope] = []
    all_digests: dict[str, str] = {}
    target_names: list[str] = []
    for target_dir in targets:
        cfg = ProjectConfig.load(target_dir)
        target_names.append(cfg.name)
        envs, digests = verify_project(
            project_dir=target_dir,
            policy=policy,
            tier=tier,
            intent_id=intent_id,
            git_revision=git_rev,
            environment=environment,
            executor=executor,
            isolated=isolated,
            run_id=run_id,
            evidence_dir=evidence_dir,
        )
        all_envelopes.extend(envs)
        all_digests.update(digests)

    pdr = build_policy_decision_record(
        policy=policy,
        tier=tier,
        intent_id=intent_id,
        git_revision=git_rev,
        templates=target_names,
        artifact_digests=all_digests,
        envelopes=all_envelopes,
        isolated=isolated,
    )
    (evidence_dir / PDR_FILENAME).write_text(
        json.dumps(pdr, indent=2, sort_keys=True) + "\n", encoding=UTF8
    )
    return emit_json(pdr, ExitCode(pdr["exit_code"]))


def cmd_probe(args: argparse.Namespace) -> ExitCode:
    project_root = _resolve_project_root(args)
    targets = discover_targets(project_root, str(args.target))
    if not targets:
        return _blocked_error(f"No {GATE_CONFIG_FILENAME} projects found under {project_root}")

    results = [run_falsifiability_probe(target_dir) for target_dir in targets]
    blocked = [r["template"] for r in results if r["status"] == GateStatus.BLOCKED.value]
    rejected = [r["template"] for r in results if r["status"] == GateStatus.FAIL.value]

    if blocked:
        exit_code = ExitCode.BLOCKED
        status = GateStatus.BLOCKED
        accepted = False
    elif rejected:
        exit_code = ExitCode.REJECTED
        status = GateStatus.FAIL
        accepted = False
    else:
        exit_code = ExitCode.ACCEPTED
        status = GateStatus.PASS
        accepted = True

    payload = ProbeSummaryPayload(
        schema_version=SCHEMA_VERSION,
        intent_id=str(args.intent),
        accepted=accepted,
        exit_code=int(exit_code),
        status=status.value,
        rejected_checks=rejected,
        blocked_checks=blocked,
        probes=results,
    )
    return emit_json(payload, exit_code)


def cmd_policy_report(args: argparse.Namespace) -> ExitCode:
    project_root = _resolve_project_root(args)
    policy = load_policy(_resolve_policy_path(args), project_root=project_root)
    tier = RiskTier(str(args.tier))
    payload = PolicyReportPayload(
        policy_version=policy.policy_version,
        risk_tier=tier.value,
        catalog_accounting=policy.accounting(tier),
        applicability=policy.applicability_records(tier),
    )
    return emit_json(payload, ExitCode.ACCEPTED)


CommandHandler = Callable[[argparse.Namespace], ExitCode]

SUBCOMMAND_HANDLERS: Final[dict[Subcommand, CommandHandler]] = {
    Subcommand.VERIFY: cmd_verify,
    Subcommand.PROBE: cmd_probe,
    Subcommand.POLICY_REPORT: cmd_policy_report,
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=CLI_PROG, description="AI-Engineering risk-tiered verification engine"
    )
    parser.add_argument(
        "--policy",
        default=None,
        help=(
            f"Optional path to {DEFAULT_POLICY_FILENAME} "
            "(defaults to project override or bundled)"
        ),
    )
    parser.add_argument(
        "--project-root",
        default=None,
        help="Target project or workspace root directory (default: current working directory)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_verify = sub.add_parser(
        Subcommand.VERIFY.value,
        help="Run risk-tiered gates and emit Policy Decision Record JSON",
    )
    p_verify.add_argument(
        "--project-root",
        default=argparse.SUPPRESS,
        help="Target project or workspace root directory (default: current working directory)",
    )
    p_verify.add_argument("--tier", choices=RISK_TIER_CHOICES, default=RiskTier.R1.value)
    p_verify.add_argument("--intent", default=DEFAULT_INTENT_LOCAL)
    p_verify.add_argument(
        "--target",
        "--template",
        dest="target",
        default=ALL_TARGETS_SELECTOR,
        help=f"{ALL_TARGETS_SELECTOR} or comma-separated project names",
    )
    p_verify.add_argument(
        "--isolated", action="store_true", help="Mark executor as an ephemeral isolated container"
    )
    p_verify.add_argument(
        "--evidence-dir",
        default=None,
        help="Directory to persist Evidence Envelopes and Policy Decision Record",
    )

    p_probe = sub.add_parser(
        Subcommand.PROBE.value,
        help="Run isolated seeded-defect falsifiability probe",
    )
    p_probe.add_argument(
        "--project-root",
        default=argparse.SUPPRESS,
        help="Target project or workspace root directory (default: current working directory)",
    )
    p_probe.add_argument(
        "--target",
        "--template",
        dest="target",
        default=ALL_TARGETS_SELECTOR,
    )
    p_probe.add_argument("--intent", default=DEFAULT_INTENT_PROBE)

    p_pol = sub.add_parser(
        Subcommand.POLICY_REPORT.value,
        help="Print the complete 56-entry catalog applicability report",
    )
    p_pol.add_argument(
        "--project-root",
        default=argparse.SUPPRESS,
        help="Optional project root checked for a local policy.toml override",
    )
    p_pol.add_argument("--tier", choices=RISK_TIER_CHOICES, default=RiskTier.R1.value)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        subcommand = Subcommand(str(args.command))
        handler = SUBCOMMAND_HANDLERS[subcommand]
        return int(handler(args))
    except (ValueError, TypeError, KeyError, OSError, tomllib.TOMLDecodeError) as exc:
        log_progress(f"{CLI_PROG} error: {exc}")
        return int(_blocked_error(str(exc)))


if __name__ == "__main__":
    sys.exit(main())
