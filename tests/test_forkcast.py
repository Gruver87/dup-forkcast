"""Forkcast unit tests."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class AccelTests(unittest.TestCase):
    def test_probe_does_not_crash(self) -> None:
        from forkcast import accel

        info = accel.probe()
        self.assertIn("ok", info)
        self.assertIn(info.get("engine"), ("rust", "python"))

    def test_scan_engine_label(self) -> None:
        from forkcast.morph import scan

        morph = scan(ROOT)
        self.assertIn(morph.engine, ("python", "rust"))
        self.assertGreater(len(morph.paths), 0)


class ParseTests(unittest.TestCase):
    def test_parse_fork(self) -> None:
        from forkcast.lang import parse

        src = '''catalog "t"
fork a {
  horizon: "2027-01-01"
  weight: 1.5
  require_present: ["x.py"]
  require_absent: ["y/**"]
  forbid_edge: { from: ["a/**"], to: ["b/**"] }
  prefer_symbol: ["Foo"]
  realize_at: 70
}
'''
        cat = parse(src)
        self.assertEqual(cat.name, "t")
        self.assertEqual(len(cat.forks), 1)
        f = cat.forks[0]
        self.assertEqual(f.weight, 1.5)
        self.assertEqual(f.require_present, ["x.py"])
        self.assertEqual(f.forbid_edge[0].frm, ["a/**"])


class ScoreTests(unittest.TestCase):
    def test_dogfood_rank(self) -> None:
        from forkcast import score

        result = score(ROOT)
        self.assertEqual(result["catalog"], "dup-forkcast")
        self.assertTrue(result["forks"])
        self.assertEqual(result["leader"], "pure_morphometry")
        leader = result["forks"][0]
        self.assertGreaterEqual(leader["score"], 70)
        self.assertIn(leader["status"], ("emerging", "contending"))

    def test_demo_leader(self) -> None:
        from forkcast import score

        demo = os.path.join(ROOT, "examples", "demo")
        result = score(demo)
        self.assertEqual(result["leader"], "modular_core")

    def test_negative_space(self) -> None:
        from forkcast.engine import score_fork, today_iso
        from forkcast.lang import parse
        from forkcast.morph import scan

        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "ok.py"), "w", encoding="utf-8") as fh:
                fh.write("def keep():\n    return 1\n")
            with open(os.path.join(tmp, "catalog.forkcast"), "w", encoding="utf-8") as fh:
                fh.write('''catalog "n"
fork clean {
  require_absent: ["secret/**"]
  prefer_symbol: ["keep"]
  realize_at: 50
}
''')
            from forkcast.lang import load
            cat = load(os.path.join(tmp, "catalog.forkcast"))
            morph = scan(tmp)
            sc = score_fork(cat.forks[0], morph, today_iso())
            self.assertGreaterEqual(sc.score, 50)
            self.assertTrue(any(e.kind == "require_absent" and e.ok for e in sc.evidence))


class CliTests(unittest.TestCase):
    def test_rank_and_verify(self) -> None:
        from forkcast.cli import main

        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "rank", "--dry-run", "--format", "text"])
        self.assertEqual(code, 0)
        self.assertIn("FORKCAST", buf.getvalue())
        self.assertIn("pure_morphometry", buf.getvalue())

        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "rank", "--format", "json", "--out",
                         os.path.join(ROOT, ".forkcast", "_test_out.json")])
        self.assertEqual(code, 0)

        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "verify"])
        self.assertEqual(code, 0)
        self.assertIn("seal OK", buf.getvalue())

        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "drift"])
        self.assertEqual(code, 0)
        self.assertIn("DRIFT", buf.getvalue())

    def test_seal_tamper(self) -> None:
        from forkcast.seal import seal_payload, verify_seal
        from forkcast import score

        result = score(ROOT)
        seal = seal_payload(result)
        self.assertTrue(verify_seal(seal))
        seal["leader"] = "tampered"
        self.assertFalse(verify_seal(seal))

    def test_add_and_multidir(self) -> None:
        from forkcast.cli import main
        from forkcast.lang import load_catalog

        with tempfile.TemporaryDirectory() as tmp:
            forks = os.path.join(tmp, "forks")
            os.makedirs(forks)
            with open(os.path.join(forks, "a.forkcast"), "w", encoding="utf-8") as fh:
                fh.write('catalog "multi"\nfork one {\n  require_present: ["x.py"]\n  realize_at: 10\n}\n')
            buf = StringIO()
            with redirect_stdout(buf):
                code = main([
                    "--root", tmp, "--catalog", "forks", "add",
                    "--id", "two", "--present", "y.py", "--claim", "second",
                ])
            self.assertEqual(code, 0, buf.getvalue())
            cat, _ = load_catalog(tmp, "forks")
            self.assertEqual({f.id for f in cat.forks}, {"one", "two"})

    def test_drift_leader_change(self) -> None:
        from forkcast.drift import drift

        cur = {
            "day": "2026-12-16", "leader": "a", "morph_sha": "111",
            "forks": [{"id": "a", "score": 90, "status": "emerging"},
                      {"id": "b", "score": 10, "status": "fading"}],
        }
        prev = {
            "day": "2026-12-01", "leader": "b", "morph_sha": "000",
            "forks": [{"id": "a", "score": 20, "status": "fading"},
                      {"id": "b", "score": 80, "status": "emerging"}],
        }
        d = drift(cur, prev)
        self.assertTrue(d["leader_changed"])
        deltas = {r["id"]: r["delta"] for r in d["forks"]}
        self.assertEqual(deltas["a"], 70.0)
        self.assertEqual(deltas["b"], -70.0)

    def test_html_and_history(self) -> None:
        from forkcast.cli import main

        out = os.path.join(ROOT, ".forkcast", "report.html")
        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "rank", "--format", "html", "--out", out])
        self.assertEqual(code, 0)
        with open(out, encoding="utf-8") as fh:
            body = fh.read()
        self.assertIn("<!doctype html>", body.lower())
        self.assertIn("pure_morphometry", body)

        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "history", "--limit", "5"])
        self.assertEqual(code, 0)
        self.assertIn("HISTORY", buf.getvalue())

    def test_freeze_sarif_and_new_clauses(self) -> None:
        from forkcast.cli import main
        from forkcast.lang import parse

        src = '''catalog "x"
fork t {
  prefer_path: ["a.py"]
  text_absent: { scope: ["**/*.py"], pattern: "EVAL_BANANA" }
  min_matches: { pattern: "**/*.py", count: 1 }
  max_matches: { pattern: "nope/**", count: 0 }
  realize_at: 50
}
'''
        cat = parse(src)
        self.assertEqual(len(cat.forks[0].text_absent), 1)
        self.assertEqual(cat.forks[0].min_matches[0].count, 1)

        freeze = os.path.join(ROOT, ".forkcast", "morph-freeze.json")
        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "freeze", "--out", freeze])
        self.assertEqual(code, 0, buf.getvalue())

        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "rank", "--freeze", freeze, "--dry-run"])
        self.assertEqual(code, 0, buf.getvalue())
        self.assertIn("pure_morphometry", buf.getvalue())

        sarif_out = os.path.join(ROOT, ".forkcast", "rank.sarif")
        buf = StringIO()
        with redirect_stdout(buf):
            code = main(["--root", ROOT, "rank", "--dry-run", "--format", "sarif", "--out", sarif_out])
        self.assertEqual(code, 0)
        with open(sarif_out, encoding="utf-8") as fh:
            payload = json.load(fh)
        self.assertEqual(payload["version"], "2.1.0")


if __name__ == "__main__":
    unittest.main()
