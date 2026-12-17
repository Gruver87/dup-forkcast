"""Minimal Forkcast MCP — 3 tools over stdio JSON-RPC (stdlib only)."""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, List, Optional

from . import __version__
from .drift import drift, gate_drift, resolve_seal
from .engine import run_score
from .lang import load_catalog, validate_catalog
from .report import as_json

PROTOCOL_VERSION = "2025-11-25"

_ROOT = {
    "type": "string",
    "description": "Workspace root (default: cwd).",
}
_CATALOG = {
    "type": "string",
    "description": "Optional path to .forkcast / forks.forkcast catalog.",
}

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "forkcast_rank",
        "description": (
            "Score and rank declared design futures against repository morphometry. "
            "Returns leader, spread, contested, per-fork scores. "
            "Scores = resemblance — not audit PASS."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": _ROOT,
                "catalog": _CATALOG,
                "today": {"type": "string", "description": "ISO date YYYY-MM-DD (optional)."},
                "explain": {
                    "type": "boolean",
                    "description": "Include per-clause contributions (default false).",
                },
            },
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "ok": {"type": "boolean"},
                "leader": {"type": "string"},
                "spread": {"type": "number"},
                "contested": {"type": "boolean"},
                "forks": {"type": "array"},
                "note": {"type": "string"},
                "error": {"type": "string"},
            },
            "required": ["ok"],
        },
    },
    {
        "name": "forkcast_drift",
        "description": (
            "Compare current ranking to a previous seal (--since). "
            "Optional fail_on gates max |Δ|. Not audit PASS."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": _ROOT,
                "catalog": _CATALOG,
                "since": {
                    "type": "string",
                    "description": "Seal id/prefix/path or 'latest' (default: latest).",
                },
                "fail_on": {
                    "type": "number",
                    "description": "Fail when max |Δ| exceeds this (optional).",
                },
                "fail_on_contested": {
                    "type": "boolean",
                    "description": "Fail when leadership is contested now.",
                },
            },
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "ok": {"type": "boolean"},
                "gate_ok": {"type": "boolean"},
                "gate_reason": {"type": "string"},
                "leader": {"type": "string"},
                "previous_leader": {"type": "string"},
                "max_abs_delta": {"type": "number"},
                "error": {"type": "string"},
            },
            "required": ["ok"],
        },
    },
    {
        "name": "forkcast_validate",
        "description": (
            "Validate catalog shape and semantics. "
            "strict=true treats semantic warnings as errors."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": _ROOT,
                "catalog": _CATALOG,
                "strict": {"type": "boolean", "description": "Fail on semantic warnings."},
            },
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "ok": {"type": "boolean"},
                "catalog": {"type": "string"},
                "warnings": {"type": "array"},
                "error": {"type": "string"},
            },
            "required": ["ok"],
        },
    },
]


def _tool_result(payload: Dict[str, Any], *, is_error: bool = False) -> Dict[str, Any]:
    text = as_json(payload) if not isinstance(payload, str) else payload
    if not isinstance(payload, dict):
        payload = {"ok": False, "error": "internal: non-dict payload"}
        is_error = True
    return {
        "content": [{"type": "text", "text": text if isinstance(text, str) else as_json(payload)}],
        "structuredContent": payload,
        "isError": bool(is_error or not payload.get("ok", True)),
    }


def _handle(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    root = os.path.abspath(str(arguments.get("root") or os.getcwd()))
    catalog = arguments.get("catalog") or None
    if catalog is not None:
        catalog = str(catalog)
    try:
        if name == "forkcast_rank":
            result = run_score(
                root,
                catalog=catalog,
                today=arguments.get("today") or None,
                explain=bool(arguments.get("explain", False)),
            )
            slim = {
                "ok": True,
                "catalog": result.get("catalog"),
                "leader": result.get("leader"),
                "spread": result.get("spread"),
                "contested": result.get("contested"),
                "morph_sha": result.get("morph_sha"),
                "day": result.get("day"),
                "forks": [
                    {
                        "id": f["id"],
                        "score": f["score"],
                        "weighted": f["weighted"],
                        "status": f["status"],
                        "claim": f.get("claim"),
                    }
                    for f in (result.get("forks") or [])
                ],
                "note": result.get("note")
                or "Scores measure resemblance — not audit PASS.",
            }
            if arguments.get("explain"):
                slim["forks"] = result.get("forks")
            return _tool_result(slim)

        if name == "forkcast_drift":
            current = run_score(root, catalog=catalog)
            since = str(arguments.get("since") or "latest")
            try:
                prev_path, previous = resolve_seal(root, since)
            except FileNotFoundError as exc:
                return _tool_result({"ok": False, "error": str(exc)}, is_error=True)
            previous = dict(previous)
            previous["_resolved_from"] = prev_path
            d = drift(current, previous)
            d["against"] = prev_path
            fail_on = arguments.get("fail_on")
            gate_ok, reason = gate_drift(
                d,
                fail_on=float(fail_on) if fail_on is not None else None,
                fail_on_contested=bool(arguments.get("fail_on_contested", False)),
            )
            d["ok"] = True
            d["gate_ok"] = gate_ok
            d["gate_reason"] = reason
            d["note"] = "Drift gate — resemblance delta, not audit PASS."
            return _tool_result(d, is_error=not gate_ok)

        if name == "forkcast_validate":
            cat, path = load_catalog(root, catalog)
            report = validate_catalog(cat, strict=bool(arguments.get("strict", False)))
            report["path"] = path
            report["ok"] = bool(report.get("ok", True))
            if arguments.get("strict") and report.get("warnings"):
                # validate_catalog may already set ok=False under strict
                if report.get("ok") is False or (
                    isinstance(report.get("warnings"), list) and report["warnings"]
                    and report.get("strict_failed")
                ):
                    pass
            return _tool_result(report, is_error=not report.get("ok", True))

        return _tool_result({"ok": False, "error": f"unknown tool: {name}"}, is_error=True)
    except Exception as exc:  # noqa: BLE001 — surface to MCP client
        return _tool_result({"ok": False, "error": str(exc)}, is_error=True)


def _reply(msg_id: Any, result: Dict[str, Any]) -> None:
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": msg_id, "result": result}) + "\n")
    sys.stdout.flush()


def _reply_error(msg_id: Any, code: int, message: str) -> None:
    sys.stdout.write(
        json.dumps(
            {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}
        )
        + "\n"
    )
    sys.stdout.flush()


def run_stdio() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        msg_id = msg.get("id")
        method = msg.get("method")
        if method == "initialize":
            _reply(
                msg_id,
                {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "dup-forkcast", "version": __version__},
                },
            )
        elif method == "tools/list":
            _reply(msg_id, {"tools": TOOLS})
        elif method == "tools/call":
            params = msg.get("params") or {}
            name = params.get("name")
            arguments = params.get("arguments") or {}
            _reply(
                msg_id,
                _handle(str(name), arguments if isinstance(arguments, dict) else {}),
            )
        elif method == "notifications/initialized":
            continue
        elif method == "ping":
            _reply(msg_id, {})
        elif msg_id is not None:
            _reply_error(msg_id, -32601, f"method not found: {method}")
    return 0


def selftest() -> int:
    """In-process smoke without a live stdio peer."""
    names = [t["name"] for t in TOOLS]
    assert names == ["forkcast_rank", "forkcast_drift", "forkcast_validate"], names
    here = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    demo = os.path.join(here, "examples", "demo")
    root = demo if os.path.isdir(demo) else here

    v = _handle("forkcast_validate", {"root": root})
    sc = v["structuredContent"]
    if not sc.get("ok"):
        print("FAIL validate:", sc, file=sys.stderr)
        return 1

    r = _handle("forkcast_rank", {"root": root})
    sc = r["structuredContent"]
    if not sc.get("ok") or not sc.get("leader"):
        print("FAIL rank:", sc, file=sys.stderr)
        return 1

    # Drift may lack a seal on a fresh demo — ok=False with FileNotFound is acceptable.
    d = _handle("forkcast_drift", {"root": root, "since": "latest"})
    if "structuredContent" not in d:
        print("FAIL drift shape", file=sys.stderr)
        return 1

    print(
        f"MCP selftest OK  protocol={PROTOCOL_VERSION}  "
        f"tools={len(TOOLS)}  demo_leader={sc.get('leader')}  version={__version__}"
    )
    print("Scores = resemblance — not audit PASS.")
    print("If Cursor does not list forkcast_* tools yet: Reload Window / restart MCP (Settings -> MCP).")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="forkcast-mcp", description="Forkcast MCP (3 tools)")
    parser.add_argument("--selftest", action="store_true", help="run in-process smoke and exit")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    return run_stdio()


if __name__ == "__main__":
    raise SystemExit(main())
