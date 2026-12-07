"""Tests for the release-time composer and hash-tracked safe upgrader."""

from __future__ import annotations

import hashlib
import json
import re
import tarfile
from typing import TYPE_CHECKING

import pytest

from scripts.assemble import (
    MANIFEST_FILENAME,
    DiffStatus,
    available_profiles,
    diff_or_upgrade,
    load_base_lock,
    render_starter,
)

if TYPE_CHECKING:
    from pathlib import Path

LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
PLACEHOLDER_RE = re.compile(r"\{\{[A-Z0-9_]+\}\}")

PROFILE_SENTINEL_FILES: dict[str, str] = {
    "python": "src/acme_widget/core.py",
    "go": "cmd/acme-widget/main.go",
    "rust": "src/lib.rs",
    "ts": "src/core.ts",
}


def _find_broken_markdown_links(root: Path) -> list[str]:
    broken: list[str] = []
    for md in sorted(root.rglob("*.md")):
        if ".git" in md.parts or ".venv" in md.parts:
            continue
        cleaned = re.sub(r"```.*?```", "", md.read_text(encoding="utf-8"), flags=re.DOTALL)
        for raw in LINK_RE.findall(cleaned):
            if raw.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target_rel = raw.split("#", 1)[0]
            if not target_rel:
                continue
            if not (md.parent / target_rel).resolve().exists():
                broken.append(f"{md.relative_to(root)} -> {raw}")
    return broken


def _find_unresolved_placeholders(root: Path) -> list[str]:
    hits: list[str] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if PLACEHOLDER_RE.search(content):
            hits.append(str(path.relative_to(root)))
    return hits


def test_available_profiles_includes_all_four_languages() -> None:
    assert available_profiles() == ["go", "python", "rust", "ts"]


@pytest.mark.parametrize("profile", ["python", "go", "rust", "ts"])
def test_render_all_profiles_are_self_contained(tmp_path: Path, profile: str) -> None:
    target = tmp_path / f"acme-widget-{profile}"
    tarball = tmp_path / f"acme-widget-{profile}.tar.gz"
    manifest = render_starter(
        profile=profile,
        target_dir=target,
        project_name="acme-widget",
        package_tarball=tarball,
    )

    lock = load_base_lock()
    assert manifest["profile"] == profile
    assert manifest["project_name"] == "acme-widget"
    assert manifest["package_name"] == "acme_widget"
    assert manifest["base_commit"] == lock["commit"]

    assert (target / "AGENTS.md").is_file()
    assert (target / "AGENTS.engineering.md").is_file()
    assert (target / "CLAUDE.md").is_symlink()
    assert (target / PROFILE_SENTINEL_FILES[profile]).is_file()
    assert (target / "gate.toml").is_file()
    assert (target / "ci" / "Containerfile").is_file()
    assert (target / "ci" / "verify-isolated.sh").is_file()
    assert (target / MANIFEST_FILENAME).is_file()
    assert not (target / ".gitignore.append").exists()
    assert not (target / ".pre-commit-config.append.yaml").exists()
    assert "AGENTS.engineering.md" in (target / "AGENTS.md").read_text(encoding="utf-8")
    assert _find_unresolved_placeholders(target) == []
    assert _find_broken_markdown_links(target) == []

    assert tarball.is_file()
    with tarfile.open(tarball, "r:gz") as archive:
        names = set(archive.getnames())
    assert "acme-widget/AGENTS.engineering.md" in names
    assert f"acme-widget/{PROFILE_SENTINEL_FILES[profile]}" in names
    assert f"acme-widget/{MANIFEST_FILENAME}" in names


def test_safe_upgrade_preserves_local_edits_and_updates_untouched_files(tmp_path: Path) -> None:
    target = tmp_path / "acme-widget"
    render_starter(profile="python", target_dir=target, project_name="acme-widget")

    eng_doc = target / "AGENTS.engineering.md"
    eng_doc.write_text(
        eng_doc.read_text(encoding="utf-8") + "\n# LOCAL-CUSTOM-RULE\n", encoding="utf-8"
    )
    readme = target / "README.md"
    readme.write_text("# Custom Acme Widget\n", encoding="utf-8")

    mdl = target / ".markdownlint.yaml"
    old_mdl_content = "# older upstream revision\nMD013: false\n"
    mdl.write_text(old_mdl_content, encoding="utf-8")
    manifest_path = target / MANIFEST_FILENAME
    manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_data["files"][".markdownlint.yaml"]["sha256"] = (
        "sha256:" + hashlib.sha256(old_mdl_content.encode("utf-8")).hexdigest()
    )
    manifest_path.write_text(json.dumps(manifest_data, indent=2) + "\n", encoding="utf-8")

    diff_report = diff_or_upgrade(target_dir=target, apply_changes=False)
    by_path = {entry["path"]: entry["status"] for entry in diff_report["entries"]}
    assert by_path["AGENTS.engineering.md"] == DiffStatus.LOCALLY_MODIFIED.value
    assert by_path["README.md"] == DiffStatus.SCAFFOLD_SKIP.value
    assert by_path[".markdownlint.yaml"] == DiffStatus.UPGRADE_SAFE.value

    up_report = diff_or_upgrade(target_dir=target, apply_changes=True)
    assert up_report["counts"][DiffStatus.UPGRADE_SAFE.value] == 1
    assert "# LOCAL-CUSTOM-RULE" in eng_doc.read_text(encoding="utf-8")
    assert readme.read_text(encoding="utf-8") == "# Custom Acme Widget\n"
    assert "older upstream revision" not in mdl.read_text(encoding="utf-8")
