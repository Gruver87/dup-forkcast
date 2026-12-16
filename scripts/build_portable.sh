#!/usr/bin/env bash
# Build sdist + wheel into dist/ for GitHub Releases / local share.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m pip install -U build -q
rm -rf dist build *.egg-info
python3 -m build
ls -la dist
echo "Portable artifacts in dist/ — pip install dist/dup_forkcast-*.whl"
