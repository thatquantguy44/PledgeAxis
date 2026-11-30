"""Portable collateral allocation model. No InventoryBallast or platform imports."""

__version__ = "0.1.0"

from collateral_optimizer.domain import Snapshot
from collateral_optimizer.engine import optimize

__all__ = ["Snapshot", "optimize", "__version__"]
