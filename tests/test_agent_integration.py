"""Offline supply-chain and release-boundary checks; no model calls."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
import tempfile
import unittest
import zipfile

from test_release import RELEASE


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "vendor" / "egm"
SKILLS = {
    "egm-bootstrap", "egm-brainstorm", "egm-draft", "egm-drift-report",
    "egm-lite", "egm-resolve", "egm-review", "egm-review-loop",
}


class AgentIntegrationTests(unittest.TestCase):
    def test_maintenance_configuration_uses_a_pinned_fork(self) -> None:
        config = json.loads((ROOT / "egm.config.json").read_text())
        self.assertEqual("pledgeaxis-egm-config/v1", config["schema"])
        self.assertRegex(config["repository_full_name"], r"^[^/\s]+/[^/\s]+$")
        owner = config["maintenance_owner"]
        if owner is None:
            owner = config["repository_full_name"].split("/", 1)[0]
        self.assertIsInstance(owner, str)
        self.assertTrue(owner.strip())
        self.assertEqual(owner, owner.strip())
        self.assertEqual("manual-reviewed", config["update_policy"])
        lock_path = PurePosixPath(config["source_lock"])
        self.assertFalse(lock_path.is_absolute())
        self.assertNotIn("..", lock_path.parts)
        self.assertEqual("vendor/egm.lock.json", lock_path.as_posix())
        lock = json.loads((ROOT / lock_path).read_text())
        self.assertNotEqual(lock["upstream_repository"], lock["source_repository"])
        self.assertRegex(lock["source_repository"], r"^https://github\.com/[^/]+/[^/]+$")
        self.assertRegex(lock["source_revision"], r"^[0-9a-f]{40}$")

    def test_vendor_matches_pinned_file_set_and_digests(self) -> None:
        lock = json.loads((ROOT / "vendor/egm.lock.json").read_text())
        self.assertEqual("pledgeaxis-egm-vendor/v1", lock["schema"])
        self.assertRegex(lock["source_revision"], r"^[0-9a-f]{40}$")
        self.assertEqual("Apache-2.0", lock["license"])
        files = {p.relative_to(PACKAGE).as_posix(): p
                 for p in PACKAGE.rglob("*") if p.is_file()}
        self.assertEqual(set(lock["files"]), set(files))
        for name, expected in lock["files"].items():
            with self.subTest(path=name):
                path = PurePosixPath(name)
                self.assertFalse(path.is_absolute())
                self.assertNotIn("..", path.parts)
                self.assertFalse(files[name].is_symlink())
                self.assertEqual(expected, hashlib.sha256(files[name].read_bytes()).hexdigest())

    def test_discovery_routes_to_complete_canonical_skills(self) -> None:
        wrappers = ROOT / ".agents/skills"
        self.assertEqual(SKILLS, {p.name for p in wrappers.iterdir()})
        for name in SKILLS:
            with self.subTest(skill=name):
                text = (wrappers / name / "SKILL.md").read_text()
                self.assertIn(f"vendor/egm/skills/{name}/SKILL.md", text)
                self.assertIn("disable-model-invocation: true", text)
                self.assertTrue((PACKAGE / "skills" / name / "SKILL.md").is_file())
        for reference in (
            "agents/design_critic.md", "agents/synthesizer.md",
            "resources/execution_instructions.md",
            "resources/document_standards/feature-spec-standard.md",
            "skills/egm-bootstrap/references/worker-return.schema.json",
            "skills/egm-draft/references/design_doc.md", "LICENSE",
        ):
            self.assertTrue((PACKAGE / reference).is_file(), reference)

    def test_host_routes_and_manifest_resources_exist(self) -> None:
        for name in ("CLAUDE.md", "GEMINI.md", ".github/copilot-instructions.md",
                     ".cursor/rules/pledgeaxis.mdc", ".windsurf/rules/pledgeaxis.md"):
            self.assertIn("AGENTS.md", (ROOT / name).read_text())
        for name in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json",
                     ".cursor-plugin/plugin.json"):
            manifest = json.loads((PACKAGE / name).read_text())
            for field in ("agents", "skills", "rules", "icon", "logo"):
                paths = manifest.get(field, [])
                if isinstance(paths, str):
                    paths = [paths]
                for path in paths:
                    self.assertTrue((PACKAGE / path).exists(), (name, path))

    def test_no_integration_symlinks_and_no_egm_in_model_wheel(self) -> None:
        # The release source archiver rejects links even outside the model tree.
        for directory in ("vendor", ".agents", ".github", ".cursor", ".windsurf"):
            self.assertFalse(any(p.is_symlink() for p in (ROOT / directory).rglob("*")))
        with tempfile.TemporaryDirectory() as temporary:
            wheel = RELEASE.build_wheel(ROOT, Path(temporary), 1792286799)
            with zipfile.ZipFile(wheel) as archive:
                names = archive.namelist()
                self.assertIn("collateral_optimizer/engine.py", names)
                self.assertTrue(all(name.startswith(("collateral_optimizer/",
                                                     "collateral_optimizer-0.1.0.dist-info/"))
                                    for name in names))


if __name__ == "__main__":
    unittest.main()
