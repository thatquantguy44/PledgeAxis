# PledgeAxis

PledgeAxis is the canonical home of the portable, offline
`collateral-optimizer` model. QuantMeridian consumes a sealed PledgeAxis
release; it must never import a mutable PledgeAxis checkout at runtime.

The model is at [projects/collateral_optimizer](projects/collateral_optimizer).
It runs only invented, deterministic `SIM` data in this repository. It is not
an execution, reservation, production-book, or market-data service.

## Local development

```bash
PYTHONDONTWRITEBYTECODE=1 \
  PYTHONPATH=projects/collateral_optimizer/src \
  python -m unittest discover -s projects/collateral_optimizer/tests -v
```

The release operator uses `scripts/release.py`; see
[docs/RELEASES.md](docs/RELEASES.md) for the local, no-GitHub-Actions
workflow and [docs/PORT_PROVENANCE.md](docs/PORT_PROVENANCE.md) for the
one-way InventoryBallast transfer proof.

An authorized operator must register an active public minisign key in
`keys/trusted-keys.json` and retain the private key outside this repository
before a signed promotion is possible. The repository deliberately ships with
no active key and no private material.

## Coding agents

Start with [AGENTS.md](AGENTS.md). The repository includes a pinned, offline
Elephant-Goldfish Model package for design and independent review; see
[agent setup and workflow](docs/AGENT_WORKFLOW.md) for host entry points,
invocation, provenance and verification limits.
