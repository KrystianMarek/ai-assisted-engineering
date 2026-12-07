# Status

Current progress snapshot — the narrative complement to `bd status`. Refresh on
any status change and during each [wiki-lint](runbooks/wiki-lint.md) pass. For
the live work queue, run `bd ready` and `bd status`.

_Last updated: 2026-12-07_

## In progress

- _none_ — Initial engineering baseline rollout (`eng-baseline`) is complete across all four profiles (`python`, `go`, `rust`, `ts`).

## Done recently

- Bootstrapped `ai-assisted-engineering` from pinned `ai-assisted-development` commit `5819e3cb53ea62346553463f706e286f7952c4dd` (`base.lock.json`).
- Shipped installable `factory-gate` v0.2.0 wheel (`engine/factory-gate/`) with `--project-root`, packaged schemas & 56-entry `policy.toml`, project-driven JSON Schema `[contract]`, `VIRTUAL_ENV`-scrubbed subprocess execution, and strict `mypy`/`ruff`/`pytest` (`eng-baseline-gate`).
- Shipped release-time composer and 3-way SHA-256 safe upgrader (`scripts/assemble.py` + `.template-manifest.json`) and Python pilot profile (`profiles/python/`, `profiles/_shared/`) (`eng-baseline-python`).
- Passed the live "not-a-demo" release gate (`scripts/release_gate.py`) completely outside both source repos: custom `acme-ledger` (`compute_invoice`) passed 30/30 R1 gates bound to its own git SHA, fail-closed host R2 exit `2`, isolated falsification probe, zero-bind-mount non-root Docker R2 CI (30/30, `isolated_executor: true`), and zero-clobber safe upgrade (`eng-baseline-release-gate`).
- Added `profiles/go/`, `profiles/rust/`, and `profiles/ts/` and verified all 4 language profiles end-to-end (`30/30` R1 envelopes + isolated falsification probe each) (`eng-baseline-polyglot`).

## Blocked / waiting

- _none_

## Next up

- Cut tagged releases (`.tar.gz` starter bundles + `factory-gate` wheel artifacts) and monitor downstream adoption feedback.

## Related

- [goals.md](goals.md) · [log.md](log.md) · [index.md](index.md)
