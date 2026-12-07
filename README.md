# ai-assisted-engineering

AI-led software engineering baseline template composed at **release time** on top of [`ai-assisted-development`](https://github.com/KrystianMarek/ai-assisted-development).

## What This Repository Provides

- **Pinned governance & documentation base (`base.lock.json`):** Composes the exact allowlisted LLM Wiki, `AGENTS.md` / `CLAUDE.md`, `bd`, and `pre-commit` foundation from a pinned commit of `ai-assisted-development`.
- **Installable `factory-gate` CLI (`engine/factory-gate/`):** Policy-as-code verification engine (`policy.toml` + JSON Schema Evidence Envelopes + `0/1/2` Policy Decision Record + isolated `falsify-probe`) that operates on any standalone project via `--project-root` with packaged schemas and default policy inside the wheel.
- **Language profiles (`profiles/{python,go,rust,ts}/`):** Clean, renameable engineering starters wired with `mise`, strict linters/typecheckers, `gate.toml`, `THREAT_MODEL.md`, `AGENTS.engineering.md`, and zero-bind-mount ephemeral container CI.
- **Release-time composer & safe upgrader (`scripts/assemble.py`):** Renders self-contained project starters (and optional `.tar.gz` release archives) and records per-file SHA-256 hashes in `.template-manifest.json` so downstream upgrades preserve local edits without `--force`.

## Quick Start

```bash
# Render a self-contained starter for python, go, rust, or ts
uv run python -m scripts.assemble render \
  --profile python \
  --target /path/to/my-service \
  --project-name my-service

# Preview upstream template updates (read-only 3-way SHA-256 diff)
uv run python -m scripts.assemble diff --target /path/to/my-service

# Apply safe upstream updates while preserving locally customized files
uv run python -m scripts.assemble upgrade --target /path/to/my-service

# Run the live "not-a-demo" release gate across all 4 languages outside this repo
uv run python -m scripts.release_gate --all-profiles
```

See [`AGENTS.md`](./AGENTS.md) for agent workflow and conventions, and [`doc/overview.md`](./doc/overview.md) for the full architecture wiki.
