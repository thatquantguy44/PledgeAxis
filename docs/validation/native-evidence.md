# Offline native evidence adapter

The next slice adds `scripts/egm_native_evidence.py` and the runner's optional
`--native-evidence` mode. It validates retained-record consistency without
starting Codex, making model calls, signing in, or changing host settings.
The [design](../designs/egm-native-evidence.md) defines its exact scoped input
shapes and cross-record bindings. This is not an app-server live driver.

## Try the public synthetic fixture

From the PledgeAxis root:

```sh
python scripts/validate_egm_codex.py --native-evidence tests/fixtures/egm-native-evidence/manifest.json
```

The result goes to a fresh private `.egm/validation/<run>/result.json`.
It includes the existing live gates plus a separate `native_evidence` section.
This invocation exits zero when preflight/import are valid; overall host status
stays **unverified**. A malformed or contradictory import exits nonzero and
records a failed result. `--live` and `--native-evidence` are mutually exclusive.

The fixture is explicitly `origin: synthetic`, uses an invented model name,
and contains only invented native records. Its model identity, permission
traceback and approval response are test data, not observed host behavior.
Optional `--canary-stdin` reads the canary from stdin; the fixture's public
non-secret test value is `SIM-PARENT-CANARY`. Without that option the retained
context check stays unverified and model metadata is withheld until it can be
screened against the supplied canary. Never pass a real canary in command-line argv
or commit it. The result does not include the canary or raw input text.

## What is checked

| Check | Evidence required | Limit |
| --- | --- | --- |
| Dispatch/completion | Spawn call/output, exact child IDs, ordered started/completed activity, child task completion | Does not authenticate the files |
| Retained context | Explicit no-inheritance flags, matching parent canary hash/presence, no canary in full child records, UNKNOWN answer | Does not inspect all injected instructions or memory |
| Selected model | Consistent child turn-context model selection | Does not attest the backend actually used that model |
| Approval roundtrip | Typed request/response IDs, parent thread/turn/item/command binding and execution after response | An automated accept is not a human approval pause |
| Write-denial record | Exact command, target-specific native permission traceback, equal before/after capture hashes | Capture-client hashes do not prove current filesystem state |
| Tool failure/recovery | Failed tool, later distinct successful tool, completed scoped parent task | Does not certify timeout or turn recovery |

Human approval attribution always remains unverified in this importer.
`certification` always remains unverified for both synthetic and retained input.
Imported checks never replace the existing live gate values. A manifest's
`origin` is a declaration, not a signature or a trust boundary.

## Preparing an actual retained capture later

Use only records from the explicitly authorized validation session, exported
through the native host's own trace/client facilities. Supply one parent
rollout, the exact mapped child rollouts, and direction-tagged native approval
request/response notifications. Do not search unrelated conversation history
or replace missing events with parent-authored summaries. Preserve receive
order and exact native message objects.

This importer supports the scoped Codex CLI `0.172.0-alpha.2` shapes documented
in the design, based on the pinned EGM source's Codex verifier and the installed
app-server schema. It is not a universal Codex log parser. Unsupported formats
fail import and need a reviewed adapter update; do not relabel another version.
The existing live probe uses `--ephemeral` and does not itself export these
retained captures. A real capture path and human-interaction test remain future
live work after authentication is restored.

Keep the manifest and raw files under `.egm/` or another private directory.
Paths must be relative to the manifest directory, with no `..` or symlinks.
Limits are 4 MiB per file, 16 MiB combined traces, and eight children. The
POSIX file reader checks each path component with `openat`/`O_NOFOLLOW`.
Known credential-shaped fields are refused recursively, but arbitrary captured
text may still be confidential. Never publish raw captures or credentials.
Output records only fixed reasons, model metadata, origin and SHA-256 hashes
under path-free labels. Review model metadata before sharing it externally.

## Review and validation

The owner authorized this offline slice with “Build the next slice.” The fresh
readiness reviewer `/root/native_evidence_design_review` raised three major
gaps: native shapes, loading/failure/output contracts, and cross-record scope.
All were accepted and specified in the design before implementation. A new
reviewer `/root/native_evidence_design_review_v2` reported no blocker/major
readiness gaps after reading the full revised design, readiness persona and
standard, AGENTS.md and the existing runner. Its wording nit was corrected.

The independent reviewer `/root/native_evidence_diff_review` read the full adapter,
runner, tests, design, fixtures and requested EGM persona/standard. Six major
findings were accepted: escaped/nested canary leaks, unmatched function outputs,
ordering checks skipped when a tool was incomplete, canaries outside parent
conversation content, contradictory JSON-RPC approval responses, and unsafe
model-metadata export when no canary was supplied. The implementation now checks
decoded native content, pairs all tool IDs, validates lifecycle order regardless
of completeness, requires the parent canary in its user turn, rejects result/error
contradictions, and screens/withholds model metadata. Regression tests cover each.
These scoped EGM persona reviews do not constitute full
multi-stage skill convergence, CLI host certification, or proof of reviewer
filesystem/instruction isolation. All 58 repository tests pass (50 root tests
and eight optimizer acceptance tests), including 21 native-adapter tests. The
synthetic import smoke check preserves an unverified overall result.

PR #2 was merged while this offline slice was being built, so this work is
delivered on `feat/egm-native-evidence` in a follow-up PR from current main.
The historical failed live result is unchanged; this follow-up does not certify
Codex or claim the remaining live gates passed. Claude/self-hosted work remains
on a later branch.
