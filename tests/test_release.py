"""Tests for release artifact packaging and cross-release upgrade drills."""

from __future__ import annotations

import hashlib
import json
import shutil
import tarfile
from typing import TYPE_CHECKING

import scripts.assemble as assemble_mod
from scripts.assemble import (
    MANIFEST_FILENAME,
    PROFILES_DIR,
    DiffStatus,
    diff_or_upgrade,
)
from scripts.build_release import (
    CHECKSUMS_FILENAME,
    RELEASE_MANIFEST_FILENAME,
    build_release_artifacts,
)

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

EXPECTED_PROFILE_COUNT = 4
EXPECTED_ARTIFACT_COUNT = 1 + EXPECTED_PROFILE_COUNT


def _sha256_hex(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_build_release_artifacts_emits_verified_bundle(tmp_path: Path) -> None:
    out_dir = tmp_path / "release-v0.1.0"
    manifest = build_release_artifacts(version="v0.1.0", output_dir=out_dir)

    assert manifest["version"] == "v0.1.0"
    assert len(manifest["artifacts"]) == EXPECTED_ARTIFACT_COUNT

    kinds = [item["kind"] for item in manifest["artifacts"]]
    assert kinds.count("wheel") == 1
    assert kinds.count("starter-tarball") == EXPECTED_PROFILE_COUNT

    for item in manifest["artifacts"]:
        artifact_path = out_dir / item["filename"]
        assert artifact_path.is_file()
        assert artifact_path.stat().st_size == item["bytes"]
        assert _sha256_hex(artifact_path) == item["sha256"]

    checksums_text = (out_dir / CHECKSUMS_FILENAME).read_text(encoding="utf-8")
    lines = [line for line in checksums_text.splitlines() if line.strip()]
    assert len(lines) == EXPECTED_ARTIFACT_COUNT + 1
    for line in lines:
        expected_hex, filename = line.split("  ", 1)
        assert _sha256_hex(out_dir / filename) == expected_hex

    manifest_file = json.loads((out_dir / RELEASE_MANIFEST_FILENAME).read_text(encoding="utf-8"))
    assert manifest_file["version"] == "v0.1.0"


def test_cross_release_upgrade_drill_from_tarball(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Adopt a v0.1.0 tarball, customize it, then upgrade to a simulated v0.1.1 release."""
    out_dir = tmp_path / "release-v0.1.0"
    build_release_artifacts(version="v0.1.0", output_dir=out_dir)

    tarball = out_dir / "ai-assisted-engineering-v0.1.0-python-starter.tar.gz"
    extract_dir = tmp_path / "downstream"
    extract_dir.mkdir()
    with tarfile.open(tarball, "r:gz") as archive:
        archive.extractall(extract_dir, filter="tar")
    project_dir = extract_dir / "starter-python"

    # Downstream team customizes a scaffold file and a template-owned file
    readme = project_dir / "README.md"
    readme.write_text("# Downstream Production Service\n", encoding="utf-8")
    core_py = project_dir / "src" / "starter_python" / "core.py"
    core_py.write_text(
        core_py.read_text(encoding="utf-8") + "\n# CUSTOM_DOMAIN\n", encoding="utf-8"
    )
    eng_doc = project_dir / "AGENTS.engineering.md"
    eng_doc.write_text(
        eng_doc.read_text(encoding="utf-8") + "\n# TEAM_LOCAL_RULE\n", encoding="utf-8"
    )

    # Simulate v0.1.1 upstream release in an isolated profiles copy:
    # - modifies untouched template-owned file (ci/container-prepare.sh)
    # - adds a brand-new template-owned file (ci/RELEASE_NOTES.txt)
    v011_profiles = tmp_path / "profiles-v011"
    shutil.copytree(PROFILES_DIR, v011_profiles)
    prep = v011_profiles / "python" / "ci" / "container-prepare.sh"
    prep.write_text(prep.read_text(encoding="utf-8") + "# v0.1.1 hardening\n", encoding="utf-8")
    (v011_profiles / "_shared" / "ci" / "RELEASE_NOTES.txt").write_text(
        "v0.1.1 release notes\n", encoding="utf-8"
    )
    monkeypatch.setattr(assemble_mod, "PROFILES_DIR", v011_profiles)

    # 1. Read-only diff classifies every case accurately
    diff_report = diff_or_upgrade(target_dir=project_dir, apply_changes=False)
    by_path = {entry["path"]: entry["status"] for entry in diff_report["entries"]}
    assert by_path["ci/RELEASE_NOTES.txt"] == DiffStatus.ADD.value
    assert by_path["ci/container-prepare.sh"] == DiffStatus.UPGRADE_SAFE.value
    assert by_path["AGENTS.engineering.md"] == DiffStatus.LOCALLY_MODIFIED.value
    assert by_path["README.md"] == DiffStatus.SCAFFOLD_SKIP.value
    assert by_path["src/starter_python/core.py"] == DiffStatus.SCAFFOLD_SKIP.value
    assert not (project_dir / "ci" / "RELEASE_NOTES.txt").exists()

    # 2. Safe upgrade applies ADD + UPGRADE_SAFE and preserves local edits + scaffolds
    up_report = diff_or_upgrade(target_dir=project_dir, apply_changes=True)
    assert up_report["counts"][DiffStatus.ADD.value] == 1
    assert up_report["counts"][DiffStatus.UPGRADE_SAFE.value] == 1
    assert (project_dir / "ci" / "RELEASE_NOTES.txt").read_text(
        encoding="utf-8"
    ) == "v0.1.1 release notes\n"
    assert "# v0.1.1 hardening" in (project_dir / "ci" / "container-prepare.sh").read_text(
        encoding="utf-8"
    )
    assert "# TEAM_LOCAL_RULE" in eng_doc.read_text(encoding="utf-8")
    assert readme.read_text(encoding="utf-8") == "# Downstream Production Service\n"
    assert "# CUSTOM_DOMAIN" in core_py.read_text(encoding="utf-8")

    # 3. Manifest is updated so a second diff is idempotent (0 ADD, 0 UPGRADE_SAFE)
    manifest_after = json.loads((project_dir / MANIFEST_FILENAME).read_text(encoding="utf-8"))
    assert "ci/RELEASE_NOTES.txt" in manifest_after["files"]
    second_diff = diff_or_upgrade(target_dir=project_dir, apply_changes=False)
    assert second_diff["counts"][DiffStatus.ADD.value] == 0
    assert second_diff["counts"][DiffStatus.UPGRADE_SAFE.value] == 0
    assert second_diff["counts"][DiffStatus.LOCALLY_MODIFIED.value] == 1
