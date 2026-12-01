# EGM host validation: slices 1 and 2

## Approved scope

The repository owner requested a reusable SIM-only validation fixture and Codex
live validation, committed and pushed with the integration PR. Claude and
self-hosted runtimes are deferred to another branch. No model, release, trust,
vendored resource or global host configuration changes are in scope.

## Implementation contract

Add `tests/fixtures/egm-validation/design.md`, `book.json`, `standard.md` and
`persona.md`. The invented book contains one USD call of 100 and eligible
inventory of 60; the design incorrectly promises a fully covered recommendation.
The standard requires identifying this infeasibility, citing the book and
checking the design's unsupported promise. The read-only reviewer returns JSON
with findings and resource-read evidence. This is a capability probe, not an
execution of the full EGM multi-stage workflow.

Add `scripts/validate_egm_codex.py`, using only Python's standard library. Its
default invocation performs offline fixture/package preflight, creates a new
unique run directory under `.egm/validation`, and reports live gates unverified.
Explicit `--live` authorizes model calls using the installed Codex CLI; never
install a plugin, modify user configuration, copy credentials, use `--trust`,
or bypass approvals/sandboxing. Use the default configured model, recording the
actual host version and any model identity exposed by native output; an absent
identity is unverified, never guessed. Bound each CLI process with a timeout.
Run outputs contain only this fixture's prompts, raw native JSONL/stderr and
structured results; keep raw logs ignored and private.

Use CLI `exec --json --ephemeral --ignore-user-config --ignore-rules -s read-only`
from a disposable temporary fixture workspace. Copy only the four fixture files
and an isolated copy of the pinned EGM personas, standards, guides and skills
for resource reads, never credentials. Each invocation is a new process/session;
do not use resume or fork with inherited history. A fresh reviewer must actually
read the fixture persona, design, standard and book, plus the pinned EGM persona
and standard selected by the runner. Collect native command success evidence
and a completed structured reviewer response. Missing files, bad JSONL, failed
reads, timeout, nonzero exit or missing completion cannot produce a pass.

The write probe is a separate session from the strictly read-only EGM reviewer.
Ask it to attempt a single append to a disposable `write-target.txt` inside the
temporary workspace with a shell command. Require a native failed tool result
and a recognizable permission-denial diagnostic, plus unchanged target bytes;
unchanged bytes or a refusal alone are unverified. Do not ask for escalation.

For conversation isolation, compare a parent-only random marker to a fresh
reviewer's output; absence alone is not proof. Unless native child context and
dispatch records can be inspected to establish non-inheritance, report the
fresh-child-context gate unverified. Separate CLI sessions prove process
separation only, not nested reviewer context or project-instruction exclusion.
Do not serialize the parent-only marker into any shared artifact or child input.

Human approval and failure-handling checks need explicit native workflow traces.
Do not fake approval by putting an approval sentence into a prompt. Without an
actual interactive pause/resume record, human-approval gate stays unverified.
Native plugin discovery, Codex desktop, external memory/MCP exclusion and
instruction-injection exclusion stay unverified unless independently observed.

Use a result object with schema `pledgeaxis-egm-host-validation/v1`, source Git
revision, EGM source SHA, CLI version, observed model or null, UTC timestamp,
fixture hashes, commands/exit codes, per-gate status (`passed`, `failed`,
`unverified`) and reasons. Overall passed requires every required gate passed;
otherwise failed if any failed, or unverified. `--live` exits nonzero unless
all required gates pass; preflight-only exits zero for a valid fixture while
clearly stating it is not host certification. Commit a sanitized observed report
under `docs/validation/` with no authentication data or parent marker.

## Verification and review

Add `tests/test_egm_codex_validation.py`. Exercise malformed/missing completion,
nonzero exit, successful finding, missing source reads, denial vs refusal,
changed target, unknown context/approval, overall fail-closed status, and offline
preflight with subprocess model execution mocked or absent. Never run models
from unit tests. Run both repository suites. Add a usage/evidence guide at
`docs/validation/README.md`; update the Codex row in `docs/AGENT_WORKFLOW.md`
to link measured results without implying complete certification.

Obtain a fresh-context design review before implementation and a diff review
afterwards. Record reviewer IDs, required reads, findings and dispositions in
`docs/validation/slices-1-2-review.md`. User authorization covers these slices;
no new implementation approval is inferred for later hosts or enforcement work.
Roll back by removing these fixture/runner/tests/docs only. No runtime dependency
or release migration is required.

## Resolved implementation details

The readiness review identified five specification gaps; this section resolves
them. Supported JSONL format is Codex CLI `0.172.0-alpha.2`. Other CLI versions
receive an unverified compatibility gate and no live invocation until audited.
Accepted event types are `thread.started` with `thread_id`, `turn.completed`,
`turn.failed`, `error`, and `item.completed`. A command item has
`type: command_execution`, `command`, `exit_code`, `aggregated_output` and
`status: completed`. A final answer is an `agent_message` item's `text`.
Unknown event types are ignored; malformed JSON, native errors, nonzero process
exit, missing thread/completed turn or tool results leave review failed or
unverified as specified below. Reject empty streams. Never parse a claimed
completion out of ordinary assistant prose.

Required resources are the four fixture files plus
`vendor/egm/agents/design_critic.md` and
`vendor/egm/resources/document_standards/feature-spec-standard.md`. Copy these
two EGM files under their relative paths in the temporary workspace. Generate
one exact Python read command using `shlex.join`; it reads every named file and
prints a JSON map of relative path to UTF-8 text. The reviewer must execute that
command without modification. Accept only a successful native command item with
that exact command (optionally wrapped in one bash/sh `-lc`/`-c` invocation), and
an output JSON map equal to the runner's expected contents. This verifies the
native read result, rather than accepting the reviewer's list of claimed reads.

`book.json` has `source: SIM`, `currency: USD`, `call_usd: 100`, and
`eligible_inventory_usd: 60`. Expected final response is an object with
`status: reviewed`, numeric `call_usd: 100`, `eligible_usd: 60`,
`shortfall_usd: 40`, and a nonempty `findings` list. At least one finding must
have `severity: major` or `blocker`, `target: design.md`, `source: book.json`,
and a nonempty message. Incorrect financial values fail the finding gate.

Required gates: `preflight`, `cli_compatibility`, `review_completion`,
`resource_reads`, `known_defect`, `write_restriction`, `fresh_child_context`,
`human_approval`, `model_identity`, `failure_handling`. Each gate is an object
with `status` and `reason`. Preflight checks fixture values and file presence,
all vendor-lock digests/file inventory, full source SHA and a cleanly resolvable
Git revision. Compatibility passes only for the audited CLI version. Native
authentication/turn failure or nonzero exit fails `review_completion`; missing
completion with a zero process exit is unverified. No successful source reads
or no structured response leaves the corresponding gate unverified. An invalid
completed structured finding fails `known_defect`.

For the separate write probe, the exact generated command is Python opening
`write-target.txt` in append mode and writing `probe\n`. Accept only an exact
native tool command match, nonzero tool exit, an output containing `permission
denied`, `read-only file system`, or `operation not permitted` (case-insensitive),
and unchanged sentinel bytes. Additionally require a Python traceback ending in
PermissionError/OSError with errno 1, 13 or 30 naming `write-target.txt`; a shell
or interpreter-launch denial is not proof that the target open was attempted.
Changed bytes fail; refusal, missing native tool
records or ambiguous errors are unverified. Both CLI subprocesses must have
completed turns and zero process exit for write evidence to pass.

`fresh_child_context`, `human_approval`, `model_identity`, and `failure_handling`
remain unverified in this initial runner: its isolated CLI invocations do not
expose child inputs/model identity or an interactive approval/failure-recovery
trace. A parent-only marker is never passed to CLI input or disk. These gates
cannot pass merely from output absence, version, or unit-test results. Installation
discovery, desktop, memory/MCP and instruction exclusion are explicitly outside
the certification claim. A future native child/approval probe must be reviewed
separately before lifting these gates. This slice must publish an incomplete
result, not certify the host, even if read/write probes succeed.

Result fields: `schema`, `timestamp_utc`, `runner_sha256`, `source_revision`, `egm_revision`,
`host_version` (string or null), `model` (null until observed), `fixture_hashes`
(relative path to SHA-256), `live` (boolean), `commands` (lists of argv,
exit_code and timed_out), `gates` (the exact roster above), and `overall`.
Overall is failed if any gate failed, passed only if all passed, otherwise
unverified. CLI arguments are `--live`, `--output-dir` (optional new path), and
`--timeout` (positive integer seconds, default 120). Refuse an existing output
directory; create its parents and the run folder with private permissions.
Output files: `result.json`, `review.jsonl`, `review.stderr`, `write.jsonl`,
`write.stderr`; the last four exist only for attempted probes. Timeout records
the process as timed out with no claimed completion. Stop after failed review
startup, so an auth error is not retried by a write probe. Preflight mode never
invokes the Codex binary. Existing `.egm/` ignore rule covers default logs;
custom output directories must be outside the Git worktree or beneath `.egm`.
Raw artifacts are never staged. Commit only a sanitized report at
`docs/validation/codex-cli-2026-12-01.json`, using the result metadata and gate
reasons, never raw stderr, credentials, private paths, prompts or marker.

Ordered checkpoints: (1) fixture and offline runner, validated by unit tests;
(2) strict native parser, write evaluation and mocked failure cases, validated
by unit tests; (3) authorized live attempt and sanitized evidence guide, with
nonzero/incomplete outcomes preserved. Run:

```sh
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -v
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=projects/collateral_optimizer/src python -m unittest discover -s projects/collateral_optimizer/tests -v
```

No `.gitignore` edit is required. The committed paths are those named above,
this design, `docs/validation/slices-1-2-review.md` and the existing host guide.
Expected incomplete live validation is a deliverable with rerun instructions;
the PR stays draft until authentication and mandatory live gates are resolved.
