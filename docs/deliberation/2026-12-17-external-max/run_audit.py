"""Real DeepSeek + DashScope qwen-max audit. Never prints keys."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

PACK = Path(__file__).resolve().parent
BRIEF = (PACK / "brief.md").read_text(encoding="utf-8")
SYS = (
    "You are a ruthless product+engineering auditor for Forkcast (DUP Labs). "
    "Output ONLY valid JSON matching the brief schema. No markdown fences. "
    "Ground answers in the brief; do not invent CI red or missing PyPI."
)


def chat_openai(url: str, key: str, model: str, messages: list, timeout: int = 240) -> str:
    body = json.dumps(
        {
            "model": model,
            "temperature": 0.3,
            "messages": messages,
            "max_tokens": 4096,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


def chat_ollama(model: str, messages: list, timeout: int = 420) -> str:
    body = json.dumps(
        {
            "model": model,
            "stream": False,
            "options": {"temperature": 0.35},
            "messages": messages,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:11434/api/chat",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["message"]["content"]


def try_qwen_max(messages: list) -> tuple[str, str]:
    """Return (text, runner_line). Prefer DashScope qwen-max; else Ollama with honest note."""
    key = (os.environ.get("DASHSCOPE_API_KEY") or "").strip()
    endpoints = [
        ("dashscope-intl", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions"),
        ("dashscope-cn", "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"),
    ]
    errors: list[str] = []
    if not key:
        errors.append("DASHSCOPE_API_KEY missing")
    else:
        for name, url in endpoints:
            try:
                txt = chat_openai(url, key, "qwen-max", messages, timeout=180)
                return txt, f"Runner: qwen-max @ {name} compatible-mode\n"
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", "replace")[:240]
                errors.append(f"{name} HTTP {exc.code}: {detail}")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{name}: {type(exc).__name__}: {exc}")

    # Honest fallback — Qwen family local, not Grok.
    (PACK / "qwen-max.error.txt").write_text(
        "DashScope qwen-max failed:\n" + "\n".join(errors) + "\n",
        encoding="utf-8",
    )
    txt = chat_ollama("qwen2.5:14b", messages, timeout=420)
    return (
        txt,
        "Runner: Ollama qwen2.5:14b @ 127.0.0.1:11434 "
        "(DashScope qwen-max unavailable — see qwen-max.error.txt; not swapped to Grok)\n",
    )


def main() -> None:
    messages = [
        {"role": "system", "content": SYS},
        {"role": "user", "content": BRIEF},
    ]

    ds_key = (os.environ.get("DUP_LLM_API_KEY") or os.environ.get("DEEPSEEK_API_KEY") or "").strip()
    ds_base = (os.environ.get("DUP_LLM_BASE_URL") or "https://api.deepseek.com/v1").rstrip("/")
    ds_model = (os.environ.get("DUP_LLM_MODEL") or "deepseek-chat").strip()
    try:
        txt = chat_openai(f"{ds_base}/chat/completions", ds_key, ds_model, messages, timeout=240)
        (PACK / "deepseek.json.txt").write_text(txt, encoding="utf-8")
        host = ds_base.replace("https://", "").replace("http://", "").replace("/v1", "")
        (PACK / "deepseek.runner.txt").write_text(f"Runner: {ds_model} @ {host}\n", encoding="utf-8")
        print(f"deepseek OK chars={len(txt)}")
    except Exception as exc:  # noqa: BLE001
        (PACK / "deepseek.error.txt").write_text(f"ERROR: {type(exc).__name__}: {exc}\n", encoding="utf-8")
        print(f"deepseek FAIL {type(exc).__name__}")

    try:
        qtxt, runner = try_qwen_max(messages)
        (PACK / "qwen.json.txt").write_text(qtxt, encoding="utf-8")
        (PACK / "qwen.runner.txt").write_text(runner, encoding="utf-8")
        print(f"qwen OK chars={len(qtxt)}")
        print(runner.strip())
    except Exception as exc:  # noqa: BLE001
        (PACK / "qwen.error.txt").write_text(f"ERROR: {type(exc).__name__}: {exc}\n", encoding="utf-8")
        print(f"qwen FAIL {type(exc).__name__}")


if __name__ == "__main__":
    main()
