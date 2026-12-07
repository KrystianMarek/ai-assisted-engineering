#!/usr/bin/env bash
# bootstrap.sh — Initialize local git hooks (pre-commit + bd) in this rendered starter.
# Safe to re-run; does not require a checkout of ai-assisted-development or ai-assisted-engineering.
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROLE="maintainer"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --role) ROLE="$2"; shift 2 ;;
    --help|-h)
      echo "Usage: ./bootstrap.sh [--role maintainer|contributor]"
      exit 0
      ;;
    *) echo "Unknown flag: $1" >&2; exit 2 ;;
  esac
done

git -C "$PROJECT_DIR" rev-parse --git-dir >/dev/null 2>&1 || git -C "$PROJECT_DIR" init -q

if command -v pre-commit >/dev/null 2>&1; then
  if [[ ! -f "$PROJECT_DIR/.git/hooks/pre-commit" ]] || ! grep -q "BEGIN BEADS INTEGRATION" "$PROJECT_DIR/.git/hooks/pre-commit"; then
    (cd "$PROJECT_DIR" && pre-commit install)
  fi
fi

if command -v bd >/dev/null 2>&1 && command -v dolt >/dev/null 2>&1; then
  if [[ ! -f "$PROJECT_DIR/.beads/config.yaml" ]]; then
    (cd "$PROJECT_DIR" && bd init) || true
  fi
  git -C "$PROJECT_DIR" config beads.role "$ROLE"
fi

echo "Bootstrap complete for $PROJECT_DIR."
