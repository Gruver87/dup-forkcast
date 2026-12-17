# Drift — change between seals

**Drift** compares the **current ranking** (live `rank`) to a **previous seal** stored under `.forkcast/` (not “catalog vs code” as a separate mode — that is what scoring already is).

## Commands

```bash
forkcast drift --since latest --fail-on 15 --fail-on-contested
forkcast drift --since <seal_prefix> --fail-on 25 --fail-on-catalog-change
```

- **`--since`**: seal digest prefix, history filename, path, or `latest` (current `seal.json`).
- CI gate tip: after a new seal, compare against the **previous history** file (Action does this automatically).

## Contested

`setting contested_at = 5` (default): leadership is **contested** when

```text
spread = weighted_#1 − weighted_#2  ≤  contested_at
```

So two futures with nearly equal weighted scores → contested (not “identical score” only).

## Catalog hash changes

Seals store `catalog_hash` (content hash of the catalog sources). Drift reports `catalog_changed` when the live catalog hash ≠ baseline seal’s hash — i.e. the **`.forkcast` / catalog text changed**, not merely the tree.

`--fail-on-catalog-change` fails the gate when that happens.

## Example

```text
leader edge_cache → edge_cache
max|Δ| 3.2
GATE ok
```

Or:

```text
GATE FAIL  max_abs_delta 22.0 > fail-on 15
```

Honesty: drift gates resemblance deltas — not audit PASS.
