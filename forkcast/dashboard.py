"""Local Forkcast dashboard — stdlib HTTP server + JSON API."""
from __future__ import annotations

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

from . import __version__
from .doctor import doctor
from .drift import drift
from .engine import run_score, today_iso
from .lang import load_catalog
from .report import as_json
from .seal import seal_payload, verify_seal


def _read_web() -> bytes:
    path = os.path.join(os.path.dirname(__file__), "web", "index.html")
    with open(path, "rb") as fh:
        return fh.read()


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
                "seal_ok": verify_seal(payload),
            })
    return {"history": rows}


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


def make_handler(root: str, catalog: Optional[str]) -> type:
    root = os.path.abspath(root)
    index = _read_web()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _json(self, code: int, payload: Dict[str, Any]) -> None:
            body = as_json(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _html(self, body: bytes) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)
            try:
                if path in ("/", "/index.html"):
                    self._html(index)
                    return
                if path == "/api/status":
                    cat, cpath = load_catalog(root, catalog)
                    self._json(200, {
                        "ok": True,
                        "version": __version__,
                        "root": root,
                        "catalog": cat.name,
                        "catalog_path": cpath,
                        "forks": len(cat.forks),
                    })
                    return
                if path == "/api/rank":
                    self._json(200, run_score(root, catalog=catalog))
                    return
                if path == "/api/drift":
                    current = run_score(root, catalog=catalog)
                    seal_path = os.path.join(root, ".forkcast", "seal.json")
                    if not os.path.isfile(seal_path):
                        self._json(200, {"error": "no previous seal — click Re-rank"})
                        return
                    with open(seal_path, encoding="utf-8") as fh:
                        previous = json.load(fh)
                    self._json(200, drift(current, previous))
                    return
                if path == "/api/history":
                    limit = int((qs.get("limit") or ["8"])[0])
                    self._json(200, _history(root, limit))
                    return
                if path == "/api/doctor":
                    self._json(200, doctor(root, catalog))
                    return
                self._json(404, {"error": "not found"})
            except Exception as exc:  # noqa: BLE001
                self._json(500, {"error": str(exc)})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            try:
                if parsed.path == "/api/rank":
                    result = run_score(root, catalog=catalog)
                    seal = seal_payload(result)
                    _save_seal(root, seal)
                    payload = dict(result)
                    payload["seal"] = seal
                    self._json(200, payload)
                    return
                self._json(404, {"error": "not found"})
            except Exception as exc:  # noqa: BLE001
                self._json(500, {"error": str(exc)})

    return Handler


def serve(root: str = ".", catalog: Optional[str] = None,
          host: str = "127.0.0.1", port: int = 8766) -> None:
    handler = make_handler(root, catalog)
    httpd = ThreadingHTTPServer((host, port), handler)
    url = f"http://{host}:{port}/"
    print(f"Forkcast dashboard {url}")
    print(f"root={os.path.abspath(root)}  Ctrl+C to stop")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        httpd.server_close()


def serve_background(root: str = ".", catalog: Optional[str] = None,
                     host: str = "127.0.0.1", port: int = 8766) -> ThreadingHTTPServer:
    handler = make_handler(root, catalog)
    httpd = ThreadingHTTPServer((host, port), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd
