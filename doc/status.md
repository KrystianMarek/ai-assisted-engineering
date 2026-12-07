# Status

Current progress snapshot — the narrative complement to `bd status`. Refresh on
any status change and during each [wiki-lint](runbooks/wiki-lint.md) pass. For
the live work queue, run `bd ready` and `bd status`.

_Last updated: 2026-12-07_

## In progress

- _none_ — `eng-baseline` and `eng-release` (`v0.1.0`) are complete across all four profiles (`python`, `go`, `rust`, `ts`).

## Done recently

- Verified ephemeral non-root Docker `R2` container CI across all four profiles (`python`, `go`, `rust`, `ts`) via `scripts/release_gate.py --all-profiles` (`30/30` envelopes each, `isolated_executor: true`, exact `git_revision` binding, zero host bind mounts) (`eng-release-docker-r2`).
- Shipped release packager (`scripts/build_release.py`) and CI/release workflows (`.github/workflows/ci-release.yml`, `.forgejo/workflows/ci-release.yml`) emitting the `factory-gate` wheel, 4 starter `.tar.gz` bundles, `release-manifest.json`, and `SHA256SUMS` (`eng-release-workflow`).
- Prepared repository for public GitHub publication: switched `base.lock.json` to public HTTPS pinned at `ai-assisted-development@bae767e`, added `AI_ASSISTED_DEV_REPO` override support, added package license/URL metadata, and verified anonymous HTTPS rendering.
- Verified cross-release upgrade drill from unpacked `v0.1.0` tarball to simulated `v0.1.1` upstream changes (`tests/test_release.py`), confirming `ADD` + `UPGRADE_SAFE` apply cleanly while preserving `LOCALLY_MODIFIED` template files and project scaffolds (`eng-release-upgrade-drill`).

## Blocked / waiting

- _none_

## Next up

- Collect feedback from the first production service adopting `v0.1.0` and iterate on `v0.1.1` starter upgrades.

## Related

- [goals.md](goals.md) · [log.md](log.md) · [index.md](index.md)
