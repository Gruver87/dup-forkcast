# Changelog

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
