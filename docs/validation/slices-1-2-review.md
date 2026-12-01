# Slices 1 and 2 decision and review record

## Authorization and scope

On 2026-12-01 the repository owner requested implementation, commit/push and
PR completion for the reusable fixture and Codex validation slices. Claude and
self-hosted validation are deferred to another branch. The implementation
follows [the design](../designs/egm-host-validation.md). No optimizer, release,
trust or vendored EGM bytes are changed.

The parent used the pinned EGM Codex guide and reviewer personas. The reviews
below used native `collaboration.spawn_agent` with `fork_turns: "none"` and
explicit source lists. These are scoped design/diff reviews, not a claim of
completing the full multi-stage EGM skill, CLI installation certification, or
two-round canonical review-loop convergence.

## Independent design review

Reviewer `/root/validation_design_review` reported reading the full design,
implementation-readiness persona/standard, AGENTS.md, Codex guide and existing
integration tests. Five major findings concerned unspecified native evidence,
fixture/response schemas, gate membership, preflight/artifact boundaries and
incremental verification. All were accepted and addressed in the design's
Resolved implementation details section before implementation.

A new reviewer, `/root/validation_design_review_v2`, read the revised design
lines 1–178, readiness persona/standard, AGENTS.md and Codex guide. Its native
completion reported no blocker or major readiness gaps. Implementation began
after that result, within the owner's approved slice scope.

## Independent implementation review

Reviewer `/root/validation_diff_review` reported reading the complete runner,
tests, design, codebase-details persona, readiness standard, AGENTS.md and all
four fixtures. Two major findings were accepted:

1. Interpreter-launch denial could be mistaken for target write enforcement.
   The evaluator now requires a native exact-command attempt, a Python traceback
   with the relevant permission errno naming `write-target.txt`, plus unchanged
   sentinel bytes. An interpreter-launch denial regression must remain unverified.
2. Malformed command/output fields could escape the parser and prevent a result.
   The evaluator now validates field types and rejects malformed nested evidence
   without claiming a pass. Regression tests cover non-text commands and outputs.

Additional conservative checks reject malformed completion order and boolean
exit codes. Timeout handling kills the child process group. Model execution is
never part of unit tests.

Reviewer `/root/validation_final_review` read the complete updated runner,
tests, design, codebase-details persona/readiness standard and all fixtures.
It identified one additional major: non-string native event types could raise
an exception in completion checks. The parser now rejects those shapes before
evaluation. Regression cases cover list, object, null and numeric event types
in both review and write evaluation, preserving a non-passing result.

All reported findings have code fixes and regression coverage; no reported
finding is waived. The final repository suites passed 37 tests (29 root tests,
eight optimizer acceptance tests). Offline preflight also passed, with overall
host status correctly unverified. The committed runner/fixtures at `a62aa47`
were then used for the final live attempt; its native authentication failure
was retained rather than treated as a successful review.

## Evidence limits and PR disposition

Each reviewer was instructed to read sources and return findings without writes,
history or memory retrieval. Required reads were reported by the native child
completion; an independently inspected child-context/tool trace is not exported
here. Fresh dispatch is not proof of repository-instruction exclusion, read-only
tool enforcement or external-memory isolation. These peer reviews must not be
used to mark CLI host-validation gates passed.

The live CLI attempt returned an authentication error and failed turn before
any review completion. [The sanitized observation](codex-cli-2026-12-01.json)
keeps unperformed gates unverified. The fixture and runner can be committed,
but live Codex certification and merge readiness remain blocked. Keep the PR
draft; sign in through the normal Codex CLI flow, rerun, then add the missing
native context/approval/recovery evidence before completing host acceptance.
