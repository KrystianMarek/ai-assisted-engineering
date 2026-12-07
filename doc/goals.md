# Goals

Long-horizon (north star) and short-horizon (current cycle) goals. When a goal
is met, move it to "Achieved"; when direction changes, revise it and note the
change in [log.md](log.md).

## North star (long horizon)

- One-command, self-contained AI-led software engineering starters across Python, Go, Rust, and JS/TS with verifiable policy-as-code gates (`factory-gate`) and zero-clobber template upgrades.
- Clean separation of concerns: `ai-assisted-development` owns language-agnostic governance & LLM Wiki; `ai-assisted-engineering` pins it at release time and adds engineering toolchains, verification, and CI.

## Current cycle (short horizon)

- [ ] Adopt a tagged `v0.1.0` starter on the first production downstream service and incorporate real-world upgrade feedback into `v0.1.1`.

## Achieved

- [x] Created non-private repository `internal/ai-assisted-engineering` and bootstrapped from pinned `ai-assisted-development` commit `5819e3c`.
- [x] Generalized `factory-gate` into an installable Python wheel (`--project-root`, packaged schemas & default policy, decoupled contract tests) — `eng-baseline-gate`.
- [x] Delivered the Python pilot profile (`profiles/python/`) + release-time composer (`scripts/assemble.py`) with `.template-manifest.json` hash tracking — `eng-baseline-python`.
- [x] Passed the live "not-a-demo" release gate outside both source repos across all 4 languages, including ephemeral non-root Docker `R2` container CI for Python, Go, Rust, and TypeScript — `eng-baseline-release-gate`, `eng-baseline-polyglot`, `eng-release-docker-r2`.
- [x] Shipped release packaging (`scripts/build_release.py`), Forgejo Actions CI/release workflow, cross-release upgrade drill (`tests/test_release.py`), and `v0.1.0` release artifacts — `eng-release-workflow`, `eng-release-upgrade-drill`.

## Related

- [overview.md](overview.md) · [status.md](status.md)
- [vision/](vision/README.md) · [plans/](plans/README.md)
