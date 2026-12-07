# Wiki Log

Append-only chronological record of wiki activity. **Newest entries at the top.**

Each entry starts with a consistent prefix so the log is greppable:

```text
## [YYYY-MM-DD] <type> | <title>
```

Types: `ingest`, `decision`, `progress`, `lint`.
Timeline: `grep "^## \[" doc/log.md | head`.

---

## [2026-12-07] progress | Completed 4-language engineering baseline and passed live release gate

Completed `eng-baseline-gate`, `eng-baseline-python`, `eng-baseline-release-gate`, and `eng-baseline-polyglot`:

- Shipped installable `factory-gate` v0.2.0 wheel (`engine/factory-gate/`) with packaged 56-entry `policy.toml` + JSON Schemas, explicit `--project-root`, and project-driven `[contract]` validation.
- Shipped release-time composer (`scripts/assemble.py`) with 3-way SHA-256 `.template-manifest.json` hash-tracked safe upgrades and language profiles `profiles/{python,go,rust,ts}/`.
- Verified live "not-a-demo" release gate (`scripts/release_gate.py --all-profiles`) outside both repos: custom `acme-ledger` Python project passed 30/30 R1, fail-closed host R2 (`exit 2`), falsification probe, zero-bind-mount non-root Docker R2 CI (30/30, `isolated_executor: true`), and safe upgrade; Go, Rust, and TypeScript rendered starters each passed 30/30 R1 envelopes bound to their own git SHA plus isolated falsification probes.

## [2026-12-07] progress | Bootstrapped ai-assisted-engineering from pinned ai-assisted-development base

Initialized `internal/ai-assisted-engineering` from `ai-assisted-development` commit `5819e3cb53ea62346553463f706e286f7952c4dd` via `adopt.sh --ref`, pinned `base.lock.json`, wired `pre-commit` + `bd` Dolt sync, and filed rollout plan [2026-12-07-engineering-baseline-rollout.md](plans/2026-12-07-engineering-baseline-rollout.md).
