# Overview

The synthesis front page of this wiki — the high-level idea, kept current as the
project evolves. Start here, then follow the links.

## What this is

`ai-assisted-engineering` is the standardized engineering baseline for new AI-led software repositories. It composes the language-agnostic documentation and governance foundation from a pinned commit of `ai-assisted-development` with an installable policy-as-code verification engine (`factory-gate`), language profiles (`python`, `go`, `rust`, `ts`), ephemeral container CI, and hash-tracked upgrade tooling.

**Primary language / runtime:** Python 3.12+ (engine & composer), plus Go, Rust, and JS/TS language profiles
**Package manager:** `uv` (Python), `mise` (polyglot toolchain pinning), `pre-commit` (commit gates)

## Architecture at a Glance

```text
ai-assisted-development (pinned commit in base.lock.json)
        │  adopt.sh --render-only --ref <sha>
        ▼
scripts/assemble.py ◄── profiles/<lang>/ + AGENTS.engineering.md
        │
        ▼
Self-contained starter (+ .template-manifest.json SHA-256 hashes)
        │
        ▼
Adopter repo runs `factory-gate verify --project-root . --tier R1`
```

## The core idea

1. **Compose at release time, not adoption time:** Adopters run one command against one self-contained artifact rather than chasing two repositories at runtime.
2. **Keep `ai-assisted-development` pure:** Documentation-only and research repos stay lightweight; engineering repos inherit governance cleanly without drift.
3. **Verify against reality:** Every release must pass the "not-a-demo" gate outside both source checkouts (renamed app, custom domain logic, installed wheel, envelopes bound to the new repo's git revision, container CI, safe upgrade).

## Related

- [goals.md](goals.md) · [status.md](status.md) · [index.md](index.md) · [log.md](log.md)
- [plans/2026-12-07-engineering-baseline-rollout.md](plans/2026-12-07-engineering-baseline-rollout.md)
- [../README.md](../README.md) · [../AGENTS.md](../AGENTS.md)
