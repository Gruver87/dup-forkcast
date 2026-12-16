# Forkcast

Competing **design futures** scored against repository morphometry.

Not ADRs. Not a linter. Not a debt ledger. You declare several possible
futures for the system; Forkcast measures which future the tree is
*becoming*.

## Install

```powershell
cd D:\DUP_Projects\dup-forkcast
pip install -e .
forkcast --version
```

Optional Rust accel (critical morph paths — walk/glob/text):

```powershell
.\scripts\build_native.ps1
forkcast bench
```

Without Rust, Forkcast stays pure-Python.

## Quick start

```powershell
forkcast init
forkcast add --id edge_path --present "src/cache/**" --absent "src/legacy/**" --claim "edge wins"
forkcast rank
forkcast rank --strict
forkcast drift
forkcast history
forkcast freeze
forkcast rank --freeze .forkcast/morph-freeze.json --dry-run
forkcast rank --format html --out .forkcast/report.html
forkcast rank --format sarif --out .forkcast/rank.sarif
forkcast show pure_morphometry
forkcast verify
forkcast explain
```

## Artifact: `.forkcast`

```forkcast
catalog "payments"

fork edge_cache {
    horizon: "2027-06-01"
    weight: 1.2
    claim: "Edge cache replaces legacy sessions"
    require_present: ["src/cache/edge.py"]
    require_absent: ["src/legacy/sessions/**"]
    forbid_edge: { from: ["src/api/**"], to: ["src/db/**"] }
    prefer_symbol: ["EdgeCache"]
    avoid_symbol: ["LegacySession"]
    realize_at: 75
}
```

Negative space (`require_absent`) is first-class: futures are partly defined
by what must **not** appear.

## Honesty

A high score means **resemblance** to a declared future.
It is not audit PASS, production readiness, or proof of correctness.
`--strict` fails only when a fork is past its horizon and still unrealized.

## Verify

```powershell
.\verify.ps1
```
