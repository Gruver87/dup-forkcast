# Scoring — how Forkcast ranks futures

A **score** is a resemblance measure of how much the current tree looks like one declared future. It is **not** audit PASS, correctness, or production readiness.

## Formula

Each fork lists scorable **clauses**. Empty clause lists → score `0`.

Otherwise every clause gets an equal share of **100** points:

```text
share = 100 / N_clauses
raw   = clamp(Σ share × frac_i, 0..100)
weighted = raw × fork.weight
```

Ranking uses **`weighted`** (then `score`, then id) so heavier futures can lead with a slightly lower raw resemblance.

| Clause | `frac` when matched | `frac` when missed |
|--------|---------------------|--------------------|
| `require_present` | 1.0 | 0.0 |
| `require_absent` | 1.0 (path gone) | 0.0 |
| `prefer_path` | 1.0 | **0.35** (soft) |
| `forbid_edge` | 1.0 (no edge) | 0.0 |
| `require_edge` | 1.0 | 0.0 |
| `prefer_symbol` | 1.0 | 0.0 |
| `avoid_symbol` | 1.0 (symbol absent) | 0.0 |
| `text_absent` / `text_present` | 1.0 / 0.0 | inverse |
| `min_matches` / `max_matches` | 1.0 if count ok | 0.0 |

Optional `scope:` limits which paths a fork sees (morphometry subset).

## `realize_at` and `horizon`

- **`realize_at`** (0..100): if `raw >= realize_at` → status **`emerging`** (realized).
- Else if `raw >= 45` → **`contending`**, else **`fading`**.
- **`horizon`** (YYYY-MM-DD): if today is past horizon and not realized → **`expired`**.

## Resemblance vs comparing futures

- Scores are **comparable within one catalog + one tree** (same morphometry day).
- Do **not** treat `85` as “85% done” in absolute product terms — it is “this many equal-weight clauses matched (with soft prefer_path).”
- Prefer **`weighted` leader** + **spread** (gap to #2) + **contested** when deciding.

## Tiny example

Fork with 4 hard clauses, 3 match → `raw = 75`. `weight = 1.2` → `weighted = 90`. If `realize_at = 70` → status `emerging`.

See also: [DRIFT.md](DRIFT.md), [LIMITS.md](LIMITS.md).
