"""The IFPRI model on the invented example economy that is part of CGE-Core.

These tests need no data from outside the repository.  The economy has one
activity, a commodity that is only imported, a commodity that is only
exported, one household, a tariff, and foreign saving.
"""
import math

import pytest
from pyomo.environ import Constraint, Objective, Param, Var, value

from cge_core import ComponentError, IFPRICGE
from cge_core.models.ifpri import (
    IFPRI_POLICY_SCENARIOS,
    IFPRI_SCENARIO_DESCRIPTIONS,
    IfpriDataError,
    IfpriScenario,
    apply_ifpri_base_closure,
    apply_ifpri_scenario,
    build_ifpri_base_solve_model,
    build_ifpri_benchmark_model,
    build_ifpri_scenario_model,
    build_synthetic_ifpri_dataset,
    calibrate_ifpri_benchmark,
    ifpri_benchmark_residuals,
    ifpri_degrees_of_freedom,
    normalize_ifpri_scenario,
    perturb_ifpri_start,
    solve_ifpri_base,
    solve_ifpri_scenario,
    validate_dataset,
    validate_ifpri_benchmark_model,
    validate_ifpri_calibration,
)
from cge_core.models.ifpri.equations import EQUATION_GROUPS

from .._util import SOLVER, requires_solver

pytestmark = pytest.mark.public_ifpri


@pytest.fixture(scope="module")
def dataset():
    return build_synthetic_ifpri_dataset()


@pytest.fixture(scope="module")
def benchmark():
    return IFPRICGE.synthetic().solve(solver=SOLVER)


# --------------------------------------------------------------------------
# Data and calibration
# --------------------------------------------------------------------------

def test_example_economy_is_marked_as_synthetic(dataset):
    assert dataset.sam.table_name == "SYNTHETIC_SAM"
    assert dataset.source_path.name == "synthetic.py"
    assert "ROW" in dataset.sets.accounts
    assert IFPRICGE.synthetic().source_kind == "synthetic"


def test_official_data_are_read_from_the_folder_named_or_from_the_environment(
        monkeypatch, tmp_path):
    monkeypatch.delenv("IFPRI_SOURCE_DIR", raising=False)
    with pytest.raises(IfpriDataError, match="IFPRI_SOURCE_DIR is not set"):
        IFPRICGE.from_official_source()
    monkeypatch.setenv("IFPRI_SOURCE_DIR", str(tmp_path))
    with pytest.raises(IfpriDataError, match="IFPRI data file not found"):
        IFPRICGE.from_official_source()
    with pytest.raises(IfpriDataError, match="IFPRI data file not found"):
        IFPRICGE.from_official_source(tmp_path / "another folder")


def test_example_economy_balances_and_calibrates(dataset):
    validate_dataset(dataset)
    assert dataset.sam.max_abs_imbalance() == pytest.approx(0.0)

    calibration = calibrate_ifpri_benchmark(dataset)
    validate_ifpri_calibration(dataset, calibration)
    q = calibration.quantities
    assert q.imports["C"] == pytest.approx(7.7)
    assert q.imports["CIMP"] == pytest.approx(15.0)
    assert q.domestic_sales["CIMP"] == pytest.approx(0.0)
    assert q.exports["C"] == pytest.approx(10.0)
    assert q.exports["CEXP"] == pytest.approx(10.0)
    assert q.domestic_sales["CEXP"] == pytest.approx(0.0)
    assert q.imports["CEXP"] == pytest.approx(0.0)
    assert calibration.taxes.import_["C"] == pytest.approx(0.1)
    assert calibration.system.foreign_saving == pytest.approx(2.0)
    assert calibration.institutions.government_saving == pytest.approx(0.7)


def test_calibration_refuses_data_that_contradict_the_accounting(dataset):
    from dataclasses import replace

    # A household that pays its whole income in tax and saves as well.
    income = dataset.sam.column_total("HH")
    taxes = replace(dataset.inputs.taxes, payments={("INSTAX", "HH"): income})
    impossible = replace(dataset, inputs=replace(dataset.inputs, taxes=taxes))
    with pytest.raises(IfpriDataError, match=r"Cannot calibrate MPS\[HH\]"):
        calibrate_ifpri_benchmark(impossible)


# --------------------------------------------------------------------------
# The model before and after its closure
# --------------------------------------------------------------------------

def test_every_equation_holds_at_the_base_year(dataset):
    model = build_ifpri_benchmark_model(dataset)
    report = validate_ifpri_benchmark_model(model)
    residuals = ifpri_benchmark_residuals(model)

    assert report.equation_count == len(residuals) > 40
    assert report.max_abs_residual < 1e-8
    assert set(report.group_max_abs_residual) == {
        "price", "production_trade", "institution", "system"}
    assert "cpi_definition" in residuals
    assert any(label.startswith("ces_value_added_foc[") for label in residuals)
    # The model equations are exactly the active constraints before a closure.
    active = sum(1 for _ in model.component_data_objects(Constraint, active=True))
    assert active == report.equation_count
    assert not model.walras_objective.active


def test_a_variable_moved_from_its_base_year_value_is_detected(dataset):
    model = build_ifpri_benchmark_model(dataset)
    model.QA["A"].set_value(value(model.QA["A"]) * 1.01)
    with pytest.raises(IfpriDataError, match="residual is too large"):
        validate_ifpri_benchmark_model(model)


def test_every_equation_function_is_attached_to_the_model(dataset):
    model = build_ifpri_benchmark_model(dataset)
    declared = {c.local_name for c in model.component_objects(Constraint)}
    in_blocks = {name for block in EQUATION_GROUPS.values() for name in block}
    assert len(in_blocks) == 46
    assert declared == in_blocks | {"walras_squared_definition", "adjusted_direct_tax_definition"}


def test_base_closure_leaves_one_unknown_to_the_objective(dataset):
    model = build_ifpri_base_solve_model(dataset)
    free = sum(1 for v in model.component_data_objects(Var, active=True) if not v.fixed)
    equations = sum(1 for _ in model.component_data_objects(Constraint, active=True))
    objectives = sum(1 for _ in model.component_data_objects(Objective, active=True))

    assert (free - equations, objectives) == (1, 1)
    assert ifpri_degrees_of_freedom(model) == 0
    assert model.CPI.fixed and model.FSAV.fixed and model.IADJ.fixed and model.GADJ.fixed
    assert model.DTINS.fixed and value(model.DTINS) == 0
    assert not model.WALRAS.fixed and not model.WALRASSQR.fixed
    assert model.walras_squared_definition.active and model.walras_objective.active
    assert model.QFS["LAB"].fixed and model.WF["CAP"].fixed
    assert not model.EXR.fixed and not model.DMPS.fixed


def test_entries_without_meaning_are_fixed(dataset):
    model = build_ifpri_base_solve_model(dataset)
    # CIMP is only imported: no domestic sales.  CEXP is only exported: no imports.
    assert model.QD["CIMP"].fixed and value(model.QD["CIMP"]) == 0
    assert model.QM["CEXP"].fixed and value(model.QM["CEXP"]) == 0
    assert model.PM["CEXP"].fixed and value(model.PM["CEXP"]) == 1
    assert not model.QM["CIMP"].fixed


def test_applying_the_base_closure_twice_changes_nothing(dataset):
    model = build_ifpri_base_solve_model(dataset)
    fixed = {id(v) for v in model.component_data_objects(Var) if v.fixed}
    apply_ifpri_base_closure(model)
    assert {id(v) for v in model.component_data_objects(Var) if v.fixed} == fixed
    assert ifpri_degrees_of_freedom(model) == 0


def test_only_world_prices_and_tax_rates_can_be_changed(dataset):
    model = build_ifpri_benchmark_model(dataset)
    changeable = {p.local_name for p in model.component_objects(Param) if p.mutable}
    assert changeable == {"pwm", "pwe", "tm", "te", "tq", "ta", "tva", "tf"}


# --------------------------------------------------------------------------
# The recorded experiments
# --------------------------------------------------------------------------

@pytest.mark.parametrize("index", [None, ""])
def test_dtins_cannot_change_when_its_equation_is_inactive(index):
    """A direct-tax adjustment has no effect under the base closure."""
    from cge_core import Scenario

    economy = IFPRICGE.synthetic()
    model = economy.build()
    economy.apply_closure(model)
    scenario = Scenario(name="TARCUT2", economy=economy, model=model)
    with pytest.raises(ComponentError, match="DTINS.*current closure.*inactive"):
        scenario.set("DTINS", index, 0.5)
    assert model.DTINS.fixed and value(model.DTINS) == 0
    assert not scenario._before
    scenario.set("DTINS", index, 0).undo("DTINS", index)
    assert model.DTINS.fixed and value(model.DTINS) == 0


def test_dtins_can_change_under_a_closure_that_uses_it():
    """The active equation, not the label, decides whether DTINS can be changed."""
    from cge_core import Scenario

    economy = IFPRICGE.synthetic()
    model = economy.build()
    economy.apply_closure(model)
    apply_ifpri_scenario(model, IfpriScenario.TARCUT2)
    scenario = Scenario(name="own direct-tax reform", economy=economy, model=model)
    # Fixing DTINS requires releasing government saving to keep the model square.
    model.GSAV.unfix()
    scenario.set("DTINS", None, 0.01)
    assert model.DTINS.fixed and value(model.DTINS) == 0.01
    assert ifpri_degrees_of_freedom(model) == 0
    scenario.undo("DTINS")
    assert not model.DTINS.fixed and value(model.DTINS) == 0


@requires_solver
@pytest.mark.public_ifpri_solver
def test_a_given_dtins_reproduces_the_recorded_direct_tax_adjustment(benchmark):
    """Fix the solved adjustment and let government saving adjust instead."""
    recorded = benchmark.experiment("TARCUT2").solve(solver=SOLVER)
    own = benchmark.experiment("TARCUT2")
    own.raw.GSAV.unfix()
    own.set("DTINS", None, recorded.value("DTINS"))
    result = own.solve(solver=SOLVER)
    assert result.value("GSAV") == pytest.approx(recorded.value("GSAV"), abs=1e-7)
    assert result.value("DTINS") == pytest.approx(recorded.value("DTINS"), abs=1e-9)
    assert abs(result.value("WALRAS")) < 1e-6


def test_experiment_names_are_those_of_the_reference_results():
    assert [scenario.value for scenario in IFPRI_POLICY_SCENARIOS] == [
        "TARCUT1", "TARCUT2", "FSAVINCR", "PWMINCR", "DEVAL"]
    assert set(IFPRI_SCENARIO_DESCRIPTIONS) == set(IFPRI_POLICY_SCENARIOS)
    assert list(IFPRICGE.experiments) == [s.value for s in IFPRI_POLICY_SCENARIOS]
    assert normalize_ifpri_scenario(" tarcut1 ") is IfpriScenario.TARCUT1
    with pytest.raises(IfpriDataError, match="Unknown IFPRI scenario"):
        normalize_ifpri_scenario("TARCUT9")


@pytest.mark.parametrize("scenario", IFPRI_POLICY_SCENARIOS)
def test_every_experiment_keeps_the_model_square(dataset, scenario):
    model = build_ifpri_scenario_model(dataset, scenario)
    assert ifpri_degrees_of_freedom(model) == 0
    assert model.scenario is scenario
    assert model._ifpri_base_calibration is model.calibration


def test_each_experiment_changes_what_its_description_says(dataset):
    base = calibrate_ifpri_benchmark(dataset)

    tariff = build_ifpri_scenario_model(dataset, IfpriScenario.TARCUT1)
    assert value(tariff.tm["C"]) == pytest.approx(0.05)
    assert not tariff.GSAV.fixed and tariff.direct_tax_definition.active

    taxes = build_ifpri_scenario_model(dataset, IfpriScenario.TARCUT2)
    assert value(taxes.tm["C"]) == pytest.approx(0.05)
    assert taxes.GSAV.fixed and value(taxes.GSAV) == pytest.approx(0.7)
    assert not taxes.DTINS.fixed
    assert not taxes.direct_tax_definition.active
    assert taxes.adjusted_direct_tax_definition.active

    saving = build_ifpri_scenario_model(dataset, IfpriScenario.FSAVINCR)
    assert saving.FSAV.fixed and value(saving.FSAV) == pytest.approx(2.2)
    assert saving.CPI.fixed and not saving.EXR.fixed

    world_price = build_ifpri_scenario_model(dataset, IfpriScenario.PWMINCR)
    for commodity in world_price.C:
        assert value(world_price.pwm[commodity]) == pytest.approx(
            1.1 * base.prices.world_import[commodity])

    devaluation = build_ifpri_scenario_model(dataset, IfpriScenario.DEVAL)
    assert devaluation.EXR.fixed and value(devaluation.EXR) == pytest.approx(1.1)
    assert devaluation.DPI.fixed and not devaluation.CPI.fixed and not devaluation.FSAV.fixed


def test_an_experiment_is_relative_to_the_base_year_however_often_it_is_applied(dataset):
    model = build_ifpri_scenario_model(dataset, IfpriScenario.TARCUT1)
    apply_ifpri_scenario(model, IfpriScenario.TARCUT1)
    assert value(model.tm["C"]) == pytest.approx(0.05)


# --------------------------------------------------------------------------
# Solving, step by step
# --------------------------------------------------------------------------

def test_perturbation_moves_free_variables_only(dataset):
    model = build_ifpri_base_solve_model(dataset)
    exchange_rate, price_index = value(model.EXR), value(model.CPI)
    perturb_ifpri_start(model, 1.01)
    assert value(model.EXR) == pytest.approx(exchange_rate * 1.01)
    assert value(model.CPI) == price_index
    with pytest.raises(ValueError, match="different from 1"):
        perturb_ifpri_start(model, 1.0)


def test_a_model_without_closure_is_not_solved(dataset):
    with pytest.raises(IfpriDataError, match="zero degrees of freedom"):
        solve_ifpri_base(build_ifpri_benchmark_model(dataset), SOLVER)


@requires_solver
@pytest.mark.public_ifpri_solver
def test_base_case_solves_from_a_start_moved_away_from_the_answer(dataset):
    model = build_ifpri_base_solve_model(dataset)
    perturb_ifpri_start(model, 1.02)
    report = solve_ifpri_base(model, SOLVER)

    assert report.solver == SOLVER
    assert report.degrees_of_freedom == 0
    assert report.termination_condition in {"optimal", "locallyOptimal"}
    assert report.max_abs_equation_residual < 1e-7
    assert abs(value(model.WALRAS)) < 1e-7
    assert value(model.EXR) == pytest.approx(1.0, abs=1e-7)
    assert value(model.QA["A"]) == pytest.approx(100.0, abs=1e-5)


@requires_solver
@pytest.mark.public_ifpri_solver
def test_tariff_cut_solves_step_by_step(dataset):
    model = build_ifpri_scenario_model(dataset, IfpriScenario.TARCUT1)
    report = solve_ifpri_scenario(model, SOLVER)
    assert report.degrees_of_freedom == 0
    assert report.max_abs_equation_residual < 1e-6
    assert abs(value(model.WALRAS)) < 1e-6


# --------------------------------------------------------------------------
# The common workflow
# --------------------------------------------------------------------------

@requires_solver
@pytest.mark.public_ifpri_solver
def test_benchmark_through_the_common_workflow(benchmark):
    summary = benchmark.summary().iloc[0]
    assert (summary["model"], summary["family"], summary["state"]) == (
        "IFPRICGE", "IFPRI Standard CGE", "benchmark")
    assert summary["largest_residual"] < 1e-7
    assert abs(benchmark.value("WALRAS")) < 1e-7
    assert benchmark.value("EXR") == pytest.approx(1.0, abs=1e-7)
    assert "numeraire" in benchmark.closure
    with pytest.raises(ComponentError, match="not present"):
        benchmark.value("NOT_A_VARIABLE")


@requires_solver
@pytest.mark.public_ifpri_solver
@pytest.mark.parametrize("scenario", IFPRI_POLICY_SCENARIOS)
def test_workflow_and_step_by_step_solutions_agree(dataset, benchmark, scenario):
    result = benchmark.experiment(scenario.value).solve(solver=SOLVER)
    model = build_ifpri_scenario_model(dataset, scenario)
    solve_ifpri_scenario(model, SOLVER)

    assert result.name == scenario.value
    assert result.summary().iloc[0]["largest_residual"] < 1e-6
    for variable in model.component_objects(Var):
        for index, element in variable.items() if variable.is_indexed() else [(None, variable)]:
            key = () if index is None else index if isinstance(index, tuple) else (index,)
            assert result.value(variable.local_name, *key) == pytest.approx(
                value(element), rel=1e-7, abs=1e-7)


@requires_solver
@pytest.mark.public_ifpri_solver
def test_devaluation_compared_with_the_benchmark(benchmark):
    result = benchmark.experiment("DEVAL").solve(solver=SOLVER)
    table = result.compare(benchmark)

    exchange_rate = table[table.component == "EXR"].iloc[0]
    assert exchange_rate["reference_value"] == pytest.approx(1.0)
    assert exchange_rate["value"] == pytest.approx(1.1)
    assert exchange_rate["difference"] == pytest.approx(0.1)
    assert exchange_rate["pct_change"] == pytest.approx(10.0)
    # WALRAS is zero in the benchmark, so it has no percentage change.
    assert math.isnan(table[table.component == "WALRAS"].iloc[0]["pct_change"])
    assert list(table.columns) == [
        "component", "index_1", "index_2", "index_3",
        "reference_value", "value", "difference", "pct_change"]
    # The benchmark is not changed by the experiment.
    assert benchmark.value("EXR") == pytest.approx(1.0, abs=1e-7)
    assert not benchmark.raw.EXR.fixed


@requires_solver
@pytest.mark.public_ifpri_solver
def test_a_tariff_shock_of_your_own_equals_the_recorded_experiment(benchmark):
    own = benchmark.scenario("half the tariff on C")
    own.tariff("C", change=-0.5)
    recorded = benchmark.experiment("TARCUT1")

    assert own.model.tm["C"].value == pytest.approx(recorded.model.tm["C"].value)
    assert own.solve(solver=SOLVER).value("EXR") == pytest.approx(
        recorded.solve(solver=SOLVER).value("EXR"), abs=1e-8)
    with pytest.raises(ComponentError, match="immutable"):
        own.set("deltaq", "C", 0.5)


# --------------------------------------------------------------------------
# Flows that the base year does not have, and demands that are zero in it
# --------------------------------------------------------------------------

def test_every_inactive_relationship_has_its_fixed_value_protected(dataset):
    """Check every entry of the closure's map, including the import-price placeholder."""
    from cge_core.models.ifpri.closure import INDICES_WITH_MEANING

    model = build_ifpri_base_solve_model(dataset)
    for name, index_set in INDICES_WITH_MEANING.items():
        for index, entry in getattr(model, name).items():
            if index in getattr(model, index_set):
                continue
            expected = 1.0 if name == "PM" else 0.0
            assert entry.fixed and value(entry) == expected, entry.name
            if name in ("QG", "QINV") and index in model.CQ:
                assert entry.lb == 0 and entry.ub is None, entry.name
            else:
                assert entry.lb == entry.ub == expected, entry.name
    assert ifpri_degrees_of_freedom(model) == 0


@pytest.mark.parametrize("component,index", [
    ("QE", "CIMP"), ("QM", "CEXP"), ("QD", "CIMP"),
    ("QXAC", ("A", "CIMP")), ("QINT", ("CIMP", "A")),
    ("QH", ("CEXP", "HH")), ("QHA", ("A", "C", "HH")),
    ("QG", "CEXP"), ("QINV", "CEXP"),
])
def test_a_scenario_cannot_create_an_absent_relationship(component, index):
    """The scenario refuses the change at once, and the model stays as it was."""
    from cge_core import Scenario

    economy = IFPRICGE.synthetic()
    model = economy.build()
    economy.apply_closure(model)
    scenario = Scenario(name="unsupported flow", economy=economy, model=model)
    with pytest.raises(ComponentError, match="fixed at 0 by equal lower and upper bounds"):
        scenario.set(component, index, 0.5)
    assert value(getattr(model, component)[index]) == 0
    assert getattr(model, component)[index].fixed
    # Assigning the existing fixed value remains harmless and undoable.
    scenario.set(component, index, 0).undo(component, index)
    assert value(getattr(model, component)[index]) == 0
    assert ifpri_degrees_of_freedom(model) == 0


def test_the_import_price_placeholder_cannot_be_changed():
    """The import price of a commodity that is not imported stays at 1.

    The refusal names the entry and says why, as the refusal for a flow that
    is held at zero does.
    """
    from cge_core import Scenario

    economy = IFPRICGE.synthetic()
    model = economy.build()
    economy.apply_closure(model)
    scenario = Scenario(name="placeholder", economy=economy, model=model)
    for new_price in (2, 0):
        with pytest.raises(ComponentError) as refusal:
            scenario.set("PM", "CEXP", new_price)
        message = str(refusal.value)
        assert "PM[CEXP] is fixed at 1 by equal lower and upper bounds" in message
        assert "put the flow in the input data" in message
    assert value(model.PM["CEXP"]) == 1
    # The value that the entry already has is accepted, and it can be undone.
    scenario.set("PM", "CEXP", 1).undo("PM", "CEXP")
    assert value(model.PM["CEXP"]) == 1 and model.PM["CEXP"].fixed


def test_the_solution_check_rejects_a_raw_edit_to_an_absent_export(dataset):
    """A raw edit that leaves the bounds intact is caught by solution validation."""
    from cge_core import SolveError
    from cge_core.pyomo_tools import validate_solution

    model = build_ifpri_base_solve_model(dataset)
    model.QE["CIMP"].set_value(0.5, skip_validation=True)
    with pytest.raises(SolveError, match=r"QE\[CIMP\].*violates bound"):
        validate_solution(model)


@requires_solver
@pytest.mark.public_ifpri_solver
def test_new_government_demand_for_an_imported_commodity_is_a_valid_shock(benchmark):
    """Zero government consumption is not the absence of a domestic market."""
    scenario = benchmark.scenario("new government demand")
    scenario.set("QG", "CIMP", 0.5)
    result = scenario.solve(solver=SOLVER)
    assert result.value("QG", "CIMP") == pytest.approx(0.5)
    assert result.value("QM", "CIMP") > benchmark.value("QM", "CIMP")
    assert result.value("EG") > benchmark.value("EG")
    assert abs(result.value("WALRAS")) < 1e-6


@pytest.fixture
def zero_investment_dataset(dataset):
    """Shift ten units from investment to consumption while keeping the SAM balanced."""
    from dataclasses import replace

    cells = dict(dataset.sam.values)
    for row, column, change in [
        ("CIMP", "S-I", -10), ("C", "S-I", 10),
        ("CIMP", "HH", 10), ("C", "HH", -10),
    ]:
        cells[row, column] += change
    return replace(dataset, sam=replace(dataset.sam, values=cells))


def test_zero_investment_in_a_domestically_supplied_good_remains_changeable(
        zero_investment_dataset):
    """A zero investment quantity can be set and undone where a domestic market exists."""
    from cge_core import Scenario

    economy = IFPRICGE(zero_investment_dataset, source_kind="synthetic")
    model = economy.build()
    economy.apply_closure(model)
    scenario = Scenario(name="new investment demand", economy=economy, model=model)
    assert model.QINV["CIMP"].fixed and value(model.QINV["CIMP"]) == 0
    assert "CIMP" in model.CQ and "CIMP" not in model.QINV_ACTIVE
    scenario.set("QINV", "CIMP", 0.5)
    assert value(model.QINV["CIMP"]) == 0.5
    assert ifpri_degrees_of_freedom(model) == 0
    scenario.undo("QINV", "CIMP")
    assert value(model.QINV["CIMP"]) == 0


@pytest.mark.parametrize("component", ["QG", "QINV"])
def test_a_new_government_or_investment_demand_cannot_be_negative(
        zero_investment_dataset, component):
    """A demand that a scenario may give has a lower bound of zero and no upper bound."""
    from cge_core import Scenario

    economy = IFPRICGE(zero_investment_dataset, source_kind="synthetic")
    model = economy.build()
    economy.apply_closure(model)
    scenario = Scenario(name="negative demand", economy=economy, model=model)
    entry = getattr(model, component)["CIMP"]
    assert entry.fixed and value(entry) == 0
    assert entry.lb == 0 and entry.ub is None
    with pytest.raises(ValueError, match=rf"{component}\[CIMP\]:.*below lower bound"):
        scenario.set(component, "CIMP", -0.5)
    assert value(entry) == 0 and entry.fixed
    assert ifpri_degrees_of_freedom(model) == 0


@requires_solver
@pytest.mark.public_ifpri_solver
def test_new_investment_demand_for_an_imported_commodity_is_a_valid_shock(
        zero_investment_dataset):
    """The saving-investment balance still holds with the new demand."""
    base = IFPRICGE(zero_investment_dataset, source_kind="synthetic").solve(solver=SOLVER)
    scenario = base.scenario("new investment demand")
    scenario.set("QINV", "CIMP", 0.5)
    result = scenario.solve(solver=SOLVER)
    assert result.value("QINV", "CIMP") == pytest.approx(0.5)
    assert abs(result.value("WALRAS")) < 1e-6
