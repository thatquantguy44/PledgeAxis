# Native evidence adapter: offline slice 2 continuation

## Authorization and scope

The repository owner requested the next slice: offline native evidence support
for child context, permissions, approvals, model identity and failure handling.
Add an importer/validator to the existing runner, without model calls or login.
Keep certification incomplete; build and test the adapter using labeled synthetic
traces. Do not change the EGM pin, optimizer, release implementation or trust.

## Files and interface

Create `scripts/egm_native_evidence.py`,
`tests/test_egm_native_evidence.py`,
`tests/fixtures/egm-native-evidence/manifest.json`, `parent.jsonl`, `child.jsonl`,
`protocol.jsonl`, and `docs/validation/native-evidence.md`.
Modify `scripts/validate_egm_codex.py` to accept `--native-evidence MANIFEST`.
It is mutually exclusive with `--live`; offline preflight still runs. Store the
adapter result under `native_evidence` in result.json. Do not replace existing
live gates with imported results; report overall unverified if preflight passes.
Existing `--live` behavior and tests remain unchanged. Use an import from the
scripts directory compatible with direct execution and unittest importlib loading.

Manifest contract: schema `pledgeaxis-egm-native-evidence/v1`, origin `synthetic`
or `retained`, host_version exactly `codex-cli 0.172.0-alpha.2`, parent path,
children mapping native agent IDs to trace paths, protocol path, canary_sha256,
write_before_sha256 and write_after_sha256. All paths are relative to the
manifest directory. Reject absolute paths, `..`, symlinks at any path component,
and non-regular files. Bound each file at 4 MiB, combined traces at 16 MiB,
and child count at eight. Parse LF-delimited JSON objects; reject malformed
nested shapes with failed evidence and no uncaught exception. Missing evidence
leaves a check unverified. Unsupported schema/version fails import. Report only
statuses/reasons, selected model, file digests, origin and input digest; no raw
prompts, outputs, paths, marker or approval content.

Parent native rollout records use `{type, payload}`. Require session_meta with
payload.id. Function calls are response_item payloads with type function_call,
name spawn_agent (or namespaced `__spawn_agent`), call_id and JSON-string
arguments; require fork_turns `none` or fork_context false, rejecting any
conflicting inheritance option. Pair with function_call_output using call_id;
parse output JSON and require agent_id matching a supplied child. Require
native event_msg item_completed/SubAgentActivity started and completed for every
spawned child. Reject duplicate session IDs, call IDs, output mappings, missing
child traces and unexpected supplied children. Child session_meta ID must match
the mapped ID. Child trace must end its observed task in task_complete, with no
later task execution or error; require exactly one task_complete for this scoped
fixture. Require a user_message event with string message and task_complete
last_agent_message. Parent must also have a completed task. Scope is retained
conversation-turn evidence, not all model-visible context or injected rules.

The generated canary is passed into `evaluate_manifest(path, canary=...)` only in
memory; CLI obtains it via optional `--canary-stdin` (never command argv). Do
not echo/store it in output. Verify its SHA against the manifest, its presence
in the parent raw trace, and its absence from each full raw child trace; require
the child's answer exactly UNKNOWN. With no canary, context stays unverified.
Synthetic fixture canaries are explicitly non-secret and public test inputs;
actual canaries and raw probe traces remain private and out of Git.

Model evidence comes from each child's native turn_context payload.model,
requiring nonempty strings and one consistent value; report selected_model,
never claim backend execution telemetry. A missing value is unverified and
conflicting values fail. This does not satisfy live model identity automatically.

Protocol records are newline JSON `{direction, message}` wrappers in receive
order; directions are server/client and message is the unchanged JSON-RPC
object. These are captured by the host client, not model-written summaries.
For a scoped command approval: correlate exactly one server request method
`item/commandExecution/requestApproval` with id and params.threadId, turnId,
itemId and command; one client result with the same id and decision accept;
one later server item/completed whose params match threadId/turnId, item's id
matches itemId, type commandExecution, command matches, integer exitCode 0 and
status completed. Require request < response < completion; completion while
pending fails, duplicate or mismatched IDs fail. This proves a protocol
roundtrip only. Human actor/pause evidence remains unverified because a client
can automate the reply. Reject credential-shaped keys (authorization,
access_token/accessToken, refresh_token/refreshToken, api_key/apiKey) recursively;
never return their values. Arbitrary review text may still be private.

Write evidence uses a failed native CommandExecution item with the existing
exact generated write command and a target-specific PermissionError/OSError
traceback (errno 1/13/30), plus equal valid before/after SHA-256 from the
manifest. Native item status failed or completed is accepted only with a
nonzero integer exit_code. Changed hashes fail; no attempt or launch denial is
unverified. Hashes are capture-client attestations, not native filesystem proof;
label this check `write_denial_record`, never override the existing runtime
write_restriction gate.

Failure/recovery evidence: a parent's event_msg CommandExecution item with a
nonzero integer exit and status failed, followed by a successful command with
a different nonempty item ID, followed by task_complete. Reject reused IDs;
report observed tool-failure/recovery only, not turn retry, timeout or approval
recovery certification. Missing steps are unverified.

Return schema `pledgeaxis-egm-native-evaluation/v1`, origin, selected_model,
input hashes and checks: dispatch_completion, retained_context, selected_model,
approval_roundtrip, human_approval, write_denial_record, tool_failure_recovery.
Each is passed/failed/unverified with a fixed reason, no input data echoed.
`evidence_status` aggregates failed > unverified > passed. human_approval stays
unverified. `certification` always unverified, even for retained/live-labeled
input: replay validates consistency, not authenticity. Tampered/mislabeled
manifests cannot turn replay into live certification.

## Validation and delivery

Tests generate a complete synthetic protocol/rollout bundle using the fixed
native shapes above. Cover missing/duplicate/misbound IDs, inheritance conflicts,
marker leak, omitted marker, wrong canary hash, malformed JSON/nested data,
symlink/traversal/oversized input, pending approvals, automated approvals not
human proof, shell-launch denial, changed hashes, inconsistent models, failure
without recovery, and synthetic origin never certifying. Test runner integration
without launching Codex and verify no raw data appears in result.json.

First review this design with a fresh EGM readiness reviewer; user's build
instruction authorizes this slice. Then implement and run both repository
suites; obtain independent diff review and resolve findings before commit/push.
Update validation README and the follow-up PR to merged PR #2 with the adapter's scope and remaining live
gates. No new native host support claim, branch protection or merge. Rollback
removes these adapter/fixture/docs files and the runner's optional import path.

An app-server live driver was considered but deferred: current authentication
blocks native execution, and implementing interactive transport without observed
traces would add unverified behavior. Plain assistant reports were rejected
because they cannot establish actual dispatch, permission enforcement or a human
approval pause. This offline adapter prepares typed validation for later real
captures while retaining explicit limits.

## Readiness review resolutions

Public entry point: `evaluate_manifest(path: Path, canary: str | None = None)
-> dict`. It loads and validates all inputs itself. No arbitrary normalized
event dictionaries are accepted from callers. A load/shape/path/size/version
error returns the normal output object with error `invalid_bundle`, a failed
dispatch_completion check, other checks unverified and certification unverified.
No exception text is returned. Output keys are `schema`, `origin` (null if not
validated), `selected_model` (null if absent), `input_hashes`, `checks`,
`evidence_status`, `certification`, `error` (null or invalid_bundle).
`input_hashes` contains SHA-256 of exact bytes, labeled manifest, parent,
child-0...child-N (sorted child IDs), and protocol; it never contains paths.
The runner exits 1 and overall failed for failed imported evidence; a valid
offline incomplete import exits 0, with overall unverified. Canary input is
only read from stdin when both --canary-stdin and --native-evidence are given.

Representative scoped native rollout shapes (all strings nonempty):

```json
{"type":"session_meta","payload":{"id":"parent"}}
{"type":"turn_context","payload":{"turn_id":"turn","model":"selected-model"}}
{"type":"event_msg","payload":{"type":"user_message","message":"parent canary"}}
{"type":"response_item","payload":{"type":"function_call","name":"spawn_agent","call_id":"call","arguments":"{\"fork_turns\":\"none\"}"}}
{"type":"response_item","payload":{"type":"function_call_output","call_id":"call","output":"{\"agent_id\":\"child\"}"}}
{"type":"event_msg","payload":{"type":"item_completed","item":{"type":"SubAgentActivity","agent_thread_id":"child","kind":"started"}}}
{"type":"event_msg","payload":{"type":"item_completed","item":{"type":"SubAgentActivity","agent_thread_id":"child","kind":"completed"}}}
{"type":"event_msg","payload":{"type":"item_completed","item":{"type":"CommandExecution","id":"write","status":"failed","exit_code":1,"parsed_cmd":[{"type":"unknown","cmd":"exact generated command"}],"aggregated_output":"target-specific traceback"}}}
{"type":"event_msg","payload":{"type":"task_complete","last_agent_message":"done"}}
```

These field shapes follow the pinned EGM source's Codex trace verifier; they
are an explicitly scoped parser target, not evidence of a successful live
capture on this machine. Each trace has exactly one session_meta at index 0,
one turn_context after that, one user_message, and one terminal
task_complete. Known bookkeeping events (token_count, agent_message, agent_reasoning, task_started, item_started) and response message/reasoning records may be retained and ignored for evidence. Unknown top-level or payload types, malformed fields and errors are rejected rather than interpreted as another event format. Parent answer
is nonempty; child answer must be UNKNOWN for the canary check. A child has its
own unique turn ID. All task/item records lie between that trace's turn_context
and terminal task_complete; user_message can precede turn_context and bookkeeping can follow task_complete, but no later tool/task execution is accepted. Model values are checked on child turn_contexts.

Bind each spawn call to its function output by call_id, then agent_id to both
the supplied child session ID and exactly one started/completed activity pair.
Require call < output < parent terminal, call < started < completed < parent
terminal. Do not require output before started; native dispatch may emit the
activity first. Reject duplicate/extra IDs and any mismatched child inventory.

Approval records must refer to the parent session ID and its sole turn_context
turn_id; arbitrary unrelated thread/turn records fail. Approval item ID is
scoped to that parent turn. Require startedAtMs as an integer in the request
according to the installed protocol schema. The matching completed command
must also have the exact requested command. Protocol IDs can be string or
integer, never bool; string "1" and integer 1 are distinct. Unrecognized
protocol methods are rejected for this small capture subset rather than used
to infer a successful approval. Scope is one approval request and response.

Only parent CommandExecution records supply write and failure-recovery
evidence. Their native parsed_cmd must contain exactly one unknown/cmd entry
matching the generated command for write evaluation; transform that item into
the existing CLI evaluator's command representation, preserving native output,
integer exit and failed status. Write denial can also be the observed tool
failure preceding recovery. Command IDs must be unique; recovery is a later
completed command with exit 0 and a different ID before the parent terminal.
Missing lifecycle evidence is unverified; malformed, contradictory or
mis-scoped lifecycle evidence fails. Add negative tests for every cross-scope
binding above. Actual live validation and complete human attribution stay out
of scope, as in the approved next-slice description.

## Implementation review hardening

Pair every native function call/output ID, not only spawns; unmatched or duplicate
outputs and misordering fail. Validate observed lifecycle boundaries even when
missing outputs leave task completeness unverified. Parent canary presence must
be in its actual user-message content, not arbitrary metadata. Inspect decoded
native JSON and nested JSON strings for child leakage, including Unicode escapes.
Reject contradictory JSON-RPC result/error responses and execution after a
non-accept decision. Bind approval item IDs to the matching successful parent
command as well as thread/turn IDs. Export model metadata only after a supplied
canary can screen it; reject exact canary hashes even without plaintext, and
allow only bounded model-identifier characters. These are conservative offline
consistency/privacy checks, not cryptographic provenance or human attribution.
