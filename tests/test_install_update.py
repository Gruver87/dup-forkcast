"""Install helpers + update check + batch (offline-safe units)."""
from __future__ import annotations

import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class UpdateTests(unittest.TestCase):
    def test_parse_version(self) -> None:
        from forkcast.update import parse_version

        self.assertGreater(parse_version("v0.3.2"), parse_version("0.3.1"))
        self.assertEqual(parse_version("1.2"), (1, 2, 0))

    def test_check_update_mocked(self) -> None:
        from forkcast import update

        fake = {
            "tag_name": "v9.9.9",
            "name": "x",
            "html_url": "https://github.com/Gruver87/dup-forkcast/releases/tag/v9.9.9",
            "published_at": "2026-12-16T00:00:00Z",
            "assets": [
                {
                    "name": "dup_forkcast-9.9.9-py3-none-any.whl",
                    "browser_download_url": "https://example/w.whl",
                    "size": 1,
                }
            ],
        }
        with mock.patch.object(update, "_get", return_value=fake):
            report = update.check_update(current="0.3.2")
        self.assertTrue(report["ok"])
        self.assertTrue(report["newer"])
        self.assertIn("install_windows", report)
        self.assertIn("install_linux", report)

    def test_cli_update(self) -> None:
        from forkcast.cli import main
        from forkcast import update

        with mock.patch.object(update, "check_update", return_value={
            "ok": True, "current": "0.3.2", "latest_tag": "v0.3.2", "newer": False,
            "html_url": "https://example", "wheels": [],
            "install_windows": "irm …", "install_linux": "curl …",
            "note": "ok",
        }):
            buf = StringIO()
            with redirect_stdout(buf):
                code = main(["update"])
            self.assertEqual(code, 0)
            self.assertIn("UPDATE", buf.getvalue())


class BatchTests(unittest.TestCase):
    def test_batch_local_paths(self) -> None:
        from forkcast.batch import batch_rank

        report = batch_rank(
            [ROOT, os.path.join(ROOT, "examples", "demo")],
            root=ROOT,
        )
        self.assertEqual(report["count"], 2)
        self.assertFalse(report["errors"])
        leaders = {r["leader"] for r in report["rows"]}
        self.assertIn("pure_morphometry", leaders)

    def test_batch_file(self) -> None:
        from forkcast.batch import load_target_list
        from forkcast.cli import main

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "repos.txt")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(f"# comment\n{ROOT}\n")
            self.assertEqual(load_target_list(path), [ROOT])
            buf = StringIO()
            with redirect_stdout(buf):
                code = main(["--root", ROOT, "batch", "--file", path])
            self.assertEqual(code, 0, buf.getvalue())
            self.assertIn("BATCH", buf.getvalue())


class InstallScriptsExistTests(unittest.TestCase):
    def test_scripts_on_disk(self) -> None:
        for name in (
            "scripts/install.ps1",
            "scripts/install.sh",
            "scripts/build_portable.ps1",
            "scripts/build_portable.sh",
            "verify.sh",
            ".github/workflows/release.yml",
        ):
            path = os.path.join(ROOT, name.replace("/", os.sep))
            self.assertTrue(os.path.isfile(path), name)
            with open(path, encoding="utf-8") as fh:
                body = fh.read()
            self.assertTrue(len(body) > 50)


if __name__ == "__main__":
    unittest.main()
