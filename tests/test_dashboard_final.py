"""Dashboard / doctor / pack coverage for 0.2.0."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
import urllib.request
from contextlib import redirect_stdout
from io import StringIO

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class FinalSurfaceTests(unittest.TestCase):
    def test_doctor_and_pack(self) -> None:
        from forkcast.cli import main

        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "doctor"])
        self.assertEqual(code, 0, buf.getvalue())
        self.assertIn("DOCTOR", buf.getvalue())

        out = os.path.join(ROOT, ".forkcast", "test-bundle.zip")
        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "pack", "--out", out])
        self.assertEqual(code, 0)
        self.assertTrue(os.path.isfile(out))

    def test_dashboard_api(self) -> None:
        from forkcast.dashboard import serve_background

        httpd = serve_background(ROOT, host="127.0.0.1", port=18766)
        try:
            with urllib.request.urlopen("http://127.0.0.1:18766/api/status", timeout=5) as resp:
                status = json.loads(resp.read().decode())
            self.assertTrue(status["ok"])
            self.assertEqual(status["catalog"], "dup-forkcast")
            with urllib.request.urlopen("http://127.0.0.1:18766/api/rank", timeout=10) as resp:
                rank = json.loads(resp.read().decode())
            self.assertEqual(rank["leader"], "pure_morphometry")
            with urllib.request.urlopen("http://127.0.0.1:18766/", timeout=5) as resp:
                html = resp.read().decode()
            self.assertIn("Forkcast Dashboard", html)
            self.assertIn("FORK", html)
            with urllib.request.urlopen("http://127.0.0.1:18766/api/doctor", timeout=10) as resp:
                doc = json.loads(resp.read().decode())
            self.assertTrue(doc["ok"])
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_readme_no_local_path(self) -> None:
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as fh:
            readme = fh.read()
        self.assertNotIn("D:\\DUP_Projects", readme)
        self.assertNotIn("D:/DUP_Projects", readme)
        # hero card may precede the H1 (same pattern as other DUP repos)
        self.assertIn("\n# forkcast\n", "\n" + readme.lower())
        self.assertIn("card-dup-forkcast.png", readme)
        self.assertIn("docs/console/console-en.png", readme)
        self.assertIn("docs/console/console-ru.png", readme)
        # benefit-first: should not open with negation stack under the title
        title_i = readme.lower().index("# forkcast")
        lead = "\n".join(readme[title_i:].splitlines()[1:5]).lower()
        self.assertNotIn("not adrs", lead)


if __name__ == "__main__":
    unittest.main()
