"""A model written as plain Python functions, run through the common workflow."""
from pathlib import Path
from types import ModuleType

import pytest
from pyomo.environ import ConcreteModel, Constraint, Param, Var

from cge_core import ComponentError, Scenario, WorkflowError
from cge_core.experimental.authoring import FunctionalEconomy, model_from_module

from ._util import SOLVER, requires_solver

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "custom_python_model" / "model.py"


def _module(*, shockable="absent", immutable=False, closed=True):
    """Return a module that defines the model x = p, where p is a parameter."""
    module = ModuleType("review_model")
    module.model_name = "ReviewModel"
    if shockable != "absent":
        module.shockable = shockable

    def build_model(_data):
        model = ConcreteModel()
        model.p = Param(initialize=1.0, mutable=not immutable)
        model.x = Var(initialize=1.0)
        model.y = Var(initialize=1.0)
        model.eq = Constraint(expr=model.x == model.p)
        return model

    def apply_default_closure(model):
        if closed:
            model.y.fix()

    module.build_model = build_model
    module.apply_default_closure = apply_default_closure
    return module


def _scenario(module):
    economy = FunctionalEconomy(module)
    model = economy.build()
    economy.apply_closure(model)
    return Scenario(name="test", economy=economy, model=model)


def test_a_module_must_define_the_two_functions():
    with pytest.raises(TypeError, match="build_model"):
        FunctionalEconomy(ModuleType("empty"))
    incomplete = ModuleType("incomplete")
    incomplete.build_model = lambda data: None
    with pytest.raises(TypeError, match="apply_default_closure"):
        FunctionalEconomy(incomplete)


def test_the_model_is_named_by_the_module():
    assert FunctionalEconomy(_module()).name == "ReviewModel"
    unnamed = _module()
    del unnamed.model_name
    assert FunctionalEconomy(unnamed).name == "review_model"


def test_without_a_shockable_list_every_changeable_component_can_be_changed():
    scenario = _scenario(_module())
    scenario.set("p", None, 2.0)
    assert scenario.model.p.value == 2.0


def test_an_empty_shockable_list_allows_no_change():
    scenario = _scenario(_module(shockable=set()))
    with pytest.raises(ComponentError, match="not declared shockable"):
        scenario.set("p", None, 2.0)


def test_a_parameter_that_pyomo_cannot_change_is_reported_as_immutable():
    scenario = _scenario(_module(shockable={"p"}, immutable=True))
    with pytest.raises(ComponentError, match="immutable"):
        scenario.set("p", None, 2.0)


def test_benchmark_only_components_cannot_be_changed():
    module = _module()
    module.benchmark_only = {"p"}
    with pytest.raises(ComponentError, match="benchmark-only"):
        _scenario(module).set("p", None, 2.0)


def test_a_closure_that_is_not_square_is_reported_before_solving():
    with pytest.raises(WorkflowError, match="degrees of freedom = 1"):
        FunctionalEconomy(_module(closed=False)).solve(solver=SOLVER)


@requires_solver
def test_the_example_module_runs_through_the_whole_workflow():
    economy = model_from_module(EXAMPLE, solver=SOLVER)
    benchmark = economy.solve()
    assert benchmark.summary().iloc[0]["model"] == "TwoGoodFunctionalExample"
    assert benchmark.value("p", "MFG") == pytest.approx(1.5)

    more_food = benchmark.scenario("more food")
    more_food.set("endowment", "FOOD", 80)
    result = more_food.solve()
    assert result.value("p", "MFG") == pytest.approx(2.0)
    assert benchmark.value("p", "MFG") == pytest.approx(1.5)

    table = result.compare(benchmark).set_index(["component", "index_1"])
    assert table.loc[("q", "FOOD"), "difference"] == pytest.approx(20.0)
    with pytest.raises(ComponentError, match="not declared shockable"):
        more_food.set("p", "FOOD", 2.0)


def test_a_module_can_be_given_by_object_path_or_import_name():
    assert model_from_module(_module()).name == "ReviewModel"
    assert model_from_module(str(EXAMPLE)).name == "TwoGoodFunctionalExample"
    with pytest.raises(TypeError, match="build_model"):
        model_from_module("json")       # an importable module that is not a model
