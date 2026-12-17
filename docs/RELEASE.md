# Release checklist — dup-forkcast

Honesty: shipping ≠ audit PASS.

## Before tag

1. Bump **both** versions to the same `X.Y.Z`:
   - `pyproject.toml` + `forkcast/__init__.py` + `server.json`
   - `native/pyproject.toml` + `native/Cargo.toml`
2. `CHANGELOG.md` has `## X.Y.Z — …`
3. Pin Action examples to `@vX.Y.Z` (README, `docs/CI.md`, workflow comments)
4. Local gate: `.\verify.ps1` green (includes `forkcast mcp --selftest`)
5. Check PyPI before retagging:
   - `pip index versions dup-forkcast`
   - `pip index versions forkcast-native`
6. Never push the same tag twice. If a tag already published wheels, bump version instead of retriggering.

## Tag

```bash
git tag vX.Y.Z
git push origin vX.Y.Z
```

Triggers:

- `publish-pypi.yml` → `dup-forkcast`
- `publish-native-pypi.yml` → `forkcast-native` (uses **skip-existing**)
- `release.yml` → GitHub Release assets

## After tag

1. Wait CI + Publish green
2. Confirm `pip index versions dup-forkcast` shows `X.Y.Z`
3. Optional: Actions → **PyPI smoke** / job on publish workflow
4. Confirm native: `pip index versions forkcast-native` shows `X.Y.Z` (or skip-existing if already there)

## Do not

- Retag to “fix” a 400 File already exists
- Ship core without bumping native when accel ABI/API changed
- Claim soak / audit PASS in release notes
