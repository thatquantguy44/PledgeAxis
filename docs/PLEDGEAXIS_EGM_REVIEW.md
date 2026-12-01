# PledgeAxis and EGM integration review

Reviewed PledgeAxis `edc798289cd54a403158b74019f10afdba6b1aa5` and the requested
EGM repository at `8b1553f5c6dc84c60b7e065f0040199d72c54c54` on 2026-12-01.
This is a repository and integration assessment, not an independent Goldfish
review, a solver-model audit, or a signed-release certification.

## Findings

1. **Shared agent guidance was missing.** The repository had no `AGENTS.md`,
   host instruction files, or discoverable project skills. Its important offline,
   provenance and release rules were spread across documentation and tests.
   The integration centralizes these rules and routes host entry points to them.
2. **EGM belongs in the development layer.** It supplies design/review prompts,
   standards and host adapters. It needs no optimizer imports, Python dependency
   changes, network services, production data, or signing keys. A pinned vendored
   runtime keeps its resources available after a normal offline clone.
3. **Skill-only copying would be incomplete.** Canonical skills load sibling
   personas, standards and references. The complete runtime and selected host
   adapters are retained with a source SHA, Apache license and per-file digests.
4. **Symlink aliases would break promotion.** `scripts/release.py` rejects links
   throughout the source archive, not just the model subtree. Discovery uses
   regular-file wrappers. The release wheel still contains only optimizer code
   and distribution metadata.
5. **Future model development needs a provenance decision.** The current
   `tests/test_transfer.py` compares HEAD's non-documentation model blobs with
   the extraction commit. Any future Python, package metadata or original
   acceptance-test change will fail that contract. Preserve historical extraction
   proof while explicitly deciding how to permit forward development; that
   separate policy change is not part of this integration.
6. **Native host support cannot be inferred from instructions.** Some EGM host
   adapters are experimental. Fresh turns do not isolate shared files, project
   instruction injection or memory. The shared contract requires truthful
   incomplete/unavailable results when required reviewer capabilities fail.

## Validation

The original eight optimizer acceptance tests and seven release/provenance
tests passed before integration. After integration, all 19 tests passed:
eight optimizer tests, the original seven root tests, and four integration
checks for vendor digests/file inventory, canonical skill routing, host resource
references, symlink exclusion and optimizer wheel contents.

Vendored bytes were also compared directly with the pinned source checkout.
No optimizer source, metadata, original acceptance tests, trust keys or release
implementation changed. The integration creates no GitHub Actions workflow.

Live plugin installation, model-backed EGM execution, reviewer isolation and
signed promotion were not run. Follow the host-specific verification guidance
in [the integration guide](AGENT_WORKFLOW.md) before claiming those capabilities.
The package lock detects file drift; it is not a signature or an upstream trust
attestation.

## Approved follow-up decisions (2026-12-01)

The repository owner approved separating historical provenance from forward
model development. `tests/test_transfer.py` now checks the fixed extraction and
ownership commits, including their ancestry, original blobs and modes; it no
longer requires HEAD's model bytes to remain frozen. The current optimizer
acceptance suite and release checks continue to validate current behavior.
A disposable-clone regression demonstrates that a later model revision passes
the history checks while misrepresenting changed bytes as the ownership baseline
fails. This resolves finding 5 above; the original finding records the initial
review state.

The owner also made EGM review mandatory for architecture, module building,
performance enhancements, optimization and solver economics, release changes,
and comparable material changes. `AGENTS.md` and `AGENT_WORKFLOW.md` now require
an independently reviewed design and human approval before implementation, plus
implementation/diff review before merge or release. Missing independent reviewer
capability is a blocker for covered work. Documentation/policy recording and
routine fixes outside the covered categories retain the ordinary workflow.

These decisions are implemented as repository instructions and provenance tests;
they do not configure GitHub branch protection. Native host validation and EGM
update ownership/source were still open at that point.

## Maintenance decision (2026-12-01)

The owner subsequently selected configurable maintenance ownership, defaulting
to the owner of PledgeAxis, with the EGM fork pinned. `egm.config.json` records
the canonical repository and an optional `maintenance_owner` override; null
resolves to the repository owner namespace. The existing fork URL and exact
commit in `vendor/egm.lock.json` are unchanged. Upstream metadata remains
attribution, not maintenance authority. Updates require the resolved repository
maintainer's approval and review; no automatic upstream tracking is configured.
Native host validation remains open.
