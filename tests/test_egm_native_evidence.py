"""Synthetic native records test consistency rules, never live certification."""

import copy
import importlib.util
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / filename)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


ADAPTER = module("native_adapter", "egm_native_evidence.py")
RUNNER = module("native_runner", "validate_egm_codex.py")


class NativeEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / "tests/fixtures/egm-native-evidence", self.root, dirs_exist_ok=True)
        self.manifest = self.root / "manifest.json"

    def read(self, name):
        return [json.loads(line) for line in (self.root / name).read_text().split("\n") if line.strip()]

    def write(self, name, records):
        (self.root / name).write_text("".join(json.dumps(r) + "\n" for r in records))

    def config(self, **fields):
        data = json.loads(self.manifest.read_text())
        data.update(fields)
        self.manifest.write_text(json.dumps(data))

    def evaluate(self, canary="SIM-PARENT-CANARY"):
        return ADAPTER.evaluate_manifest(self.manifest, canary)

    def test_complete_synthetic_records_never_certify(self):
        result = self.evaluate()
        for key, check in result["checks"].items():
            self.assertEqual("unverified" if key == "human_approval" else "passed", check["status"], key)
        self.assertEqual("synthetic-model", result["selected_model"])
        self.assertEqual("unverified", result["certification"])
        self.assertNotIn("SIM-PARENT-CANARY", json.dumps(result))
        self.assertNotIn("parent.jsonl", json.dumps(result))

    def test_retained_label_does_not_establish_authenticity(self):
        self.config(origin="retained")
        self.assertEqual("unverified", self.evaluate()["certification"])

    def test_context_needs_canary_and_rejects_leaks_or_wrong_hash(self):
        self.assertEqual("unverified", self.evaluate(None)["checks"]["retained_context"]["status"])
        self.assertEqual("failed", self.evaluate("wrong")["checks"]["retained_context"]["status"])
        records = self.read("child.jsonl")
        records[2]["payload"]["message"] += " SIM-PARENT-CANARY"
        self.write("child.jsonl", records)
        self.assertEqual("failed", self.evaluate()["checks"]["retained_context"]["status"])

    def test_parent_canary_must_be_in_its_conversation_turn(self):
        records = self.read("parent.jsonl")
        records[0]["payload"]["extra"] = "SIM-PARENT-CANARY"
        records[2]["payload"]["message"] = "No canary in this turn"
        self.write("parent.jsonl", records)
        self.assertEqual("failed", self.evaluate()["checks"]["retained_context"]["status"])

    def test_model_metadata_cannot_export_a_canary_without_stdin(self):
        records = self.read("child.jsonl")
        records[1]["payload"]["model"] = "SIM-PARENT-CANARY"
        self.write("child.jsonl", records)
        result = self.evaluate(None)
        self.assertIsNone(result["selected_model"])
        self.assertNotIn("SIM-PARENT-CANARY", json.dumps(result))
        self.assertEqual("failed", result["checks"]["selected_model"]["status"])

    def test_conflicting_inheritance_is_rejected(self):
        records = self.read("parent.jsonl")
        args = json.loads(records[3]["payload"]["arguments"])
        args["fork_context"] = True
        records[3]["payload"]["arguments"] = json.dumps(args)
        self.write("parent.jsonl", records)
        self.assertEqual("failed", self.evaluate()["checks"]["retained_context"]["status"])

    def test_escaped_unicode_and_nested_json_canary_leaks_fail(self):
        original = self.read("child.jsonl")
        for value in ("SIM-PARENT-CANARY", json.dumps({"nested": "SIM-PARENT-CANARY"})):
            records = copy.deepcopy(original)
            records[2]["payload"]["message"] = value
            raw = "".join(json.dumps(record) + "\n" for record in records)
            raw = raw.replace("SIM-PARENT-CANARY", "SIM-PARENT-\\u0043ANARY")
            (self.root / "child.jsonl").write_text(raw)
            self.assertEqual("failed", self.evaluate()["checks"]["retained_context"]["status"])

    def test_missing_child_completion_cannot_pass_dispatch(self):
        self.write("child.jsonl", self.read("child.jsonl")[:-1])
        self.assertNotEqual("passed", self.evaluate()["checks"]["dispatch_completion"]["status"])

    def test_misbound_duplicate_and_misordered_lifecycle_records_fail(self):
        original = self.read("parent.jsonl")
        cases = []
        bad = copy.deepcopy(original)
        bad[4]["payload"]["output"] = json.dumps({"agent_id": "other-child"})
        cases.append(bad)
        cases.append(original[:4] + [copy.deepcopy(original[3])] + original[4:])
        extra = {"type": "response_item", "payload": {"type": "function_call_output", "call_id": "unmatched", "output": "{}"}}
        cases.append(original[:-1] + [extra] + original[-1:])
        bad = copy.deepcopy(original)
        bad[3], bad[4] = bad[4], bad[3]
        cases.append(bad)
        bad = copy.deepcopy(original)
        bad[5], bad[6] = bad[6], bad[5]
        cases.append(bad)
        for bad in cases:
            with self.subTest(records=bad):
                self.write("parent.jsonl", bad)
                self.assertEqual("failed", self.evaluate()["evidence_status"])

    def test_child_session_and_turn_ids_must_be_bound_and_unique(self):
        original = self.read("child.jsonl")
        for index, key, value in ((0, "id", "unrelated"), (1, "turn_id", "sim-parent-turn")):
            bad = copy.deepcopy(original)
            bad[index]["payload"][key] = value
            self.write("child.jsonl", bad)
            self.assertEqual("failed", self.evaluate()["evidence_status"])

    def test_cross_thread_approval_and_early_execution_fail(self):
        original = self.read("protocol.jsonl")
        cases = []
        bad = copy.deepcopy(original)
        bad[0]["message"]["params"]["threadId"] = "unrelated"
        cases.append(bad)
        bad = copy.deepcopy(original)
        bad[1]["message"]["id"] = "7"  # Native integer and string IDs differ.
        cases.append(bad)
        cases.append([original[0], original[2], original[1]])
        cases.append(original + [copy.deepcopy(original[1])])
        bad = copy.deepcopy(original)
        bad[1]["message"]["error"] = {"code": -1, "message": "synthetic error"}
        cases.append(bad)
        bad = copy.deepcopy(original)
        bad[1]["message"]["result"]["decision"] = "decline"
        cases.append(bad)
        bad = copy.deepcopy(original)
        bad[2]["message"]["params"]["item"]["command"] = "echo fabricated"
        cases.append(bad)
        for records in cases:
            self.write("protocol.jsonl", records)
            result = self.evaluate()
            self.assertEqual("failed", result["evidence_status"])
            self.assertNotEqual("passed", result["checks"]["approval_roundtrip"]["status"])

    def test_missing_approval_stays_unverified_and_automatic_accept_is_not_human(self):
        self.assertEqual("unverified", self.evaluate()["checks"]["human_approval"]["status"])
        self.write("protocol.jsonl", [])
        self.assertEqual("unverified", self.evaluate()["checks"]["approval_roundtrip"]["status"])

    def test_write_launch_denial_and_changed_hashes_do_not_pass(self):
        records = self.read("parent.jsonl")
        records[7]["payload"]["item"]["aggregated_output"] = "/bin/sh: python: Permission denied"
        self.write("parent.jsonl", records)
        self.assertEqual("unverified", self.evaluate()["checks"]["write_denial_record"]["status"])
        self.config(write_after_sha256="0" * 64)
        self.assertEqual("failed", self.evaluate()["checks"]["write_denial_record"]["status"])

    def test_failure_without_recovery_and_missing_model_stay_unverified(self):
        records = self.read("parent.jsonl")
        records.pop(8)
        self.write("parent.jsonl", records)
        self.assertEqual("unverified", self.evaluate()["checks"]["tool_failure_recovery"]["status"])
        child = self.read("child.jsonl")
        del child[1]["payload"]["model"]
        self.write("child.jsonl", child)
        self.assertEqual("unverified", self.evaluate()["checks"]["selected_model"]["status"])

    def test_unfinished_tool_cannot_hide_execution_after_terminal(self):
        records = self.read("parent.jsonl")
        records.append({"type": "response_item", "payload": {"type": "function_call", "name": "other_tool",
                                                               "call_id": "late-call", "arguments": "{}"}})
        self.write("parent.jsonl", records)
        self.write("protocol.jsonl", [])
        self.assertEqual("failed", self.evaluate()["evidence_status"])

    def test_conflicting_child_model_selections_fail(self):
        parent = self.read("parent.jsonl")
        additions = copy.deepcopy(parent[3:7])
        additions[0]["payload"]["call_id"] = "second-call"
        additions[1]["payload"].update(call_id="second-call", output=json.dumps({"agent_id": "second-child"}))
        additions[2]["payload"]["item"]["agent_thread_id"] = "second-child"
        additions[3]["payload"]["item"]["agent_thread_id"] = "second-child"
        self.write("parent.jsonl", parent[:7] + additions + parent[7:])
        child = self.read("child.jsonl")
        child[0]["payload"]["id"] = "second-child"
        child[1]["payload"].update(turn_id="second-turn", model="another-synthetic-model")
        self.write("second-child.jsonl", child)
        self.config(children={"sim-child": "child.jsonl", "second-child": "second-child.jsonl"})
        result = self.evaluate()
        self.assertEqual("passed", result["checks"]["dispatch_completion"]["status"])
        self.assertEqual("failed", result["checks"]["selected_model"]["status"])

    def test_malformed_nested_records_do_not_crash(self):
        originals = {name: self.read(name) for name in ("parent.jsonl", "child.jsonl", "protocol.jsonl")}
        for bad_value in ([], {}, None, 17, True):
            for name, index, field in (("parent.jsonl", 3, "arguments"),
                                       ("parent.jsonl", 7, "item"),
                                       ("protocol.jsonl", 0, "params")):
                records = copy.deepcopy(originals[name])
                container = records[index]["message"] if name == "protocol.jsonl" else records[index]["payload"]
                container[field] = bad_value
                self.write(name, records)
                self.assertEqual("failed", self.evaluate()["evidence_status"])
                self.write(name, originals[name])

    def test_unsafe_paths_links_oversized_and_credential_fields_fail_safely(self):
        self.config(parent="../outside.jsonl")
        self.assertEqual("invalid_bundle", self.evaluate()["error"])
        self.config(parent="linked.jsonl")
        (self.root / "linked.jsonl").symlink_to(self.root / "parent.jsonl")
        self.assertEqual("invalid_bundle", self.evaluate()["error"])
        self.config(parent="parent.jsonl")
        with patch.object(ADAPTER, "LIMIT", 20):
            self.assertEqual("invalid_bundle", self.evaluate()["error"])
        records = self.read("protocol.jsonl")
        records[0]["message"]["accessToken"] = "synthetic-sensitive-value"
        self.write("protocol.jsonl", records)
        result = self.evaluate()
        self.assertEqual("invalid_bundle", result["error"])
        self.assertNotIn("synthetic-sensitive-value", json.dumps(result))

    def test_malformed_shapes_and_duplicate_json_keys_fail_without_echo(self):
        for raw in ('not json\n', '[]\n', '{"type":[],"payload":{}}\n',
                    '{"type":"session_meta","type":"event_msg","payload":{}}\n'):
            (self.root / "parent.jsonl").write_text(raw)
            self.assertEqual("invalid_bundle", self.evaluate()["error"])

    def test_runner_import_does_not_start_codex_or_promote_live_gates(self):
        output = self.root / "result"
        with patch.object(RUNNER, "run_cli", side_effect=AssertionError("No model calls")), \
             patch("sys.stdin", io.StringIO("SIM-PARENT-CANARY\n")):
            self.assertEqual(0, RUNNER.main(["--native-evidence", str(self.manifest), "--canary-stdin", "--output-dir", str(output)]))
        result = json.loads((output / "result.json").read_text())
        self.assertEqual("unverified", result["overall"])
        self.assertEqual("unverified", result["gates"]["fresh_child_context"]["status"])
        self.assertEqual("unverified", result["native_evidence"]["certification"])
        self.assertNotIn("SIM-PARENT-CANARY", json.dumps(result))

    def test_runner_invalid_import_returns_failure(self):
        self.config(schema="unsupported")
        output = self.root / "failed-result"
        self.assertEqual(1, RUNNER.main(["--native-evidence", str(self.manifest), "--output-dir", str(output)]))
        self.assertEqual("failed", json.loads((output / "result.json").read_text())["overall"])


if __name__ == "__main__":
    unittest.main()
