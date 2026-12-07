# AGENTS.engineering.md

Engineering conventions for **`{{PROJECT_NAME}}`** (profile: `{{PROFILE}}`).
This file complements [`AGENTS.md`](./AGENTS.md) (which owns documentation, LLM Wiki, `bd`, and git completion rules) so engineering guidelines upgrade independently of project-specific governance edits.

## Verification & Quality Gates

- **Toolchain pinning:** Use [`mise`](https://mise.jdx.dev/) (`mise.toml`) for language runtime versions and standard tasks.
- **Policy-as-code verification (`factory-gate`):**
  - Local pre-PR verification (Risk Tier `R1`):
    ```bash
    factory-gate verify --project-root . --tier R1 --intent <bd-ticket-or-pr-id>
    ```
  - Isolated falsifiability probe (proves tests catch a seeded defect in a temp copy without poisoning host build caches):
    ```bash
    factory-gate probe --project-root .
    ```
  - High-risk (`R2`+) isolated container verification (fail-closed on host; requires non-root ephemeral container):
    ```bash
    ./ci/verify-isolated.sh R2 <bd-ticket-or-pr-id>
    ```
- **Contract:** `factory-gate` prints a single Policy Decision Record JSON object to `stdout`, human-readable progress to `stderr`, and exits `0` (accepted), `1` (rejected), or `2` (blocked / missing tool / unisolated R2).
- **Evidence artifacts:** Persisted under `.factory-gate/evidence/<run-id>/` (gitignored).

## Safe Template Upgrades

This repository records template-owned file hashes in `.template-manifest.json`.
When upgrading from a newer `ai-assisted-engineering` release:

- Files whose local SHA-256 still matches `.template-manifest.json` update cleanly (`UPGRADE_SAFE`).
- Files you have customized locally (`LOCALLY_MODIFIED`) and project-owned scaffold files (`README.md`, `doc/overview.md`, `src/`, `tests/`) are preserved automatically.
