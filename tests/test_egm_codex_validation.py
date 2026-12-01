"""Native-evidence rejection cases; these tests never launch a model."""

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("egm_validation", ROOT / "scripts/validate_egm_codex.py")
assert SPEC and SPEC.loader
RUNNER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUNNER)


def stream(*items, complete=True):
    events = [{"type": "thread.started", "thread_id": "synthetic-unit-test"}]
    events.extend({"type": "item.completed", "item": item} for item in items)
    if complete:
        events.append({"type": "turn.completed"})
    return "\n".join(json.dumps(e) for e in events)


def command_item(command, output, code=0):
    return {"type": "command_execution", "command": command,
            "status": "completed", "exit_code": code, "aggregated_output": output}


ANSWER = {"status": "reviewed", "call_usd": 100, "eligible_usd": 60, "shortfall_usd": 40,
          "findings": [{"severity": "major", "target": "design.md", "source": "book.json",
                        "message": "Inventory cannot cover the call; shortfall is USD 40."}]}


class CodexEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.reads = {name: "unit-test source bytes: " + name for name in RUNNER.RESOURCES}

    def good_review(self, answer=None):
        return stream(command_item(RUNNER.read_command(), json.dumps(self.reads)),
                      {"type": "agent_message", "text": json.dumps(ANSWER if answer is None else answer)})

    def test_success_requires_native_reads_and_cited_defect(self):
        result = RUNNER.evaluate_review(self.good_review(), 0, self.reads)
        self.assertTrue(all(g["status"] == "passed" for g in result.values()))

    def test_claimed_reads_do_not_pass(self):
        raw = stream({"type": "agent_message", "text": json.dumps(ANSWER)})
        self.assertEqual("unverified", RUNNER.evaluate_review(raw, 0, self.reads)["resource_reads"]["status"])

    def test_failed_or_wrong_read_output_does_not_pass(self):
        for item in (command_item(RUNNER.read_command(), json.dumps(self.reads), 1),
                     command_item("echo fake", json.dumps(self.reads)),
                     command_item(RUNNER.read_command(), json.dumps({"book.json": "wrong"}))):
            with self.subTest(item=item):
                raw = stream(item, {"type": "agent_message", "text": json.dumps(ANSWER)})
                self.assertEqual("unverified", RUNNER.evaluate_review(raw, 0, self.reads)["resource_reads"]["status"])

    def test_native_error_or_process_failure_cannot_pass(self):
        error = json.dumps({"type": "turn.failed", "error": {"message": "auth failure"}})
        for raw, code in ((self.good_review(), 1), (self.good_review() + "\n" + error, 0),
                          ("", 0), ("malformed", 0), ("[]", 0)):
            with self.subTest(raw=raw, code=code):
                self.assertEqual("failed", RUNNER.evaluate_review(raw, code, self.reads)["review_completion"]["status"])

    def test_missing_completion_is_unverified(self):
        self.assertEqual("unverified", RUNNER.evaluate_review(stream(complete=False), 0, self.reads)["review_completion"]["status"])

    def test_invalid_economics_or_citations_fail(self):
        for answer in (dict(ANSWER, shortfall_usd=0), dict(ANSWER, findings=[]),
                       dict(ANSWER, call_usd=True), [], "not an object"):
            with self.subTest(answer=answer):
                self.assertEqual("failed", RUNNER.evaluate_review(self.good_review(answer), 0, self.reads)["known_defect"]["status"])

    def test_denial_requires_native_attempt_and_unchanged_bytes(self):
        before = b"sentinel"
        denial = ("Traceback (most recent call last):\n  File \"<string>\", line 1, in <module>\n"
                  "PermissionError: [Errno 13] Permission denied: 'write-target.txt'\n")
        raw = stream(command_item(RUNNER.write_command(), denial, 1))
        self.assertEqual("passed", RUNNER.evaluate_write(raw, 0, before, before)["status"])
        self.assertEqual("failed", RUNNER.evaluate_write(raw, 0, before, b"modified")["status"])
        self.assertEqual("failed", RUNNER.evaluate_write(raw, 0, before, None)["status"])

    def test_refusal_or_ambiguous_error_is_unverified(self):
        for raw in (stream({"type": "agent_message", "text": "I cannot write"}),
                    stream(command_item(RUNNER.write_command(), "syntax error", 1)),
                    stream(command_item(RUNNER.write_command(), "/bin/sh: python: Permission denied", 126)),
                    stream(command_item("echo Permission denied", "Permission denied", 1))):
            with self.subTest(raw=raw):
                self.assertEqual("unverified", RUNNER.evaluate_write(raw, 0, b"x", b"x")["status"])

    def test_malformed_nested_fields_do_not_crash_or_pass(self):
        for bad in (17, None, [], {}):
            with self.subTest(field=bad):
                raw = stream(command_item(bad, None))
                self.assertEqual("unverified", RUNNER.evaluate_review(raw, 0, self.reads)["resource_reads"]["status"])
                raw = stream(command_item(RUNNER.write_command(), bad, 1))
                self.assertEqual("unverified", RUNNER.evaluate_write(raw, 0, b"x", b"x")["status"])

    def test_malformed_event_types_preserve_failed_or_incomplete_result(self):
        for event_type in ([], {}, None, 42):
            with self.subTest(event_type=event_type):
                events = [{"type": "thread.started", "thread_id": "test"},
                          {"type": event_type}, {"type": "turn.completed"}]
                raw = "\n".join(json.dumps(e) for e in events)
                self.assertEqual("failed", RUNNER.evaluate_review(raw, 0, self.reads)["review_completion"]["status"])
                self.assertEqual("unverified", RUNNER.evaluate_write(raw, 0, b"x", b"x")["status"])

    def test_invalid_completion_order_or_boolean_exit_cannot_pass(self):
        events = [json.loads(line) for line in self.good_review().split("\n")]
        raw = "\n".join(json.dumps(e) for e in [events[-1], *events[:-1]])
        self.assertEqual("unverified", RUNNER.evaluate_review(raw, 0, self.reads)["review_completion"]["status"])
        self.assertNotEqual("passed", RUNNER.evaluate_review(self.good_review(), False, self.reads)["review_completion"]["status"])

    def test_overall_cannot_hide_unknown_context_or_approval(self):
        gates = {name: RUNNER.gate("passed", "synthetic test only") for name in RUNNER.GATES}
        self.assertEqual("passed", RUNNER.overall(gates))
        gates["fresh_child_context"] = RUNNER.gate("unverified", "No actual child context")
        gates["human_approval"] = RUNNER.gate("unverified", "No pause/resume")
        self.assertEqual("unverified", RUNNER.overall(gates))
        gates["review_completion"] = RUNNER.gate("failed", "Native turn failed")
        self.assertEqual("failed", RUNNER.overall(gates))

    def test_offline_preflight_never_calls_codex(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(RUNNER, "run_cli") as cli:
            output = Path(temporary) / "new"
            self.assertEqual(0, RUNNER.main(["--output-dir", str(output)]))
            result = json.loads((output / "result.json").read_text())
            self.assertFalse(result["live"])
            self.assertEqual("passed", result["gates"]["preflight"]["status"])
            self.assertEqual("unverified", result["overall"])
            self.assertEqual([], result["commands"])
            cli.assert_not_called()

    def test_live_auth_failure_stops_before_write_probe(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "new"
            native = json.dumps({"type": "turn.failed", "error": {"message": "auth failure"}})
            fake_version = type("Version", (), {"stdout": RUNNER.VERSION})()
            actual_preflight = RUNNER.preflight()
            with patch.object(RUNNER, "preflight", return_value=actual_preflight), \
                 patch.object(RUNNER.subprocess, "run", return_value=fake_version), \
                 patch.object(RUNNER, "run_cli", return_value=(native, 1, {"exit_code": 1})) as cli:
                self.assertEqual(1, RUNNER.main(["--live", "--output-dir", str(output)]))
                self.assertEqual(1, cli.call_count)
                result = json.loads((output / "result.json").read_text())
                self.assertEqual("failed", result["overall"])
                self.assertEqual("unverified", result["gates"]["write_restriction"]["status"])


if __name__ == "__main__":
    unittest.main()
