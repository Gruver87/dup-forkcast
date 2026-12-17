# PyPI — dup-forkcast + forkcast-native

Trusted Publisher + GitHub Environment `pypi` уже работают для **`dup-forkcast`**.
Автозагрузка на тег `v*.*.*` включена (workflow `publish-pypi.yml`).

## Version contract

| Package | Role | Same tag? |
|---------|------|-----------|
| `dup-forkcast` | core CLI / MCP / scoring | required |
| `forkcast-native` | optional Rust accel | **same `X.Y.Z` as core** from 0.4.5 |

Install matching pair:

```bash
pip install dup-forkcast==0.4.5
pip install 'dup-forkcast[native]==0.4.5'   # pulls forkcast-native==0.4.5
# or
pip install forkcast-native==0.4.5
```

`forkcast doctor` tips when installed native version ≠ core. Mismatch is not a hard failure — pure Python still works.

Historical note: on the `v0.4.4` tag, core published as 0.4.4 while native stayed 0.4.3 (retrigger → PyPI 400). Fixed by aligned bumps + `skip-existing` on native publish. See [RELEASE.md](RELEASE.md).

## forkcast-native (отдельный пакет)

Нужен **второй** pending publisher на PyPI (один environment `pypi` ок):

| Field | Value |
|-------|--------|
| PyPI Project Name | `forkcast-native` |
| Owner | `Gruver87` |
| Repository | `dup-forkcast` |
| Workflow name | `publish-native-pypi.yml` |
| Environment name | `pypi` |

https://pypi.org/manage/account/publishing/

После добавления — тег `vX.Y.Z` зальёт win/linux wheels (cp311–313), либо:

```text
Actions → Publish forkcast-native (PyPI) → Run workflow → publish=true, tag=vX.Y.Z
```

## Manual re-publish

- `dup-forkcast`: Actions → **Publish to PyPI (OIDC)** → `publish=true`
- `forkcast-native`: Actions → **Publish forkcast-native (PyPI)** → `publish=true`

Clean-room check (after index catches up):

```powershell
.\scripts\pypi_smoke.ps1 -Version 0.4.5
```

Honesty: PyPI presence ≠ audit PASS.
