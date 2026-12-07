"""Release-time template composer and hash-tracked safe upgrader.

Composes a pinned commit of `ai-assisted-development` (from base.lock.json) with
`profiles/_shared/` and `profiles/<profile>/` into a single self-contained starter,
recording SHA-256 hashes in `.template-manifest.json` so future upgrades preserve
local edits without `--force`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final, TypedDict

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

REPO_ROOT: Final[Path] = Path(__file__).resolve().parents[1]
BASE_LOCK_FILE: Final[Path] = REPO_ROOT / "base.lock.json"
BASE_REPO_ENV_VAR: Final[str] = "AI_ASSISTED_DEV_REPO"
PROFILES_DIR: Final[Path] = REPO_ROOT / "profiles"
SHARED_PROFILE_NAME: Final[str] = "_shared"
MANIFEST_FILENAME: Final[str] = ".template-manifest.json"
MANIFEST_SCHEMA_VERSION: Final[str] = "1.0"
UTF8: Final[str] = "utf-8"
SHA256_PREFIX: Final[str] = "sha256:"
SYMLINK_PREFIX: Final[str] = "symlink:"
PROJECT_NAME_RE: Final[re.Pattern[str]] = re.compile(r"^[a-z][a-z0-9-]{1,62}$")

APPEND_TARGETS: Final[Mapping[str, str]] = {
    ".gitignore.append": ".gitignore",
    ".pre-commit-config.append.yaml": ".pre-commit-config.yaml",
}

SCAFFOLD_EXACT_PATHS: Final[frozenset[str]] = frozenset(
    {
        "README.md",
        "AGENTS.md",
        "THREAT_MODEL.md",
        "pyproject.toml",
        "uv.lock",
        "go.mod",
        "go.sum",
        "Cargo.toml",
        "Cargo.lock",
        "package.json",
        "package-lock.json",
        "tsconfig.json",
        "gate.toml",
        "mise.toml",
        "doc/overview.md",
        "doc/goals.md",
        "doc/status.md",
        "doc/log.md",
    }
)

SCAFFOLD_PREFIXES: Final[tuple[str, ...]] = (
    "src/",
    "cmd/",
    "internal/",
    "tests/",
    "schemas/",
)

ENGINEERING_SECTION_MARKER: Final[str] = "## Engineering Conventions"
ENGINEERING_SECTION_BLOCK: Final[str] = """
## Engineering Conventions

Language-specific build, verification (`factory-gate`), container CI, and safe
upgrade conventions live in [`AGENTS.engineering.md`](./AGENTS.engineering.md).
Keep project-specific governance edits here in `AGENTS.md` so engineering
guidelines can upgrade cleanly without conflicts.
"""


class Ownership(StrEnum):
    TEMPLATE = "template"
    SCAFFOLD = "scaffold"


class DiffStatus(StrEnum):
    ADD = "ADD"
    UNCHANGED = "UNCHANGED"
    UPGRADE_SAFE = "UPGRADE_SAFE"
    LOCALLY_MODIFIED = "LOCALLY_MODIFIED"
    SCAFFOLD_SKIP = "SCAFFOLD_SKIP"


class BaseLock(TypedDict):
    repository: str
    commit: str
    pinned_at: str
    export_command: str


class ManifestEntry(TypedDict):
    sha256: str
    ownership: str


class TemplateManifest(TypedDict):
    schema_version: str
    profile: str
    project_name: str
    package_name: str
    base_commit: str
    engineering_commit: str
    files: dict[str, ManifestEntry]


class DiffRecord(TypedDict):
    path: str
    status: str
    ownership: str


class UpgradeReport(TypedDict):
    profile: str
    project_name: str
    target: str
    base_commit: str
    engineering_commit: str
    dry_run: bool
    counts: dict[str, int]
    entries: list[DiffRecord]


@dataclass(frozen=True, slots=True)
class RenderContext:
    profile: str
    project_name: str
    package_name: str
    base_commit: str
    engineering_commit: str

    def replacements(self) -> tuple[tuple[str, str], ...]:
        return (
            ("{{PROJECT_NAME}}", self.project_name),
            ("{{PACKAGE_NAME}}", self.package_name),
            ("{{PROFILE}}", self.profile),
            ("{{BASE_COMMIT}}", self.base_commit),
        )


def validate_project_name(name: str) -> str:
    if not PROJECT_NAME_RE.match(name):
        raise ValueError(
            f"Invalid project name '{name}': must match ^[a-z][a-z0-9-]{{1,62}}$ (kebab-case)"
        )
    return name


def package_name_for(project_name: str) -> str:
    return project_name.replace("-", "_")


def load_base_lock(lock_path: Path = BASE_LOCK_FILE) -> BaseLock:
    raw = json.loads(lock_path.read_text(encoding=UTF8))
    if not isinstance(raw, dict):
        raise TypeError(f"{lock_path} must be a JSON object")
    return BaseLock(
        repository=str(raw["repository"]),
        commit=str(raw["commit"]),
        pinned_at=str(raw.get("pinned_at", "")),
        export_command=str(raw.get("export_command", "")),
    )


def get_git_head(repo_dir: Path) -> str:
    git_bin = shutil.which("git")
    if git_bin is None:
        return "unknown"
    proc = subprocess.run(
        [git_bin, "-C", str(repo_dir), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    rev = proc.stdout.strip()
    return rev if proc.returncode == 0 and rev else "unknown"


def available_profiles() -> list[str]:
    return sorted(
        entry.name
        for entry in PROFILES_DIR.iterdir()
        if entry.is_dir() and entry.name != SHARED_PROFILE_NAME
    )


def ownership_for(rel_path: str) -> Ownership:
    if rel_path in SCAFFOLD_EXACT_PATHS or rel_path.startswith(SCAFFOLD_PREFIXES):
        return Ownership.SCAFFOLD
    return Ownership.TEMPLATE


def digest_entry(path: Path) -> str:
    if path.is_symlink():
        return f"{SYMLINK_PREFIX}{os.readlink(path)}"
    return f"{SHA256_PREFIX}{hashlib.sha256(path.read_bytes()).hexdigest()}"


def _apply_replacements(text: str, ctx: RenderContext) -> str:
    result = text
    for needle, value in ctx.replacements():
        result = result.replace(needle, value)
    return result


def _export_pinned_base(
    *,
    base_lock: BaseLock,
    staging_dir: Path,
    base_repo_override: Path | None,
) -> None:
    if base_repo_override is not None:
        base_repo = base_repo_override.resolve()
        adopt_script = base_repo / "adopt.sh"
        if not adopt_script.is_file():
            raise FileNotFoundError(f"adopt.sh not found in --base-repo: {base_repo}")
        _run_base_export(adopt_script, base_lock["commit"], staging_dir)
        return

    env_override = os.environ.get(BASE_REPO_ENV_VAR, "").strip()
    if env_override:
        env_repo = Path(env_override).expanduser().resolve()
        adopt_script = env_repo / "adopt.sh"
        if not adopt_script.is_file():
            raise FileNotFoundError(
                f"adopt.sh not found in {BASE_REPO_ENV_VAR}: {env_repo}"
            )
        _run_base_export(adopt_script, base_lock["commit"], staging_dir)
        return

    git_bin = shutil.which("git")
    if git_bin is None:
        raise RuntimeError("git is required to clone pinned base repository")
    with tempfile.TemporaryDirectory(prefix="aae-base-clone-") as tmp_clone:
        subprocess.run(
            [git_bin, "clone", "--quiet", base_lock["repository"], tmp_clone],
            check=True,
        )
        _run_base_export(Path(tmp_clone) / "adopt.sh", base_lock["commit"], staging_dir)


def _run_base_export(adopt_script: Path, commit: str, staging_dir: Path) -> None:
    bash_bin = shutil.which("bash")
    if bash_bin is None:
        raise RuntimeError("bash is required to execute base adopt.sh")
    subprocess.run(
        [
            bash_bin,
            str(adopt_script),
            "--ref",
            commit,
            "--render-only",
            "--target",
            str(staging_dir),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )


def _copy_layer(layer_dir: Path, staging_dir: Path, ctx: RenderContext) -> None:
    if not layer_dir.is_dir():
        return
    for src_path in sorted(layer_dir.rglob("*")):
        if src_path.is_dir():
            continue
        rel_raw = src_path.relative_to(layer_dir).as_posix()
        if rel_raw in APPEND_TARGETS:
            target_file = staging_dir / APPEND_TARGETS[rel_raw]
            addition = _apply_replacements(src_path.read_text(encoding=UTF8), ctx)
            existing = target_file.read_text(encoding=UTF8) if target_file.is_file() else ""
            if addition.strip() not in existing:
                sep = "" if (not existing or existing.endswith("\n")) else "\n"
                target_file.write_text(existing + sep + addition, encoding=UTF8)
            continue

        rel_rendered = _apply_replacements(rel_raw, ctx)
        dst_path = staging_dir / rel_rendered
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            rendered_text = _apply_replacements(src_path.read_text(encoding=UTF8), ctx)
        except UnicodeDecodeError:
            shutil.copy2(src_path, dst_path)
        else:
            dst_path.write_text(rendered_text, encoding=UTF8)
            if dst_path.suffix == ".sh" or (src_path.stat().st_mode & stat.S_IXUSR):
                dst_path.chmod(dst_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _link_engineering_agents(staging_dir: Path) -> None:
    agents_path = staging_dir / "AGENTS.md"
    if not agents_path.is_file():
        return
    content = agents_path.read_text(encoding=UTF8)
    if ENGINEERING_SECTION_MARKER in content:
        return
    marker = "<!-- BEADS-INTEGRATION:BEGIN -->"
    if marker in content:
        updated = content.replace(marker, ENGINEERING_SECTION_BLOCK.lstrip("\n") + "\n" + marker, 1)
    else:
        updated = content.rstrip("\n") + "\n" + ENGINEERING_SECTION_BLOCK
    agents_path.write_text(updated, encoding=UTF8)


def _collect_relative_files(root: Path) -> list[str]:
    items: list[str] = []
    for path in sorted(root.rglob("*")):
        if path.is_dir() and not path.is_symlink():
            continue
        rel = path.relative_to(root).as_posix()
        if rel == MANIFEST_FILENAME:
            continue
        items.append(rel)
    return items


def _build_manifest(staging_dir: Path, ctx: RenderContext) -> TemplateManifest:
    files: dict[str, ManifestEntry] = {}
    for rel in _collect_relative_files(staging_dir):
        files[rel] = ManifestEntry(
            sha256=digest_entry(staging_dir / rel),
            ownership=ownership_for(rel).value,
        )
    return TemplateManifest(
        schema_version=MANIFEST_SCHEMA_VERSION,
        profile=ctx.profile,
        project_name=ctx.project_name,
        package_name=ctx.package_name,
        base_commit=ctx.base_commit,
        engineering_commit=ctx.engineering_commit,
        files=files,
    )


def render_to_staging(
    *,
    profile: str,
    project_name: str,
    staging_dir: Path,
    base_repo_override: Path | None = None,
) -> tuple[RenderContext, TemplateManifest]:
    validate_project_name(project_name)
    profile_dir = PROFILES_DIR / profile
    if not profile_dir.is_dir() or profile == SHARED_PROFILE_NAME:
        raise ValueError(f"Unknown profile '{profile}'. Available: {available_profiles()}")

    base_lock = load_base_lock()
    ctx = RenderContext(
        profile=profile,
        project_name=project_name,
        package_name=package_name_for(project_name),
        base_commit=base_lock["commit"],
        engineering_commit=get_git_head(REPO_ROOT),
    )

    _export_pinned_base(
        base_lock=base_lock,
        staging_dir=staging_dir,
        base_repo_override=base_repo_override,
    )
    _copy_layer(PROFILES_DIR / SHARED_PROFILE_NAME, staging_dir, ctx)
    _copy_layer(profile_dir, staging_dir, ctx)
    _link_engineering_agents(staging_dir)

    manifest = _build_manifest(staging_dir, ctx)
    (staging_dir / MANIFEST_FILENAME).write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding=UTF8
    )
    return ctx, manifest


def _copy_entry(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_symlink() or dst.exists():
        dst.unlink()
    if src.is_symlink():
        dst.symlink_to(os.readlink(src))
    else:
        shutil.copy2(src, dst)


def _write_tarball(staging_dir: Path, tarball_path: Path, project_name: str) -> None:
    tarball_path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(tarball_path, "w:gz") as archive:
        for path in sorted(staging_dir.rglob("*")):
            if path.is_dir() and not path.is_symlink():
                continue
            rel = path.relative_to(staging_dir).as_posix()
            archive.add(path, arcname=f"{project_name}/{rel}", recursive=False)


def render_starter(
    *,
    profile: str,
    target_dir: Path,
    project_name: str,
    base_repo_override: Path | None = None,
    package_tarball: Path | None = None,
) -> TemplateManifest:
    """Render a complete self-contained starter into target_dir (and optional .tar.gz)."""
    target_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="aae-render-") as tmp:
        staging = Path(tmp) / project_name
        staging.mkdir()
        _, manifest = render_to_staging(
            profile=profile,
            project_name=project_name,
            staging_dir=staging,
            base_repo_override=base_repo_override,
        )
        for rel in _collect_relative_files(staging):
            _copy_entry(staging / rel, target_dir / rel)
        _copy_entry(staging / MANIFEST_FILENAME, target_dir / MANIFEST_FILENAME)
        if package_tarball is not None:
            _write_tarball(staging, package_tarball, project_name)
    return manifest


def _load_target_manifest(target_dir: Path) -> TemplateManifest:
    manifest_path = target_dir / MANIFEST_FILENAME
    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"{manifest_path} not found — target was not rendered by assemble.py"
        )
    raw = json.loads(manifest_path.read_text(encoding=UTF8))
    if not isinstance(raw, dict):
        raise TypeError(f"Invalid manifest format in {manifest_path}")
    files_raw = raw.get("files", {})
    files: dict[str, ManifestEntry] = {}
    if isinstance(files_raw, dict):
        for rel, info in files_raw.items():
            if isinstance(info, dict):
                files[str(rel)] = ManifestEntry(
                    sha256=str(info["sha256"]),
                    ownership=str(info["ownership"]),
                )
    return TemplateManifest(
        schema_version=str(raw.get("schema_version", MANIFEST_SCHEMA_VERSION)),
        profile=str(raw["profile"]),
        project_name=str(raw["project_name"]),
        package_name=str(raw["package_name"]),
        base_commit=str(raw["base_commit"]),
        engineering_commit=str(raw["engineering_commit"]),
        files=files,
    )


def _classify_file(
    *,
    rel: str,
    ownership: Ownership,
    upstream_digest: str,
    target_path: Path,
    prior_manifest: TemplateManifest,
) -> DiffStatus:
    exists = target_path.exists() or target_path.is_symlink()
    if not exists:
        return DiffStatus.ADD
    if ownership is Ownership.SCAFFOLD:
        return DiffStatus.SCAFFOLD_SKIP
    local_digest = digest_entry(target_path)
    if local_digest == upstream_digest:
        return DiffStatus.UNCHANGED
    prior_entry = prior_manifest["files"].get(rel)
    if prior_entry is not None and local_digest == prior_entry["sha256"]:
        return DiffStatus.UPGRADE_SAFE
    return DiffStatus.LOCALLY_MODIFIED


def diff_or_upgrade(
    *,
    target_dir: Path,
    apply_changes: bool,
    base_repo_override: Path | None = None,
) -> UpgradeReport:
    """Compare or safely upgrade target_dir using 3-way SHA-256 hash tracking."""
    prior = _load_target_manifest(target_dir)
    with tempfile.TemporaryDirectory(prefix="aae-upgrade-") as tmp:
        staging = Path(tmp) / prior["project_name"]
        staging.mkdir()
        ctx, upstream_manifest = render_to_staging(
            profile=prior["profile"],
            project_name=prior["project_name"],
            staging_dir=staging,
            base_repo_override=base_repo_override,
        )

        entries: list[DiffRecord] = []
        counts: dict[str, int] = {status.value: 0 for status in DiffStatus}
        next_files: dict[str, ManifestEntry] = dict(prior["files"])

        for rel, up_entry in sorted(upstream_manifest["files"].items()):
            own = Ownership(up_entry["ownership"])
            dst = target_dir / rel
            status = _classify_file(
                rel=rel,
                ownership=own,
                upstream_digest=up_entry["sha256"],
                target_path=dst,
                prior_manifest=prior,
            )
            counts[status.value] += 1
            entries.append(DiffRecord(path=rel, status=status.value, ownership=own.value))

            if apply_changes and status in (DiffStatus.ADD, DiffStatus.UPGRADE_SAFE):
                _copy_entry(staging / rel, dst)
                next_files[rel] = up_entry
            elif apply_changes and status is DiffStatus.UNCHANGED:
                next_files[rel] = up_entry

        if apply_changes:
            updated_manifest = TemplateManifest(
                schema_version=MANIFEST_SCHEMA_VERSION,
                profile=ctx.profile,
                project_name=ctx.project_name,
                package_name=ctx.package_name,
                base_commit=ctx.base_commit,
                engineering_commit=ctx.engineering_commit,
                files=next_files,
            )
            (target_dir / MANIFEST_FILENAME).write_text(
                json.dumps(updated_manifest, indent=2, sort_keys=True) + "\n", encoding=UTF8
            )

    return UpgradeReport(
        profile=ctx.profile,
        project_name=ctx.project_name,
        target=str(target_dir.resolve()),
        base_commit=ctx.base_commit,
        engineering_commit=ctx.engineering_commit,
        dry_run=not apply_changes,
        counts=counts,
        entries=entries,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="assemble.py",
        description="Release-time composer and safe upgrader for ai-assisted-engineering",
    )
    parser.add_argument(
        "--base-repo",
        default=None,
        help="Optional local path to ai-assisted-development checkout",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_render = sub.add_parser("render", help="Render a self-contained starter into --target")
    p_render.add_argument("--profile", required=True, help="Language profile (e.g. python)")
    p_render.add_argument("--target", required=True, help="Destination directory")
    p_render.add_argument("--project-name", required=True, help="Kebab-case project name")
    p_render.add_argument(
        "--package-tarball",
        default=None,
        help="Optional output .tar.gz release archive path",
    )

    p_diff = sub.add_parser("diff", help="Read-only 3-way hash diff against upstream template")
    p_diff.add_argument("--target", required=True, help="Rendered project directory")

    p_up = sub.add_parser(
        "upgrade",
        help="Safely apply ADD and UPGRADE_SAFE files while preserving LOCALLY_MODIFIED files",
    )
    p_up.add_argument("--target", required=True, help="Rendered project directory")
    p_up.add_argument("--dry-run", action="store_true", help="Report planned changes only")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    base_override = Path(str(args.base_repo)) if args.base_repo is not None else None

    if args.command == "render":
        tarball = Path(str(args.package_tarball)) if args.package_tarball is not None else None
        manifest = render_starter(
            profile=str(args.profile),
            target_dir=Path(str(args.target)),
            project_name=str(args.project_name),
            base_repo_override=base_override,
            package_tarball=tarball,
        )
        print(json.dumps(manifest, indent=2, sort_keys=True))
        return 0

    if args.command == "diff":
        report = diff_or_upgrade(
            target_dir=Path(str(args.target)),
            apply_changes=False,
            base_repo_override=base_override,
        )
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0

    if args.command == "upgrade":
        report = diff_or_upgrade(
            target_dir=Path(str(args.target)),
            apply_changes=not bool(args.dry_run),
            base_repo_override=base_override,
        )
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
