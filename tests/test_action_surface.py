"""Composite action + reusable workflow surface for 0.4.2."""
from __future__ import annotations

import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ActionSurfaceTests(unittest.TestCase):
    def test_action_yml(self) -> None:
        path = ROOT / "action.yml"
        self.assertTrue(path.is_file())
        text = path.read_text(encoding="utf-8")
        self.assertIn("comment-pr", text)
        self.assertIn("forkcast-pr.md", text)
        self.assertIn("forkcast-gate-bot", text)
        self.assertIn("install-from", text)

    def test_reusable_and_gate(self) -> None:
        reusable = (ROOT / ".github/workflows/reusable-gate.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_call", reusable)
        self.assertIn("Gruver87/dup-forkcast@v0.4.2", reusable)
        gate = (ROOT / ".github/workflows/forkcast-gate.yml").read_text(encoding="utf-8")
        self.assertIn("uses: ./", gate)
        self.assertIn("install-from: path", gate)

    def test_publish_pypi(self) -> None:
        text = (ROOT / ".github/workflows/publish-pypi.yml").read_text(encoding="utf-8")
        self.assertIn("pypa/gh-action-pypi-publish", text)
        self.assertIn("id-token: write", text)
        self.assertIn("workflow_dispatch", text)
        # No tag auto-upload until Trusted Publisher exists.
        self.assertNotIn("tags:", text.split("on:")[1].split("jobs:")[0])
        self.assertTrue((ROOT / "docs/PYPI.md").is_file())

    def test_release_native_matrix(self) -> None:
        text = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        self.assertIn("ubuntu-latest", text)
        self.assertIn("windows-latest", text)
        self.assertNotIn("macos-latest", text)
        self.assertIn('"3.11"', text)
        self.assertIn('"3.12"', text)

    def test_dashboard_short_root_and_ru(self) -> None:
        html = (ROOT / "forkcast/web/index.html").read_text(encoding="utf-8")
        self.assertIn("function shortRoot", html)
        self.assertIn("hCompare:", html)
        self.assertIn("Сравнение деревьев", html)
        self.assertIn("pip install dup-forkcast", html)

    def test_readme_action_and_pypi(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("pip install dup-forkcast", readme)
        self.assertIn("uses: Gruver87/dup-forkcast@v0.4.2", readme)


if __name__ == "__main__":
    unittest.main()
