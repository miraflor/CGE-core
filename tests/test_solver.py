"""Finding a solver, solving, and measuring how well equations hold."""
import sys
import types
from pathlib import Path

import pytest
from pyomo.environ import ConcreteModel, Constraint, Objective, Var, inequality
from pyomo.opt import SolverStatus, TerminationCondition

import tests._util as test_util
from cge_core import SolveError
from cge_core import solver as solvers
from cge_core.pyomo_tools import (
    degrees_of_freedom, equation_residuals, largest_residual, objective_value, residual,
)

from ._util import SOLVER, requires_solver


def _small_model():
    model = ConcreteModel()
    model.x = Var(initialize=2.0)
    model.equal = Constraint(expr=model.x == 2.0)
    return model


# --------------------------------------------------------------------------
# Which solver is used
# --------------------------------------------------------------------------

def test_without_a_preference_ipopt_is_tried_in_a_fixed_order(monkeypatch):
    monkeypatch.setattr(solvers, "_activate_ampl_ipopt", lambda: False)
    for present, expected in (({"ipopt", "cyipopt"}, "ipopt"), ({"cyipopt"}, "cyipopt")):
        monkeypatch.setattr(solvers, "_probe", lambda name, present=present: name in present)
        assert solvers.resolve_solver() == expected


def test_with_no_solver_present_the_default_one_is_installed(monkeypatch):
    calls = []
    monkeypatch.setattr(solvers, "_probe", lambda name: False)
    monkeypatch.setattr(solvers, "_activate_ampl_ipopt", lambda: calls.append("activate") or False)
    monkeypatch.setattr(
        solvers, "_install_default_solver", lambda: calls.append("install") or "ipoptnl")

    assert solvers.resolve_solver() == "ipoptnl"
    assert calls == ["activate", "install"]


def test_a_request_for_ipopt_accepts_the_ipopt_of_the_ampl_bundle(monkeypatch):
    monkeypatch.setattr(solvers, "_probe", lambda name: False)
    monkeypatch.setattr(solvers, "_activate_ampl_ipopt", lambda: True)
    assert solvers.resolve_solver("ipopt") == "ipoptnl"


def test_a_request_for_another_solver_is_never_replaced_or_installed(monkeypatch):
    installed = []
    monkeypatch.setattr(solvers, "_probe", lambda name: False)
    monkeypatch.setattr(solvers, "_activate_ampl_ipopt", lambda: False)
    monkeypatch.setattr(
        solvers, "_install_default_solver", lambda: installed.append(True) or "ipopt")

    with pytest.raises(solvers.SolverResolutionError, match="requested solver"):
        solvers.resolve_solver("cyipopt")
    assert installed == []


def test_ampl_ipopt_is_registered_with_pyomo_under_the_name_ipoptnl(monkeypatch, tmp_path):
    executable = tmp_path / "ipopt"
    executable.write_text("fake", encoding="utf-8")
    executable.chmod(0o755)
    fake_amplpy = types.ModuleType("amplpy")
    fake_amplpy.modules = types.SimpleNamespace(find=lambda name: str(executable))
    monkeypatch.setitem(sys.modules, "amplpy", fake_amplpy)

    registered = {}

    class FakeExecutable:
        def set_path(self, value):
            registered["path"] = value

    def executable_factory(name):
        registered["name"] = name
        return FakeExecutable()

    monkeypatch.setattr(solvers, "Executable", executable_factory)
    monkeypatch.setattr(
        solvers, "_probe",
        lambda name: (name == "ipoptnl"
                      and registered.get("path") == str(Path(executable).resolve())))

    assert solvers._activate_ampl_ipopt() is True
    assert registered == {"name": "ipoptnl", "path": str(Path(executable).resolve())}


def test_cyipopt_without_scipy_counts_as_absent(monkeypatch):
    class ReportedAvailable:
        def available(self, exception_flag=False):
            return True

    real_find_spec = solvers.importlib.util.find_spec
    monkeypatch.setattr(solvers, "SolverFactory", lambda name: ReportedAvailable())
    monkeypatch.setattr(
        solvers.importlib.util, "find_spec",
        lambda name: None if name == "scipy" else real_find_spec(name))
    solvers._forget_probe_results()
    try:
        assert solvers._probe("cyipopt") is False
    finally:
        solvers._forget_probe_results()


def test_the_tests_ask_the_library_which_solver_to_use(monkeypatch):
    monkeypatch.delenv("CGE_TEST_NO_SOLVER", raising=False)
    calls = []
    monkeypatch.setattr(
        test_util, "resolve_solver", lambda preferred=None: calls.append(preferred) or "ipopt")
    assert test_util._available_solver() == "ipopt"
    assert calls == [None]

    def unresolvable(preferred=None):
        raise solvers.SolverResolutionError("no usable solver")

    monkeypatch.setattr(test_util, "resolve_solver", unresolvable)
    assert test_util._available_solver() is None


def test_solver_info_describes_the_machine_without_raising(monkeypatch):
    def unresolvable(preferred=None, *, install=True):
        assert not install
        raise solvers.SolverResolutionError("no usable solver")

    monkeypatch.setattr(solvers, "resolve_solver", unresolvable)
    monkeypatch.setattr(solvers, "_probe", lambda name: False)
    info = solvers.solver_info().as_dict()
    assert info["selected"] is None and info["detail"] == "no usable solver"
    assert set(info) == {"selected", "ipopt", "cyipopt", "python", "platform", "detail"}


# --------------------------------------------------------------------------
# Solving
# --------------------------------------------------------------------------

class _FakeSolver:
    """A solver that returns whatever status and termination it was created with."""

    def __init__(self, status, termination):
        self.options = {}
        self.results = types.SimpleNamespace(
            solver=types.SimpleNamespace(status=status, termination_condition=termination))
        self.tee = None

    def solve(self, model, tee=False):
        self.tee = tee
        return self.results


def _solve_with(monkeypatch, status, termination, name="ipopt", **keywords):
    fake = _FakeSolver(status, termination)
    monkeypatch.setattr(solvers, "resolve_solver", lambda preferred=None: name)
    monkeypatch.setattr(solvers, "SolverFactory", lambda solver_name: fake)
    return fake, solvers.solve_model(_small_model(), **keywords)


@pytest.mark.parametrize("termination", [
    TerminationCondition.optimal, TerminationCondition.locallyOptimal])
def test_an_optimal_termination_is_accepted(monkeypatch, termination):
    _, (name, results) = _solve_with(monkeypatch, SolverStatus.ok, termination)
    assert name == "ipopt"
    assert results.solver.termination_condition is termination


@pytest.mark.parametrize("status, termination", [
    (SolverStatus.ok, TerminationCondition.feasible),
    (SolverStatus.ok, TerminationCondition.maxIterations),
    (SolverStatus.warning, TerminationCondition.infeasible),
    (SolverStatus.error, TerminationCondition.optimal),
])
def test_any_other_termination_is_a_solve_error_that_keeps_the_results(
        monkeypatch, status, termination):
    with pytest.raises(SolveError, match="acceptable optimum") as raised:
        _solve_with(monkeypatch, status, termination)
    assert raised.value.results.solver.termination_condition is termination


@pytest.mark.parametrize("name", ["ipopt", "ipoptnl"])
def test_options_reach_every_form_of_ipopt(monkeypatch, name):
    fake, _ = _solve_with(
        monkeypatch, SolverStatus.ok, TerminationCondition.optimal, name=name,
        options={"tol": 1e-10, "max_iter": 3000}, tee=True)
    assert fake.options == {"tol": 1e-10, "max_iter": 3000}
    assert fake.tee is True


def test_options_are_not_passed_to_a_solver_that_is_not_ipopt(monkeypatch):
    fake, _ = _solve_with(
        monkeypatch, SolverStatus.ok, TerminationCondition.optimal, name="other",
        options={"tol": 1e-10})
    assert fake.options == {}


@requires_solver
def test_a_real_solve_moves_the_variables_to_the_solution():
    model = ConcreteModel()
    model.x = Var(initialize=5.0)
    model.y = Var(initialize=5.0)
    model.sum = Constraint(expr=model.x + model.y == 3.0)
    model.difference = Constraint(expr=model.x - model.y == 1.0)
    solvers.solve_model(model, SOLVER)
    assert (model.x.value, model.y.value) == pytest.approx((2.0, 1.0))
    assert largest_residual(model) < 1e-8


# --------------------------------------------------------------------------
# How well equations hold
# --------------------------------------------------------------------------

def test_residual_is_signed_for_equations_and_zero_for_satisfied_inequalities():
    model = _small_model()
    model.lower = Constraint(expr=model.x >= 1.0)
    model.upper = Constraint(expr=model.x <= 3.0)
    model.ranged = Constraint(expr=inequality(0.0, model.x, 4.0))
    constraints = (model.equal, model.lower, model.upper, model.ranged)

    assert [residual(c) for c in constraints] == pytest.approx([0.0, 0.0, 0.0, 0.0])
    model.x.set_value(5.0)
    assert [residual(c) for c in constraints] == pytest.approx([3.0, 0.0, 2.0, 1.0])
    model.x.set_value(-1.0)
    assert [residual(c) for c in constraints] == pytest.approx([-3.0, -2.0, 0.0, -1.0])


def test_residuals_are_labelled_and_leave_out_dropped_equations():
    model = ConcreteModel()
    model.x = Var(["a", "b"], initialize=1.0)
    model.level = Constraint(["a", "b"], rule=lambda m, i: m.x[i] == 3.0)
    model.total = Constraint(expr=model.x["a"] + model.x["b"] == 2.5)
    model.level["b"].deactivate()

    assert equation_residuals(model) == {"level['a']": -2.0, "total": -0.5}
    assert equation_residuals(model, ["total"]) == {"total": -0.5}
    assert largest_residual(model) == 2.0
    assert largest_residual(ConcreteModel()) == 0.0


def test_degrees_of_freedom_counts_free_variables_minus_active_equations():
    model = ConcreteModel()
    model.x = Var(["a", "b"], initialize=1.0)
    model.level = Constraint(["a", "b"], rule=lambda m, i: m.x[i] == 3.0)
    assert degrees_of_freedom(model) == 0
    model.x["a"].fix()
    assert degrees_of_freedom(model) == -1
    model.level["a"].deactivate()
    assert degrees_of_freedom(model) == 0


def test_objective_value_is_none_for_a_model_without_objective():
    model = _small_model()
    assert objective_value(model) is None
    model.objective = Objective(expr=model.x * 3)
    assert objective_value(model) == 6.0
