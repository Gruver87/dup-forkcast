"""GitHub remote: parse safety + fetch/rank (live network when available)."""
from __future__ import annotations

import json
import os
import tarfile
import tempfile
import unittest
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class ParseGithubTests(unittest.TestCase):
    def test_slug_and_url(self) -> None:
        from forkcast.remote import parse_github_ref

        a = parse_github_ref("octocat/Hello-World")
        self.assertEqual(a.owner, "octocat")
        self.assertEqual(a.repo, "Hello-World")
        self.assertEqual(a.ref, "HEAD")

        b = parse_github_ref("octocat/Hello-World@main")
        self.assertEqual(b.ref, "main")

        c = parse_github_ref("https://github.com/octocat/Hello-World/tree/master")
        self.assertEqual(c.owner, "octocat")
        self.assertEqual(c.repo, "Hello-World")
        self.assertEqual(c.ref, "master")

    def test_rejects_non_github_host(self) -> None:
        from forkcast.remote import RemoteError, parse_github_ref

        with self.assertRaises(RemoteError):
            parse_github_ref("https://evil.example/octocat/Hello-World")

    def test_rejects_path_traversal_repo(self) -> None:
        from forkcast.remote import RemoteError, parse_github_ref

        with self.assertRaises(RemoteError):
            parse_github_ref("../etc/passwd")


class TarballExtractTests(unittest.TestCase):
    def test_strip_prefix(self) -> None:
        from forkcast.remote import _extract_tarball

        buf = BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            data = b"def keep():\n    return 1\n"
            info = tarfile.TarInfo(name="owner-repo-abc123/src/ok.py")
            info.size = len(data)
            tar.addfile(info, BytesIO(data))
            cat = b'catalog "r"\nfork a { require_present: ["src/ok.py"] realize_at: 10 }\n'
            info2 = tarfile.TarInfo(name="owner-repo-abc123/forks.forkcast")
            info2.size = len(cat)
            tar.addfile(info2, BytesIO(cat))
        blob = buf.getvalue()
        with tempfile.TemporaryDirectory() as tmp:
            _extract_tarball(blob, tmp)
            self.assertTrue(os.path.isfile(os.path.join(tmp, "src", "ok.py")))
            self.assertTrue(os.path.isfile(os.path.join(tmp, "forks.forkcast")))


class FetchGithubMockTests(unittest.TestCase):
    def test_fetch_uses_tarball_bytes(self) -> None:
        from forkcast import remote

        buf = BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            body = b"print(1)\n"
            info = tarfile.TarInfo(name="acme-demo-deadbeef/app.py")
            info.size = len(body)
            tar.addfile(info, BytesIO(body))
        blob = buf.getvalue()

        def fake_info(gh, token=None):
            return {"default_branch": "main", "private": False, "full_name": gh.slug}

        with tempfile.TemporaryDirectory() as cache:
            with mock.patch.object(remote, "repo_info", side_effect=fake_info):
                with mock.patch.object(remote, "_http_get", return_value=blob):
                    meta = remote.fetch_github(
                        "acme/demo", ref="main", cache_base=cache, force=True, method="tarball",
                    )
            self.assertEqual(meta["method"], "tarball")
            self.assertTrue(os.path.isfile(os.path.join(meta["path"], "app.py")))
            # second call hits cache
            meta2 = remote.fetch_github("acme/demo", ref="main", cache_base=cache)
            self.assertTrue(meta2.get("cached"))


@unittest.skipUnless(
    os.environ.get("FORKCAST_LIVE_GITHUB") == "1",
    "set FORKCAST_LIVE_GITHUB=1 to hit the real GitHub API",
)
class LiveGithubTests(unittest.TestCase):
    def test_rank_own_repo(self) -> None:
        from forkcast.cli import main

        buf = StringIO()
        with redirect_stdout(buf):
            code = main([
                "--root", ROOT,
                "--repo", "Gruver87/dup-forkcast",
                "--ref", "master",
                "rank", "--dry-run", "--format", "json",
            ])
        self.assertEqual(code, 0, buf.getvalue())
        payload = json.loads(buf.getvalue())
        self.assertIn("remote", payload)
        self.assertEqual(payload["remote"]["ref"]["slug"], "Gruver87/dup-forkcast")


class CliGithubParseTests(unittest.TestCase):
    def test_github_parse_cli(self) -> None:
        from forkcast.cli import main

        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["github", "parse", "octocat/Spoon-Knife@main"])
        self.assertEqual(code, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["slug"], "octocat/Spoon-Knife")
        self.assertEqual(data["ref"], "main")


if __name__ == "__main__":
    unittest.main()
