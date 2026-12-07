# ai-assisted-engineering

AI-led software engineering baseline template composed at **release time** on top of [`ai-assisted-development`](https://github.com/KrystianMarek/ai-assisted-development).

## What This Repository Provides

- **Pinned governance & documentation base (`base.lock.json`):** Composes the exact allowlisted LLM Wiki, `AGENTS.md` / `CLAUDE.md`, `bd`, and `pre-commit` foundation from a pinned commit of `ai-assisted-development`.
- **Installable `factory-gate` CLI (`engine/factory-gate/`):** Policy-as-code verification engine (`policy.toml` + JSON Schema Evidence Envelopes + `0/1/2` Policy Decision Record + isolated `falsify-probe`) that operates on any standalone project via `--project-root` with packaged schemas and default policy inside the wheel.
- **Language profiles (`profiles/{python,go,rust,ts}/`):** Clean, renameable engineering starters wired with `mise`, strict linters/typecheckers, `gate.toml`, `THREAT_MODEL.md`, `AGENTS.engineering.md`, and ephemeral container CI.
- **Release-time composer & safe upgrader (`scripts/assemble.py`):** Renders self-contained project starters and records per-file SHA-256 hashes in `.template-manifest.json` so downstream upgrades preserve local edits instead of relying on `--force`.

## Quick Start

```bash
# Assemble a standalone Python starter (composed with pinned ai-assisted-development base)
uv run python scripts/assemble.py render --profile python --target /path/to/new-project --project-name my-service

# Check for upstream template updates without overwriting local edits
uv run python scripts/assemble.py diff --profile python --target /path/to/existing-project
```

See [`AGENTS.md`](./AGENTS.md) for agent workflow and conventions, and [`doc/overview.md`](./doc/overview.md) for the full architecture wiki.
