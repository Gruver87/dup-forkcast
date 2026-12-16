# PyPI registration → first upload (dup-forkcast)

Автозаливки на тег **нет** (чтобы CI не краснел до publisher).
Workflow: `.github/workflows/publish-pypi.yml` — **Actions → Run workflow** с `publish=true`.

Trusted Publisher + GitHub Environment `pypi` уже настроены → можно заливать вручную.

## 1. Аккаунт

1. Открой https://pypi.org/account/register/
2. Подтверди email.
3. Включи 2FA (обязательно для Trusted Publishing):  
   https://pypi.org/manage/account/

## 2. Имя пакета

Проект в `pyproject.toml`: **`dup-forkcast`**.  
Проверь, что имя свободно: https://pypi.org/project/dup-forkcast/  
(если занято — сначала решить rename; сейчас имя в репо уже `dup-forkcast`).

## 3. Trusted Publisher (без API-токена в секретах)

1. https://pypi.org/manage/account/publishing/  
   или при создании проекта: **Publishing** → **Add a new pending publisher**
2. Заполни:

| Field | Value |
|-------|--------|
| PyPI Project Name | `dup-forkcast` |
| Owner | `Gruver87` |
| Repository | `dup-forkcast` |
| Workflow name | `publish-pypi.yml` |
| Environment name | `pypi` |

3. В GitHub репо: **Settings → Environments → New environment → `pypi`**  
   (имя должно совпасть с `environment: pypi` в workflow).

Pending publisher создаёт проект при **первом** успешном upload.

## 4. Залить 0.4.2

После шагов 1–3:

1. GitHub → Actions → **Publish to PyPI (OIDC)** → **Run workflow**
2. `tag` = `v0.4.2`
3. `publish` = **true**
4. Дождаться зелёного job `Publish to PyPI via OIDC`
5. Проверка: `pip index versions dup-forkcast` → должна быть `0.4.2`

Build-only (без upload): тот же workflow с `publish` = false.

## Honesty

Появление на PyPI ≠ audit PASS. Scores = resemblance.
