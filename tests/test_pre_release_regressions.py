"""Faults that an audit of the code found, each with the test that keeps it from coming back.

The tests are in the order of the parts of the library that they exercise:
tables given to a model, documents of the ``.cge.md`` language, the check of
a solution, scenarios, and the choice of the solver.
"""
import math
from types import SimpleNamespace

import pandas as pd
import pytest
from pyomo.environ import ConcreteModel, Constraint, Param, Var, value

from cge_core import CamCGE, DataValidationError, Economy, Scenario, SolveError, StandardCGE, sam
from cge_core.experimental.spec import CGESpecError, compile_document, parse_text
from cge_core.experimental.spec.expressions import evaluate
from cge_core.models.camcge.model import read_tables, validate_tables
from cge_core.pyomo_tools import largest_term, validate_solution


# --------------------------------------------------------------------------
# Tables given to a model
# --------------------------------------------------------------------------

@pytest.mark.parametrize("tolerance", [math.nan, math.inf, -1])
def test_a_balance_tolerance_must_be_a_finite_number_from_zero_up(tolerance):
    table = pd.DataFrame([[0., 1.], [0., 0.]], index=["A", "B"], columns=["A", "B"])
    with pytest.raises(DataValidationError, match="tolerance"):
        sam.check_balanced(table, tolerance)


@pytest.mark.parametrize("amount", [math.nan, math.inf, "not a number"])
def test_a_table_with_a_cell_that_is_not_a_finite_number_is_refused(amount):
    table = pd.DataFrame([[amount]], index=["A"], columns=["A"])
    with pytest.raises(DataValidationError):
        sam.check_balanced(table)


def test_a_table_given_to_a_model_needs_the_same_unique_labels_on_rows_and_columns():
    """A table built by a program gets the checks that ``read_sam`` makes on a file."""
    empty = pd.DataFrame()
    different_labels = pd.DataFrame([[1]], index=["A"], columns=["B"])
    repeated_labels = pd.DataFrame([[0, 0], [0, 0]], index=["A", "A"], columns=["A", "A"])
    for table in (empty, different_labels, repeated_labels):
        with pytest.raises(DataValidationError):
            StandardCGE(table)


def test_a_cameroon_table_without_a_required_row_is_refused():
    """The model reads a missing cell as zero, so a missing row would change it without an error."""
    tables = read_tables(CamCGE.EXAMPLE_DATA)
    tables["zz"] = tables["zz"].drop("m0")
    with pytest.raises(DataValidationError, match="m0"):
        validate_tables(tables)


# --------------------------------------------------------------------------
# Documents of the .cge.md language
# --------------------------------------------------------------------------

def test_a_sum_does_not_take_a_name_that_the_document_uses():
    """A sum is replaced by a name of the form ``_agg_0``, which the document may use too."""
    goods = {"goods": [1, 2]}
    assert evaluate("sum(i in goods, i) + _agg_0", {**goods, "_agg_0": 10}) == 13
    assert evaluate("sum (i in goods, prod(j in goods, i+j))", goods) == 18
    # "consum" ends in "sum" and is not a sum.
    with pytest.raises((ValueError, SyntaxError)):
        evaluate("consum(i in goods, i)", goods)


@pytest.mark.parametrize("source, message", [
    ("set g = [A]\nparam a[A] = 1\nparam a[A] = 2", "Duplicate assignment"),
    ("param a = missing", "Invalid parameter"),
    ("var x >= 2 <= 1", "Invalid bounds"),
    ("var x >= 2\nfix x = 1", "outside declared bounds"),
    ("var component >= 0", "Reserved model component"),
])
def test_an_error_in_a_document_names_the_line_of_its_statement(source, message):
    document = parse_text(f"```cge\n{source}\n```", path="regression.cge.md")
    with pytest.raises(CGESpecError, match=message) as error:
        compile_document(document)
    assert error.value.line >= 2      # line 1 is the line that opens the block


def test_a_parameter_can_use_an_earlier_one_and_a_variable_starts_inside_its_bounds():
    document = parse_text(
        "```cge\nparam a = 2\nparam b = a * 3\nvar x >= 2 <= 4\nequation e: x = b / a\n```")
    model = compile_document(document)
    assert value(model.b) == 6
    assert value(model.x) == 2        # a variable starts at 1; here the lower bound is nearer


def test_a_code_block_that_is_not_marked_cge_is_not_read():
    assert not parse_text("```cge-example\nnot a declaration\n```").variables


# --------------------------------------------------------------------------
# The check of a solution
# --------------------------------------------------------------------------

def test_a_solution_that_breaks_an_equation_or_holds_a_value_that_is_no_number_is_refused():
    model = ConcreteModel()
    model.x = Var(initialize=1, bounds=(0, 2))
    model.e = Constraint(expr=model.x == 1)
    validate_solution(model)

    model.x.set_value(2)
    with pytest.raises(SolveError, match="Infeasible solution"):
        validate_solution(model)

    model.x.set_value(math.nan, skip_validation=True)
    with pytest.raises(SolveError, match="Nonfinite"):
        validate_solution(model)


def test_the_solution_check_measures_a_residual_against_the_terms_of_its_equation():
    """The same residual is rounding error between large flows and an error between prices."""
    residual = 1.3e-6
    model = ConcreteModel()
    model.supply = Var(initialize=5e8)
    model.demand = Var(initialize=5e8 - residual)
    model.price = Var(initialize=1.0)
    model.cost = Var(initialize=1.0 - residual)
    model.market = Constraint(expr=model.supply == model.demand)
    assert largest_term(model.market) == 5e8
    validate_solution(model)                                # 2.6e-15 of the flows: accepted

    model.zero_profit = Constraint(expr=model.price == model.cost)
    assert largest_term(model.zero_profit) == 1.0
    with pytest.raises(SolveError, match="zero_profit violates"):
        validate_solution(model)                            # 1.3e-6 of a price: refused


def test_the_terms_of_an_equation_are_what_its_two_sides_add_or_subtract():
    model = ConcreteModel()
    model.x = Var(initialize=3.0)
    model.y = Var(initialize=-40.0)
    model.z = Var(initialize=2.0)
    model.a = Param(initialize=100.0, mutable=True)
    model.sum_both_sides = Constraint(expr=model.x + model.y == model.a * model.z - (model.x + 7))
    assert largest_term(model.sum_both_sides) == 200.0      # a*z
    model.constant_side = Constraint(expr=model.x * model.y == 5)
    assert largest_term(model.constant_side) == 120.0       # |x*y|
    model.range = Constraint(expr=(0, model.x, 1000))
    assert largest_term(model.range) == 1000.0


# --------------------------------------------------------------------------
# Scenarios
# --------------------------------------------------------------------------

def test_a_component_without_an_index_takes_none_or_an_empty_text_and_changes_add_up():
    model = ConcreteModel()
    model.p = Param(initialize=100., mutable=True)
    scenario = Scenario(name="test", economy=Economy(), model=model)

    scenario.scale("p", None, change=.1).scale("p", "", change=.1)
    assert value(model.p) == pytest.approx(121)      # two changes of 10% give 21%

    scenario.undo("p", "")
    assert value(model.p) == 100                     # the value before the first change


def test_a_wrong_solution_reported_as_optimal_is_refused_and_leaves_the_scenario_as_it_was(
        monkeypatch):
    model = ConcreteModel()
    model.x = Var(initialize=1)
    model.e = Constraint(expr=model.x == 1)
    scenario = Scenario(name="test", economy=Economy(), model=model)

    def reports_success_with_a_wrong_value(candidate, *args):
        """Stand in for the solver: break the equation and report an optimal solution."""
        candidate.x.set_value(9)
        return "fake", SimpleNamespace(
            solver=SimpleNamespace(status="ok", termination_condition="optimal"))

    monkeypatch.setattr("cge_core.workflow.solve_model", reports_success_with_a_wrong_value)
    with pytest.raises(SolveError, match="Infeasible solution"):
        scenario.solve()
    assert value(scenario.raw.x) == 1


# --------------------------------------------------------------------------
# The choice of the solver
# --------------------------------------------------------------------------

def test_the_report_of_installed_solvers_does_not_download_one(monkeypatch):
    """``cge doctor`` asks with ``install=False``; without a solver it must stop, not download."""
    from cge_core import solver

    monkeypatch.setattr(solver, "_probe", lambda name: False)
    monkeypatch.setattr(solver, "_activate_ampl_ipopt", lambda: False)

    def must_not_be_called():
        pytest.fail("A solver was downloaded although install=False.")

    monkeypatch.setattr(solver, "_install_default_solver", must_not_be_called)
    with pytest.raises(solver.SolverResolutionError, match="No installed"):
        solver.resolve_solver(install=False)
