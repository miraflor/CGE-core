"""Step-by-step functions for checking the model against the published results.

``IFPRICGE`` and the common workflow are the usual way to run the model.  The
functions here take the same steps one at a time, so that a test can look at
the model between them: build, close, move the starting point away from the
answer, solve, and compare each variable with a table of reference values.

The reference values come from running the original GAMS model.  They are in
``validation/gams/ifpri_standard/reference/full_precision_targets.csv`` of the
source repository.
"""
import csv
import math
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from pyomo.environ import Var, value

from cge_core.pyomo_tools import largest_residual
from cge_core.solver import solve_model

from .closure import apply_ifpri_base_closure, ifpri_degrees_of_freedom
from .model import IFPRICGE, build_ifpri_benchmark_model, validate_ifpri_benchmark_model
from .scenarios import apply_ifpri_scenario, normalize_ifpri_scenario
from .validation import IfpriDataError


@dataclass(frozen=True)
class IfpriSolveReport:
    """What the solver reported, and how well the equations hold at its answer."""

    solver: str
    status: str
    termination_condition: str
    degrees_of_freedom: int
    max_abs_equation_residual: float


@dataclass(frozen=True)
class IfpriReferenceComparison:
    """Differences between a solved model and a table of reference values."""

    compared_values: int
    max_abs_difference: float
    max_relative_difference: float
    worst_absolute: str
    worst_relative: str
    differences: Mapping[str, float]


# --------------------------------------------------------------------------
# Build and close
# --------------------------------------------------------------------------

def build_ifpri_base_solve_model(dataset, calibration=None):
    """Return the base model, checked against the base year and closed, ready to solve."""
    model = build_ifpri_benchmark_model(dataset, calibration)
    validate_ifpri_benchmark_model(model)
    apply_ifpri_base_closure(model)
    return model


def build_ifpri_scenario_model(dataset, scenario, calibration=None):
    """Return the model of one recorded experiment, ready to solve.

    Its variables start at their base-year values.
    """
    selected = normalize_ifpri_scenario(scenario)
    model = build_ifpri_benchmark_model(dataset, calibration)
    apply_ifpri_base_closure(model)
    apply_ifpri_scenario(model, selected)
    # The replication tests read the base-year calibration under this name.
    model._ifpri_base_calibration = model.calibration
    return model


# --------------------------------------------------------------------------
# Solve
# --------------------------------------------------------------------------

def perturb_ifpri_start(model, factor=1.02):
    """Multiply every free, nonzero variable by ``factor``.

    A model that starts at its own solution proves little when it "solves".
    Moving the start away makes the solver do the work.
    """
    if factor <= 0 or math.isclose(factor, 1.0):
        raise ValueError("factor must be positive and different from 1")
    for item in model.component_data_objects(Var, active=True):
        if item.fixed:
            continue
        current = value(item, exception=False)
        if current is None or abs(current) < 1e-14:
            continue
        candidate = current * factor
        if item.lb is not None:
            candidate = max(candidate, float(value(item.lb)) * 1.01)
        if item.ub is not None:
            candidate = min(candidate, float(value(item.ub)) * 0.99)
        item.set_value(candidate)


def solve_ifpri_base(model, solver=None, tee=False):
    """Solve a closed model and return an :class:`IfpriSolveReport`.

    ``tee=True`` shows the solver's own log.  Raises ``SolveError`` if the
    solver does not stop at an optimal solution.
    """
    if ifpri_degrees_of_freedom(model) != 0:
        raise IfpriDataError(
            "The IFPRI model must have zero degrees of freedom before solving."
        )
    name, results = solve_model(model, solver, IFPRICGE.solver_options, tee=tee)
    return IfpriSolveReport(
        solver=name,
        status=str(results.solver.status),
        termination_condition=str(results.solver.termination_condition),
        degrees_of_freedom=ifpri_degrees_of_freedom(model),
        max_abs_equation_residual=largest_residual(model),
    )


def solve_ifpri_scenario(model, solver=None, tee=False):
    """Solve the model of an experiment.  The steps are those of :func:`solve_ifpri_base`."""
    return solve_ifpri_base(model, solver=solver, tee=tee)


# --------------------------------------------------------------------------
# Compare with the reference values
# --------------------------------------------------------------------------

def load_ifpri_reference_targets(path, solver="NLP", scenario="BASE"):
    """Return ``{(symbol, index): value}`` for one solver and scenario of the reference table.

    The table has the columns ``solver, scenario, symbol, index1, index2,
    index3, value``.  ``index`` in the result is a tuple of the index columns
    that are not empty.
    """
    targets = {}
    with Path(path).open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            if (row["solver"].upper() != solver.upper()
                    or row["scenario"].upper() != scenario.upper()):
                continue
            index = tuple(row[key] for key in ("index1", "index2", "index3") if row[key])
            targets[(row["symbol"], index)] = float(row["value"])
    if not targets:
        raise IfpriDataError(f"No {solver}/{scenario} targets were found in {path}.")
    return targets


def compare_ifpri_model_to_reference(model, targets):
    """Compare every variable of ``model`` that the reference table also has.

    The relative difference of a value is its absolute difference divided by
    the larger of 1 and the absolute reference value.
    """
    absolute = {}
    relative = {}
    for component in model.component_objects(Var, active=True):
        symbol = component.local_name.upper()
        entries = component.items() if component.is_indexed() else ((None, component),)
        for index, item in entries:
            if index is None:
                key_index = ()
            elif isinstance(index, tuple):
                key_index = tuple(str(part) for part in index)
            else:
                key_index = (str(index),)
            if (symbol, key_index) not in targets:
                continue
            expected = targets[(symbol, key_index)]
            label = symbol + ("[" + ",".join(key_index) + "]" if key_index else "")
            absolute[label] = abs(float(value(item)) - expected)
            relative[label] = absolute[label] / max(1.0, abs(expected))
    if not absolute:
        raise IfpriDataError("No Pyomo variables matched the reference target table.")
    worst_absolute = max(absolute, key=absolute.get)
    worst_relative = max(relative, key=relative.get)
    return IfpriReferenceComparison(
        compared_values=len(absolute),
        max_abs_difference=absolute[worst_absolute],
        max_relative_difference=relative[worst_relative],
        worst_absolute=worst_absolute,
        worst_relative=worst_relative,
        differences=MappingProxyType(absolute),
    )
