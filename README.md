# ai-assisted-engineering

AI-led software engineering baseline template composed at **release time** on top of [`ai-assisted-development`](https://github.com/KrystianMarek/ai-assisted-development).

## What This Repository Provides

- **Pinned governance & documentation base (`base.lock.json`):** Composes the exact allowlisted LLM Wiki, `AGENTS.md` / `CLAUDE.md`, `bd`, and `pre-commit` foundation from a pinned commit of `ai-assisted-development` over public HTTPS (or a local checkout via `--base-repo` / `AI_ASSISTED_DEV_REPO`).
- **Installable `factory-gate` CLI (`engine/factory-gate/`):** Policy-as-code verification engine (`policy.toml` + JSON Schema Evidence Envelopes + `0/1/2` Policy Decision Record + isolated `falsify-probe`) that operates on any standalone project via `--project-root` with packaged schemas and default policy inside the wheel.
- **Language profiles (`profiles/{python,go,rust,ts}/`):** Clean, renameable engineering starters wired with `mise`, strict linters/typecheckers, `gate.toml`, `THREAT_MODEL.md`, `AGENTS.engineering.md`, and zero-bind-mount ephemeral container CI.
- **Release-time composer & safe upgrader (`scripts/assemble.py`):** Renders self-contained project starters (and optional `.tar.gz` release archives) and records per-file SHA-256 hashes in `.template-manifest.json` so downstream upgrades preserve local edits without `--force`.

## Available Profiles

| Profile | Toolchain / Build | Linter & Static Analysis | Lockfile |
| --- | --- | --- | --- |
| `python` | `uv`, Python 3.13, `pytest` | `ruff` (18 rule groups), `mypy --strict` | `uv.lock` |
| `go` | `go` (stdlib, `CGO_ENABLED=0`) | `gofmt`, `golangci-lint` v2, `go vet` | `go.sum` |
| `rust` | `cargo` (edition 2021, `--locked`) | `cargo fmt --check`, `cargo clippy -D warnings` | `Cargo.lock` |
| `ts` | Node 22+, `tsc`, `node:test` | `biome check`, `tsc --noEmit` (strict) | `package-lock.json` |

## Quick Usage Reference

### 1. Render a standalone starter (and optional release tarball)

```bash
# Render a self-contained starter (profile: python | go | rust | ts)
uv run python -m scripts.assemble render \
  --profile python \
  --project-name my-service \
  --target /path/to/my-service

# Also emit a distributable .tar.gz starter bundle
uv run python -m scripts.assemble render \
  --profile python \
  --project-name my-service \
  --target /path/to/my-service \
  --package-tarball dist/my-service-starter.tar.gz

# Optional: point at a local clone of ai-assisted-development for offline rendering
AI_ASSISTED_DEV_REPO=/path/to/ai-assisted-development \
  uv run python -m scripts.assemble render --profile python --project-name my-service --target /path/to/my-service
```

### 2. Install or build `factory-gate`

```bash
# Option A: install directly from a GitHub Release wheel
uv tool install https://github.com/KrystianMarek/ai-assisted-engineering/releases/download/v0.1.0/factory_gate-0.2.0-py3-none-any.whl

# Option B: build the standalone wheel from source (engine/factory-gate/dist/factory_gate-*.whl)
(cd engine/factory-gate && uv build --wheel)
uv tool install engine/factory-gate/dist/factory_gate-*.whl
```

### 3. Bootstrap and verify inside a rendered project

```bash
cd /path/to/my-service

# Initialize git, pre-commit hooks, and bd tracking (safe to re-run)
./bootstrap.sh

# Seed dependencies once (Python: uv sync --group dev | TypeScript: npm install | Go & Rust: pre-seeded)

# Local pre-PR verification (Risk Tier R1)
factory-gate verify --project-root . --tier R1 --intent <ticket-id>

# Isolated seeded-defect falsifiability probe (does not mutate host worktree)
factory-gate probe --project-root .

# High-risk (R2+) isolated non-root container verification (zero host bind mounts)
./ci/verify-isolated.sh R2 <ticket-id> /path/to/factory_gate-*.whl
```

### 4. Preview and apply safe template upgrades

```bash
# Read-only 3-way SHA-256 diff against the current template
uv run python -m scripts.assemble diff --target /path/to/my-service

# Apply ADD and UPGRADE_SAFE updates while preserving LOCALLY_MODIFIED files and scaffolds
uv run python -m scripts.assemble upgrade --target /path/to/my-service
```

### 5. Run the live 4-language release gate & build release artifacts

```bash
# Verifies custom Python domain + rendered Go, Rust, and TypeScript starters
# (R1, falsification probe, and ephemeral non-root Docker R2 CI) outside this repository
uv run python -m scripts.release_gate --all-profiles

# Build wheel, 4 starter .tar.gz bundles, release-manifest.json, and SHA256SUMS
uv run python -m scripts.build_release --version v0.1.0 --output-dir dist/release/v0.1.0
```

## Documentation

See [`AGENTS.md`](./AGENTS.md) for agent workflow and conventions, and [`doc/overview.md`](./doc/overview.md) for the full architecture wiki.
