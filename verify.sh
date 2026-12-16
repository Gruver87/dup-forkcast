#!/usr/bin/env bash
# Local verification gate for dup-forkcast (Linux/macOS).
set -euo pipefail
cd "$(dirname "$0")"
echo "== pip install -e . =="
python3 -m pip install -e . -q
echo "== unittest =="
python3 -m unittest discover -s tests -v
echo "== doctor --ci =="
python3 -m forkcast doctor --ci
echo "== determinism fixtures =="
python3 -m forkcast verify --determinism --fixtures
echo "== dogfood rank --strict =="
python3 -m forkcast rank --strict --format text
echo "== pack --pr-comment =="
python3 -m forkcast pack --pr-comment --out .forkcast/verify-bundle.zip
echo "== selftest =="
python3 -m forkcast selftest
echo "== demo =="
python3 -m forkcast --root examples/demo rank --dry-run --format text
echo "OK: forkcast verify.sh green — dashboard: forkcast serve"
