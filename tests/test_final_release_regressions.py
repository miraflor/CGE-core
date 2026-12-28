"""The accounting identity that a closure leaves out must hold at every accepted solution.

A closure drops one equation, or keeps it with a variable for its residual,
because Walras' law makes it follow from the others.  A solve is accepted
only if that identity holds.  Its residual is judged against the size of the
identity: its largest term.

The tests of absent flows are in ``test_zero_flows.py`` and those of the
numeraire in ``test_numeraire.py``.
"""
import math
from types import SimpleNamespace

import pytest
from pyomo.environ import ConcreteModel, Constraint, Var

from cge_core import CamCGE, Economy, IFPRICGE, Scenario, SimpleCGE, SolveError, StandardCGE
from cge_core.pyomo_tools import largest_term, validate_accounting
from cge_core.workflow import _solve_and_record


def reports_success(model, *args):
    """Stand in for the solver: leave the model as it is and report an optimal solution."""
    return "fake", SimpleNamespace(
        solver=SimpleNamespace(status="ok", termination_condition="optimal"))


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_a_residual_or_a_size_that_is_not_finite_is_refused(bad):
    with pytest.raises(SolveError, match="accounting residual"):
        validate_accounting({"balance": bad}, {"balance": 10})
    with pytest.raises(SolveError, match="accounting scale"):
        validate_accounting({"balance": 0}, {"balance": bad})


def test_a_residual_is_judged_against_the_size_of_its_identity():
    """2e-6 is rounding error between flows of 1e8, and an error between flows of 1."""
    validate_accounting({"balance": 2e-6}, {"balance": 1e8})
    with pytest.raises(SolveError, match="balance.*residual.*scale.*tolerance"):
        validate_accounting({"balance": 2e-6}, {"balance": 1})


def test_the_variable_that_holds_the_residual_is_left_out_of_the_size():
    """A residual cannot be its own measure: a large residual would then look small."""
    model = ConcreteModel()
    model.supply = Var(initialize=10)
    model.demand = Var(initialize=11)
    model.slack = Var(initialize=1e9)
    model.balance = Constraint(expr=model.supply == model.demand + model.slack)
    assert largest_term(model.balance, exclude=model.slack) == 11


@pytest.mark.parametrize("factory", [SimpleCGE.example, StandardCGE.example,
                                     CamCGE.example, IFPRICGE.synthetic])
def test_every_bundled_model_gives_a_size_for_each_identity_that_it_reports(factory):
    economy = factory()
    model = economy.build()
    economy.apply_closure(model)
    scales = economy.accounting_scales(model)
    assert scales.keys() == economy.accounting_residuals(model).keys()
    assert all(math.isfinite(scale) and scale > 0 for scale in scales.values())


def test_a_failed_accounting_check_returns_the_scenario_to_its_values(monkeypatch):
    class OmittedIdentity(Economy):
        """An economy whose closure leaves out the identity ``x == 1``."""

        def accounting_residuals(self, model):
            return {"omitted": model.x.value - 1}

        def accounting_scales(self, model):
            return {"omitted": 1}

    model = ConcreteModel()
    model.x = Var(initialize=1, bounds=(0, 10))
    model.x.fix()
    model.omitted = Constraint(expr=model.x == 1)
    model.omitted.deactivate()
    scenario = Scenario(name="test", economy=OmittedIdentity(), model=model)

    def breaks_the_identity(candidate, *args):
        """Stand in for the solver: return a value that the omitted identity does not allow."""
        candidate.x.set_value(2)
        return reports_success(candidate)

    monkeypatch.setattr("cge_core.workflow.solve_model", breaks_the_identity)
    with pytest.raises(SolveError, match="Accounting identity omitted"):
        scenario.solve()
    assert model.x.value == 1


def test_a_walras_residual_is_refused_even_if_the_solver_reports_success(monkeypatch):
    economy = IFPRICGE.synthetic()
    model = economy.build()
    economy.apply_closure(model)
    model.WALRAS.set_value(1)
    # Only the accounting check is under test here: the solver and the check
    # of the equations are replaced by stand-ins that accept everything.
    monkeypatch.setattr("cge_core.workflow.solve_model", reports_success)
    monkeypatch.setattr("cge_core.workflow.validate_solution", lambda *args, **kw: None)
    with pytest.raises(SolveError, match="IFPRICGE.*WALRAS"):
        _solve_and_record(economy, model, "test", None)
