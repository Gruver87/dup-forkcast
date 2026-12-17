# Synthesis — Forkcast external-max 2026-12-17

## Runners (real)

- `deepseek.runner.txt` → deepseek-chat @ api.deepseek.com
- `qwen.runner.txt` → Ollama qwen2.5:14b @ 127.0.0.1:11434  
  (DashScope **qwen-max** unavailable — `qwen-max.error.txt`: intl HTTP 401 invalid_api_key; cn SSL EOF. **Not** swapped to Grok.)

## Verdict

DeepSeek: feature-complete; critical trust gaps are **native version skew**, **non-idempotent native publish**, **no clean-room PyPI smoke**, MCP reload hint, RELEASE checklist.  
Qwen (local fallback): agrees on native skew + MCP reload; also listed generic items (Action/dashboard) **not** grounded as broken — deprioritized.

## Ship in 0.4.5 (this cut)

| ID | Action |
|----|--------|
| C1 | Bump `forkcast-native` to 0.4.5; `skip-existing` on native PyPI publish |
| C2 | Post-publish PyPI smoke (version / determinism / mcp --selftest) |
| C3 | PYPI/README native contract + doctor tip on core↔native mismatch |
| C4 | MCP reload hint in selftest + README |
| C6 | `docs/RELEASE.md` checklist |

## Explicit skip

More MCP tools, second engine, macOS native as critical, SaaS, inventing PASS/soak, auto-posting Show HN (draft only).
