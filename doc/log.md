# Wiki Log

Append-only chronological record of wiki activity. **Newest entries at the top.**

Each entry starts with a consistent prefix so the log is greppable:

```
## [YYYY-MM-DD] <type> | <title>
```

Types: `ingest`, `decision`, `progress`, `lint`.
Timeline: `grep "^## \[" doc/log.md | head`.

---

## [2026-12-07] progress | Bootstrapped ai-assisted-engineering from pinned ai-assisted-development base

Initialized `internal/ai-assisted-engineering` from `ai-assisted-development` commit `5819e3cb53ea62346553463f706e286f7952c4dd` via `adopt.sh --ref`, pinned `base.lock.json`, wired `pre-commit` + `bd` Dolt sync, and filed rollout plan [2026-12-07-engineering-baseline-rollout.md](plans/2026-12-07-engineering-baseline-rollout.md).
