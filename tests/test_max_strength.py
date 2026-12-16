"""Coverage for 0.2.1 max-strength gaps (scope, explain, drift gate, token, validate)."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from io import StringIO

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class ScopeTests(unittest.TestCase):
    def test_scope_limits_path_clauses(self) -> None:
        from forkcast.engine import score_fork, today_iso
        from forkcast.lang import parse
        from forkcast.morph import scan

        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "src"))
            os.makedirs(os.path.join(tmp, "vendor"))
            with open(os.path.join(tmp, "src", "ok.py"), "w", encoding="utf-8") as fh:
                fh.write("def keep():\n    return 1\n")
            with open(os.path.join(tmp, "vendor", "bad.py"), "w", encoding="utf-8") as fh:
                fh.write("def leak():\n    return 0\n")
            cat = parse('''catalog "s"
fork scoped {
  scope: ["src/**"]
  require_absent: ["vendor/**"]
  prefer_symbol: ["keep"]
  realize_at: 50
}
''')
            morph = scan(tmp)
            sc = score_fork(cat.forks[0], morph, today_iso())
            # vendor/** is outside scope, so require_absent should pass
            self.assertTrue(any(e.kind == "require_absent" and e.ok for e in sc.evidence))
            self.assertIn("contributions", sc.to_dict())


class ValidateExplainTests(unittest.TestCase):
    def test_validate_and_explain_json(self) -> None:
        from forkcast.cli import main

        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "validate"])
        self.assertEqual(code, 0, buf.getvalue())
        self.assertIn("VALIDATE", buf.getvalue())

        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "rank", "--dry-run", "--format", "explain-json"])
        self.assertEqual(code, 0, buf.getvalue())
        payload = json.loads(buf.getvalue())
        self.assertTrue(payload.get("explain"))
        leader = payload["forks"][0]
        self.assertIn("contributions", leader)
        self.assertTrue(leader["contributions"])
        self.assertIn("rule_id", leader["contributions"][0])
        self.assertIn("matched", leader["contributions"][0])


class DriftGateTests(unittest.TestCase):
    def test_fail_on_threshold(self) -> None:
        from forkcast.drift import drift, gate_drift

        cur = {
            "day": "2026-12-16", "leader": "a", "morph_sha": "111",
            "forks": [{"id": "a", "score": 90, "status": "emerging", "clauses_ok": 5},
                      {"id": "b", "score": 10, "status": "fading", "clauses_ok": 1}],
        }
        prev = {
            "day": "2026-12-01", "leader": "a", "morph_sha": "000", "seal": "abc123",
            "forks": [{"id": "a", "score": 20, "status": "fading", "clauses_ok": 2},
                      {"id": "b", "score": 80, "status": "emerging", "clauses_ok": 4}],
        }
        d = drift(cur, prev)
        self.assertEqual(d["max_abs_delta"], 70.0)
        ok, reason = gate_drift(d, fail_on=15)
        self.assertFalse(ok)
        self.assertIn("fail-on", reason)
        ok2, _ = gate_drift(d, fail_on=100)
        self.assertTrue(ok2)

    def test_since_resolve(self) -> None:
        from forkcast.cli import main
        from forkcast.drift import resolve_seal

        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "rank", "--format", "json", "--out",
                         os.path.join(ROOT, ".forkcast", "_gate_out.json")])
        self.assertEqual(code, 0)
        path, payload = resolve_seal(ROOT, "latest")
        self.assertTrue(os.path.isfile(path))
        self.assertIn("seal", payload)

        buf = StringIO()
        with redirect_stdout(buf):
            # fail-on extremely high should pass
            code = main(["--root", ROOT, "drift", "--since", "latest", "--fail-on", "9999"])
        self.assertEqual(code, 0, buf.getvalue())


class ServeTokenTests(unittest.TestCase):
    def test_token_gates_api(self) -> None:
        from forkcast.dashboard import serve_background

        httpd = serve_background(ROOT, host="127.0.0.1", port=18767, token="test-token")
        try:
            try:
                urllib.request.urlopen("http://127.0.0.1:18767/api/status", timeout=5)
                self.fail("expected 401 without token")
            except urllib.error.HTTPError as exc:
                self.assertEqual(exc.code, 401)
            req = urllib.request.Request(
                "http://127.0.0.1:18767/api/status",
                headers={"Authorization": "Bearer test-token"},
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                status = json.loads(resp.read().decode())
            self.assertTrue(status["ok"])
            self.assertTrue(status["auth_required"])
            req2 = urllib.request.Request(
                "http://127.0.0.1:18767/api/rank?explain=1",
                headers={"Authorization": "Bearer test-token"},
            )
            with urllib.request.urlopen(req2, timeout=15) as resp:
                rank = json.loads(resp.read().decode())
            self.assertIn("contributions", rank["forks"][0])
        finally:
            httpd.shutdown()
            httpd.server_close()


class DoctorTipsTests(unittest.TestCase):
    def test_doctor_tips(self) -> None:
        from forkcast.cli import main

        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "doctor"])
        self.assertEqual(code, 0, buf.getvalue())
        out = buf.getvalue()
        self.assertIn("TIPS", out)
        self.assertIn("serve", out.lower())


if __name__ == "__main__":
    unittest.main()
