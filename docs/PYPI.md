# PyPI — dup-forkcast + forkcast-native

Trusted Publisher + GitHub Environment `pypi` уже работают для **`dup-forkcast`**.
Автозагрузка на тег `v*.*.*` включена (workflow `publish-pypi.yml`).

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

Install:

```bash
pip install dup-forkcast
pip install forkcast-native   # optional Rust accel
```

## Manual re-publish

- `dup-forkcast`: Actions → **Publish to PyPI (OIDC)** → `publish=true`
- `forkcast-native`: Actions → **Publish forkcast-native (PyPI)** → `publish=true`

Honesty: PyPI presence ≠ audit PASS.
