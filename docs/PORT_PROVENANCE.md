# Collateral Optimizer port provenance

## Ownership

PledgeAxis is the sole forward-looking release owner of
`projects/collateral_optimizer`. InventoryBallast retains its source tree as a
frozen historical reference, not a fallback or synchronization peer.

* InventoryBallast extraction revision:
  `f121c44d62af3064750f36156bbda37d50c8d40b`
* QuantMeridian historical pin:
  `eb74850a0f972ca9e1f40558ecd7909d3e76e6b3`
* PledgeAxis extraction commit: `b75bc50d4e1fda5757fd65872895c51dd5a480c0`.
* PledgeAxis ownership-and-release commit:
  `d42317a49758fe57e7753d35fd8fd21389e8e602`.

The historical QuantMeridian pin is a descendant of the InventoryBallast
extraction revision. The transfer criterion is the path, mode, and SHA-256
table below, not Git ancestry.

## Exact extraction map

| Path | SHA-256 |
| --- | --- |
| `projects/collateral_optimizer/DEMO.md` | `fa57000135064aa15d7fa827a01062b43d9d52c10ab864b7ba57740728beb877` |
| `projects/collateral_optimizer/README.md` | `3f334507d8882cadf73b751ff4caf67c3c773e1f1407f472e18885149575d410` |
| `projects/collateral_optimizer/WHITEPAPER.md` | `b315e8555068e12c5e815094fd5820431b212782f199191d1a0405f164474629` |
| `projects/collateral_optimizer/pyproject.toml` | `c5074edaca05dca696fcb2f9762158882b3e7b618d7e33501d66c6427463bc2f` |
| `projects/collateral_optimizer/src/collateral_optimizer/__init__.py` | `3f717c8751f38ed7444c557de9c227cd0bf70894ed20673029a0214a52036c37` |
| `projects/collateral_optimizer/src/collateral_optimizer/cli.py` | `c600573d849fc57794362bc3900948224bde5ae79521e72169d013030323113a` |
| `projects/collateral_optimizer/src/collateral_optimizer/demo.py` | `9c6707df071e97e81d211db97764f72637dd8ab80c5674e4d255c823d6647907` |
| `projects/collateral_optimizer/src/collateral_optimizer/domain.py` | `45062e3784043e40bf72cef6bcb399fa0ead106ce0cbf543fdce5d174907812b` |
| `projects/collateral_optimizer/src/collateral_optimizer/engine.py` | `ad675b85e58d943dc2fcd6dd8208c3d19da17cd9f0d0ea6728fc08b05818f46d` |
| `projects/collateral_optimizer/src/collateral_optimizer/formulation.py` | `386a6d93a8374318bd24cf06a660759580ff2a7e09c89dcc4c20574710bd2ec2` |
| `projects/collateral_optimizer/src/collateral_optimizer/solver.py` | `90b0db447146e1e77f79a2f8655cc6d02147247d5df1e5deb54ec932743890d6` |
| `projects/collateral_optimizer/src/collateral_optimizer/verify.py` | `d8cbf256544cedac2bd67ed49b856586a4c56668a634d3c5f61a6bed34d01e70` |
| `projects/collateral_optimizer/tests/test_collateral_optimizer.py` | `dc520a48feac9edb0d1375e5a6238b0fcd15e26218f372244fb275ae016db158` |

All files have Git mode `100644`.

## Two-commit boundary

Commit 1 creates exactly the 13 paths above. Commit 2 may change only
`README.md`, `DEMO.md`, and `WHITEPAPER.md` inside the imported tree, and
only to point ownership and reference links at PledgeAxis. Python, package
metadata, and the original acceptance suite remain byte-identical **at that
historical boundary**. The transfer test enforces those rules against the two
pinned Git trees and checks that the ownership commit remains an ancestor of
HEAD. It also verifies every original extraction blob and mode.

Subsequent PledgeAxis commits may evolve model code, metadata and acceptance
tests. Historical provenance is not a permanent freeze of HEAD. Validate current
behavior using the current optimizer acceptance suite and root release tests;
validate released contents against the resolved release commit and manifest.
Do not repin the historical commits or original blob table to accommodate new
code. Model changes must follow the mandatory design and independent review
policy in [AGENTS.md](../AGENTS.md). A regression fixture commits a model change
in a disposable clone to prove forward development preserves the historical
checks, while a false ownership baseline with changed bytes is still rejected.

Generated bundles, wheels, SBOMs, signatures, and promotion records stay
outside Git.
