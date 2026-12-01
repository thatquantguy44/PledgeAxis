# Repository-local Elephant-Goldfish integration

PledgeAxis uses [Elephant-Goldfish Model](https://github.com/thatquantguy44/elephant-goldfish-model)
as a development workflow. The Elephant uses project context to develop a design;
fresh Goldfish reviewers check what the document and its cited sources actually
explain. This package is tooling for coding agents, not a collateral model or a
runtime dependency of `collateral-optimizer`.

## Package and provenance

`vendor/egm.lock.json` pins the requested repository at
`8b1553f5c6dc84c60b7e065f0040199d72c54c54` (plugin version `0.1.1`), with
SHA-256 for each copied file. Its manifests identify Google as the original
upstream. The Apache-2.0 license and original notices are retained in
`vendor/egm/LICENSE` and individual files. Vendored files are unchanged.

The selection contains the complete OpenAI runtime produced by the source
`scripts/pack_plugin.py --target openai`, plus the source Claude, Cursor,
Copilot and OpenCode adapters and Markdown guides. Tests, website build tools,
GitHub workflows and the source repository's contributor `AGENTS.md` are not
installed. No global plugin installation or account settings are changed.

The package is checked in so a normal clone can read all workflow resources
offline. Do not replace it with skill-only copies: EGM loads sibling personas,
standards and references. Do not use symlink-based skill discovery: PledgeAxis's
release archiver rejects symlinks anywhere in the committed source archive.

## Entry points and host capabilities

[AGENTS.md](../AGENTS.md) is the shared project contract. The small host-specific
instruction files route to it. `.agents/skills/egm-*/SKILL.md` contains discovery
wrappers that route to the unchanged canonical skills in `vendor/egm`.
If a host does not discover these files, explicitly ask it to read `AGENTS.md`.
These entry points do not establish universal native plugin support.

| Host | Entry and required guide | Verification here |
| --- | --- | --- |
| Codex | `AGENTS.md`, `.agents/skills/`; [Codex guide](../vendor/egm/docs/codex.md) | CLI 0.172.0-alpha.2 live attempt blocked by authentication; [evidence and rerun guide](validation/README.md); isolation and desktop unverified |
| Claude Code | `CLAUDE.md`; [Claude guide](../vendor/egm/docs/claude.md); local package via `claude --plugin-dir ./vendor/egm` | Not tested; upstream requires 2.1.271+ for `omitClaudeMd` |
| GitHub Copilot | `.github/copilot-instructions.md`; [Copilot CLI guide](../vendor/egm/docs/copilot.md) | Not tested; upstream CLI adapter experimental, IDE/cloud isolation unverified |
| Cursor | `.cursor/rules/pledgeaxis.mdc`; [Cursor guide](../vendor/egm/docs/cursor.md) | Not tested; upstream adapter experimental |
| Gemini / Antigravity | `GEMINI.md`; [harness guide](../vendor/egm/docs/harnesses.md) | Not tested; distinguish supported Antigravity surfaces from other Gemini hosts |
| Windsurf | `.windsurf/rules/pledgeaxis.md`; [Windsurf design](../vendor/egm/docs/designs/windsurf_support.md) | Manual routing only; fresh review capability unverified |
| OpenCode / other agents | Explicitly read `AGENTS.md`; [OpenCode guide](../vendor/egm/docs/opencode.md) | Not tested; OpenCode adapter targets V1 1.18.29, not V2 |

For manual invocation, start in the PledgeAxis root and use this request:

```text
Read AGENTS.md and docs/AGENT_WORKFLOW.md.
EGM package root: <absolute PledgeAxis path>/vendor/egm
EGM artifact directory: .egm
Read the applicable host guide and canonical skills/egm-review/SKILL.md
under that package. Review <target document path>.
```

Resolve the absolute package path before starting reviewers. For Claude, use
the local plugin loader so `${CLAUDE_PLUGIN_ROOT}` is resolved by the host.
Do not substitute an unpinned marketplace installation. Check for an existing
EGM installation to avoid duplicate skill registrations or mixed versions.
On a host with no adapter, drafting may use the shared resources, but stop
Goldfish execution until native fresh-context dispatch and tool constraints
can be established. Do not emulate reviewers in the parent conversation.

## Choosing a workflow

EGM design and fresh-context Goldfish review are mandatory for architecture,
module construction or substantial module changes, performance enhancements,
optimization and solver economics, solver algorithms, public APIs/data contracts,
release/build/packaging, signing/trust, and comparable correctness, constraint,
numerical or verification changes. This applies regardless of diff size.
Review the design and obtain explicit human approval before implementation;
review the resulting implementation/diff before merge or release. Record the
reviewed scope/revision, findings, their resolution and approval in a durable
decision record linked from the change. Unavailable or incomplete independent
review blocks covered implementation or completion; it is not a waiver.

Documentation clarifications, policy recording, and routine fixes outside the
covered categories may proceed with ordinary code review and tests. Treat
uncertain scope as covered. This is an agent instruction policy, not a claim
that GitHub branch protection or automated review enforcement is configured.

| Task | Canonical skill |
| --- | --- |
| Explore requirements and trade-offs | `egm-brainstorm` |
| Turn an agreed brief into a specification | `egm-draft` |
| Independently review a specification or existing document | `egm-review` |
| Small change with explicit checklist and execution phases | `egm-lite` |
| Review a different document type using selected standards | `egm-review-loop` |
| Resolve agreed findings | `egm-resolve` |
| Compare design documents to code | `egm-drift-report` |
| Reconstruct documentation from code | `egm-bootstrap` |

Read the selected skill rather than treating this table as its procedure.
Canonical workflows may require additional human approval pauses. Tasks covered
by the mandatory policy must use the appropriate workflow. A review or draft
does not grant authority to implement, promote, or deploy changes.

Session artifacts go in `.egm/`; use a separate subfolder via an explicit
`EGM artifact directory:` override for concurrent tasks. Approved specifications
may be retained under `docs/designs/`. Keep tests and final implementation
validation separate from the design review result.

## Updating or removing the integration

### Configurable maintenance ownership

`egm.config.json` is the repository's maintenance configuration. Coding agents
read it through `AGENTS.md`; it does not install an updater or change plugin
manifests. Maintenance ownership is resolved as follows:

1. Use a non-empty `maintenance_owner` when explicitly configured (for example,
   `"thatquantguy44"` or `"my-organization/quant-platform"`).
2. Otherwise, `null` means the owner namespace of `repository_full_name`.
   The checked-in default is therefore `thatquantguy44`, owner of PledgeAxis.
3. Missing or malformed configuration must be reported and fixed before updates;
   never interpret it as authority delegated to EGM or Google.

This is a responsibility assignment, not a GitHub permission grant. After a
repository transfer, update `repository_full_name` to the new canonical name;
with a null override, maintenance then follows the new owner. A developer's
personal clone or remote does not silently change the configured owner.

`source_lock` points to the authoritative fork URL, full commit and file digests
in `vendor/egm.lock.json`. The selected source remains
`thatquantguy44/elephant-goldfish-model` at
`8b1553f5c6dc84c60b7e065f0040199d72c54c54`. The lock's `upstream_repository`
and bundled manifests preserve original attribution only. They do not authorize
fetching newer upstream code, changing the pin, or automatic marketplace updates.
Changing the maintenance owner does not change the selected fork or commit.

`update_policy: "manual-reviewed"` requires the resolved repository maintainer's
explicit approval for a source/pin change. Fork URL changes and updates must
follow the mandatory EGM review policy. Never use a branch/tag/latest ref at
runtime or fall back to another source when the fork is unavailable. Continue
using the checked-in pinned files; if those cannot be verified, report a failure.

### Update procedure

For an approved update from the configured fork, resolve a full source commit,
build its OpenAI runtime using
the source packager in a fresh temporary directory, add the same host adapters
and Markdown guides, and review the resource diff. Replace the vendor directory
and regenerate the lock's file hashes together. Preserve license notices.
Run both suites in `AGENTS.md`. Hash checks detect accidental changes, not a
malicious coordinated change to both package and lock; review provenance too.
Record the candidate SHA, host/version, installation, workflow and isolation
results separately before claiming native host support.

To remove, delete `egm.config.json`, `vendor/egm`, its lock, the discovery wrappers, host routing
files and EGM-specific instructions. Preserve any approved project designs.
No Python dependencies, model contracts or release artifacts need migration.
