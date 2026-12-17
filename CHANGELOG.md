# Changelog

## 0.4.6 — 2026-12-17

Hotfix: MCP `--selftest` reload hint used ASCII `->` so Windows cp1252 consoles do not crash after OK.

## 0.4.5 — 2026-12-17

Release-trust cut from DeepSeek + Qwen deliberation (`docs/deliberation/2026-12-17-external-max/`):

- Align `forkcast-native` to **0.4.5**; PyPI native publish uses `skip-existing`
- Publish workflow verifies core ↔ native version lock; clean-room PyPI smoke after upload
- `pip install 'dup-forkcast[native]'` pins matching native; doctor tips on skew
- MCP `--selftest` + README: Cursor reload hint; `docs/RELEASE.md` checklist
- Example reusable gate workflow under `examples/workflows/`

## 0.4.4 — 2026-12-17

External-user readiness (docs + MCP, no CLI bloat):

- MCP stdio: `forkcast_rank`, `forkcast_drift`, `forkcast_validate`
  (`forkcast mcp` / `forkcast-mcp`, protocol 2025-11-25, `--selftest`)
- Docs: SCORING, DRIFT, LIMITS, COMPARE, DETERMINISM, CI, OUTREACH
- README: 5-minute quick start, rank table, limits/compare/MCP; removed
  «never audit PASS» from the lead paragraph (Honesty section kept)
- `examples/payments` catalog; CI runs `forkcast mcp --selftest`
- `server.json` for registry metadata

## 0.4.3 — 2026-12-17

Close-out cut:

- PyPI auto-upload on `v*.*.*` tags for `dup-forkcast`
- `publish-native-pypi.yml` → optional `forkcast-native` on PyPI (win/linux)
- Gate drift: hard fail vs previous history seal (seed skip only if fewer than 2 seals)
- Profile card slot + install line on Gruver87 README

## 0.4.2 — 2026-12-16

Optional ship cut from the post-0.4.1 backlog:

- Composite Action `uses: Gruver87/dup-forkcast@v0.4.2` + reusable workflow
  `.github/workflows/reusable-gate.yml` (PR brief comment upsert)
- PyPI OIDC + `docs/PYPI.md` (Trusted Publisher; later enabled auto on tag in 0.4.3)
- Native wheels: ubuntu / windows × CPython 3.11–3.13 (no macOS)
- Dashboard: full EN/RU labels on all tabs; short root path in subtitle
- Install docs prefer PyPI; CI one-liner documented in README / release notes

## 0.4.1 — 2026-12-16

Ship cut: remaining trust tools + bilingual dashboard + showcase screenshots.

- `diff-catalog`, `parity` (python↔rust scores)
- Example workflow `.github/workflows/forkcast-gate.yml`
- Dashboard: EN/RU toggle, brief, determinism/parity pills, catalog hash
- API: `/api/determinism`, `/api/parity`, `/api/export?format=brief`
- `docs/console/console-{en,ru}.png` + `docs/CONSOLE.md` showcase shots
- Release workflow: collect native wheels from `native/target/wheels` only
  (Windows self-copy fix)

## 0.4.0 — 2026-12-16

Trust / CI contract (DeepSeek+Qwen full-max audit):

- Determinism: `forkcast verify --determinism` (+ `--fixtures` golden suite)
- Drift baseline block (`catalog_hash`, seal id, fileset); `--fail-on-contested`,
  `--fail-on-catalog-change`
- Semantic `validate --strict` with stable warning codes
- `.forkcastignore` + fileset hash in seals / rank JSON
- Catalog provenance; refuse sealing remote-sourced catalogs unless
  `--allow-remote-catalog`
- `rank --format brief` / `forkcast brief --pr`; `pack --pr-comment`
- `doctor --ci`; seal `--note` rationale

## 0.3.2 — 2026-12-16

Easy download / install for Windows + Linux:

- `scripts/install.ps1` — one-liner: `irm …/install.ps1 | iex`
- `scripts/install.sh` — one-liner: `curl …/install.sh | bash`
- GitHub Actions `release.yml` — on `v*` tag publishes wheels + native + install bundle zip
- `scripts/build_portable.ps1` / `.sh` — local sdist/wheel build
- `verify.sh` alongside `verify.ps1`
- `forkcast update` — check latest GitHub release + print install lines
- `forkcast batch` — rank many repos with one catalog
- project.urls + OS classifiers for discoverability

## 0.3.1 — 2026-12-16

Dashboard + compare max cut:

- Full ops dashboard: Rank / Explain / GitHub / Compare / Drift / Catalog / Ops
- API: `/api/catalog`, `/api/validate`, `/api/fork`, `/api/compare`, `/api/export`,
  `/api/remotes`, `/api/accel`, drift `?since=&fail_on=`
- `forkcast compare --right owner/repo` — same catalog across trees
- Export JSON / MD / SARIF from UI; contribution bars; history sparkline
- Bearer token field in UI; remote fetch rate-limit; cached remotes list

## 0.3.0 — 2026-12-16

Network GitHub scoring (local-first remains default):

- `forkcast --repo owner/repo rank` — fetch + score against workspace catalog
- `forkcast github fetch|info|rank owner/repo[@ref]`
- Tarball download via GitHub API (stdlib); optional `git clone --depth 1`
- Cache under `.forkcast/remotes/`; `FORKCAST_GITHUB_TOKEN` / `GITHUB_TOKEN`
- Dashboard: Rank GitHub + `POST /api/remote` / `GET /api/remote/info`
- Host allowlist: github.com only (no arbitrary URL fetch)

## 0.2.1 — 2026-12-16

Max-strength gaps from DeepSeek+Qwen audit:

- Fork `scope:` — limit morphometry clauses to a subtree
- `rank --format explain-json` / `--explain-json` — per-clause contributions
- `/api/rank?explain=1` — same attribution over the dashboard API
- `drift --since <seal> --fail-on <delta>` — CI baseline gate
- `serve --token` — Bearer auth for `/api/*`; CORS closed by default
- `catalog_version` + `forkcast validate`
- Doctor tips (scope, drift gates, serve bind policy)

## 0.2.0 — 2026-12-16

Final feature release:

- Live dashboard: `forkcast serve` + JSON API
- `doctor`, `pack`, `watch`
- Benefit-first README (no machine-local Install paths)
- Full command surface for CI + local ops

## 0.1.4 — 2026-12-16

- Optional Rust accelerator (`forkcast_native`) for tree walk, glob, text search
- `forkcast bench` — Python vs Rust morph timings
- Python fallback unchanged when native wheel absent
- CI job builds native on Ubuntu/Windows and runs bench

## 0.1.3 — 2026-12-16

- New clauses: `prefer_path`, `require_edge`, `text_absent`, `text_present`,
  `min_matches`, `max_matches`
- Stronger relative-import resolution in morphometry
- `forkcast freeze` (+ `--with-texts`) and `rank --freeze`
- `rank --format sarif` for CI annotations
- CI: checkout@v5 / setup-python@v6; freeze+SARIF smoke jobs

## 0.1.2 — 2026-12-16

- `rank --format html`
- `forkcast history` — archived seals
- `setting contested_at` for leadership contest threshold

## 0.1.1 — 2026-12-16

- `forkcast add` — append a fork to catalog (file or `forks/` dir)
- `forkcast drift` — compare current scores to previous seal
- seal history under `.forkcast/history/`
- multi-file catalogs (`forks/*.forkcast` merge)
- `setting ignore = [...]` for morphometry scan

## 0.1.0 — 2026-12-16

Initial release:

- `.forkcast` catalog format (competing futures)
- morphometry scan (paths, symbols, import edges)
- scoring clauses: present / absent / forbid_edge / prefer / avoid
- rank, show, verify, init, explain, selftest
- seals under `.forkcast/seal.json` (resemblance statement, not PASS)
- DeepSeek + Qwen deliberation on record under `_mega_deliberation/new-product-2026-12-16`
