"""MCP surface — 3 tools, selftest, protocol."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "demo"


class McpSurfaceTests(unittest.TestCase):
    def test_tools_list(self) -> None:
        from forkcast.mcp_server import PROTOCOL_VERSION, TOOLS

        self.assertEqual(PROTOCOL_VERSION, "2025-11-25")
        names = [t["name"] for t in TOOLS]
        self.assertEqual(
            names, ["forkcast_rank", "forkcast_drift", "forkcast_validate"]
        )
        for t in TOOLS:
            self.assertIn("inputSchema", t)
            self.assertIn("outputSchema", t)

    def test_handle_rank_and_validate(self) -> None:
        from forkcast.mcp_server import _handle

        root = str(DEMO if DEMO.is_dir() else ROOT)
        v = _handle("forkcast_validate", {"root": root})
        self.assertIn("structuredContent", v)
        self.assertTrue(v["structuredContent"]["ok"])
        r = _handle("forkcast_rank", {"root": root})
        self.assertTrue(r["structuredContent"]["ok"])
        self.assertTrue(r["structuredContent"].get("leader"))
        self.assertIn("structuredContent", r)
        self.assertFalse(r.get("isError"))

    def test_cli_selftest(self) -> None:
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        proc = subprocess.run(
            [sys.executable, "-m", "forkcast", "mcp", "--selftest"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("MCP selftest OK", proc.stdout)

    def test_server_json(self) -> None:
        path = ROOT / "server.json"
        self.assertTrue(path.is_file())
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data.get("version"), "0.4.6")
        self.assertIn("dup-forkcast", data.get("description", "").lower() + data.get("name", ""))


if __name__ == "__main__":
    unittest.main()
