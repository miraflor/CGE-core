"""Helpers shared by the tests."""
import os

import pytest

from cge_core.solver import SolverResolutionError, resolve_solver


def _available_solver():
    """Return the solver CGE-Core would use on this machine, or ``None`` if there is none.

    The tests that need a solver are skipped when this is ``None``, so it
    asks exactly the question the library asks.
    """
    if os.environ.get("CGE_TEST_NO_SOLVER") == "1":
        return None
    try:
        return resolve_solver()
    except SolverResolutionError:
        return None


SOLVER = _available_solver()

requires_solver = pytest.mark.skipif(
    SOLVER is None, reason="no local NLP solver (ipopt/cyipopt) available")
