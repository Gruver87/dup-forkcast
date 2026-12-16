"""Dashboard 0.3.1 surface: compare, export, catalog, validate, explain."""
from __future__ import annotations

import json
import os
import unittest
import urllib.request
from contextlib import redirect_stdout
from io import StringIO

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class DashboardMaxTests(unittest.TestCase):
    def test_new_api_endpoints(self) -> None:
        from forkcast.dashboard import serve_background

        httpd = serve_background(ROOT, host="127.0.0.1", port=18768)
        try:
            def get(path: str):
                with urllib.request.urlopen(f"http://127.0.0.1:18768{path}", timeout=20) as resp:
                    return json.loads(resp.read().decode())

            status = get("/api/status")
            self.assertIn("/api/compare", status["endpoints"])
            self.assertTrue(get("/api/validate")["ok"])
            cat = get("/api/catalog")
            self.assertEqual(cat["name"], "dup-forkcast")
            self.assertGreaterEqual(len(cat["forks"]), 1)
            rank = get("/api/rank?explain=1")
            self.assertIn("contributions", rank["forks"][0])
            fid = rank["forks"][0]["id"]
            fork = get(f"/api/fork?id={fid}")
            self.assertEqual(fork["fork"]["id"], fid)
            remotes = get("/api/remotes")
            self.assertIn("remotes", remotes)
            accel = get("/api/accel")
            self.assertIn("engine", accel)

            with urllib.request.urlopen(
                "http://127.0.0.1:18768/api/export?format=md", timeout=20
            ) as resp:
                md = resp.read().decode()
            self.assertIn("Forkcast", md)

            with urllib.request.urlopen("http://127.0.0.1:18768/", timeout=5) as resp:
                html = resp.read().decode()
            self.assertIn("Compare", html)
            self.assertIn("Explain", html)
            self.assertIn("btnCompare", html)
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_compare_module(self) -> None:
        from forkcast.compare import compare_scores

        left = {
            "leader": "a", "spread": 10, "catalog": "t", "root": "/l",
            "forks": [{"id": "a", "score": 80, "status": "emerging", "claim": "x"},
                      {"id": "b", "score": 20, "status": "fading", "claim": "y"}],
        }
        right = {
            "leader": "b", "spread": 5, "catalog": "t", "root": "/r",
            "forks": [{"id": "a", "score": 30, "status": "fading", "claim": "x"},
                      {"id": "b", "score": 70, "status": "emerging", "claim": "y"}],
        }
        cmp = compare_scores(left, right, left_label="local", right_label="remote")
        self.assertFalse(cmp["leader_same"])
        by_id = {r["id"]: r for r in cmp["forks"]}
        self.assertEqual(by_id["a"]["prefer"], "local")
        self.assertEqual(by_id["b"]["prefer"], "remote")


class CompareCliTests(unittest.TestCase):
    def test_compare_help_wired(self) -> None:
        from forkcast.cli import build_parser

        p = build_parser()
        args = p.parse_args(["compare", "--right", "octocat/Hello-World", "--format", "json"])
        self.assertEqual(args.cmd, "compare")
        self.assertEqual(args.right, "octocat/Hello-World")


if __name__ == "__main__":
    unittest.main()
