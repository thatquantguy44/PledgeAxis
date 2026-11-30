#!/usr/bin/env python3
"""Prove the one-way, byte-for-byte InventoryBallast extraction."""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path


EXTRACTION_REVISION = "f121c44d62af3064750f36156bbda37d50c8d40b"
MODEL_ROOT = Path("projects/collateral_optimizer")
PATHS = (
    "DEMO.md",
    "README.md",
    "WHITEPAPER.md",
    "pyproject.toml",
    "src/collateral_optimizer/__init__.py",
    "src/collateral_optimizer/cli.py",
    "src/collateral_optimizer/demo.py",
    "src/collateral_optimizer/domain.py",
    "src/collateral_optimizer/engine.py",
    "src/collateral_optimizer/formulation.py",
    "src/collateral_optimizer/solver.py",
    "src/collateral_optimizer/verify.py",
    "tests/test_collateral_optimizer.py",
)
DOCUMENTATION_DELTAS = {"README.md", "DEMO.md", "WHITEPAPER.md"}


def git(repository: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(repository), *args], text=True
    ).strip()


def git_bytes(repository: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(repository), *args])


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventoryballast-root", type=Path, required=True)
    parser.add_argument("--pledgeaxis-root", type=Path,
                        default=Path(__file__).resolve().parents[1])
    parser.add_argument("--strict-documents", action="store_true",
                        help="also require the three ownership documents to match")
    arguments = parser.parse_args(argv)

    inventoryballast = arguments.inventoryballast_root.resolve()
    pledgeaxis = arguments.pledgeaxis_root.resolve()
    try:
        if git(inventoryballast, "rev-parse", EXTRACTION_REVISION) != EXTRACTION_REVISION:
            raise RuntimeError("extraction revision is unavailable")
        mismatches: list[str] = []
        for relative in PATHS:
            if relative in DOCUMENTATION_DELTAS and not arguments.strict_documents:
                continue
            source = git_bytes(
                inventoryballast,
                "show",
                f"{EXTRACTION_REVISION}:{MODEL_ROOT.as_posix()}/{relative}",
            )
            target = pledgeaxis / MODEL_ROOT / relative
            expected_mode = git(
                inventoryballast, "ls-tree", EXTRACTION_REVISION, "--",
                f"{MODEL_ROOT.as_posix()}/{relative}",
            ).split()[0]
            actual_mode = git(
                pledgeaxis, "ls-tree", "HEAD", "--",
                f"{MODEL_ROOT.as_posix()}/{relative}",
            ).split()[0]
            if (not target.is_file() or sha256(target) != hashlib.sha256(source).hexdigest()
                    or expected_mode != actual_mode):
                mismatches.append(relative)
        if mismatches:
            raise RuntimeError("mismatched paths: " + ", ".join(mismatches))
    except (OSError, subprocess.CalledProcessError, RuntimeError) as error:
        print(f"extraction verification failed: {error}", file=sys.stderr)
        return 1

    checked = len(PATHS) if arguments.strict_documents else len(PATHS) - len(DOCUMENTATION_DELTAS)
    print(f"verified {checked} extracted files at {EXTRACTION_REVISION}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
