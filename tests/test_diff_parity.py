"""diff-catalog + accel parity coverage."""
from __future__ import annotations

import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class DiffCatalogTests(unittest.TestCase):
    def test_same_catalog_zero_delta(self) -> None:
        from forkcast.diff_catalog import diff_catalog

        cat = os.path.join(ROOT, "forks.forkcast")
        report = diff_catalog(ROOT, catalog_a=cat, catalog_b=cat, today="2026-12-16")
        self.assertTrue(report["leader_same"])
        for row in report["forks"]:
            self.assertEqual(row["delta"], 0.0)

    def test_cli(self) -> None:
        from forkcast.cli import main

        cat = os.path.join(ROOT, "forks.forkcast")
        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "diff-catalog", "--right", cat])
        self.assertEqual(code, 0, buf.getvalue())
        self.assertIn("DIFF-CATALOG", buf.getvalue())


class ParityTests(unittest.TestCase):
    def test_parity_runs(self) -> None:
        from forkcast.cli import main

        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "parity"])
        self.assertIn(code, (0, 1), buf.getvalue())
        self.assertIn("PARITY", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
