"""The numeraire: a scenario may change it, every solve records it, ``compare`` reports it.

A CGE model determines relative prices only.  Its closure holds one price
fixed, the numeraire, and every other price is measured against it.  If the
numeraire is doubled, every price must double and no quantity may change.
This is the homogeneity test of a model, so the workflow has to allow it.

``compare`` records the numeraire of both solutions.  It warns when the two
solutions do not measure prices in the same unit, because the changes of
prices in the table then include the change of unit.
"""
import warnings
from dataclasses import replace
from types import MappingProxyType, SimpleNamespace

import pytest

from cge_core import CamCGE, IFPRICGE, Result, Scenario, SimpleCGE, StandardCGE

from ._util import SOLVER, requires_solver

#: Quantities and prices of each model: a doubled numeraire leaves the first
#: unchanged and doubles the second.  The IFPRI prices ``WF``, ``WFDIST`` and
#: ``PM`` are not listed.  The price of a factor is ``WF`` times ``WFDIST``,
#: and the closure holds one of the two fixed for each factor.  ``PM`` has a
#: fixed entry for a commodity that is not imported.
QUANTITIES = {
    SimpleCGE: ("X", "F", "Z"),
    StandardCGE: ("Y", "F", "X", "Z", "Xp", "Xg", "Xv", "E", "M", "Q", "D"),
    IFPRICGE: ("QA", "QVA", "QINTA", "QXAC", "QHA", "QX", "QD", "QE", "QM", "QQ", "QF",
               "QFS", "QINT", "QT", "QH", "QG", "QINV"),
}
PRICES = {
    SimpleCGE: ("px", "pz", "pf"),
    StandardCGE: ("pf", "py", "pz", "pq", "pe", "pm", "pd", "epsilon"),
    IFPRICGE: ("EXR", "PA", "PXAC", "PVA", "PINTA", "PX", "PDS", "PDD", "PE", "PQ", "CPI", "DPI"),
}

DIFFERENT_UNIT = "do not measure prices in the same unit"
NOT_FIXED = "this result does not hold it fixed"


def closed_model(economy):
    """Return the model of an economy with its closure applied, not solved."""
    model = economy.build()
    economy.apply_closure(model)
    return model


def compared_without_warning(result, reference):
    """Return ``result.compare(reference)``; fail if it gives a warning."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        return result.compare(reference)


def changes(table, components):
    """Return the percentage changes of the listed components, without the flows that are zero."""
    return table[table["component"].isin(components)]["pct_change"].dropna()


def reports_success(model, *args):
    """Stand in for the solver: leave the model as it is and report an optimal solution."""
    return "fake", SimpleNamespace(
        solver=SimpleNamespace(status="ok", termination_condition="optimal"))


# --------------------------------------------------------------------------
# A scenario may change the numeraire
# --------------------------------------------------------------------------

@pytest.mark.parametrize("factory", [SimpleCGE.example, StandardCGE.example, IFPRICGE.synthetic])
def test_a_scenario_can_give_the_numeraire_another_value_and_undo_it(factory):
    economy = factory()
    model = closed_model(economy)
    scenario = Scenario(name="doubled", economy=economy, model=model)
    component, index = economy.normalization_anchor(model)
    numeraire = model.component(component)[index]
    before = numeraire.value

    scenario.set(component, index, 2 * before)
    assert numeraire.value == 2 * before and numeraire.fixed

    scenario.undo(component, index)
    assert numeraire.value == before and numeraire.fixed


@requires_solver
@pytest.mark.parametrize("factory", [SimpleCGE.example, StandardCGE.example, IFPRICGE.synthetic])
def test_doubling_the_numeraire_doubles_every_price_and_changes_no_quantity(factory):
    base = factory().solve(solver=SOLVER)
    model_class = type(base.economy)
    component, index = base.economy.normalization_anchor(base.raw)
    numeraire = base.raw.component(component)[index]
    doubled = base.scenario("numeraire doubled")
    doubled.set(component, index, 2 * numeraire.value)
    result = doubled.solve(solver=SOLVER)

    with pytest.warns(UserWarning, match=DIFFERENT_UNIT):
        table = result.compare(base)

    assert changes(table, QUANTITIES[model_class]).abs().max() < 1e-6
    assert (changes(table, PRICES[model_class]) - 100).abs().max() < 1e-6
    record = table.attrs["normalization"]
    assert record["result"]["value"] == 2 * record["reference"]["value"]
    assert DIFFERENT_UNIT in record["warning"]


# --------------------------------------------------------------------------
# What compare records, and when it warns
# --------------------------------------------------------------------------

@requires_solver
def test_compare_records_the_numeraire_of_both_solutions():
    base = StandardCGE.example().solve(solver=SOLVER)
    reform = base.scenario("no tariff on bread")
    reform.tariff("BRD", 0)

    table = compared_without_warning(reform.solve(solver=SOLVER), base)

    labour = {"component": "pf", "index": ("LAB",), "value": 1.0, "fixed": True}
    assert table.attrs["normalization"] == {"reference": labour, "result": labour, "warning": None}


@requires_solver
def test_a_model_that_names_no_numeraire_has_nothing_to_record():
    base = CamCGE.example().solve(solver=SOLVER)
    more_foreign_saving = base.scenario("more foreign saving")
    more_foreign_saving.set("fsav", None, 500)

    table = compared_without_warning(more_foreign_saving.solve(solver=SOLVER), base)

    assert table.attrs["normalization"] == {"reference": None, "result": None, "warning": None}


def test_compare_reads_the_record_of_the_solve_and_not_the_model_as_it_is_now(monkeypatch):
    monkeypatch.setattr("cge_core.workflow.solve_model", reports_success)
    economy = StandardCGE.example()
    base = economy.solve()
    scenario = base.scenario("inspection")

    # The model is changed after the solve.  The record of the solve says what was solved.
    scenario.raw.pf["LAB"].set_value(2)
    as_solved = Result(economy, scenario.raw, base.state)
    assert compared_without_warning(as_solved, base).attrs["normalization"]["warning"] is None

    # A record that says "fixed at 2" gives the warning, whatever the model holds now.
    scenario.raw.pf["LAB"].set_value(1)
    record = MappingProxyType({**base.state.normalization, "value": 2.0})
    doubled = Result(economy, scenario.raw, replace(base.state, normalization=record))
    message = r"holds pf\[LAB\] fixed at 2.0, and pf\[LAB\] is 1.0 in the reference"
    with pytest.warns(UserWarning, match=message):
        table = doubled.compare(base)
    assert table.attrs["normalization"]["result"]["value"] == 2.0


# --------------------------------------------------------------------------
# Another price as the numeraire
# --------------------------------------------------------------------------

@requires_solver
def test_the_recorded_devaluation_is_compared_with_the_benchmark_without_a_warning():
    """DEVAL fixes the producer price index, which has the same value in the benchmark."""
    base = IFPRICGE.synthetic().solve(solver=SOLVER)
    result = base.experiment("DEVAL").solve(solver=SOLVER)

    record = compared_without_warning(result, base).attrs["normalization"]

    assert record["reference"]["component"] == "CPI"
    assert record["result"]["component"] == "DPI"
    assert record["reference"]["fixed"] and record["result"]["fixed"]
    assert record["warning"] is None
    assert result.value("EXR") == pytest.approx(1.1)


@requires_solver
def test_a_devaluation_written_on_raw_is_treated_like_the_recorded_one():
    base = IFPRICGE.synthetic().solve(solver=SOLVER)
    recorded = base.experiment("DEVAL").solve(solver=SOLVER)
    own = base.scenario("my devaluation")
    own.raw.CPI.unfix()
    own.raw.DPI.fix()
    own.raw.EXR.fix(1.1 * base.value("EXR"))
    own.raw.FSAV.unfix()
    result = own.solve(solver=SOLVER)

    assert result.value("FSAV") == pytest.approx(recorded.value("FSAV"), rel=1e-8)
    against_the_benchmark = compared_without_warning(result, base).attrs["normalization"]
    assert against_the_benchmark["result"]["component"] == "DPI"
    against_the_recorded = compared_without_warning(result, recorded).attrs["normalization"]
    assert against_the_recorded["warning"] is None


@requires_solver
def test_two_experiments_with_different_numeraires_get_the_warning():
    """After a tariff cut the producer price index is not at the value where DEVAL fixes it."""
    base = IFPRICGE.synthetic().solve(solver=SOLVER)
    devaluation = base.experiment("DEVAL").solve(solver=SOLVER)
    tariff_cut = base.experiment("TARCUT1").solve(solver=SOLVER)

    with pytest.warns(UserWarning, match=DIFFERENT_UNIT):
        devaluation.compare(tariff_cut)
    with pytest.warns(UserWarning, match=DIFFERENT_UNIT):
        tariff_cut.compare(devaluation)


@requires_solver
def test_a_numeraire_released_on_raw_is_solved_and_reported():
    base = StandardCGE.example().solve(solver=SOLVER)
    in_labour = base.scenario("no tariff on bread")
    in_labour.tariff("BRD", 0)
    in_capital = base.scenario("no tariff on bread, prices in units of capital")
    in_capital.tariff("BRD", 0)
    in_capital.raw.pf["LAB"].unfix()
    in_capital.raw.pf["CAP"].fix()
    result = in_capital.solve(solver=SOLVER)

    # The numeraire sets the unit of prices only: the quantities are the same.
    output_in_labour = in_labour.solve(solver=SOLVER).value("Z", "BRD")
    assert result.value("Z", "BRD") == pytest.approx(output_in_labour, rel=1e-9)
    with pytest.warns(UserWarning, match=NOT_FIXED):
        record = result.compare(base).attrs["normalization"]
    assert record["result"]["fixed"] is False and NOT_FIXED in record["warning"]


@requires_solver
def test_the_exchange_rate_can_replace_the_price_index_as_numeraire():
    base = IFPRICGE.synthetic().solve(solver=SOLVER)
    scenario = base.experiment("TARCUT1")
    scenario.raw.CPI.unfix()
    scenario.raw.EXR.fix()
    result = scenario.solve(solver=SOLVER)

    assert result.value("EXR") == base.value("EXR")
    assert result.value("CPI") != pytest.approx(base.value("CPI"), rel=1e-6)
    with pytest.warns(UserWarning, match=NOT_FIXED):
        result.compare(base)
