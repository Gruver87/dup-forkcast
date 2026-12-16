"""Local Forkcast dashboard — stdlib HTTP server + JSON API."""
from __future__ import annotations

import hmac
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from . import __version__, accel
from .compare import compare_scores
from .doctor import doctor
from .drift import drift, gate_drift, resolve_seal
from .engine import run_score, today_iso
from .lang import load_catalog, validate_catalog
from .remote import RemoteError, fetch_github, parse_github_ref, repo_info
from .report import as_json, html_report, markdown, sarif
from .seal import seal_payload, verify_seal

# Simple in-process rate limit for expensive remote fetches
_REMOTE_LOCK = threading.Lock()
_REMOTE_LAST = 0.0
_REMOTE_MIN_INTERVAL = 1.5


def _read_web() -> bytes:
    path = os.path.join(os.path.dirname(__file__), "web", "index.html")
    with open(path, "rb") as fh:
        return fh.read()


def _local_catalog(root: str, catalog: Optional[str]) -> Optional[str]:
    if catalog:
        return catalog
    for name in ("forks.forkcast", "catalog.forkcast", "forks"):
        local = os.path.join(root, name)
        if os.path.exists(local):
            return local
    return None


def _history(root: str, limit: int = 8) -> Dict[str, Any]:
    hist = os.path.join(root, ".forkcast", "history")
    rows = []
    if os.path.isdir(hist):
        files = sorted(
            (n for n in os.listdir(hist) if n.endswith(".json")),
            reverse=True,
        )[: max(1, limit)]
        for name in files:
            path = os.path.join(hist, name)
            with open(path, encoding="utf-8") as fh:
                payload = json.load(fh)
            rows.append({
                "file": name,
                "day": payload.get("day"),
                "leader": payload.get("leader"),
                "spread": payload.get("spread"),
                "contested": payload.get("contested"),
                "morph_sha": payload.get("morph_sha"),
                "seal": (payload.get("seal") or "")[:12],
                "remote": payload.get("remote"),
                "forks": payload.get("forks") or [],
                "seal_ok": verify_seal(payload),
            })
    return {"history": rows}


def _list_remotes(root: str) -> Dict[str, Any]:
    base = os.path.join(root, ".forkcast", "remotes", "github")
    rows: List[Dict[str, Any]] = []
    if os.path.isdir(base):
        for owner in sorted(os.listdir(base)):
            op = os.path.join(base, owner)
            if not os.path.isdir(op):
                continue
            for repo in sorted(os.listdir(op)):
                rp = os.path.join(op, repo)
                if not os.path.isdir(rp):
                    continue
                for ref in sorted(os.listdir(rp)):
                    dest = os.path.join(rp, ref)
                    meta_path = os.path.join(dest, ".forkcast-remote.json")
                    meta = {}
                    if os.path.isfile(meta_path):
                        with open(meta_path, encoding="utf-8") as fh:
                            meta = json.load(fh)
                    rows.append({
                        "slug": f"{owner}/{repo}",
                        "ref": ref,
                        "path": dest,
                        "fetched_at": meta.get("fetched_at"),
                        "method": meta.get("method"),
                        "html_url": (meta.get("ref") or {}).get("html_url"),
                    })
    return {"remotes": rows, "count": len(rows)}


def _save_seal(root: str, seal: Dict[str, Any]) -> None:
    os.makedirs(os.path.join(root, ".forkcast"), exist_ok=True)
    with open(os.path.join(root, ".forkcast", "seal.json"), "w", encoding="utf-8") as fh:
        fh.write(as_json(seal) + "\n")
    hist = os.path.join(root, ".forkcast", "history")
    os.makedirs(hist, exist_ok=True)
    day = seal.get("day") or today_iso()
    digest = (seal.get("seal") or "noseal")[:12]
    with open(os.path.join(hist, f"{day}-{digest}.json"), "w", encoding="utf-8") as fh:
        fh.write(as_json(seal) + "\n")


def _rate_limit_remote() -> None:
    global _REMOTE_LAST
    with _REMOTE_LOCK:
        now = time.monotonic()
        wait = _REMOTE_MIN_INTERVAL - (now - _REMOTE_LAST)
        if wait > 0:
            time.sleep(wait)
        _REMOTE_LAST = time.monotonic()


def _score_remote(
    root: str,
    catalog: Optional[str],
    spec: str,
    ref: Optional[str] = None,
    force: bool = False,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    _rate_limit_remote()
    meta = fetch_github(
        spec,
        ref=ref,
        force=force,
        cache_base=os.path.join(root, ".forkcast", "remotes"),
    )
    cat_path = _local_catalog(root, catalog)
    result = run_score(str(meta["path"]), catalog=cat_path, explain=True)
    result["remote"] = meta
    return result, meta


def make_handler(root: str, catalog: Optional[str],
                 token: Optional[str] = None) -> type:
    root = os.path.abspath(root)
    index = _read_web()
    expected = token or ""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _cors(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "null")
            self.send_header("X-Content-Type-Options", "nosniff")

        def _json(self, code: int, payload: Dict[str, Any]) -> None:
            body = as_json(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self._cors()
            self.end_headers()
            self.wfile.write(body)

        def _text(self, code: int, body: str, content_type: str) -> None:
            raw = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(raw)))
            self._cors()
            self.end_headers()
            self.wfile.write(raw)

        def _html(self, body: bytes) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self._cors()
            self.end_headers()
            self.wfile.write(body)

        def _authorized(self) -> bool:
            if not expected:
                return True
            auth = self.headers.get("Authorization") or ""
            if auth.lower().startswith("bearer "):
                got = auth[7:].strip()
                return hmac.compare_digest(got, expected)
            qs = parse_qs(urlparse(self.path).query)
            got = (qs.get("token") or [""])[0]
            return bool(got) and hmac.compare_digest(got, expected)

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(204)
            self._cors()
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)
            try:
                if path in ("/", "/index.html"):
                    self._html(index)
                    return
                if path.startswith("/api/") and not self._authorized():
                    self._json(401, {"error": "unauthorized — pass Authorization: Bearer <token>"})
                    return
                if path == "/api/status":
                    cat, cpath = load_catalog(root, catalog)
                    probe = accel.probe()
                    self._json(200, {
                        "ok": True,
                        "version": __version__,
                        "root": root,
                        "catalog": cat.name,
                        "catalog_path": cpath,
                        "catalog_version": cat.catalog_version,
                        "forks": len(cat.forks),
                        "auth_required": bool(expected),
                        "accel": probe,
                        "endpoints": [
                            "/api/status", "/api/rank", "/api/drift", "/api/history",
                            "/api/doctor", "/api/validate", "/api/catalog", "/api/fork",
                            "/api/accel", "/api/remotes", "/api/remote", "/api/remote/info",
                            "/api/compare", "/api/export", "/api/determinism", "/api/parity",
                        ],
                    })
                    return
                if path == "/api/rank":
                    explain = (qs.get("explain") or ["1"])[0] in ("1", "true", "yes")
                    self._json(200, run_score(root, catalog=catalog, explain=explain))
                    return
                if path == "/api/fork":
                    fid = (qs.get("id") or [""])[0]
                    result = run_score(root, catalog=catalog, explain=True)
                    fork = next((f for f in result["forks"] if f["id"] == fid), None)
                    if fork is None:
                        self._json(404, {"error": f"unknown fork {fid!r}"})
                        return
                    self._json(200, {
                        "fork": fork,
                        "catalog": result.get("catalog"),
                        "morph_sha": result.get("morph_sha"),
                        "day": result.get("day"),
                        "note": result.get("note"),
                    })
                    return
                if path == "/api/catalog":
                    cat, cpath = load_catalog(root, catalog)
                    self._json(200, {
                        "name": cat.name,
                        "path": cpath,
                        "catalog_version": cat.catalog_version,
                        "settings": cat.settings,
                        "sources": list(cat.sources),
                        "forks": [f.to_dict() for f in cat.forks],
                        "note": "Catalog shape — not audit PASS.",
                    })
                    return
                if path == "/api/validate":
                    cat, cpath = load_catalog(root, catalog)
                    report = validate_catalog(cat)
                    report["path"] = cpath
                    self._json(200, report)
                    return
                if path == "/api/accel":
                    self._json(200, accel.probe())
                    return
                if path == "/api/remotes":
                    self._json(200, _list_remotes(root))
                    return
                if path == "/api/drift":
                    current = run_score(root, catalog=catalog)
                    since = (qs.get("since") or [""])[0]
                    fail_on = (qs.get("fail_on") or [None])[0]
                    if since:
                        prev_path, previous = resolve_seal(root, since)
                    else:
                        seal_path = os.path.join(root, ".forkcast", "seal.json")
                        if not os.path.isfile(seal_path):
                            self._json(200, {"error": "no previous seal — click Re-rank"})
                            return
                        prev_path = seal_path
                        with open(seal_path, encoding="utf-8") as fh:
                            previous = json.load(fh)
                    d = drift(current, previous)
                    d["against"] = prev_path
                    if fail_on is not None and str(fail_on).strip() != "":
                        ok, reason = gate_drift(d, fail_on=float(fail_on))
                        d["gate_ok"] = ok
                        d["gate_reason"] = reason
                    self._json(200, d)
                    return
                if path == "/api/history":
                    limit = int((qs.get("limit") or ["12"])[0])
                    self._json(200, _history(root, limit))
                    return
                if path == "/api/doctor":
                    self._json(200, doctor(root, catalog))
                    return
                if path == "/api/remote/info":
                    spec = (qs.get("repo") or [""])[0]
                    if not spec:
                        self._json(400, {"error": "pass ?repo=owner/name"})
                        return
                    gh = parse_github_ref(spec)
                    self._json(200, repo_info(gh))
                    return
                if path == "/api/export":
                    fmt = (qs.get("format") or ["json"])[0]
                    result = run_score(root, catalog=catalog, explain=True)
                    seal = seal_payload(result)
                    if fmt == "md":
                        self._text(200, markdown(result), "text/markdown; charset=utf-8")
                        return
                    if fmt == "html":
                        self._text(200, html_report(result, seal), "text/html; charset=utf-8")
                        return
                    if fmt == "sarif":
                        self._text(200, sarif(result), "application/sarif+json; charset=utf-8")
                        return
                    if fmt == "brief":
                        from .brief import brief_explain, pr_comment
                        mode = (qs.get("mode") or ["text"])[0]
                        if mode == "pr":
                            self._text(200, pr_comment(result), "text/markdown; charset=utf-8")
                        else:
                            self._json(200, brief_explain(result))
                        return
                    payload = dict(result)
                    payload["seal"] = seal
                    self._json(200, payload)
                    return
                if path == "/api/parity":
                    from .parity import check_accel_parity
                    self._json(200, check_accel_parity(root, catalog=catalog))
                    return
                if path == "/api/determinism":
                    from .determinism import check_determinism
                    self._json(200, check_determinism(root, catalog=catalog))
                    return
                self._json(404, {"error": "not found", "hint": "see /api/status endpoints"})
            except RemoteError as exc:
                self._json(400, {"error": str(exc)})
            except FileNotFoundError as exc:
                self._json(404, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001
                self._json(500, {"error": str(exc)})

        def _read_json_body(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            if length > 1_000_000:
                raise RemoteError("request body too large")
            raw = self.rfile.read(length)
            if not raw:
                return {}
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise RemoteError("JSON body must be an object")
            return data

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            try:
                if parsed.path.startswith("/api/") and not self._authorized():
                    self._json(401, {"error": "unauthorized — pass Authorization: Bearer <token>"})
                    return
                if parsed.path == "/api/rank":
                    result = run_score(root, catalog=catalog, explain=True)
                    seal = seal_payload(result)
                    _save_seal(root, seal)
                    payload = dict(result)
                    payload["seal"] = seal
                    self._json(200, payload)
                    return
                if parsed.path == "/api/remote":
                    body = self._read_json_body()
                    spec = str(body.get("repo") or "").strip()
                    if not spec:
                        self._json(400, {"error": "JSON body needs {\"repo\": \"owner/name\"}"})
                        return
                    result, _meta = _score_remote(
                        root, catalog, spec,
                        ref=str(body["ref"]) if body.get("ref") else None,
                        force=bool(body.get("refresh") or body.get("force")),
                    )
                    if body.get("seal"):
                        seal = seal_payload(result)
                        _save_seal(root, seal)
                        result["seal"] = seal
                    self._json(200, result)
                    return
                if parsed.path == "/api/compare":
                    body = self._read_json_body()
                    left_repo = str(body.get("left") or body.get("repo_a") or "").strip()
                    right_repo = str(body.get("right") or body.get("repo_b") or "").strip()
                    # Default left = local workspace
                    if left_repo:
                        left, _ = _score_remote(
                            root, catalog, left_repo,
                            ref=str(body["left_ref"]) if body.get("left_ref") else None,
                            force=bool(body.get("refresh")),
                        )
                        left_label = left_repo
                    else:
                        left = run_score(root, catalog=catalog, explain=True)
                        left_label = "local"
                    if not right_repo:
                        self._json(400, {"error": "need right/repo_b GitHub spec"})
                        return
                    right, _ = _score_remote(
                        root, catalog, right_repo,
                        ref=str(body["right_ref"]) if body.get("right_ref") else (
                            str(body["ref"]) if body.get("ref") else None
                        ),
                        force=bool(body.get("refresh")),
                    )
                    cmp = compare_scores(
                        left, right, left_label=left_label, right_label=right_repo,
                    )
                    cmp["left_full"] = {
                        "leader": left.get("leader"), "spread": left.get("spread"),
                        "morph": left.get("morph"), "remote": left.get("remote"),
                    }
                    cmp["right_full"] = {
                        "leader": right.get("leader"), "spread": right.get("spread"),
                        "morph": right.get("morph"), "remote": right.get("remote"),
                    }
                    self._json(200, cmp)
                    return
                self._json(404, {"error": "not found"})
            except RemoteError as exc:
                self._json(400, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001
                self._json(500, {"error": str(exc)})

    return Handler


def serve(root: str = ".", catalog: Optional[str] = None,
          host: str = "127.0.0.1", port: int = 8766,
          token: Optional[str] = None) -> None:
    if host not in ("127.0.0.1", "localhost", "::1") and not token:
        print("warning: binding non-localhost without --token exposes repo morphometry")
    handler = make_handler(root, catalog, token=token)
    httpd = ThreadingHTTPServer((host, port), handler)
    url = f"http://{host}:{port}/"
    print(f"Forkcast dashboard {url}")
    print(f"root={os.path.abspath(root)}  auth={'on' if token else 'off'}  Ctrl+C to stop")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        httpd.server_close()


def serve_background(root: str = ".", catalog: Optional[str] = None,
                     host: str = "127.0.0.1", port: int = 8766,
                     token: Optional[str] = None) -> ThreadingHTTPServer:
    handler = make_handler(root, catalog, token=token)
    httpd = ThreadingHTTPServer((host, port), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd
