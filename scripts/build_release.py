"""Build versioned release artifacts (factory-gate wheel + 4 starter tarballs + SHA256SUMS)."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Final, TypedDict

from scripts.assemble import (
    REPO_ROOT,
    UTF8,
    available_profiles,
    get_git_head,
    load_base_lock,
    render_starter,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

ENGINE_DIR: Final[Path] = REPO_ROOT / "engine" / "factory-gate"
SHA256_CHUNK_SIZE: Final[int] = 65_536
RELEASE_MANIFEST_FILENAME: Final[str] = "release-manifest.json"
CHECKSUMS_FILENAME: Final[str] = "SHA256SUMS"


class ReleaseArtifact(TypedDict):
    filename: str
    kind: str
    profile: str | None
    bytes: int
    sha256: str


class ReleaseManifest(TypedDict):
    schema_version: str
    version: str
    engineering_commit: str
    base_commit: str
    artifacts: list[ReleaseArtifact]


def _sha256_hex(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(SHA256_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def _build_wheel(output_dir: Path) -> Path:
    uv_bin = shutil.which("uv")
    if uv_bin is None:
        raise RuntimeError("uv is required to build the factory-gate wheel")
    subprocess.run([uv_bin, "build", "--wheel"], cwd=str(ENGINE_DIR), check=True)
    wheels = sorted((ENGINE_DIR / "dist").glob("factory_gate-*.whl"))
    if not wheels:
        raise FileNotFoundError("No factory_gate-*.whl produced under engine/factory-gate/dist/")
    wheel_src = wheels[-1]
    wheel_dst = output_dir / wheel_src.name
    shutil.copy2(wheel_src, wheel_dst)
    return wheel_dst


def build_release_artifacts(
    *,
    version: str,
    output_dir: Path,
    base_repo_override: Path | None = None,
) -> ReleaseManifest:
    """Build wheel, assemble all profile starter tarballs, and emit SHA256SUMS + manifest."""
    clean_version = version.strip()
    if not clean_version:
        raise ValueError("Release version must be non-empty")

    output_dir.mkdir(parents=True, exist_ok=True)
    artifacts: list[ReleaseArtifact] = []

    wheel_path = _build_wheel(output_dir)
    artifacts.append(
        ReleaseArtifact(
            filename=wheel_path.name,
            kind="wheel",
            profile=None,
            bytes=wheel_path.stat().st_size,
            sha256=_sha256_hex(wheel_path),
        )
    )

    with tempfile.TemporaryDirectory(prefix="aae-release-build-") as tmp:
        tmp_root = Path(tmp)
        for profile in available_profiles():
            project_name = f"starter-{profile}"
            tarball_name = f"ai-assisted-engineering-{clean_version}-{profile}-starter.tar.gz"
            tarball_path = output_dir / tarball_name
            render_starter(
                profile=profile,
                target_dir=tmp_root / project_name,
                project_name=project_name,
                base_repo_override=base_repo_override,
                package_tarball=tarball_path,
            )
            artifacts.append(
                ReleaseArtifact(
                    filename=tarball_name,
                    kind="starter-tarball",
                    profile=profile,
                    bytes=tarball_path.stat().st_size,
                    sha256=_sha256_hex(tarball_path),
                )
            )

    lock = load_base_lock()
    manifest = ReleaseManifest(
        schema_version="1.0",
        version=clean_version,
        engineering_commit=get_git_head(REPO_ROOT),
        base_commit=lock["commit"],
        artifacts=artifacts,
    )
    manifest_path = output_dir / RELEASE_MANIFEST_FILENAME
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding=UTF8)

    checksum_lines = [f"{item['sha256']}  {item['filename']}" for item in artifacts]
    checksum_lines.append(f"{_sha256_hex(manifest_path)}  {RELEASE_MANIFEST_FILENAME}")
    (output_dir / CHECKSUMS_FILENAME).write_text("\n".join(checksum_lines) + "\n", encoding=UTF8)

    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="build_release.py",
        description="Build factory-gate wheel, 4 starter tarballs, and SHA256SUMS",
    )
    parser.add_argument("--version", required=True, help="Release tag/version (e.g. v0.1.0)")
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Destination directory (defaults to dist/release/<version>)",
    )
    parser.add_argument(
        "--base-repo",
        default=None,
        help="Optional local checkout path for ai-assisted-development",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    version = str(args.version)
    output_dir = (
        Path(str(args.output_dir))
        if args.output_dir is not None
        else REPO_ROOT / "dist" / "release" / version
    )
    base_override = Path(str(args.base_repo)) if args.base_repo is not None else None
    manifest = build_release_artifacts(
        version=version,
        output_dir=output_dir,
        base_repo_override=base_override,
    )
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
