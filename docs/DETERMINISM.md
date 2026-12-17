# Determinism

Forkcast scoring is intended to be **deterministic** for a fixed tree + catalog + `today`.

## What is checked

`forkcast verify --determinism` runs `rank` twice and compares a **canonical JSON** subset:

- catalog / catalog_hash / day / leader / spread / contested  
- morph_sha / fileset_hash  
- per-fork id, score, weighted, status, clauses_ok, contribution rule_ids  

Same input → same ranking scores (and SARIF/text derived from that). Engine label (python vs rust) is not part of the canonical body when scores match.

## Fixtures

```bash
forkcast verify --determinism --fixtures
```

Runs golden trees under `tests/fixtures/determinism/*`.

Example:

```text
DETERMINISM fixtures=5  OK
  [ok] contested            leader=...
  [ok] negative_space       leader=...
...
Golden fixture determinism — not audit PASS.
```

## README one-liner

Forkcast is deterministic: same input → same score, ranking, and SARIF. Check: `forkcast verify --determinism --fixtures`.
