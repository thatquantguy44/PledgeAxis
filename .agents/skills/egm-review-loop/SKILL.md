---
name: egm-review-loop
description: Repository-local EGM entry point for egm-review-loop; use only when requested.
disable-model-invocation: true
---

# PledgeAxis egm-review-loop entry point

Read the repository-root `AGENTS.md` and `docs/AGENT_WORKFLOW.md` first.
This file is a discovery wrapper, not the canonical workflow.
Resolve the repository root from this file's location (three directories up
from its containing skill directory), then run from that root.
Set the EGM package root to `<repository>/vendor/egm`.
Read the applicable host guide in that package and then
`<repository>/vendor/egm/skills/egm-review-loop/SKILL.md`.
Follow that canonical skill, including its approval gates.
Resolve all skill-relative references against the canonical skill directory;
resolve `agents/`, `resources/` and `docs/` against the EGM package root.
Do not derive the package root from this wrapper or use another installation.
In Claude, load `vendor/egm` as a local plugin instead so the host resolves
its native adapters and plugin-root variables.

EGM artifact directory: .egm
