from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
MODEL_ROOT = Path("projects/collateral_optimizer")
SOURCE_REVISION = "f121c44d62af3064750f36156bbda37d50c8d40b"
EXTRACTION_COMMIT = "b75bc50d4e1fda5757fd65872895c51dd5a480c0"
OWNERSHIP_COMMIT = "d42317a49758fe57e7753d35fd8fd21389e8e602"
ALLOWED_DOCUMENTS = {"README.md", "DEMO.md", "WHITEPAPER.md"}
EXTRACTION_BLOBS = {
    "projects/collateral_optimizer/DEMO.md": "72824ae76b3cd3ad9e00ce15059d42ca9e3f61d7",
    "projects/collateral_optimizer/README.md": "3215f4a9cc3f08781748068b00f4fa4434dba2ff",
    "projects/collateral_optimizer/WHITEPAPER.md": "dcd86257e7e6fe3da68da2f9719bc4807963b412",
    "projects/collateral_optimizer/pyproject.toml": "c1623ed5643de921908a3c85129aeb0c17963f13",
    "projects/collateral_optimizer/src/collateral_optimizer/__init__.py": "79c71ea5a33185b10710bae52902dc9d05c1827c",
    "projects/collateral_optimizer/src/collateral_optimizer/cli.py": "251178382962f76f98dee9a2a85a83baf36b7dde",
    "projects/collateral_optimizer/src/collateral_optimizer/demo.py": "3a943c6a455cf949055c1bed78a32eca89df85fd",
    "projects/collateral_optimizer/src/collateral_optimizer/domain.py": "7c120463abb96405cb35728b5a1a67f5794c76ad",
    "projects/collateral_optimizer/src/collateral_optimizer/engine.py": "658af086467e3fd2fbd468ab69fec6f2df3dc2c3",
    "projects/collateral_optimizer/src/collateral_optimizer/formulation.py": "ad082a2e4d3243c6b1a9ae6205856e21fbd1941d",
    "projects/collateral_optimizer/src/collateral_optimizer/solver.py": "59e9fed2ed4aabe90568207b37b6190533d20f38",
    "projects/collateral_optimizer/src/collateral_optimizer/verify.py": "7ce8d372fd68b86bca0d7a719599cc09e27ac5e6",
    "projects/collateral_optimizer/tests/test_collateral_optimizer.py": "2d5bab4af2d056c1868b52381f704b7d49d3009e",
}


def git(*args: str) -> str:
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()


class TransferTests(unittest.TestCase):
    def test_historical_boundary_is_preserved_in_current_ancestry(self) -> None:
        self.assertEqual(EXTRACTION_COMMIT, git("rev-parse", f"{OWNERSHIP_COMMIT}^"))
        git("merge-base", "--is-ancestor", OWNERSHIP_COMMIT, "HEAD")

    def test_commit_one_added_exactly_thirteen_files(self) -> None:
        files = git("diff-tree", "--no-commit-id", "--name-only", "-r", EXTRACTION_COMMIT).splitlines()
        self.assertEqual(sorted(EXTRACTION_BLOBS), sorted(files))

    def test_extraction_blobs_and_modes_match_original_table(self) -> None:
        for path, expected_blob in EXTRACTION_BLOBS.items():
            self.assertEqual(expected_blob, git("rev-parse", f"{EXTRACTION_COMMIT}:{path}"), path)
            self.assertEqual("100644", git("ls-tree", EXTRACTION_COMMIT, "--", path).split()[0], path)

    def test_ownership_commit_changes_only_the_three_documentation_files(self) -> None:
        changed = set(
            git("diff", "--name-only", f"{EXTRACTION_COMMIT}..{OWNERSHIP_COMMIT}", "--",
                MODEL_ROOT.as_posix()).splitlines()
        )
        self.assertEqual(
            {f"{MODEL_ROOT.as_posix()}/{name}" for name in ALLOWED_DOCUMENTS},
            changed,
        )

    def test_ownership_commit_preserves_non_documentation_bytes_and_modes(self) -> None:
        for path, expected_blob in EXTRACTION_BLOBS.items():
            relative = Path(path).relative_to(MODEL_ROOT).as_posix()
            if relative in ALLOWED_DOCUMENTS:
                continue
            actual_blob = git("rev-parse", f"{OWNERSHIP_COMMIT}:{path}")
            self.assertEqual(expected_blob, actual_blob, path)
            actual_mode = git("ls-tree", OWNERSHIP_COMMIT, "--", path).split()[0]
            self.assertEqual("100644", actual_mode, path)


class ProvenanceEvolutionTests(unittest.TestCase):
    def test_later_model_changes_pass_history_checks_but_not_a_false_baseline(self) -> None:
        # Use a disposable local clone: never modify the developer's worktree.
        with tempfile.TemporaryDirectory() as temporary:
            checkout = Path(temporary) / "repo"
            subprocess.run(["git", "clone", "--shared", "--quiet", str(ROOT), str(checkout)],
                           check=True)
            with patch(f"{__name__}.ROOT", checkout):
                model = checkout / MODEL_ROOT / "src/collateral_optimizer/engine.py"
                model.write_text(model.read_text() + "\n# Future model revision fixture.\n")
                git("add", MODEL_ROOT.as_posix())
                git("-c", "user.name=Provenance test", "-c", "user.email=test@example.invalid",
                    "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
                    "commit", "--quiet", "-m", "Test future model revision")
                for name in unittest.defaultTestLoader.getTestCaseNames(TransferTests):
                    TransferTests(name).debug()
                # The same checks still reject changed bytes if misrepresented
                # as the ownership baseline, rather than a forward revision.
                with patch(f"{__name__}.OWNERSHIP_COMMIT", git("rev-parse", "HEAD")):
                    with self.assertRaises(AssertionError):
                        TransferTests(
                            "test_ownership_commit_preserves_non_documentation_bytes_and_modes"
                        ).debug()


if __name__ == "__main__":
    unittest.main()
