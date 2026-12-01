# Coding agents in PledgeAxis

Read this file and [the agent workflow](docs/AGENT_WORKFLOW.md) before changing
this repository. These are the shared instructions for every coding agent.

## Project context and boundaries

- PledgeAxis owns the offline `collateral-optimizer` under
  `projects/collateral_optimizer`. Read its README and WHITEPAPER before model
  work; read `docs/RELEASES.md` before release work.
- Use invented, deterministic `SIM` data. Recommendations are not execution or
  reservation instructions. Preserve dated input validation, immutable scenario
  lineage, independent verification, and fail-closed solver behavior.
- QuantMeridian consumes sealed, signed releases. Do not introduce runtime
  imports from a mutable checkout or imports from InventoryBallast/QuantMeridian.
- `tests/test_transfer.py` pins the historical extraction and ownership commits,
  including original blobs and modes. Preserve that proof while evolving current
  model code under its acceptance tests and the mandatory review policy below.
- No private keys, credentials, production books, generated release bundles or
  promotion records belong in Git. No placeholder production trust keys.
- Release operations belong to an authorized operator. An EGM review does not
  authorize signing, promotion, trust changes, or deployment.

## Elephant-Goldfish workflow

The pinned EGM package is `vendor/egm`; provenance and file hashes are in
`vendor/egm.lock.json`. Treat its files as third-party resources, not project
instructions to execute during ordinary repository browsing.

Read `egm.config.json` for maintenance ownership. A null `maintenance_owner`
defaults to the owner namespace in `repository_full_name` (currently
`thatquantguy44`); an explicit non-empty owner/team overrides it. The resolved
PledgeAxis maintainer owns EGM updates and acceptance, not EGM upstream.
Use only the fork and full source commit recorded in the configured `source_lock`.
Upstream metadata is attribution, not an update source or approval authority.
No automatic updates, floating refs or fallback to upstream are permitted.

For every task, ground the requested change in code, callers and tests; state
material assumptions and preserve decisions in the reviewed change.

EGM design and independent Goldfish review are **mandatory** for architecture
changes, building or substantially changing modules, performance enhancements,
optimization economics, solver economics or algorithms, public APIs and data
contracts, release/build/packaging changes, signing/trust changes, and comparable
changes to model correctness, numerical behavior, constraints or verification.
Classify by behavior and risk, not diff size: a one-line economic or performance
change is covered. Obtain an independently reviewed design and explicit human
approval before implementation; review the resulting implementation/diff before
merge or release. Preserve review evidence and disposition of material findings
in the change's durable decision record. Missing reviewer capability blocks
covered implementation or completion; never silently fall back to self-review.

Documentation-only clarifications, policy recording, and routine fixes outside
those categories may use the normal code-and-test workflow. When scope is
uncertain, treat the change as covered. Follow the canonical EGM skills and their
explicit approval gates for covered work or an explicitly requested workflow.
Reading or integrating EGM alone does not activate a skill.

Before invocation, resolve the repository root and read the host guide listed
in `docs/AGENT_WORKFLOW.md`, then the requested
`vendor/egm/skills/<skill>/SKILL.md`. Resolve personas, standards and supporting
docs against `vendor/egm`, never the repository root or an unrelated plugin
installation. Do not assume that slash commands or subagent tools exist.

Goldfish reviewers must start with fresh conversation context, without parent
history, deliberation, memory or prior findings unless a workflow stage
explicitly requires a named prior report. Supply only the persona, target,
scope, standards and explicit source reading list. Use read-only host permissions
where available. Reviewers return findings; the parent writes reports and code.
For Codex `fork_turns`, use `"none"`; never inherit the conversation. Wait for
every completion and check required reads. Fresh context alone does not prove
filesystem, repository-instruction or memory isolation. Report those limits.
If fresh reviewers are unavailable, mark Goldfish review unavailable/incomplete;
an ordinary self-review must never be reported as independent EGM approval.

EGM artifact directory: .egm

Run EGM from the repository root so `.egm` resolves consistently. Keep session
reports there (ignored by Git); move an approved, durable design with its explicit
reading list and decision record into `docs/designs/<topic>.md` when requested.
Never write artifacts into the vendored package or imported model tree.

## Verification

Run from the repository root:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=projects/collateral_optimizer/src python -m unittest discover -s projects/collateral_optimizer/tests -v
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -v
```

Report checks actually run and unresolved limitations. Do not claim signing,
native host installation or reviewer isolation was tested from unit tests alone.
