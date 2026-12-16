"""0.4.0 trust contract: determinism, ignore, provenance, brief, validate strict."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FIXTURES = os.path.join(ROOT, "tests", "fixtures", "determinism")


class DeterminismTests(unittest.TestCase):
    def test_fixtures_deterministic(self) -> None:
        from forkcast.determinism import check_all_fixtures

        report = check_all_fixtures(FIXTURES)
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["count"], 5)

    def test_cli_verify_fixtures(self) -> None:
        from forkcast.cli import main

        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["verify", "--determinism", "--fixtures"])
        self.assertEqual(code, 0, buf.getvalue())
        self.assertIn("DETERMINISM", buf.getvalue())


class IgnoreProvenanceTests(unittest.TestCase):
    def test_forkcastignore_and_hash(self) -> None:
        from forkcast.engine import run_score

        result = run_score(ROOT, explain=True, today="2026-12-16")
        self.assertIn("catalog_provenance", result)
        self.assertTrue(result["catalog_provenance"]["catalog_hash"])
        self.assertTrue(result["fileset_hash"])
        self.assertTrue(any("forkcastignore" in p or p.endswith("**")
                            for p in result.get("ignore_patterns") or []))

    def test_validate_strict_codes(self) -> None:
        from forkcast.lang import parse, validate_catalog

        cat = parse('''catalog "t"
fork empty {
  weight: 0
  realize_at: 50
}
''')
        report = validate_catalog(cat, strict=True)
        self.assertFalse(report["ok"])
        self.assertTrue(report["codes"])


class BriefPackTests(unittest.TestCase):
    def test_brief_and_pr(self) -> None:
        from forkcast.cli import main

        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "brief"])
        self.assertEqual(code, 0, buf.getvalue())
        self.assertIn("Forkcast brief", buf.getvalue())

        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "brief", "--pr"])
        self.assertEqual(code, 0)
        self.assertIn("### Forkcast", buf.getvalue())

    def test_pack_pr_comment(self) -> None:
        from forkcast.cli import main

        out = os.path.join(ROOT, ".forkcast", "trust-bundle.zip")
        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "pack", "--pr-comment", "--out", out])
        self.assertEqual(code, 0, buf.getvalue())
        self.assertTrue(os.path.isfile(out))


class DriftBaselineTests(unittest.TestCase):
    def test_baseline_block(self) -> None:
        from forkcast.drift import drift

        cur = {
            "day": "2026-12-16", "leader": "a", "morph_sha": "111",
            "catalog_provenance": {"catalog_hash": "aaa"},
            "forks": [{"id": "a", "score": 90, "status": "emerging", "clauses_ok": 5}],
        }
        prev = {
            "day": "2026-12-01", "leader": "a", "morph_sha": "000", "seal": "deadbeef",
            "catalog_hash": "bbb",
            "forks": [{"id": "a", "score": 80, "status": "emerging", "clauses_ok": 4}],
        }
        d = drift(cur, prev)
        self.assertEqual(d["baseline"]["catalog_hash"], "bbb")
        self.assertTrue(d["catalog_changed"])


if __name__ == "__main__":
    unittest.main()
