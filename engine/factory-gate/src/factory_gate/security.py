"""Secret scanning/redaction, config schema checks, and CycloneDX-style SBOM provenance."""

from __future__ import annotations

import hashlib
import json
import re
import tomllib
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Final

from .models import (
    COMPONENT_TYPE_APPLICATION,
    COMPONENT_TYPE_LIBRARY,
    CYCLONEDX_BOM_VERSION,
    CYCLONEDX_FORMAT,
    CYCLONEDX_SPEC_VERSION,
    DEFAULT_COMPONENT_VERSION,
    DEFAULT_PACKAGE_VERSION,
    EVIDENCE_PARENT_DIR_NAME,
    MISSING_DIGEST,
    SHA256_CHUNK_SIZE,
    SHA256_PREFIX,
    UNKNOWN_LICENSE,
    UTF8,
    LockfileName,
    SbomComponent,
    SbomDocument,
    SbomMetadata,
    SbomProperty,
    SecretFinding,
    SecretRule,
)

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

SECRET_PATTERNS: Final[tuple[tuple[SecretRule, re.Pattern[str]], ...]] = (
    (SecretRule.AWS_ACCESS_KEY, re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    (SecretRule.GITHUB_PAT, re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    (SecretRule.GENERIC_SK_TOKEN, re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    (SecretRule.PRIVATE_KEY_BLOCK, re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    (
        SecretRule.INLINE_SECRET_ASSIGNMENT,
        re.compile(
            r"(?i)\b(?:api_key|secret_key|access_token|private_token)"
            r"\s*[:=]\s*['\"][A-Za-z0-9_\-/+=]{16,}['\"]"
        ),
    ),
)

SKIP_DIRS: Final[frozenset[str]] = frozenset(
    {
        ".git",
        ".beads",
        ".venv",
        "node_modules",
        "target",
        "dist",
        "build",
        ".evidence",
        EVIDENCE_PARENT_DIR_NAME,
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "__pycache__",
        ".stryker-tmp",
        "mutants.out",
    }
)

BINARY_SUFFIXES: Final[frozenset[str]] = frozenset(
    {".png", ".jpg", ".jpeg", ".gif", ".wasm", ".bin", ".exe", ".pyc", ".whl"}
)

CONFIG_FILENAMES: Final[frozenset[str]] = frozenset(
    {
        "mise.toml",
        "policy.toml",
        "gate.toml",
        "pyproject.toml",
        "Cargo.toml",
        "mutants.toml",
        "package.json",
        "tsconfig.json",
        "stryker.config.json",
        ".template-manifest.json",
    }
)

SCHEMA_FILE_SUFFIX: Final[str] = ".schema.json"
TOML_SUFFIX: Final[str] = ".toml"
JSON_SUFFIX: Final[str] = ".json"
GO_MOD_VERSION_SUFFIX: Final[str] = "/go.mod"
NODE_MODULES_PREFIX: Final[str] = "node_modules/"
GO_SUM_MIN_PARTS: Final[int] = 2


def sha256_bytes(data: bytes) -> str:
    return f"{SHA256_PREFIX}{hashlib.sha256(data).hexdigest()}"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(SHA256_CHUNK_SIZE):
            digest.update(chunk)
    return f"{SHA256_PREFIX}{digest.hexdigest()}"


def redact_text(text: str) -> tuple[str, int]:
    """Redact credential-like patterns and return (redacted_text, match_count)."""
    total = 0
    redacted = text
    for rule, pattern in SECRET_PATTERNS:
        redacted, count = pattern.subn(f"[REDACTED:{rule.value}]", redacted)
        total += count
    return redacted, total


def _is_skipped_path(path: Path, root: Path) -> bool:
    return any(part in SKIP_DIRS for part in path.relative_to(root).parts)


def scan_directory_for_secrets(root: Path) -> list[SecretFinding]:
    """Scan text files under root for secret patterns without returning raw secret values."""
    findings: list[SecretFinding] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or _is_skipped_path(path, root):
            continue
        if path.suffix.lower() in BINARY_SUFFIXES:
            continue
        try:
            content = path.read_text(encoding=UTF8)
        except (OSError, UnicodeDecodeError):
            continue
        rel_path = str(path.relative_to(root))
        for lineno, line in enumerate(content.splitlines(), start=1):
            for rule, pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    findings.append(SecretFinding(file=rel_path, line=lineno, rule=rule.value))
    return findings


def validate_configs(root: Path) -> tuple[bool, list[str], int]:
    """Validate TOML/JSON config files under root and ensure zero embedded secrets."""
    errors: list[str] = []
    checked = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file() or _is_skipped_path(path, root):
            continue
        if path.name not in CONFIG_FILENAMES and not path.name.endswith(SCHEMA_FILE_SUFFIX):
            continue
        checked += 1
        rel = str(path.relative_to(root))
        try:
            content = path.read_text(encoding=UTF8)
            if path.suffix == TOML_SUFFIX:
                tomllib.loads(content)
            elif path.suffix == JSON_SUFFIX:
                json.loads(content)
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError, json.JSONDecodeError) as exc:
            errors.append(f"{rel}: parse error: {exc}")
            continue
        _, secret_hits = redact_text(content)
        if secret_hits > 0:
            errors.append(f"{rel}: contains {secret_hits} secret-like value(s)")
    return (not errors and checked > 0), errors, checked


def _parse_go_sum_components(lock_path: Path) -> list[SbomComponent]:
    components: list[SbomComponent] = []
    seen: set[tuple[str, str]] = set()
    for line in lock_path.read_text(encoding=UTF8).splitlines():
        parts = line.split()
        if len(parts) < GO_SUM_MIN_PARTS:
            continue
        key = (parts[0], parts[1].removesuffix(GO_MOD_VERSION_SUFFIX))
        if key not in seen:
            seen.add(key)
            components.append(
                SbomComponent(type=COMPONENT_TYPE_LIBRARY, name=key[0], version=key[1])
            )
    return components


def _parse_toml_package_components(lock_path: Path) -> list[SbomComponent]:
    data = tomllib.loads(lock_path.read_text(encoding=UTF8))
    raw_packages = data.get("package", [])
    if not isinstance(raw_packages, list):
        return []
    return [
        SbomComponent(
            type=COMPONENT_TYPE_LIBRARY,
            name=str(pkg.get("name", "")),
            version=str(pkg.get("version", "")),
        )
        for pkg in raw_packages
        if isinstance(pkg, dict)
    ]


def _parse_npm_lock_components(lock_path: Path) -> list[SbomComponent]:
    data = json.loads(lock_path.read_text(encoding=UTF8))
    raw_packages = data.get("packages", {})
    if not isinstance(raw_packages, dict):
        return []
    components: list[SbomComponent] = []
    for pkg_path, info in raw_packages.items():
        if not pkg_path or not isinstance(info, dict):
            continue
        pkg_name = str(info.get("name") or str(pkg_path).split(NODE_MODULES_PREFIX)[-1])
        components.append(
            SbomComponent(
                type=COMPONENT_TYPE_LIBRARY,
                name=pkg_name,
                version=str(info.get("version", DEFAULT_PACKAGE_VERSION)),
                license=str(info.get("license", UNKNOWN_LICENSE)),
            )
        )
    return components


def _extract_lockfile_components(lock_path: Path) -> list[SbomComponent]:
    if not lock_path.is_file():
        return []
    if lock_path.name == LockfileName.GO_SUM:
        return _parse_go_sum_components(lock_path)
    if lock_path.name in (LockfileName.CARGO_LOCK, LockfileName.UV_LOCK):
        return _parse_toml_package_components(lock_path)
    if lock_path.name == LockfileName.PACKAGE_LOCK_JSON:
        return _parse_npm_lock_components(lock_path)
    return []


def generate_sbom(
    project_name: str,
    project_dir: Path,
    lockfile_rel: str,
    artifact_digests: Mapping[str, str],
    *,
    project_version: str = DEFAULT_COMPONENT_VERSION,
) -> SbomDocument:
    """Generate a lightweight CycloneDX 1.5 JSON SBOM bound to the project lockfile."""
    lock_path = project_dir / lockfile_rel
    lock_digest = sha256_file(lock_path) if lock_path.is_file() else MISSING_DIGEST
    components = _extract_lockfile_components(lock_path)

    return SbomDocument(
        bomFormat=CYCLONEDX_FORMAT,
        specVersion=CYCLONEDX_SPEC_VERSION,
        version=CYCLONEDX_BOM_VERSION,
        metadata=SbomMetadata(
            timestamp=datetime.now(UTC).isoformat(),
            component=SbomComponent(
                type=COMPONENT_TYPE_APPLICATION,
                name=project_name,
                version=project_version,
            ),
            properties=[
                SbomProperty(name="lockfile", value=lockfile_rel),
                SbomProperty(name="lockfile_digest", value=lock_digest),
                SbomProperty(
                    name="artifact_digests",
                    value=json.dumps(dict(artifact_digests), sort_keys=True),
                ),
            ],
        ),
        components=components,
    )
