"""Doctor tips when forkcast-native version skews from core."""
from __future__ import annotations

import unittest
from unittest import mock

from forkcast import __version__
from forkcast.doctor import doctor


class DoctorNativeTipTests(unittest.TestCase):
    def test_tip_on_native_skew(self) -> None:
        fake = {"ok": True, "engine": "rust", "version": "0.0.0-test"}
        with mock.patch("forkcast.doctor.accel.probe", return_value=fake):
            report = doctor(".")
        joined = "\n".join(report.get("tips") or [])
        self.assertIn("forkcast-native 0.0.0-test", joined)
        self.assertIn(__version__, joined)

    def test_no_tip_when_versions_match(self) -> None:
        fake = {"ok": True, "engine": "rust", "version": __version__}
        with mock.patch("forkcast.doctor.accel.probe", return_value=fake):
            report = doctor(".")
        joined = "\n".join(report.get("tips") or [])
        self.assertNotIn("forkcast-native", joined)


if __name__ == "__main__":
    unittest.main()
