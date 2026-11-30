from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("pledgeaxis_release", ROOT / "scripts" / "release.py")
assert SPEC and SPEC.loader
RELEASE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RELEASE)


class ReleaseTests(unittest.TestCase):
    def test_canonical_json_is_stable_and_lf_terminated(self) -> None:
        self.assertEqual(b'{"a":1,"b":true}\n', RELEASE.canonical_json({"b": True, "a": 1}))

    def test_safe_relative_rejects_escape(self) -> None:
        with self.assertRaises(RELEASE.ReleaseFailure) as raised:
            RELEASE.safe_relative(RELEASE.PurePosixPath("../escape"))
        self.assertEqual("PA_MANIFEST_INVALID", raised.exception.code)

    def test_unconfigured_key_fails_closed(self) -> None:
        with self.assertRaises(RELEASE.ReleaseFailure) as raised:
            RELEASE.active_key(ROOT, "unconfigured")
        self.assertEqual("PA_KEY_UNTRUSTED", raised.exception.code)

    def test_verify_rejects_noncanonical_manifest_before_signature(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            bundle = Path(temporary)
            (bundle / "release-manifest.json").write_text('{"schema":"x"}\n', encoding="utf-8")
            with self.assertRaises(RELEASE.ReleaseFailure) as raised:
                RELEASE.verify(type("Arguments", (), {"bundle_dir": bundle})())
        self.assertEqual("PA_MANIFEST_INVALID", raised.exception.code)


if __name__ == "__main__":
    unittest.main()
