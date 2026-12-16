# Forkcast dashboard (ops console)

**localhost only.** `forkcast serve` → http://127.0.0.1:8765/ (or `--port 8766`).

Scores = resemblance to declared futures. **Never** audit PASS.

| Русский | English |
|---------|---------|
| ![пульт RU](console/console-ru.png) | ![console EN](console/console-en.png) |

## Order

1. **Rank** — leader, spread, morphometry, doctor tips, brief / seal / export.
2. **Explain** — per-fork contributions (which clauses moved the score).
3. **GitHub** — fetch `owner/repo` (github.com only) and rank against the local catalog.
4. **Compare / Drift** — left vs right, or delta vs a previous seal.
5. **Catalog / Ops** — validate shape, determinism, accel parity, honesty note.

Languages in the header: **EN · RU** (all tabs). Subtitle shows a short root (`…/dup-forkcast`); full path is in the hover title. Screenshots from live Rank tab after `forkcast serve`.
