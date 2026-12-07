# Wiki Log

Append-only chronological record of wiki activity. **Newest entries at the top.**

Each entry starts with a consistent prefix so the log is greppable:

```text
## [YYYY-MM-DD] <type> | <title>
```

Types: `ingest`, `decision`, `progress`, `lint`.
Timeline: `grep "^## \[" doc/log.md | head`.

---

## [2026-12-07] progress | Prepared repository for public GitHub release

- Switched `base.lock.json` to public HTTPS (`https://github.com/KrystianMarek/ai-assisted-development.git`), bumped pinned base commit to `bae767e`, and replaced `local_fallback` with explicit `--base-repo` / `AI_ASSISTED_DEV_REPO` overrides.
- Added `.github/workflows/ci-release.yml` (4-language toolchain setup, live release gate, and GitHub Release publication on `v*` tags), Apache-2.0 / repository URL metadata in both `pyproject.toml` files, and GitHub Release install instructions in `README.md`.

## [2026-12-07] progress | Verified 4-language Docker R2 CI, shipped release automation, and cut v0.1.0

Completed `eng-release` (`eng-release-docker-r2`, `eng-release-workflow`, `eng-release-upgrade-drill`; see [2026-12-07-v010-release-and-polyglot-r2.md](plans/2026-12-07-v010-release-and-polyglot-r2.md)):

- Extended `scripts/release_gate.py --all-profiles` to run `./ci/verify-isolated.sh R2` inside ephemeral non-root containers for Go, Rust, and TypeScript in addition to Python; all 4 passed `30/30` envelopes with `isolated_executor: true` and exact `git_revision` binding.
- Added `scripts/build_release.py`, `.forgejo/workflows/ci-release.yml`, and `tests/test_release.py` (including an end-to-end `v0.1.0 -> v0.1.1` tarball upgrade drill) and published `v0.1.0` with wheel, 4 starter tarballs, `release-manifest.json`, and `SHA256SUMS`.

## [2026-12-07] progress | Completed 4-language engineering baseline and passed live release gate

Completed `eng-baseline-gate`, `eng-baseline-python`, `eng-baseline-release-gate`, and `eng-baseline-polyglot`:

- Shipped installable `factory-gate` v0.2.0 wheel (`engine/factory-gate/`) with packaged 56-entry `policy.toml` + JSON Schemas, explicit `--project-root`, and project-driven `[contract]` validation.
- Shipped release-time composer (`scripts/assemble.py`) with 3-way SHA-256 `.template-manifest.json` hash-tracked safe upgrades and language profiles `profiles/{python,go,rust,ts}/`.
- Verified live "not-a-demo" release gate (`scripts/release_gate.py --all-profiles`) outside both repos: custom `acme-ledger` Python project passed 30/30 R1, fail-closed host R2 (`exit 2`), falsification probe, zero-bind-mount non-root Docker R2 CI (30/30, `isolated_executor: true`), and safe upgrade; Go, Rust, and TypeScript rendered starters each passed 30/30 R1 envelopes bound to their own git SHA plus isolated falsification probes.

## [2026-12-07] progress | Bootstrapped ai-assisted-engineering from pinned ai-assisted-development base

Initialized `ai-assisted-engineering` from `ai-assisted-development` commit `5819e3cb53ea62346553463f706e286f7952c4dd` via `adopt.sh --ref`, pinned `base.lock.json`, wired `pre-commit` + `bd` Dolt sync, and filed rollout plan [2026-12-07-engineering-baseline-rollout.md](plans/2026-12-07-engineering-baseline-rollout.md).
