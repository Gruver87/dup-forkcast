# Forkcast external-readiness audit — 2026-12-17

Product: **dup-forkcast** (PyPI `dup-forkcast` **v0.4.5**, optional `forkcast-native` still **0.4.3** on PyPI).
Author: DUP Labs / Uladzimir Dabranski. Repo: https://github.com/Gruver87/dup-forkcast

## What already shipped (do NOT ask to rebuild)

- Morphometry scoring, catalog DSL, negative space, seals, drift gates, contested, freeze/SARIF
- Determinism fixtures + `forkcast verify --determinism --fixtures`
- GitHub Action + reusable gate + PR brief comment
- PyPI OIDC for `dup-forkcast` (0.4.4 live); native win/linux wheels (0.4.3 already uploaded)
- Dashboard EN/RU, compare/batch/github remote, doctor/pack
- MCP: exactly 3 tools (`forkcast_rank`, `forkcast_drift`, `forkcast_validate`), protocol 2025-11-25, `--selftest`, Cursor mcp.json
- Docs: SCORING, DRIFT, LIMITS, COMPARE, DETERMINISM, CI, OUTREACH, PYPI, CONSOLE
- README 5-min quickstart, honesty section kept (lead «never audit PASS» trimmed)
- examples/demo + examples/payments
- Constraints: no 49 MCP tools, no second engine, no CLI bloat, free first, no invented PASS/soak

## Known residual

- Tag `v0.4.4` retriggered native publish → PyPI `400 File already exists` (native still versioned 0.4.3)
- Outreach list in docs only — no Show HN / Reddit posts yet
- Cursor MCP may need reload in open sessions

## Your job

Output **ONLY valid JSON** (no markdown fences) with this schema:

```json
{
  "critical_now": [{"id":"C1","title":"...","why":"...","effort":"S|M|L","ship_in":"0.4.5|docs|ops"}],
  "should_do_soon": [{"id":"S1","title":"...","why":"...","effort":"S|M|L"}],
  "explicitly_skip": [{"id":"X1","title":"...","why":"..."}],
  "max_ship_set_0_4_5": ["C1","..."],
  "one_paragraph_verdict": "..."
}
```

Rules:
- Prefer **critical for external users** (first 5 minutes, trust, install, CI, honesty, MCP, version skew) over new features.
- Cap `critical_now` at ≤7 items. Cap `max_ship_set_0_4_5` at what one engineer can finish in a focused session.
- Do not invent that CI is red or PyPI missing if not stated.
- Do not recommend SaaS, LLM auto-futures, macOS native as critical.
- Be concrete (file/command level when possible).
