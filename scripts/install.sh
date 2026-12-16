#!/usr/bin/env bash
# Forkcast one-liner installer for Linux / macOS.
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/Gruver87/dup-forkcast/main/scripts/install.sh | bash
#   curl -fsSL .../install.sh | bash -s -- --with-native
#   ./scripts/install.sh --from-release
set -euo pipefail

REPO="Gruver87/dup-forkcast"
WITH_NATIVE=0
FROM_RELEASE=0
VERSION="latest"
PYTHON="${PYTHON:-python3}"

for arg in "$@"; do
  case "$arg" in
    --with-native) WITH_NATIVE=1 ;;
    --from-release) FROM_RELEASE=1 ;;
    --version=*) VERSION="${arg#*=}" ;;
    --python=*) PYTHON="${arg#*=}" ;;
    -h|--help)
      echo "Usage: install.sh [--from-release] [--with-native] [--version=vX.Y.Z] [--python=python3]"
      exit 0
      ;;
  esac
done

echo "== Forkcast install (POSIX) =="
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "Need $PYTHON on PATH (3.10+)." >&2
  exit 1
fi
"$PYTHON" - <<'PY'
import sys
assert sys.version_info >= (3, 10), sys.version
print("python", ".".join(map(str, sys.version_info[:3])))
PY

"$PYTHON" -m pip install --upgrade pip setuptools wheel -q

installed=0
if [[ "$FROM_RELEASE" -eq 1 ]]; then
  echo "Fetching GitHub release asset ($VERSION)…"
  if [[ "$VERSION" == "latest" ]]; then
    api="https://api.github.com/repos/${REPO}/releases/latest"
  else
    api="https://api.github.com/repos/${REPO}/releases/tags/${VERSION}"
  fi
  tmpdir="$(mktemp -d)"
  trap 'rm -rf "$tmpdir"' EXIT
  curl -fsSL "$api" -o "$tmpdir/rel.json"
  wheel_url="$("$PYTHON" - <<'PY' "$tmpdir/rel.json"
import json, sys
rel = json.load(open(sys.argv[1], encoding="utf-8"))
assets = rel.get("assets") or []
pick = None
for a in assets:
    n = a.get("name") or ""
    if n.startswith("dup_forkcast-") and n.endswith("-py3-none-any.whl"):
        pick = a
        break
if pick is None:
    for a in assets:
        n = a.get("name") or ""
        if n.startswith("dup_forkcast-") and n.endswith(".whl"):
            pick = a
            break
if not pick:
    raise SystemExit(2)
print(pick["browser_download_url"])
print(pick["name"])
PY
)" || true
  if [[ -n "${wheel_url:-}" ]]; then
    url="$(echo "$wheel_url" | head -n1)"
    name="$(echo "$wheel_url" | tail -n1)"
    curl -fsSL "$url" -o "$tmpdir/$name"
    "$PYTHON" -m pip install --upgrade "$tmpdir/$name"
    installed=1
    echo "installed wheel $name"
  else
    echo "No wheel on release; falling back to git."
  fi
fi

if [[ "$installed" -eq 0 ]]; then
  if ! "$PYTHON" -m pip install --upgrade "dup-forkcast"; then
    echo "PyPI miss — installing from GitHub…"
    "$PYTHON" -m pip install --upgrade "git+https://github.com/${REPO}.git"
  fi
fi

if [[ "$WITH_NATIVE" -eq 1 ]]; then
  echo "Optional Rust accel…"
  if ! "$PYTHON" -m pip install --upgrade "forkcast-native"; then
    echo "PyPI miss for forkcast-native — building from source (needs Rust + maturin)…"
    src="$(mktemp -d)"
    git clone --depth 1 "https://github.com/${REPO}.git" "$src"
    (
      cd "$src/native"
      "$PYTHON" -m pip install -U maturin -q
      maturin build --release
      wheel="$(find . -name 'forkcast_native-*.whl' | head -n 1)"
      if [[ -n "$wheel" ]]; then
        "$PYTHON" -m pip install --force-reinstall "$wheel"
      fi
    )
    rm -rf "$src"
  fi
fi

"$PYTHON" -m forkcast --version
"$PYTHON" -m forkcast doctor --format text 2>/dev/null | head -n 8 || true
echo
echo "OK. Try:"
echo "  forkcast init"
echo "  forkcast serve"
echo "  forkcast --repo owner/repo rank"
echo "Resemblance scores ≠ audit PASS."
