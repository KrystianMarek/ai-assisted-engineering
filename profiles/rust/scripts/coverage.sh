#!/usr/bin/env sh
set -eu

find_llvm_tool() {
  tool="$1"
  sysroot="$(rustc --print sysroot)"
  for candidate in \
    "$sysroot"/lib/rustlib/*/bin/"$tool" \
    /opt/homebrew/opt/llvm/bin/"$tool" \
    /opt/homebrew/opt/llvm@22/bin/"$tool" \
    /usr/local/opt/llvm/bin/"$tool" \
    "$(command -v "$tool" 2>/dev/null || true)" \
    "$(xcrun --find "$tool" 2>/dev/null || true)"
  do
    if [ -n "$candidate" ] && [ -x "$candidate" ]; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done
  return 1
}

PROFDATA="$(find_llvm_tool llvm-profdata || true)"
LLVMCOV="$(find_llvm_tool llvm-cov || true)"

if [ -z "$PROFDATA" ] || [ -z "$LLVMCOV" ]; then
  echo "llvm-profdata/llvm-cov not found" >&2
  exit 2
fi

COV_DIR="target/cov"
rm -rf "$COV_DIR"
mkdir -p "$COV_DIR"

LLVM_PROFILE_FILE="$COV_DIR/{{PACKAGE_NAME}}-%p-%m.profraw" \
  RUSTFLAGS="-C instrument-coverage" \
  cargo test --locked --target-dir "$COV_DIR/target" >/dev/null

"$PROFDATA" merge -sparse "$COV_DIR"/*.profraw -o "$COV_DIR/merged.profdata"

BINS=""
find "$COV_DIR/target/debug" -maxdepth 5 -type f \( -name '{{PROJECT_NAME}}' -o -name '{{PACKAGE_NAME}}-*' -o -name 'suite-*' \) -perm -111 > "$COV_DIR/bins.list"
while IFS= read -r f; do
  case "$f" in
    *.d|*.rlib|*.rmeta|*.dSYM*) continue ;;
    *) BINS="$BINS --object $f" ;;
  esac
done < "$COV_DIR/bins.list"

# shellcheck disable=SC2086
"$LLVMCOV" report --instr-profile="$COV_DIR/merged.profdata" --ignore-filename-regex='/.cargo/|/rustc/|tests/' $BINS
