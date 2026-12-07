# Plan: Engineering Baseline Rollout (Python Pilot -> Polyglot)

## Objective

Build `internal/ai-assisted-engineering` as a release-time-composed software engineering baseline layered on a pinned commit of `ai-assisted-development`, delivering an installable `factory-gate` CLI wheel, hash-tracked safe upgrades, and self-contained starters for Python (pilot) followed by Go, Rust, and JS/TS.

## Scope

Included:

1. **Base pin (`base.lock.json`):** Pin `ai-assisted-development` commit `5819e3cb53ea62346553463f706e286f7952c4dd`.
2. **Generalized `factory-gate` (`engine/factory-gate/`):**
   - Installable Python package (`uv build --wheel`) with `factory-gate` console script.
   - Explicit `--project-root` (default `$PWD`), never resolving paths relative to `__file__`.
   - Packaged JSON Schemas (`schemas/`) and default 56-entry `policy.toml` inside `factory_gate.data` via `importlib.resources`.
   - Project-driven `contract_tests` (remove hardcoded `budgetcalc` `balance == 60` assumption; support optional JSON contract expectations or exit-0 verification from `gate.toml`).
   - Full `mypy --strict` (`disallow_any_explicit = true`), 18-group `ruff`, and `pytest` coverage.
3. **Python pilot profile & release composer (`profiles/python/`, `scripts/assemble.py`):**
   - Clean, renameable Python starter with `mise.toml`, `pyproject.toml`, `gate.toml`, `THREAT_MODEL.md`, `AGENTS.engineering.md`, `ci/Containerfile`, and `ci/verify-isolated.sh`.
   - `scripts/assemble.py` composes pinned `ai-assisted-development` base + selected profile + `.template-manifest.json` (SHA-256 hashes per rendered file) and supports `render`, `diff`, and `upgrade` (preserving locally modified files without `--force`).
4. **"Not-a-demo" release gate (`scripts/release_gate.py`):**
   - Render outside both source repos into `/tmp`, rename the app, replace sample logic/CLI, install the built `factory-gate` wheel into a clean venv, verify `factory-gate verify --tier R1` (envelopes bound to new repo's git SHA), `factory-gate probe`, ephemeral container CI, and safe upgrade preserving local edits.
5. **Polyglot expansion (`profiles/{go,rust,ts}/`):**
   - Add Go, Rust, and JS/TS profiles on the same generalized contract and pass the release gate for all 4 languages.

Excluded:

- Runtime multi-repo adoption (composition happens strictly at release/render time).
- Mutating `ai-assisted-development` with engineering-specific tooling.

## Tasks

- [x] Bootstrap `ai-assisted-engineering` from pinned `ai-assisted-development` (`5819e3c`) and pin `base.lock.json`
- [x] Generalize `factory-gate` into an installable wheel under `engine/factory-gate/` (`eng-baseline-gate`)
- [x] Build `profiles/python/` and `scripts/assemble.py` with `.template-manifest.json` hash-tracked safe upgrades (`eng-baseline-python`)
- [x] Execute and pass the "not-a-demo" release gate outside both source repos (`eng-baseline-release-gate`)
- [x] Add `profiles/go/`, `profiles/rust/`, and `profiles/ts/` and verify all 4 languages (`eng-baseline-polyglot`)

## Milestones

1. **M1 (Engine):** `factory-gate` wheel builds cleanly, passes `mypy --strict`, `ruff`, and unit tests. *(Complete)*
2. **M2 (Python Pilot + Release Gate):** Renamed non-demo Python project passes `factory-gate verify`, `probe`, Docker container CI, and safe upgrade outside both source repos. *(Complete)*
3. **M3 (Polyglot Complete):** Go, Rust, and JS/TS profiles pass the same end-to-end verification. *(Complete)*

## Dependencies

- `ai-assisted-development` commit `5819e3cb53ea62346553463f706e286f7952c4dd` (allowlist manifest + `--render-only` + `--ref`).
- Local toolchains: `uv`, `python3.12+`, `mise`, `go`, `cargo`/`rustc`, `node`/`npm`, `docker`, `pre-commit`, `bd`.

## Success Criteria

- `mypy --strict`, `ruff`, `pytest`, and `pre-commit run --all-files` exit `0`.
- Release gate proves a renamed, non-`budgetcalc` project outside both repos gets exit `0`, git-bound Evidence Envelopes, `PASS -> FAIL -> PASS` falsification probe, isolated container verification, and zero-clobber upgrade.
- All 4 language profiles pass end-to-end verification and are pushed to `origin/main` with synced `bd dolt push`.

## Related

- [../overview.md](../overview.md) · [../goals.md](../goals.md) · [../status.md](../status.md) · [../index.md](../index.md)
