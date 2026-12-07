# Goals

Long-horizon (north star) and short-horizon (current cycle) goals. When a goal
is met, move it to "Achieved"; when direction changes, revise it and note the
change in [log.md](log.md).

## North star (long horizon)

- One-command, self-contained AI-led software engineering starters across Python, Go, Rust, and JS/TS with verifiable policy-as-code gates (`factory-gate`) and zero-clobber template upgrades.
- Clean separation of concerns: `ai-assisted-development` owns language-agnostic governance & LLM Wiki; `ai-assisted-engineering` pins it at release time and adds engineering toolchains, verification, and CI.

## Current cycle (short horizon)

- [ ] Generalize `factory-gate` into an installable Python wheel (`--project-root`, packaged schemas & default policy, decoupled contract tests) — `eng-baseline-gate`.
- [ ] Deliver the Python pilot profile (`profiles/python/`) + release-time composer (`scripts/assemble.py`) with `.template-manifest.json` hash tracking — `eng-baseline-python`.
- [ ] Pass the "not-a-demo" release gate outside both source repos — `eng-baseline-release-gate`.
- [ ] Expand profiles to Go, Rust, and JS/TS and verify all 4 languages end-to-end — `eng-baseline-polyglot`.

## Achieved

- [x] Created non-private repository `internal/ai-assisted-engineering` and bootstrapped from pinned `ai-assisted-development` commit `5819e3c`.

## Related

- [overview.md](overview.md) · [status.md](status.md)
- [vision/](vision/README.md) · [plans/](plans/README.md)
