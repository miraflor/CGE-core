"""The common workflow: benchmark, scenario, solve, compare.

Tested here on the standard model.  Every bundled model runs through the same
code, in ``cge_core/workflow.py``.
"""
import math
from types import MappingProxyType

import pytest
from pyomo.environ import ConcreteModel, Var

from cge_core import (
    ComponentError, DataValidationError, Economy, Equilibrium, IFPRICGE, Result, Scenario,
    SimpleCGE, SolveError, StandardCGE, WorkflowError,
)
from cge_core import solver as solver_module
from cge_core.workflow import _State

from ._util import SOLVER, requires_solver


@pytest.fixture(scope="module")
def benchmark():
    return StandardCGE.example().solve(solver=SOLVER)


@pytest.fixture
def scenario():
    """A scenario that has not been solved: enough to test how shocks are applied."""
    economy = StandardCGE.example()
    model = economy.build()
    economy.apply_closure(model)
    return Scenario(name="test", economy=economy, model=model)


def _state(label, variables, objective):
    return _State(
        label=label, variables=MappingProxyType(variables), parameters=MappingProxyType({}),
        objective=objective, solver=MappingProxyType({}), largest_residual=0.0)


# --------------------------------------------------------------------------
# Reading values
# --------------------------------------------------------------------------

@requires_solver
def test_value_reads_components_with_no_index_one_index_and_two_indices(benchmark):
    assert benchmark.value("epsilon") == pytest.approx(1.0, abs=1e-8)
    assert benchmark.value("Z", "BRD") == pytest.approx(73.0, abs=1e-4)
    assert benchmark.value("F", "LAB", "BRD") > 0
    assert benchmark.value("taum", "BRD") > 0


@requires_solver
def test_value_explains_a_wrong_name_or_index(benchmark):
    with pytest.raises(ComponentError, match="not present"):
        benchmark.value("does_not_exist")
    with pytest.raises(ComponentError, match="does not identify"):
        benchmark.value("Z")
    with pytest.raises(ComponentError, match="does not identify"):
        benchmark.value("Z", "NOT_A_GOOD")


@requires_solver
def test_summary_is_one_row_that_names_model_state_and_solver(benchmark):
    summary = benchmark.summary()
    assert list(summary.columns) == [
        "model", "family", "state", "solver", "status", "termination",
        "objective", "largest_residual",
    ]
    row = summary.iloc[0]
    assert (row["model"], row["family"], row["state"]) == (
        "StandardCGE", "Hosoe standard CGE", "benchmark")
    assert row["solver"] == SOLVER
    assert row["largest_residual"] < 1e-6


@requires_solver
def test_closure_is_described_in_a_sentence(benchmark):
    assert "numeraire" in benchmark.closure
    assert "LAB" in benchmark.closure


@requires_solver
def test_solving_prints_nothing(capsys):
    StandardCGE.example().solve(solver=SOLVER).scenario("quiet").solve(solver=SOLVER)
    assert capsys.readouterr().out == ""


# --------------------------------------------------------------------------
# Benchmarks and scenarios are independent of each other
# --------------------------------------------------------------------------

@requires_solver
def test_solving_an_economy_twice_gives_two_independent_benchmarks():
    economy = StandardCGE.example()
    first = economy.solve(solver=SOLVER)
    second = economy.solve(solver=SOLVER)

    assert first is not second
    assert first.raw is not second.raw
    assert second.value("Z", "BRD") == pytest.approx(first.value("Z", "BRD"), abs=1e-9)


@requires_solver
def test_benchmarks_with_different_numeraires_coexist():
    labour = StandardCGE.example().solve(solver=SOLVER)
    capital = StandardCGE(StandardCGE.example().sam, numeraire="CAP").solve(solver=SOLVER)

    assert labour.raw.pf["LAB"].fixed and not labour.raw.pf["CAP"].fixed
    assert capital.raw.pf["CAP"].fixed and not capital.raw.pf["LAB"].fixed
    assert labour.value("pf", "LAB") == pytest.approx(1.0, abs=1e-9)
    assert capital.value("pf", "CAP") == pytest.approx(1.0, abs=1e-9)
    # The numeraire fixes the price level only: quantities are the same.
    assert capital.value("Z", "BRD") == pytest.approx(labour.value("Z", "BRD"), abs=1e-6)


def test_numeraire_must_be_a_factor():
    with pytest.raises(ComponentError, match="BRD"):
        StandardCGE(StandardCGE.example().sam, numeraire="BRD").solve(solver=SOLVER)


@requires_solver
def test_scenarios_are_independent_and_leave_the_benchmark_unchanged(benchmark):
    original = benchmark.value("taum", "BRD")
    targets = (0.0, original * 0.5, original)
    scenarios = [benchmark.scenario(name) for name in ("A", "B", "C")]

    results = []
    for scenario, target in zip(scenarios, targets):
        scenario.set("taum", "BRD", target)
        results.append(scenario.solve(solver=SOLVER))

    assert [result.value("taum", "BRD") for result in results] == pytest.approx(targets)
    assert benchmark.value("taum", "BRD") == original
    assert benchmark.raw.taum["BRD"].value == original
    assert results[0].value("Z", "BRD") != pytest.approx(results[1].value("Z", "BRD"), abs=1e-10)
    assert results[2].value("Z", "BRD") == pytest.approx(benchmark.value("Z", "BRD"), abs=1e-7)


@requires_solver
def test_a_scenario_can_be_solved_again_and_earlier_results_do_not_change(benchmark):
    scenario = benchmark.scenario("tariff sweep")

    scenario.set("taum", "BRD", 0.10)
    first = scenario.solve(solver=SOLVER)
    first_output = first.value("Z", "BRD")

    scenario.set("taum", "BRD", 0.00)
    second = scenario.solve(solver=SOLVER)

    assert first.value("taum", "BRD") == 0.10
    assert first.value("Z", "BRD") == first_output
    assert second.value("taum", "BRD") == 0.0
    assert second.value("Z", "BRD") != pytest.approx(first_output, abs=1e-10)
    assert first.name == second.name == "tariff sweep"


@requires_solver
def test_solving_keeps_the_model_of_the_scenario_and_gives_the_result_a_copy(benchmark):
    scenario = benchmark.scenario("tariff sweep")
    held = scenario.raw                       # a reference taken before the solve
    scenario.set("taum", "BRD", 0.10)
    first = scenario.solve(solver=SOLVER)

    assert scenario.raw is held               # the reference now shows the solution
    assert held.Z["BRD"].value == first.value("Z", "BRD")
    assert first.raw is not held              # the result has a model of its own

    scenario.set("taum", "BRD", 0.00)
    scenario.solve(solver=SOLVER)
    assert first.raw.taum["BRD"].value == 0.10
    assert first.raw.Z["BRD"].value == first.value("Z", "BRD")


def test_a_failed_solve_returns_every_variable_to_its_value(monkeypatch):
    economy = StandardCGE.example()
    model = economy.build()
    economy.apply_closure(model)
    scenario = Scenario(name="test", economy=economy, model=model)
    before = {item.name: (item.value, item.stale) for item in model.component_data_objects(Var)}

    def moves_everything_then_fails(candidate, *args):
        for item in candidate.component_data_objects(Var):
            if not item.fixed:
                item.set_value(item.value * 3.0)
        raise SolveError("synthetic failure")

    monkeypatch.setattr("cge_core.workflow.solve_model", moves_everything_then_fails)
    with pytest.raises(SolveError, match="synthetic failure"):
        scenario.solve()
    assert {item.name: (item.value, item.stale)
            for item in model.component_data_objects(Var)} == before


def test_a_scenario_needs_a_name():
    economy = StandardCGE.example()
    model = economy.build()
    economy.apply_closure(model)
    equilibrium = Equilibrium(economy=economy, model=model, state=_state("benchmark", {}, None))
    for bad in ("", "   ", None, 3):
        with pytest.raises(ValueError, match="non-empty"):
            equilibrium.scenario(bad)
    assert equilibrium.scenario("  reform  ").name == "reform"


# --------------------------------------------------------------------------
# Changing a scenario
# --------------------------------------------------------------------------

def test_set_changes_a_parameter_and_undo_restores_the_first_value(scenario):
    original = scenario.model.taum["BRD"].value
    scenario.set("taum", "BRD", 0.1).set("taum", "BRD", 0.2)
    assert scenario.model.taum["BRD"].value == 0.2
    scenario.undo("taum", "BRD")
    assert scenario.model.taum["BRD"].value == original
    with pytest.raises(ComponentError, match="No stored original"):
        scenario.undo("taum", "BRD")


def test_set_fixes_a_variable_and_undo_frees_it_again(scenario):
    price = scenario.model.pz["BRD"]
    original = price.value
    assert not price.fixed

    scenario.set("pz", "BRD", original * 1.1)
    assert price.fixed and price.value == pytest.approx(original * 1.1)

    scenario.undo("pz", "BRD")
    assert not price.fixed and price.value == original


def test_set_explains_an_unknown_component_or_index(scenario):
    with pytest.raises(ComponentError, match="does not exist"):
        scenario.set("not_a_parameter", "BRD", 0)
    with pytest.raises(ComponentError, match="not an index"):
        scenario.set("taum", "NOT_A_GOOD", 0)
    with pytest.raises(ComponentError, match="not a variable or parameter"):
        scenario.set("eqpf", "CAP", 0)


def test_set_rejects_a_value_outside_the_bounds_of_a_variable(scenario):
    original = scenario.model.pz["BRD"].value
    with pytest.raises(ValueError, match="lower bound"):
        scenario.set("pz", "BRD", -1.0)
    assert scenario.model.pz["BRD"].value == original
    assert not scenario.model.pz["BRD"].fixed
    # The refused change left nothing to undo.
    with pytest.raises(ComponentError, match="No stored original"):
        scenario.undo("pz", "BRD")


@pytest.mark.parametrize("bad", ["not-a-number", float("nan"), float("inf"), float("-inf")])
def test_set_rejects_a_value_that_is_not_a_finite_number(scenario, bad):
    original = scenario.model.taum["BRD"].value
    with pytest.raises(ValueError, match="finite numeric"):
        scenario.set("taum", "BRD", bad)
    assert scenario.model.taum["BRD"].value == original


def test_base_year_data_cannot_be_changed_but_endowments_can(scenario):
    for name, index in (("Z0", "BRD"), ("F0", ("CAP", "BRD")), ("sam", ("BRD", "HOH")),
                        ("alpha", "BRD")):
        with pytest.raises(ComponentError, match="immutable"):
            scenario.set(name, index, 1.0)

    original = scenario.model.FF["CAP"].value
    scenario.set("FF", "CAP", original * 1.05)
    assert scenario.model.FF["CAP"].value == pytest.approx(original * 1.05)


def test_named_shocks_take_a_level_or_a_proportional_change(scenario):
    tariff = scenario.model.taum["BRD"].value
    scenario.tariff("BRD", change=-0.5)
    assert scenario.model.taum["BRD"].value == pytest.approx(tariff * 0.5)
    scenario.tariff("BRD", 0)
    assert scenario.model.taum["BRD"].value == 0.0

    scenario.production_tax("MLK", 0.05)
    assert scenario.model.tauz["MLK"].value == 0.05
    capital = scenario.model.FF["CAP"].value
    scenario.endowment("CAP", change=0.10)
    assert scenario.model.FF["CAP"].value == pytest.approx(capital * 1.10)

    with pytest.raises(ValueError, match="not both"):
        scenario.tariff("BRD", 0.1, change=0.1)
    with pytest.raises(ValueError, match="required"):
        scenario.tariff("BRD")


def test_a_model_without_tariffs_has_no_tariff_shock():
    economy = SimpleCGE.example()
    model = economy.build()
    economy.apply_closure(model)
    with pytest.raises(ComponentError, match="does not declare"):
        Scenario(name="test", economy=economy, model=model).tariff("BRD", 0)


@requires_solver
def test_unfix_releases_only_what_this_scenario_fixed(benchmark):
    scenario = benchmark.scenario("release test")

    with pytest.raises(ComponentError, match="exogenous as a parameter"):
        scenario.unfix("Sf")
    with pytest.raises(ComponentError, match="was not fixed by set"):
        scenario.unfix("epsilon")
    # The numeraire is fixed by the closure of the model, not by this scenario.
    with pytest.raises(ComponentError, match="was not fixed by set"):
        scenario.unfix("pf", "LAB")

    scenario.set("epsilon", None, 1.0)
    scenario.unfix("epsilon")
    result = scenario.solve(solver=SOLVER)
    assert result.value("epsilon") == pytest.approx(1.0, abs=1e-6)


def test_a_closure_that_is_not_square_is_reported_before_the_solver_runs(scenario, monkeypatch):
    def solver_must_not_run(*arguments, **keywords):
        raise AssertionError("the solver was called")

    monkeypatch.setattr("cge_core.workflow.solve_model", solver_must_not_run)
    scenario.set("epsilon", None, 1.0)      # one unknown fewer, the same equations
    with pytest.raises(WorkflowError, match="degrees of freedom = -1"):
        scenario.solve()


# --------------------------------------------------------------------------
# Comparing results
# --------------------------------------------------------------------------

@pytest.fixture(scope="module")
def no_tariffs(benchmark):
    scenario = benchmark.scenario("tariff abolition")
    scenario.tariff("BRD", 0).tariff("MLK", 0)
    return scenario.solve(solver=SOLVER)


@requires_solver
def test_compare_reports_this_result_minus_the_reference(benchmark, no_tariffs):
    table = no_tariffs.compare(benchmark)
    bread = table[(table.component == "Z") & (table.index_1 == "BRD")].iloc[0]
    difference = no_tariffs.value("Z", "BRD") - benchmark.value("Z", "BRD")

    assert bread["reference_value"] == benchmark.value("Z", "BRD")
    assert bread["value"] == no_tariffs.value("Z", "BRD")
    assert bread["difference"] == pytest.approx(difference)
    assert bread["pct_change"] == pytest.approx(difference / benchmark.value("Z", "BRD") * 100)

    # Abolishing tariffs raises welfare, so the objective difference is positive.
    objective = table.attrs["objective"]
    assert objective["difference"] == pytest.approx(no_tariffs.objective - benchmark.objective)
    assert objective["difference"] > 0
    assert objective["reference_value"] == benchmark.objective
    assert objective["reference"] == benchmark.objective      # the older name of the same number
    assert objective["value"] == no_tariffs.objective
    assert objective["value"] == no_tariffs.objective


@requires_solver
def test_compare_has_one_row_for_every_variable_element(benchmark, no_tariffs):
    table = no_tariffs.compare(benchmark)
    assert list(table.columns) == [
        "component", "index_1", "index_2", "reference_value", "value",
        "difference", "pct_change",
    ]
    assert len(table) == 48
    assert not table.duplicated(["component", "index_1", "index_2"]).any()
    # A percentage change, not a ratio: most variables move by a few per cent.
    assert table["pct_change"].abs().median() < 50


@requires_solver
def test_compare_accepts_another_result_as_reference(benchmark, no_tariffs):
    half = benchmark.scenario("half tariffs")
    half.tariff("BRD", change=-0.5).tariff("MLK", change=-0.5)
    table = no_tariffs.compare(half.solve(solver=SOLVER))
    assert table.attrs["objective"]["difference"] > 0


@requires_solver
def test_compare_refuses_results_of_a_different_model(benchmark, no_tariffs):
    simple = SimpleCGE.example().solve(solver=SOLVER)
    with pytest.raises(WorkflowError, match="different models"):
        no_tariffs.compare(simple)
    with pytest.raises(TypeError, match="Equilibrium or Result"):
        no_tariffs.compare(benchmark.raw)


@requires_solver
def test_results_of_two_economies_of_the_same_model_can_be_compared(no_tariffs):
    """A sensitivity analysis compares one model calibrated twice."""
    calibrated_again = StandardCGE.example().solve(solver=SOLVER)
    table = no_tariffs.compare(calibrated_again)
    assert table.attrs["objective"]["difference"] > 0


def test_compare_refuses_results_measured_in_different_units():
    in_labour = StandardCGE(StandardCGE.example().sam, numeraire="LAB")
    in_capital = StandardCGE(StandardCGE.example().sam, numeraire="CAP")
    reference = Result(economy=in_labour, model=None, state=_state("a", {("x", ()): 1.0}, 1.0))
    current = Result(economy=in_capital, model=None, state=_state("b", {("x", ()): 1.0}, 1.0))
    with pytest.raises(WorkflowError, match="different units.*CAP.*LAB"):
        current.compare(reference)


def test_percentage_change_from_zero_is_nan():
    economy = StandardCGE.example()
    reference = Result(economy=economy, model=None, state=_state(
        "benchmark", {("x", ()): 0.0, ("y", ()): 1e-17, ("z", ("A",)): 2.0}, 1.0))
    current = Result(economy=economy, model=None, state=_state(
        "scenario", {("x", ()): 1.0, ("y", ()): 1.0, ("z", ("A",)): 3.0}, 2.0))

    table = current.compare(reference).set_index("component")
    assert math.isnan(table.loc["x", "pct_change"])
    assert math.isnan(table.loc["y", "pct_change"])     # 1e-17 is the solver's zero
    assert table.loc["z", "pct_change"] == pytest.approx(50.0)
    assert table.loc["z", "index_1"] == "A" and table.loc["x", "index_1"] == ""
    assert table.attrs["objective"]["pct_change"] == pytest.approx(100.0)


def test_compare_refuses_results_with_different_variables():
    economy = StandardCGE.example()
    reference = Result(economy=economy, model=None, state=_state("a", {("x", ()): 1.0}, 1.0))
    current = Result(economy=economy, model=None, state=_state("b", {("y", ()): 1.0}, 1.0))
    with pytest.raises(WorkflowError, match="do not have the same variables"):
        current.compare(reference)


# --------------------------------------------------------------------------
# Recorded experiments
# --------------------------------------------------------------------------

@pytest.fixture
def ifpri_equilibrium():
    """An IFPRI benchmark that has not been solved: enough to test how scenarios are created."""
    economy = IFPRICGE.synthetic()
    model = economy.build()
    economy.apply_closure(model)
    return Equilibrium(economy=economy, model=model, state=_state("benchmark", {}, None))


def test_a_misspelt_experiment_name_is_refused(ifpri_equilibrium):
    assert ifpri_equilibrium.experiment("tarcut1").model.scenario.value == "TARCUT1"
    with pytest.raises(WorkflowError, match="This model records: TARCUT1, TARCUT2"):
        ifpri_equilibrium.experiment("TARCUT")


def test_a_scenario_label_never_changes_the_model(ifpri_equilibrium):
    assert not hasattr(ifpri_equilibrium.scenario("my own reform").model, "scenario")
    # A label close to the name of a recorded experiment is still only a label.
    assert not hasattr(ifpri_equilibrium.scenario("TARCUT").model, "scenario")


@pytest.mark.parametrize("name", ["TARCUT1", "tarcut1", " DEVAL "])
def test_the_name_of_a_recorded_experiment_is_refused_as_a_scenario_label(ifpri_equilibrium, name):
    """In v0.8.0 this call ran the experiment; it must not return the benchmark unnoticed."""
    with pytest.raises(WorkflowError, match=r"base\.experiment\('" + name.strip() + r"'\)"):
        ifpri_equilibrium.scenario(name)


def test_a_model_without_recorded_experiments_says_so():
    economy = StandardCGE.example()
    model = economy.build()
    economy.apply_closure(model)
    equilibrium = Equilibrium(economy=economy, model=model, state=_state("benchmark", {}, None))
    with pytest.raises(WorkflowError, match="This model records: none"):
        equilibrium.experiment("TARCUT1")


# --------------------------------------------------------------------------
# When something goes wrong
# --------------------------------------------------------------------------

def test_a_solver_that_fails_to_run_is_reported_as_a_solve_error(monkeypatch):
    class BrokenSolver:
        options = {}

        def available(self, exception_flag=False):
            return True

        def solve(self, model, **keywords):
            raise RuntimeError("synthetic solver crash")

    monkeypatch.setattr(solver_module, "_probe", lambda name: name == "broken")
    monkeypatch.setattr(solver_module, "SolverFactory", lambda name: BrokenSolver())
    with pytest.raises(SolveError, match="Solver execution failed"):
        StandardCGE.example().solve(solver="broken")


def test_an_unusable_solver_is_reported_as_a_solve_error(monkeypatch):
    monkeypatch.setattr(solver_module, "_probe", lambda name: False)
    with pytest.raises(SolveError, match="not usable"):
        StandardCGE.example().solve(solver="no_such_solver")


def test_division_by_zero_in_a_model_definition_is_reported_as_a_data_error():
    """The bundled models check their data first; this is the net under a model of your own."""
    class DividesByZero(Economy):
        def build(self):
            return 1 / 0

    with pytest.raises(DataValidationError, match="benchmark flow"):
        DividesByZero().solve(solver=SOLVER)


def test_equal_bounds_on_a_custom_variable_do_not_imply_an_absent_flow():
    """A custom model may use equal bounds for a reason unrelated to its input data."""
    model = ConcreteModel()
    model.x = Var(initialize=2, bounds=(2, 2))
    model.x.fix()
    scenario = Scenario(name="custom", economy=Economy(), model=model)
    with pytest.raises(ComponentError, match="x is fixed at 2 by equal lower and upper bounds"):
        scenario.set("x", None, 3)
    assert model.x.value == 2 and not scenario._before
    scenario.set("x", None, 2).undo("x")
    assert model.x.fixed and model.x.value == 2


@pytest.mark.parametrize("amount, direction", [(-1, "below lower"), (11, "above upper")])
def test_bound_errors_name_the_variable_and_index(amount, direction):
    """The error identifies which entry of an indexed variable is outside its bounds."""
    model = ConcreteModel()
    model.x = Var(["A"], initialize=5, bounds=(0, 10))
    scenario = Scenario(name="custom", economy=Economy(), model=model)
    with pytest.raises(ValueError, match=rf"x\[A\]:.*{direction} bound"):
        scenario.set("x", "A", amount)
    assert model.x["A"].value == 5 and not model.x["A"].fixed
    assert not scenario._before
