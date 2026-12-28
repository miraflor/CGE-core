"""CGE-Core: computable general equilibrium models in Python.

    from cge_core import StandardCGE

    base = StandardCGE.example().solve()
    reform = base.scenario("no tariff on bread")
    reform.tariff("BRD", 0)
    result = reform.solve()
    result.compare(base)

The four bundled models are used in the same way: ``SimpleCGE``,
``StandardCGE``, ``CamCGE`` and ``IFPRICGE``.
"""
from cge_core import sam
from cge_core._version import __version__
from cge_core.errors import (
    CGEError, ComponentError, DataValidationError, SolveError, WorkflowError,
)
from cge_core.models import CamCGE, IFPRICGE, SimpleCGE, StandardCGE
from cge_core.workflow import Economy, Equilibrium, Result, Scenario

__all__ = [
    "SimpleCGE", "StandardCGE", "CamCGE", "IFPRICGE",
    "Economy", "Equilibrium", "Scenario", "Result", "sam",
    "CGEError", "WorkflowError", "ComponentError", "DataValidationError", "SolveError",
    "__version__",
]
