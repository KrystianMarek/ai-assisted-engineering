#!/usr/bin/env bash
# ci/verify-isolated.sh — Run factory-gate inside an ephemeral, non-root container.
# Usage: ./ci/verify-isolated.sh [R1|R2] [intent-id] [optional-factory-gate-wheel-path]
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TIER="${1:-R2}"
INTENT="${2:-container-ci}"
WHEEL_PATH="${3:-${FACTORY_GATE_WHEEL:-}}"
IMAGE_TAG="factory-gate-ci-{{PROJECT_NAME}}:local"

if ! command -v docker >/dev/null 2>&1; then
  echo "verify-isolated.sh: docker is required for isolated container verification" >&2
  exit 2
fi

BUILD_CTX="$(mktemp -d)"
cleanup() { rm -rf "$BUILD_CTX"; }
trap cleanup EXIT

cp -f "$PROJECT_DIR/ci/Containerfile" "$BUILD_CTX/Containerfile"
if [[ -n "$WHEEL_PATH" && -f "$WHEEL_PATH" ]]; then
  cp -f "$WHEEL_PATH" "$BUILD_CTX/$(basename "$WHEEL_PATH")"
  HAS_LOCAL_WHEEL=1
else
  HAS_LOCAL_WHEEL=0
fi

echo "[ci] building ephemeral image $IMAGE_TAG ..." >&2
docker build \
  --quiet \
  --build-arg "HAS_LOCAL_WHEEL=$HAS_LOCAL_WHEEL" \
  -t "$IMAGE_TAG" \
  -f "$BUILD_CTX/Containerfile" \
  "$BUILD_CTX" >/dev/null

echo "[ci] running isolated factory-gate verify (tier=$TIER, intent=$INTENT) ..." >&2
COPYFILE_DISABLE=1 tar -C "$PROJECT_DIR" \
  --exclude='.venv' \
  --exclude='.factory-gate' \
  --exclude='dist' \
  --exclude='node_modules' \
  --exclude='target' \
  --exclude='.pytest_cache' \
  --exclude='.mypy_cache' \
  --exclude='.ruff_cache' \
  --exclude='__pycache__' \
  -cf - . \
| docker run \
  --rm \
  -i \
  --cap-drop=ALL \
  --security-opt=no-new-privileges:true \
  -e "FACTORY_ISOLATED=1" \
  -e "FACTORY_EXECUTOR_ID=ephemeral-container-ci" \
  "$IMAGE_TAG" \
  bash -euo pipefail -c '
    tar -C /workspace --no-same-owner -xf - >&2
    cd /workspace
    if [[ -f /workspace/ci/container-prepare.sh ]]; then
      bash /workspace/ci/container-prepare.sh >&2
    fi
    factory-gate verify --project-root /workspace --tier "'"$TIER"'" --intent "'"$INTENT"'" --isolated
  '
