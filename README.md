<p align="center">
  <a href="https://github.com/Gruver87">
    <img src="https://raw.githubusercontent.com/Gruver87/Gruver87/main/assets/card-dup-forkcast.png" alt="dup-forkcast — competing design futures by morphometry" width="880" />
  </a>
</p>

# Forkcast

See which architecture your codebase is **becoming** — before the team argues about it in a doc.

| Русский | English |
|---------|---------|
| ![пульт RU](docs/console/console-ru.png) | ![console EN](docs/console/console-en.png) |

Declare competing design futures in a `.forkcast` catalog. Forkcast scores the repository morphometry (paths, imports, symbols, negative space) and ranks which future is winning, which is fading, and which expired unrealized. Use it in CI, freeze morph snapshots for regression, export SARIF, and open the live dashboard.

Optional Rust accelerator speeds tree walk / glob / text search; pure Python always works. CI can gate on drift, contested leadership, catalog hash changes, and scoring determinism — scores remain resemblance, never audit PASS.

## Install

```bash
pip install dup-forkcast
pip install forkcast-native   # optional Rust accel (win/linux)
forkcast --version
```

**Windows (PowerShell, one line):**

```powershell
irm https://raw.githubusercontent.com/Gruver87/dup-forkcast/main/scripts/install.ps1 | iex
```

**Linux / macOS (one line):**

```bash
curl -fsSL https://raw.githubusercontent.com/Gruver87/dup-forkcast/main/scripts/install.sh | bash
```

From a [GitHub Release](https://github.com/Gruver87/dup-forkcast/releases) wheel if PyPI is unreachable:

```powershell
pip install dup_forkcast-*-py3-none-any.whl
```

Dev checkout:

```powershell
pip install -e .
forkcast --version
```

### CI one-liner (other repos)

```yaml
name: Forkcast
on: [push, pull_request]
permissions:
  contents: read
  pull-requests: write
jobs:
  gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - uses: Gruver87/dup-forkcast@v0.4.3
        with:
          comment-pr: true
```

Or call the reusable workflow:

```yaml
jobs:
  forkcast:
    uses: Gruver87/dup-forkcast/.github/workflows/reusable-gate.yml@v0.4.3
    permissions:
      contents: read
      pull-requests: write
```

Optional Rust accel (faster morph scan):

```powershell
.\scripts\build_native.ps1
# Linux: cd native && maturin build --release && pip install target/wheels/forkcast_native-*.whl
forkcast bench
```

Check for a newer release (does not auto-install):

```powershell
forkcast update
```

## Quick start

```powershell
forkcast init
forkcast add --id edge_path --present "src/cache/**" --absent "src/legacy/**" --claim "edge wins"
forkcast validate --strict
forkcast rank
forkcast rank --strict
forkcast rank --format brief
forkcast rank --format explain-json
forkcast brief --pr
forkcast drift --since latest --fail-on 15 --fail-on-contested
forkcast verify --determinism --fixtures
forkcast history
forkcast freeze
forkcast doctor --ci
forkcast pack --pr-comment --out forkcast-bundle.zip
forkcast serve --token SECRET
```

### GitHub (network)

Score a remote tree with your local catalog (or the repo’s own `.forkcast` if present):

```powershell
forkcast --repo owner/repo rank
forkcast github fetch owner/repo@main
forkcast github info owner/repo
forkcast github rank https://github.com/owner/repo
```

Optional auth for private repos / higher rate limits: set `FORKCAST_GITHUB_TOKEN` or `GITHUB_TOKEN` (never commit it). Cache lives under `.forkcast/remotes/`.

Dashboard: `forkcast serve` → `http://127.0.0.1:8766` — tabs Rank / Explain / GitHub / Compare / Drift / Catalog / Ops. Pass `--token` to gate `/api/*`. Export JSON/MD/SARIF from the UI.

Compare the same catalog across trees:

```powershell
forkcast compare --right owner/other-repo
forkcast compare --left owner/a --right owner/b --format json
```

Also useful:

```powershell
forkcast rank --format html --out .forkcast/report.html
forkcast rank --format sarif --out .forkcast/rank.sarif
forkcast rank --freeze .forkcast/morph-freeze.json --dry-run
forkcast watch --seconds 5
forkcast explain
```

## Artifact: `.forkcast`

```forkcast
catalog "payments"
catalog_version 1

setting ignore = ["tests", "examples"]
setting contested_at = 5

fork edge_cache {
    horizon: "2027-06-01"
    weight: 1.2
    claim: "Edge cache replaces legacy sessions"
    scope: ["src/**"]
    require_present: ["src/cache/edge.py"]
    require_absent: ["src/legacy/sessions/**"]
    forbid_edge: { from: ["src/api/**"], to: ["src/db/**"] }
    prefer_symbol: ["EdgeCache"]
    avoid_symbol: ["LegacySession"]
    text_absent: { scope: ["src/**/*.py"], pattern: "shell\\s*=\\s*True" }
    min_matches: { pattern: "src/cache/**/*.py", count: 1 }
    realize_at: 75
}
```

Negative space (`require_absent`) is first-class: futures are partly defined by what must **not** appear. Optional `scope` limits which paths a fork evaluates.

## Commands

| Command | Purpose |
|---------|---------|
| `init` / `add` | Scaffold catalog / append a fork |
| `validate` | Catalog shape/semantics (`--strict`) |
| `rank` | Score + seal (+ brief/explain-json/html/sarif) |
| `brief` | Compact CI/PR explanation |
| `drift` / `history` | Baseline-aware drift; `--fail-on*` CI gates |
| `verify` | Seal check or `--determinism` / `--fixtures` |
| `freeze` | Morph snapshot for offline replay |
| `bench` | Python vs Rust morph timings |
| `doctor` | Health check + actionable tips |
| `pack` | Zip evidence bundle |
| `watch` | Re-rank on an interval |
| `serve` | Local dashboard + JSON API (`--token`, Rank GitHub) |
| `github` | Fetch / info / rank a GitHub repo over the network |
| `compare` | Same catalog vs local and/or two GitHub trees |
| `batch` | Rank many GitHub repos / paths at once |
| `update` | Check GitHub Releases for a newer version |
| `verify` / `explain` / `selftest` | Seal check / docs / tests |

## Honesty

A high score means **resemblance** to a declared future — not audit PASS, production readiness, or proof of correctness. `--strict` fails when a fork is past its horizon and still unrealized.

## Verify

```powershell
.\verify.ps1
```
