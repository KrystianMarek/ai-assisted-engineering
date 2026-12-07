# Status

Current progress snapshot — the narrative complement to `bd status`. Refresh on
any status change and during each [wiki-lint](runbooks/wiki-lint.md) pass. For
the live work queue, run `bd ready` and `bd status`.

_Last updated: 2026-12-07_

## In progress

- `eng-baseline-gate`: Generalizing `factory-gate` into an installable CLI package under `engine/factory-gate/`.

## Done recently

- Bootstrapped `ai-assisted-engineering` from pinned `ai-assisted-development` commit `5819e3cb53ea62346553463f706e286f7952c4dd` (`base.lock.json`).
- Configured `pre-commit` + `bd` Dolt tracking (`eng-baseline` epic created).

## Blocked / waiting

- _none_

## Next up

- `eng-baseline-python`: Python pilot profile + `scripts/assemble.py` release composer + `.template-manifest.json`.
- `eng-baseline-release-gate`: "Not-a-demo" E2E release gate outside both source repos.
- `eng-baseline-polyglot`: Go, Rust, and JS/TS profiles.

## Related

- [goals.md](goals.md) · [log.md](log.md) · [index.md](index.md)
