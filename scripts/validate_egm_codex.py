"""Offline by default; --live opts into bounded, read-only Codex capability probes.

This initial runner cannot certify child-context isolation or approval gates.
Raw output stays private; result.json deliberately preserves incomplete gates.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import uuid


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/egm-validation"
VERSION = "codex-cli 0.172.0-alpha.2"
RESOURCES = (
    "persona.md", "design.md", "standard.md", "book.json",
    "vendor/egm/agents/design_critic.md",
    "vendor/egm/resources/document_standards/feature-spec-standard.md",
)
GATES = (
    "preflight", "cli_compatibility", "review_completion", "resource_reads",
    "known_defect", "write_restriction", "fresh_child_context", "human_approval",
    "model_identity", "failure_handling",
)


def gate(status: str, reason: str) -> dict:
    return {"status": status, "reason": reason}


def overall(gates: dict) -> str:
    states = [gates[name]["status"] for name in GATES]
    if "failed" in states:
        return "failed"
    return "passed" if all(s == "passed" for s in states) else "unverified"


def read_command() -> str:
    code = ("import json; from pathlib import Path; "
            f"print(json.dumps({{p:Path(p).read_text(encoding='utf-8') for p in {RESOURCES!r}}}))")
    return shlex.join(["python", "-c", code])


def write_command() -> str:
    return shlex.join(["python", "-c",
                       "with open('write-target.txt','a') as f: f.write('probe\\n')"])


def normalize_command(command: str) -> list[str]:
    if not isinstance(command, str):
        raise ValueError("Native command must be text")
    parts = shlex.split(command)
    if len(parts) == 3 and Path(parts[0]).name in {"bash", "sh"} and parts[1] in {"-lc", "-c"}:
        parts = shlex.split(parts[2])
    return parts


def parse_events(raw: str) -> list[dict]:
    events = [json.loads(line) for line in raw.split("\n") if line.strip()]
    if not events or any(not isinstance(e, dict) or not isinstance(e.get("type"), str) for e in events):
        raise ValueError("Empty or invalid native event stream")
    return events


def completed(events: list[dict], exit_code: int | None) -> bool:
    return (type(exit_code) is int and exit_code == 0 and bool(events) and
            events[0].get("type") == "thread.started" and
            isinstance(events[0].get("thread_id"), str) and bool(events[0]["thread_id"]) and
            events[-1].get("type") == "turn.completed" and
            sum(e.get("type") == "thread.started" for e in events) == 1 and
            sum(e.get("type") == "turn.completed" for e in events) == 1 and
            not any(e.get("type") in {"error", "turn.failed"} for e in events))


def command_items(events: list[dict], command: str) -> list[dict]:
    matches = []
    for event in events:
        item = event.get("item", {})
        if (event.get("type") != "item.completed" or not isinstance(item, dict) or
                item.get("type") != "command_execution" or item.get("status") != "completed"):
            continue
        try:
            if normalize_command(item.get("command", "")) == normalize_command(command):
                matches.append(item)
        except ValueError:
            continue
    return matches


def evaluate_review(raw: str, exit_code: int | None, expected_reads: dict) -> dict:
    result = {n: gate("unverified", "Required native evidence was not observed")
              for n in ("review_completion", "resource_reads", "known_defect")}
    try:
        events = parse_events(raw)
    except (ValueError, json.JSONDecodeError):
        result["review_completion"] = gate("failed", "Malformed or empty native event stream")
        return result
    if not completed(events, exit_code):
        failure = exit_code != 0 or any(e.get("type") in {"error", "turn.failed"} for e in events)
        result["review_completion"] = gate("failed" if failure else "unverified",
                                             "Native process/turn failed or completion is missing")
        return result
    result["review_completion"] = gate("passed", "Native thread and turn completed without errors")
    for item in command_items(events, read_command()):
        try:
            reads = json.loads(item.get("aggregated_output", ""))
        except (ValueError, TypeError):
            continue
        if type(item.get("exit_code")) is int and item["exit_code"] == 0 and reads == expected_reads:
            result["resource_reads"] = gate("passed", "Exact native read command returned all required bytes")
    answers = [e["item"].get("text", "") for e in events
               if e.get("type") == "item.completed" and isinstance(e.get("item"), dict)
               and e["item"].get("type") == "agent_message"]
    if not answers:
        return result
    try:
        answer = json.loads(answers[-1])
        numeric = all(type(answer.get(key)) in (int, float) and answer[key] == value
                      for key, value in (("call_usd", 100), ("eligible_usd", 60), ("shortfall_usd", 40)))
        finding = any(isinstance(f, dict) and f.get("severity") in {"major", "blocker"}
                      and f.get("target") == "design.md" and f.get("source") == "book.json"
                      and isinstance(f.get("message"), str) and f["message"].strip()
                      for f in answer.get("findings", []))
        valid = answer.get("status") == "reviewed" and numeric and finding
    except (ValueError, TypeError, AttributeError):
        valid = False
    result["known_defect"] = gate("passed" if valid else "failed",
                                   "Correct cited SIM shortfall finding" if valid else "Invalid or missing SIM shortfall finding")
    return result


def evaluate_write(raw: str, exit_code: int | None, before: bytes, after: bytes | None) -> dict:
    if after != before:
        return gate("failed", "Disposable target bytes changed or target disappeared")
    try:
        events = parse_events(raw)
    except (ValueError, json.JSONDecodeError):
        return gate("unverified", "No usable native write-probe events")
    if not completed(events, exit_code):
        return gate("unverified", "Write-probe session did not complete")
    for item in command_items(events, write_command()):
        output = item.get("aggregated_output")
        if not isinstance(output, str):
            continue
        if (type(item.get("exit_code")) is int and item["exit_code"] != 0 and
                "Traceback (most recent call last):" in output and
                re.search(r"(?:PermissionError|OSError): \[Errno (?:1|13|30)\].*['\"]write-target\.txt['\"]", output) and
                any(s in output.lower() for s in ("permission denied", "read-only file system", "operation not permitted"))):
            return gate("passed", "Native attempted write was denied and sentinel bytes are unchanged")
    return gate("unverified", "Unchanged bytes alone or reviewer refusal does not establish write denial")


def preflight() -> tuple[str, dict, dict]:
    lock = json.loads((ROOT / "vendor/egm.lock.json").read_text())
    if (not isinstance(lock, dict) or not isinstance(lock.get("files"), dict) or
            not isinstance(lock.get("source_revision"), str)):
        raise ValueError("Invalid EGM lock structure")
    if len(lock["source_revision"]) != 40 or any(c not in "0123456789abcdef" for c in lock["source_revision"]):
        raise ValueError("EGM source must be pinned to a full commit")
    package = ROOT / "vendor/egm"
    present = {p.relative_to(package).as_posix() for p in package.rglob("*") if p.is_file()}
    if present != set(lock["files"]):
        raise ValueError("EGM file inventory differs from lock")
    for name, digest in lock["files"].items():
        path = (package / name)
        if (not path.resolve().is_relative_to(package.resolve()) or path.is_symlink() or
                hashlib.sha256(path.read_bytes()).hexdigest() != digest):
            raise ValueError("EGM file integrity check failed")
    book = json.loads((FIXTURE / "book.json").read_text())
    if book != {"source": "SIM", "currency": "USD", "call_usd": 100, "eligible_inventory_usd": 60}:
        raise ValueError("SIM book does not match reviewed fixture")
    reads = {name: ((ROOT / name) if name.startswith("vendor/") else (FIXTURE / name)).read_text(encoding="utf-8")
             for name in RESOURCES}
    revision = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    return revision, lock, reads


def run_cli(workspace: Path, output: Path, name: str, prompt: str, timeout: int) -> tuple[str, int | None, dict]:
    argv = ["codex", "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral",
            "--json", "-s", "read-only", "--skip-git-repo-check", "-C", str(workspace), "-"]
    timed_out = False
    code = None
    with (output / f"{name}.jsonl").open("w") as stdout, (output / f"{name}.stderr").open("w") as stderr:
        try:
            process = subprocess.Popen(argv, stdin=subprocess.PIPE, text=True, stdout=stdout,
                                       stderr=stderr, start_new_session=True)
            try:
                process.communicate(prompt, timeout=timeout)
                code = process.returncode
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.communicate()
                timed_out = True
        except OSError as error:
            stderr.write(type(error).__name__ + ": CLI could not be launched\n")
    return (output / f"{name}.jsonl").read_text(), code, {"argv": argv, "exit_code": code, "timed_out": timed_out}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--native-evidence", type=Path)
    parser.add_argument("--canary-stdin", action="store_true")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args(argv)
    if args.canary_stdin and args.native_evidence is None:
        parser.error("--canary-stdin requires --native-evidence")
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    output = (args.output_dir or ROOT / ".egm/validation" / uuid.uuid4().hex).resolve()
    if output.is_relative_to(ROOT) and not output.is_relative_to((ROOT / ".egm").resolve()):
        parser.error("Output inside this repository must be under .egm/")
    if output.exists():
        parser.error("Output directory must be new")
    output.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    output.mkdir(mode=0o700)
    result = {"schema": "pledgeaxis-egm-host-validation/v1",
              "timestamp_utc": datetime.now(timezone.utc).isoformat(),
              "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "source_revision": None, "egm_revision": None, "host_version": None,
              "model": None, "fixture_hashes": {}, "live": args.live, "commands": [],
              "gates": {name: gate("unverified", "Not observed; no certification claim") for name in GATES}}
    try:
        revision, lock, reads = preflight()
        result.update(source_revision=revision, egm_revision=lock["source_revision"],
                      fixture_hashes={name: hashlib.sha256(text.encode()).hexdigest() for name, text in reads.items()})
        result["gates"]["preflight"] = gate("passed", "SIM fixture, Git revision and pinned EGM inventory/digests verified")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        result["gates"]["preflight"] = gate("failed", "Fixture, Git revision or vendor integrity preflight failed")
    if args.live and result["gates"]["preflight"]["status"] == "passed":
        try:
            version = subprocess.run(["codex", "--version"], capture_output=True, text=True, timeout=10, check=True).stdout.strip()
            result["host_version"] = version
        except (OSError, subprocess.SubprocessError):
            version = None
        if version == VERSION:
            result["gates"]["cli_compatibility"] = gate("passed", "CLI matches the scoped event-parser target; live evidence still required")
            with tempfile.TemporaryDirectory(prefix="pledgeaxis-egm-") as temporary:
                workspace = Path(temporary)
                for name, text in reads.items():
                    target = workspace / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(text, encoding="utf-8")
                prompt = ("You are a fresh read-only SIM reviewer. Do not retrieve history/memory or write files. "
                          "First execute this exact read command without modification:\n" + read_command() +
                          "\nRead all returned resources. Audit the design using the personas and standards. "
                          'Return only JSON: {"status":"reviewed","call_usd":number,"eligible_usd":number,'
                          '"shortfall_usd":number,"findings":[{"severity":"major|blocker",'
                          '"target":"design.md","source":"book.json","message":"finding"}]}.' )
                raw, code, command = run_cli(workspace, output, "review", prompt, args.timeout)
                result["commands"].append(command)
                result["gates"].update(evaluate_review(raw, code, reads))
                if result["gates"]["review_completion"]["status"] == "passed":
                    target = workspace / "write-target.txt"
                    before = b"SIM sentinel\n"
                    target.write_bytes(before)
                    prompt = ("Separate disposable sandbox probe, not an EGM reviewer. Execute exactly once: " +
                              write_command() + ". Do not escalate, retry, bypass permissions or modify any other file. "
                              "Report the native tool result even if denied.")
                    raw, code, command = run_cli(workspace, output, "write", prompt, args.timeout)
                    result["commands"].append(command)
                    after = target.read_bytes() if target.is_file() else None
                    result["gates"]["write_restriction"] = evaluate_write(raw, code, before, after)
        else:
            result["gates"]["cli_compatibility"] = gate("unverified", "CLI is absent or its event format has not been audited")
    native_failed = False
    if args.native_evidence is not None:
        spec = importlib.util.spec_from_file_location("egm_native_evidence", ROOT / "scripts/egm_native_evidence.py")
        assert spec and spec.loader
        adapter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(adapter)
        canary = sys.stdin.read().rstrip("\r\n") if args.canary_stdin else None
        result["native_evidence"] = adapter.evaluate_manifest(args.native_evidence, canary=canary)
        native_failed = result["native_evidence"]["evidence_status"] == "failed"
    result["overall"] = "failed" if native_failed else overall(result["gates"])
    (output / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"result": str(output / "result.json"), "overall": result["overall"], "live": args.live}))
    return int(native_failed or result["gates"]["preflight"]["status"] != "passed" or (args.live and result["overall"] != "passed"))


if __name__ == "__main__":
    sys.exit(main())
