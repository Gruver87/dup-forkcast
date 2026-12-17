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

Declare competing design futures in a `.forkcast` catalog. Forkcast scores repository morphometry (paths, imports, symbols, negative space) and ranks which future is winning, which is fading, and which expired unrealized. Use it in CI, freeze morph snapshots for regression, export SARIF, and open the live dashboard.

Optional Rust accelerator speeds tree walk / glob / text search; pure Python always works. CI can gate on drift, contested leadership, catalog hash changes, and scoring determinism.

**v0.4.6** · Docs: [SCORING](docs/SCORING.md) · [DRIFT](docs/DRIFT.md) · [DETERMINISM](docs/DETERMINISM.md) · [CI](docs/CI.md) · [LIMITS](docs/LIMITS.md) · [COMPARE](docs/COMPARE.md)

## Install

```bash
pip install dup-forkcast==0.4.6
pip install 'dup-forkcast[native]==0.4.6'   # optional matching Rust accel (win/linux)
forkcast --version
```

```powershell
irm https://raw.githubusercontent.com/Gruver87/dup-forkcast/main/scripts/install.ps1 | iex
```

Release ritual: [docs/RELEASE.md](docs/RELEASE.md) · PyPI contract: [docs/PYPI.md](docs/PYPI.md)

## Quick start (≈5 minutes)

```bash
pip install dup-forkcast==0.4.6
forkcast init
forkcast add --id edge_path --present "src/cache/**" --absent "src/legacy/**" --claim "edge wins"
forkcast validate --strict
forkcast rank
```

Example ranking table:

```text
Future            Score   Status
edge_cache         85.0   emerging
legacy_sessions    20.0   fading
```

Try the payments demo:

```bash
forkcast --root examples/payments rank --dry-run --format text
```

## Catalog fragment

```forkcast
catalog "payments"
catalog_version 1
setting contested_at = 5

fork edge_cache {
    horizon: "2027-06-01"
    weight: 1.2
    claim: "Edge cache replaces legacy sessions"
    scope: ["src/**"]
    require_present: ["src/cache/edge.py"]
    require_absent: ["src/legacy/sessions/**"]
    prefer_symbol: ["EdgeCache"]
    avoid_symbol: ["LegacySession"]
    realize_at: 75
}
```

Negative space (`require_absent`) is first-class. Details: [docs/SCORING.md](docs/SCORING.md).

## Determinism

Forkcast is deterministic: same input → same score, ranking, and SARIF.

```bash
forkcast verify --determinism --fixtures
```

See [docs/DETERMINISM.md](docs/DETERMINISM.md).

## CI / PR comment

```yaml
- uses: Gruver87/dup-forkcast@v0.4.6
  with:
    comment-pr: true
```

In a PR, Forkcast comments ranking + drift (`forkcast brief --pr`). Example and setup: [docs/CI.md](docs/CI.md).

## MCP (3 tools)

`forkcast_rank` · `forkcast_drift` · `forkcast_validate`  
Protocol `2025-11-25` · `forkcast mcp --selftest` · entry point `forkcast-mcp`

```json
{
  "mcpServers": {
    "forkcast": {
      "command": "forkcast",
      "args": ["mcp"]
    }
  }
}
```

If Cursor does not list `forkcast_*` tools after adding the server: **Reload Window** / restart MCP (Settings -> MCP).

## What Forkcast does **not** do

- Not a test runner, type checker, linter, or code-review substitute  
- Not runtime monitoring  
- Not audit PASS / production readiness / proof of correctness  

Full list: [docs/LIMITS.md](docs/LIMITS.md).

## How it differs

| Peer | Role | Forkcast |
|------|------|----------|
| ADRE | defender (drift vs learned arch) | prophet (rank futures) |
| archfit | validator (fitness) | analyst (ranking) |
| ArchUnit | test (pass/fail) | rating (ordered scores) |

More: [docs/COMPARE.md](docs/COMPARE.md).

## More commands

```bash
forkcast drift --since latest --fail-on 15 --fail-on-contested
forkcast brief --pr
forkcast serve --token SECRET
forkcast --repo owner/repo rank
forkcast compare --right owner/other-repo
forkcast doctor --ci
forkcast pack --pr-comment --out forkcast-bundle.zip
```

Dashboard: `forkcast serve` → http://127.0.0.1:8766/

## Honesty

A high score means **resemblance** to a declared future — not audit PASS, production readiness, or proof of correctness. `--strict` fails when a fork is past its horizon and still unrealized.

## Verify

```powershell
.\verify.ps1
```
