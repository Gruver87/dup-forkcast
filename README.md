# Forkcast

See which architecture your codebase is **becoming** — before the team argues about it in a doc.

Declare competing design futures in a `.forkcast` catalog. Forkcast scores the repository morphometry (paths, imports, symbols, negative space) and ranks which future is winning, which is fading, and which expired unrealized. Use it in CI, freeze morph snapshots for regression, export SARIF, and open the live dashboard.

Optional Rust accelerator speeds tree walk / glob / text search; pure Python always works.

## Install

```powershell
pip install -e .
forkcast --version
```

Optional Rust accel:

```powershell
.\scripts\build_native.ps1
forkcast bench
```

## Quick start

```powershell
forkcast init
forkcast add --id edge_path --present "src/cache/**" --absent "src/legacy/**" --claim "edge wins"
forkcast rank
forkcast rank --strict
forkcast drift
forkcast history
forkcast freeze
forkcast doctor
forkcast pack --out forkcast-bundle.zip
forkcast serve
```

Dashboard: open the URL printed by `forkcast serve` (default `http://127.0.0.1:8766`).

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

setting ignore = ["tests", "examples"]
setting contested_at = 5

fork edge_cache {
    horizon: "2027-06-01"
    weight: 1.2
    claim: "Edge cache replaces legacy sessions"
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

Negative space (`require_absent`) is first-class: futures are partly defined by what must **not** appear.

## Commands

| Command | Purpose |
|---------|---------|
| `init` / `add` | Scaffold catalog / append a fork |
| `rank` | Score + seal (+ html/json/md/sarif) |
| `drift` / `history` | Leadership change vs prior seals |
| `freeze` | Morph snapshot for offline replay |
| `bench` | Python vs Rust morph timings |
| `doctor` | Health check (catalog, accel, seal) |
| `pack` | Zip evidence bundle |
| `watch` | Re-rank on an interval |
| `serve` | Local dashboard + JSON API |
| `verify` / `explain` / `selftest` | Seal check / docs / tests |

## Honesty

A high score means **resemblance** to a declared future — not audit PASS, production readiness, or proof of correctness. `--strict` fails when a fork is past its horizon and still unrealized.

## Verify

```powershell
.\verify.ps1
```
