#!/usr/bin/env python3
"""Create and verify a sealed, local PledgeAxis collateral-model release."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any


REPOSITORY = "thatquantguy44/PledgeAxis"
MODEL_DIRECTORY = PurePosixPath("projects/collateral_optimizer")
SCRIPT_ROOT = Path(__file__).resolve().parents[1]
REQUIRED_BUNDLE_PATHS = (
    "release-manifest.json",
    "release-manifest.json.minisig",
    "artifact/collateral_optimizer-0.1.0-py3-none-any.whl",
    "artifact/model-requirements.lock",
    "artifact/model.sbom.json",
    "artifact/compatibility-v1.json",
    "artifact/release-verifier.py",
)


class ReleaseFailure(RuntimeError):
    """A stable, path-free release failure."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def canonical_json(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8") + b"\n"


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def read_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ReleaseFailure("PA_MANIFEST_INVALID", "A required JSON artifact is invalid.") from error


def safe_relative(path: PurePosixPath) -> str:
    if path.is_absolute() or ".." in path.parts or path == PurePosixPath("."):
        raise ReleaseFailure("PA_MANIFEST_INVALID", "A release path is invalid.")
    return path.as_posix()


def run(*command: str, cwd: Path | None = None, code: str = "PA_ARTIFACT_DIGEST_MISMATCH") -> str:
    try:
        return subprocess.check_output(command, cwd=cwd, text=True, stderr=subprocess.PIPE).strip()
    except (OSError, subprocess.CalledProcessError) as error:
        raise ReleaseFailure(code, "A required release command failed.") from error


def repo_root(source_root: Path) -> Path:
    supplied = Path(os.path.abspath(source_root))
    if not str(source_root):
        raise ReleaseFailure("PA_ROOT_UNSET", "A PledgeAxis source root is required.")
    if supplied.is_symlink():
        raise ReleaseFailure("PA_ROOT_SYMLINK", "A symbolic source root is not allowed.")
    if not supplied.exists() or not supplied.is_dir():
        raise ReleaseFailure("PA_ROOT_UNREADABLE", "The source root is not readable.")
    try:
        resolved = supplied.resolve(strict=True)
        top_level = Path(run("git", "-C", str(resolved), "rev-parse", "--show-toplevel",
                             code="PA_ROOT_NOT_REPOSITORY")).resolve(strict=True)
    except (OSError, ReleaseFailure) as error:
        if isinstance(error, ReleaseFailure):
            raise
        raise ReleaseFailure("PA_ROOT_UNREADABLE", "The source root is not readable.") from error
    if top_level != resolved or not (resolved / "projects" / "collateral_optimizer").is_dir():
        raise ReleaseFailure("PA_ROOT_NOT_REPOSITORY", "The source root is not PledgeAxis.")
    model_root = resolved / MODEL_DIRECTORY
    if model_root.is_symlink():
        raise ReleaseFailure("PA_ROOT_SYMLINK", "A symbolic model path is not allowed.")
    return resolved


def checked_revision(source_root: Path, revision: str | None) -> tuple[str, str]:
    dirty = run(
        "git", "-C", str(source_root), "status", "--porcelain=v1", "--untracked-files=all",
        code="PA_ROOT_NOT_REPOSITORY",
    )
    if dirty:
        raise ReleaseFailure("PA_ROOT_DIRTY", "The source root has tracked or untracked changes.")
    requested = revision or "HEAD"
    resolved = run(
        "git", "-C", str(source_root), "rev-parse", "--verify", f"{requested}^{{commit}}",
        code="PA_REVISION_MISMATCH",
    )
    head = run(
        "git", "-C", str(source_root), "rev-parse", "--verify", "HEAD^{commit}",
        code="PA_REVISION_MISMATCH",
    )
    if resolved != head:
        raise ReleaseFailure("PA_REVISION_MISMATCH", "The requested revision is not checked out.")
    tree = run("git", "-C", str(source_root), "rev-parse", f"{resolved}^{{tree}}",
               code="PA_REVISION_MISMATCH")
    return resolved, tree


def archive_revision(source_root: Path, revision: str, temporary_root: Path) -> Path:
    archive = temporary_root / "source.tar"
    try:
        with archive.open("wb") as destination:
            subprocess.run(
                ["git", "-C", str(source_root), "archive", "--format=tar", revision],
                check=True, stdout=destination, stderr=subprocess.PIPE,
            )
        snapshot = temporary_root / "snapshot"
        snapshot.mkdir()
        with tarfile.open(archive) as source:
            for member in source.getmembers():
                member_path = PurePosixPath(member.name)
                if member.issym() or member.islnk() or member_path.is_absolute() or ".." in member_path.parts:
                    raise ReleaseFailure("PA_SOURCE_TOCTOU", "The source archive contains an unsafe path.")
            source.extractall(snapshot, filter="data")
    except (OSError, subprocess.CalledProcessError, tarfile.TarError) as error:
        if isinstance(error, ReleaseFailure):
            raise
        raise ReleaseFailure("PA_SOURCE_TOCTOU", "The source archive could not be created.") from error
    return snapshot


def source_file_map(snapshot: Path) -> dict[str, str]:
    project = snapshot / MODEL_DIRECTORY
    if not project.is_dir():
        raise ReleaseFailure("PA_SOURCE_TOCTOU", "The archived model directory is missing.")
    result: dict[str, str] = {}
    for path in sorted(project.rglob("*")):
        if path.is_symlink():
            raise ReleaseFailure("PA_SOURCE_TOCTOU", "The archive contains a symbolic model file.")
        if path.is_file():
            relative = PurePosixPath(path.relative_to(snapshot).as_posix())
            result[safe_relative(relative)] = sha256_file(path)
    return result


def build_wheel(snapshot: Path, output: Path, epoch: int) -> Path:
    project = snapshot / MODEL_DIRECTORY
    source = project / "src" / "collateral_optimizer"
    wheel = output / "collateral_optimizer-0.1.0-py3-none-any.whl"
    timestamp = datetime.fromtimestamp(epoch, tz=timezone.utc).timetuple()[:6]
    files: dict[str, bytes] = {}
    for path in sorted(source.rglob("*.py")):
        files[path.relative_to(project / "src").as_posix()] = path.read_bytes()
    metadata = (
        "Metadata-Version: 2.1\nName: collateral-optimizer\nVersion: 0.1.0\n"
        "Summary: Standalone post-trade collateral allocation and substitution model\n"
        "Requires-Python: >=3.11\nRequires-Dist: pydantic (>=2.7)\n"
        "Requires-Dist: numpy (>=1.26)\nRequires-Dist: scipy (>=1.13)\n"
    ).encode("utf-8")
    wheel_metadata = b"Wheel-Version: 1.0\nGenerator: pledgeaxis-release.py (1)\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    files["collateral_optimizer-0.1.0.dist-info/METADATA"] = metadata
    files["collateral_optimizer-0.1.0.dist-info/WHEEL"] = wheel_metadata
    record_lines = []
    for name in sorted(files):
        digest = base64.urlsafe_b64encode(hashlib.sha256(files[name]).digest()).rstrip(b"=").decode("ascii")
        record_lines.append(f"{name},sha256={digest},{len(files[name])}")
    files["collateral_optimizer-0.1.0.dist-info/RECORD"] = (
        "\n".join(record_lines + ["collateral_optimizer-0.1.0.dist-info/RECORD,,"]) + "\n"
    ).encode("utf-8")
    with zipfile.ZipFile(wheel, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=timestamp)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, files[name], compress_type=zipfile.ZIP_DEFLATED,
                             compresslevel=9)
    return wheel


def vector_data(snapshot: Path) -> dict[str, Any]:
    code = """
import hashlib, json
from collateral_optimizer.demo import SCENARIOS, apply_demo_scenario, build_demo_book
from collateral_optimizer.engine import optimize
vectors = []
for scenario_id in SCENARIOS:
    snapshot = apply_demo_scenario(build_demo_book(), scenario_id)
    result = optimize(snapshot)
    raw = json.dumps(result.model_dump(mode='json'), sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')
    vectors.append({'scenario_id': scenario_id, 'input_sha256': snapshot.canonical_hash(), 'result_sha256': hashlib.sha256(raw).hexdigest(), 'status': result.status, 'verified': result.verified})
print(json.dumps({'schema': 'pledgeaxis-compatibility-v1', 'snapshot_schema_version': '1.0', 'result_schema_version': '1.0', 'scenarios': vectors}, sort_keys=True))
"""
    environment = {**os.environ, "PYTHONPATH": str(snapshot / MODEL_DIRECTORY / "src"),
                   "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        output = subprocess.check_output(
            [sys.executable, "-c", code], text=True, env=environment,
            stderr=subprocess.PIPE,
        )
        return json.loads(output)
    except (OSError, subprocess.CalledProcessError, json.JSONDecodeError) as error:
        raise ReleaseFailure("PA_ARTIFACT_DIGEST_MISMATCH", "Compatibility vectors could not run.") from error


def run_model_tests(snapshot: Path) -> None:
    project = snapshot / MODEL_DIRECTORY
    environment = {
        **os.environ,
        "PYTHONPATH": str(project / "src"),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    try:
        subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
            cwd=project, env=environment, check=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise ReleaseFailure("PA_ARTIFACT_DIGEST_MISMATCH", "The archived model tests failed.") from error


def assert_clean_after(source_root: Path, revision: str, tree: str) -> None:
    latest, latest_tree = checked_revision(source_root, revision)
    if latest != revision or latest_tree != tree:
        raise ReleaseFailure("PA_SOURCE_TOCTOU", "The source changed during promotion.")


def active_key(source_root: Path, key_id: str) -> tuple[dict[str, Any], Path]:
    trusted = read_json(source_root / "keys" / "trusted-keys.json")
    for item in trusted.get("keys", []):
        if item.get("key_id") == key_id and item.get("state") == "active":
            public_key = source_root / "keys" / f"{key_id}.pub"
            if public_key.is_file() and sha256_file(public_key) == item.get("fingerprint_sha256"):
                return item, public_key
    raise ReleaseFailure("PA_KEY_UNTRUSTED", "The requested signing key is not active.")


def sign_manifest(manifest: Path, signature: Path, secret_key: Path) -> None:
    if shutil.which("minisign") is None:
        raise ReleaseFailure("PA_MINISIGN_UNAVAILABLE", "The required minisign command is unavailable.")
    try:
        subprocess.run(
            ["minisign", "-Sm", str(manifest), "-s", str(secret_key), "-x", str(signature)],
            check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise ReleaseFailure("PA_SIGNATURE_FAILED", "The release manifest could not be signed.") from error


def promote(arguments: argparse.Namespace) -> int:
    if not arguments.source_root:
        raise ReleaseFailure("PA_ROOT_UNSET", "A PledgeAxis source root is required.")
    source_root = repo_root(arguments.source_root)
    revision, tree = checked_revision(source_root, arguments.revision)
    key, public_key = active_key(source_root, arguments.key_id)
    bundle = arguments.bundle_dir.resolve()
    if bundle.exists() and any(bundle.iterdir()):
        raise ReleaseFailure("PA_BUNDLE_NOT_EMPTY", "The bundle output directory is not empty.")
    bundle.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pledgeaxis-release-") as temporary:
        snapshot = archive_revision(source_root, revision, Path(temporary))
        source_map = source_file_map(snapshot)
        run_model_tests(snapshot)
        artifact = bundle / "artifact"
        artifact.mkdir()
        lock = snapshot / "release" / "requirements-model.lock"
        vectors_path = snapshot / "release" / "compatibility-v1.json"
        toolchain = read_json(snapshot / "release" / "toolchain.lock.json")
        actual_vectors = vector_data(snapshot)
        expected_vectors = read_json(vectors_path)
        if canonical_json(actual_vectors) != canonical_json(expected_vectors):
            raise ReleaseFailure("PA_ARTIFACT_DIGEST_MISMATCH", "Compatibility vectors changed.")
        epoch = int(toolchain["archive"]["source_date_epoch"])
        wheel = build_wheel(snapshot, artifact, epoch)
        copied_lock = artifact / "model-requirements.lock"
        copied_vectors = artifact / "compatibility-v1.json"
        copied_sbom = artifact / "model.sbom.json"
        shutil.copyfile(lock, copied_lock)
        shutil.copyfile(vectors_path, copied_vectors)
        sbom = {
            "builder": "pledgeaxis-release.py/1",
            "distribution": "collateral-optimizer",
            "model_lock_sha256": sha256_file(copied_lock),
            "package_version": "0.1.0",
            "python": toolchain["python"],
            "vector_runner": toolchain["vector_runner"],
        }
        copied_sbom.write_bytes(canonical_json(sbom))
        verifier = artifact / "release-verifier.py"
        shutil.copyfile(Path(__file__), verifier)
        key_dir = bundle / "keys"
        key_dir.mkdir()
        copied_public_key = key_dir / public_key.name
        shutil.copyfile(public_key, copied_public_key)
        manifest = {
            "schema": "pledgeaxis-release/v1",
            "repository": REPOSITORY,
            "subdirectory": MODEL_DIRECTORY.as_posix(),
            "source_revision": revision,
            "source_files": source_map,
            "source_digest_sha256": sha256_bytes(canonical_json(source_map)),
            "distribution": "collateral-optimizer",
            "package_version": "0.1.0",
            "entry_point": "collateral_optimizer.cli:main",
            "snapshot_schema_version": "1.0",
            "result_schema_version": "1.0",
            "capabilities": {
                "lp": True, "mip": True, "named_sim_scenarios": True,
                "source_domain_verifier": True, "production_book": False,
            },
            "wheel_sha256": sha256_file(wheel),
            "model_lock_sha256": sha256_file(copied_lock),
            "model_sbom_sha256": sha256_file(copied_sbom),
            "compatibility_vector_sha256": sha256_file(copied_vectors),
            "toolchain": toolchain,
            "key_id": key["key_id"],
        }
        manifest["release_id"] = sha256_bytes(canonical_json(manifest))
        manifest_path = bundle / "release-manifest.json"
        manifest_path.write_bytes(canonical_json(manifest))
        signature = bundle / "release-manifest.json.minisig"
        sign_manifest(manifest_path, signature, arguments.secret_key)
        assert_clean_after(source_root, revision, tree)
        record_directory = arguments.record_dir.resolve() if arguments.record_dir else bundle.parent / f"{manifest['release_id']}.record"
        record_directory.mkdir(parents=True, exist_ok=True)
        (record_directory / "release-record.json").write_bytes(canonical_json({
            "bundle_sha256": sha256_bytes(canonical_json({
                path.as_posix(): sha256_file(path) for path in sorted(bundle.rglob("*")) if path.is_file()
            })),
            "key_id": key["key_id"],
            "manifest_sha256": sha256_file(manifest_path),
            "release_id": manifest["release_id"],
            "source_revision": revision,
            "timestamp_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }))
    print(json.dumps({"release_id": manifest["release_id"], "bundle_dir": str(bundle)}))
    return 0


def verify(arguments: argparse.Namespace) -> int:
    bundle = arguments.bundle_dir.resolve()
    try:
        manifest_path = bundle / "release-manifest.json"
        manifest = read_json(manifest_path)
        if canonical_json(manifest) != manifest_path.read_bytes():
            raise ReleaseFailure("PA_MANIFEST_INVALID", "The manifest is not canonical.")
        release_id = manifest.pop("release_id", None)
        if not isinstance(release_id, str) or sha256_bytes(canonical_json(manifest)) != release_id:
            raise ReleaseFailure("PA_MANIFEST_INVALID", "The manifest release ID is invalid.")
        manifest["release_id"] = release_id
        artifacts = {
            "artifact/collateral_optimizer-0.1.0-py3-none-any.whl": manifest["wheel_sha256"],
            "artifact/model-requirements.lock": manifest["model_lock_sha256"],
            "artifact/model.sbom.json": manifest["model_sbom_sha256"],
            "artifact/compatibility-v1.json": manifest["compatibility_vector_sha256"],
        }
        for relative, expected in artifacts.items():
            if sha256_file(bundle / relative) != expected:
                raise ReleaseFailure("PA_ARTIFACT_DIGEST_MISMATCH", "A bundle artifact digest differs.")
        required = set(REQUIRED_BUNDLE_PATHS) | {f"keys/{manifest['key_id']}.pub"}
        present = {path.relative_to(bundle).as_posix() for path in bundle.rglob("*") if path.is_file()}
        if present != required:
            raise ReleaseFailure("PA_MANIFEST_INVALID", "The bundle file set is invalid.")
        if shutil.which("minisign") is None:
            raise ReleaseFailure("PA_MINISIGN_UNAVAILABLE", "The required minisign command is unavailable.")
        subprocess.run(
            ["minisign", "-Vm", str(manifest_path), "-p",
             str(bundle / "keys" / f"{manifest['key_id']}.pub"), "-x",
             str(bundle / "release-manifest.json.minisig")],
            check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
    except ReleaseFailure:
        raise
    except (OSError, KeyError, subprocess.CalledProcessError) as error:
        raise ReleaseFailure("PA_SIGNATURE_FAILED", "The bundle signature could not be verified.") from error
    print(json.dumps({"release_id": manifest["release_id"], "verified": True}))
    return 0


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    commands = result.add_subparsers(dest="command", required=True)
    promote_parser = commands.add_parser("promote")
    promote_parser.add_argument("--source-root", type=Path)
    promote_parser.add_argument("--bundle-dir", type=Path, required=True)
    promote_parser.add_argument("--record-dir", type=Path)
    promote_parser.add_argument("--key-id", required=True)
    promote_parser.add_argument("--secret-key", type=Path, required=True)
    promote_parser.add_argument("--revision")
    verify_parser = commands.add_parser("verify")
    verify_parser.add_argument("--bundle-dir", type=Path, required=True)
    return result


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        return promote(arguments) if arguments.command == "promote" else verify(arguments)
    except ReleaseFailure as error:
        print(json.dumps({"code": error.code, "message": str(error)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
