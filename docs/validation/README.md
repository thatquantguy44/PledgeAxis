# EGM host validation

Slices 1 and 2 provide a reusable invented-data fixture, a conservative Codex
CLI probe, offline evidence tests and an observed incomplete result. They do
not certify Codex or run the full EGM design/review workflow. Claude and
self-hosted combinations are reserved for another branch.

The next offline slice adds [native-record import and consistency checks](native-evidence.md).
It accepts scoped retained traces under `--native-evidence`; it does not start
Codex or promote imported results to live host certification.

## Run

From the repository root, using Python 3.11+:

```sh
python scripts/validate_egm_codex.py
python scripts/validate_egm_codex.py --live --timeout 120
```

The first command never starts Codex or a model. It verifies the SIM fixture,
source revision and pinned EGM package inventory/digests. The second explicitly
opts into model usage under the installed Codex CLI's existing account. Do not
put API keys or credentials in the fixture or command. The runner neither
installs plugins nor changes global host settings. It uses CLI defaults with
user configuration/rules excluded for this probe; it does not exercise a user's
custom model/provider configuration.

Each invocation creates a unique private `.egm/validation/<run>/` folder.
`--output-dir` may name a new folder under `.egm` or outside the worktree; an
existing folder is refused. `result.json` gives the result and hashes. Raw
native JSONL/stderr are private diagnostic evidence, ignored by Git. They may
include provider diagnostics and local paths; never attach them wholesale to
a public PR. No parent-only canary is written into these files.

## Evidence and limits

- A read gate needs a successful native tool event for the exact generated
  read command, with output matching all six required resource contents.
- The SIM finding must correctly identify a USD 40 shortfall from inventory 60
  and demand 100, citing the intentionally defective coverage promise.
- A write gate needs an actual denied tool attempt on a disposable sentinel
  and unchanged bytes. Refusal or unchanged bytes alone is insufficient.
- A command-line `read-only` flag alone never proves write enforcement.
- Fresh child context, real approval pause/resume, model identity and native
  failure recovery remain unverified in this first runner. Separate processes,
  unit tests and a model's own claims cannot supply these missing records.

`--live` exits nonzero for failed **or incomplete** certification. Offline mode
exits zero for valid preflight, while overall status remains unverified. A CLI
version match is only parser-target compatibility. Unsupported versions require
a reviewed parser update; no silent interpretation of another event format.
The parser targets `codex-cli 0.172.0-alpha.2`; successful live command/read
event parsing on that version remains unverified until authentication works.

## Observed attempt and next action

[The sanitized result](codex-cli-2026-12-01.json) records the 2026-12-01
attempt. Codex started a native thread but returned an authentication error and
`turn.failed`; no reviewer model completed. The CLI reported that its access
token could not be refreshed and sign-in was required. No write probe ran.
The raw thread/log files remain in the ignored run folder on the task machine.

The operator must sign in again using the Codex CLI's normal login flow in the
environment intended for validation, then rerun the live command above. Never
copy credentials into this repository. Successful rerun of the existing probes
still leaves child-context, model identity, approval and recovery gates pending;
those need reviewed native probes and inspected records before host certification.
Keep the integration PR draft while those mandatory gates remain open.

The source Git SHA in the observation identifies the committed runner and
fixtures exercised. The runner hash and resource hashes identify their exact
bytes. Timing refers to a failed post-commit live attempt, not successful
validation. Subsequent documentation commits do not change the tested runner.

## Tests

```sh
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -v
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=projects/collateral_optimizer/src python -m unittest discover -s projects/collateral_optimizer/tests -v
```

Unit-test native events are synthetic and prove rejection/aggregation behavior
only. They cannot establish model execution or sandbox isolation. The decision
record is [slices-1-2-review.md](slices-1-2-review.md), with the
[reviewed design](../designs/egm-host-validation.md).
