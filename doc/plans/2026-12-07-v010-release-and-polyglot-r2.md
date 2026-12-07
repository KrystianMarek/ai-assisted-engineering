# Plan: v0.1.0 Release & Polyglot Docker R2 Hardening

## Objective

Complete `eng-release` by proving ephemeral non-root Docker `R2` container CI across all four language profiles (`python`, `go`, `rust`, `ts`), shipping automated release packaging + Forgejo Actions workflows, cutting the `v0.1.0` release with verified artifacts (`factory-gate` wheel, 4 starter `.tar.gz` bundles, and `SHA256SUMS`), and verifying a cross-release upgrade drill.

## Scope

Included:

1. **Polyglot Docker `R2` (`eng-release-docker-r2`):**
   - Extend `scripts/release_gate.py --all-profiles` to run `./ci/verify-isolated.sh R2` inside ephemeral non-root containers for `go`, `rust`, and `ts` in addition to `python`.
   - Fix any container toolchain, non-root permission, or lockfile/lint/coverage edge cases exposed during live container execution.
2. **Release automation & `v0.1.0` (`eng-release-workflow`):**
   - Add `scripts/build_release.py` (strict `mypy` + `ruff`) that builds the `factory-gate` wheel, assembles all 4 starter `.tar.gz` bundles with a specified release tag, and generates `SHA256SUMS`.
   - Add Forgejo Actions CI & release workflow (`.forgejo/workflows/ci-release.yml`) for PR/push validation and tagged release artifact publication.
   - Cut and publish `v0.1.0` on `internal/ai-assisted-engineering` with attached verified artifacts.
3. **Cross-release upgrade drill (`eng-release-upgrade-drill`):**
   - Add an automated cross-revision upgrade test (and execute live against rendered starters) proving `UPGRADE_SAFE` updates apply cleanly across upstream template changes while `LOCALLY_MODIFIED` template files and project scaffolds are preserved untouched.

Excluded:

- Publishing `factory-gate` to public PyPI (artifacts are distributed via repository releases).

## Tasks

- [x] Extend `scripts/release_gate.py` for Go, Rust, and TS Docker `R2` verification and pass live (`eng-release-docker-r2`)
- [x] Add `scripts/build_release.py` + `.forgejo/workflows/ci-release.yml`, test locally, and publish `v0.1.0` (`eng-release-workflow`)
- [x] Verify cross-release upgrade drill and update wiki (`eng-release-upgrade-drill`)

## Milestones

1. **M1:** Live `scripts/release_gate.py --all-profiles` passes Docker `R2` (`isolated_executor: true`, 30/30 envelopes) across all 4 languages.
2. **M2:** `v0.1.0` release is published with `factory-gate` wheel, 4 starter `.tar.gz` bundles, and `SHA256SUMS`.
3. **M3:** Cross-release upgrade drill passes and wiki/tracker are up to date.

## Dependencies

- Docker daemon available for container image builds (`python:3.13-slim`, `golang:1.24-bookworm`, `rust:1.86-slim-bookworm`, `node:22-slim`).
- `fj` CLI authenticated against `internal/ai-assisted-engineering`.

## Success Criteria

- `mypy --strict`, `ruff`, `pytest`, `pre-commit run --all-files`, and `scripts/release_gate.py --all-profiles` (including Docker `R2` for all 4 profiles) exit `0`.
- `v0.1.0` release exists on remote with verified wheel, 4 starter `.tar.gz` bundles, and `SHA256SUMS`.
- All `eng-release*` `bd` issues closed and pushed.

## Related

- [../overview.md](../overview.md) · [../goals.md](../goals.md) · [../status.md](../status.md) · [../index.md](../index.md)
