"""A flow that the base year does not have is held at zero and has no equation.

Real social accounting matrices contain zeros: a sector that uses no land, a
government that buys nothing from one sector, an economy without a direct tax.
The textbook models keep every variable above a small lower bound, so such a
flow could not be zero: v0.8.0 left a residual of that size in one equation.
The models now hold the flow at exactly zero and write no equation for it.
"""
import math

import pytest

from cge_core import ComponentError, DataValidationError, Scenario, SimpleCGE, StandardCGE
from cge_core.models.standard.model import LOWER_BOUND
from cge_core.pyomo_tools import degrees_of_freedom, elements, largest_residual

from ._util import SOLVER, requires_solver


def changed(table, moves):
    """Return a copy of a SAM with ``(row, column, amount)`` added to its cells.

    Every case below chooses moves that keep each account balanced.
    """
    table = table.copy()
    for row, column, amount in moves:
        table.loc[row, column] += amount
    assert (table.sum(axis=1) - table.sum(axis=0)).abs().max() < 1e-12
    return table


def with_land(table, moves):
    """Return a SAM with a third factor account, LND, between LAB and the next account."""
    order = list(table.index)
    order.insert(order.index("LAB") + 1, "LND")
    return changed(table.reindex(index=order, columns=order, fill_value=0.0), moves)


def standard_sam():
    return StandardCGE.example().sam.astype(float)


#: name of the case: (SAM, factors, variable, index, equation,
#:                    percentage change of the output of BRD and MLK when both tariffs are removed)
#: The percentage changes are those of v0.8.0, which differ in the sixth digit
#: because v0.8.0 kept the absent flow at its lower bound of 0.00001.
STANDARD_CASES = {
    "land is used by one sector only": (
        with_land(standard_sam(), [("CAP", "BRD", -5), ("LND", "BRD", 5),
                                   ("HOH", "CAP", -5), ("HOH", "LND", 5)]),
        ("CAP", "LAB", "LND"), "F", ("LND", "MLK"), "eqF", (2.0094, -1.2809)),
    "a sector buys none of one good as an input": (
        changed(standard_sam(), [("MLK", "BRD", -17), ("BRD", "BRD", 17),
                                 ("BRD", "HOH", -17), ("MLK", "HOH", 17)]),
        ("CAP", "LAB"), "X", ("MLK", "BRD"), "eqX", (1.9856, -1.2636)),
    "the household buys none of one good": (
        changed(standard_sam(), [("BRD", "HOH", -20), ("MLK", "HOH", 20), ("BRD", "GOV", 10),
                                 ("MLK", "GOV", -10), ("BRD", "INV", 10), ("MLK", "INV", -10)]),
        ("CAP", "LAB"), "Xp", ("BRD",), "eqXp", (1.1156, -0.7099)),
    "the government buys none of one good": (
        changed(standard_sam(), [("MLK", "GOV", -14), ("BRD", "GOV", 14),
                                 ("BRD", "HOH", -14), ("MLK", "HOH", 14)]),
        ("CAP", "LAB"), "Xg", ("MLK",), "eqXg", (0.2816, -0.1792)),
    "one good has no investment demand": (
        changed(standard_sam(), [("MLK", "INV", -15), ("BRD", "INV", 15),
                                 ("BRD", "HOH", -15), ("MLK", "HOH", 15)]),
        ("CAP", "LAB"), "Xv", ("MLK",), "eqXv", (2.5956, -1.6518)),
    "there is no direct tax": (
        changed(standard_sam(), [("GOV", "HOH", -23), ("INV", "HOH", 23), ("BRD", "GOV", -12),
                                 ("MLK", "GOV", -11), ("BRD", "INV", 12), ("MLK", "INV", 11)]),
        ("CAP", "LAB"), "Td", (), "eqTd", (1.7173, -1.0928)),
    "the household does not save": (
        changed(standard_sam(), [("INV", "HOH", -17), ("BRD", "HOH", 9), ("MLK", "HOH", 8),
                                 ("BRD", "INV", -9), ("MLK", "INV", -8)]),
        ("CAP", "LAB"), "Sp", (), "eqSp", (2.1547, -1.3712)),
    "the government does not save": (
        changed(standard_sam(), [("INV", "GOV", -2), ("BRD", "GOV", 2), ("BRD", "INV", -2)]),
        ("CAP", "LAB"), "Sg", (), "eqSg", (2.0019, -1.2739)),
}


def element(component, index):
    return component[index] if index else component


@pytest.mark.parametrize("case", STANDARD_CASES)
def test_an_absent_flow_is_held_at_zero_and_has_no_equation(case):
    table, factors, variable, index, equation, _ = STANDARD_CASES[case]
    economy = StandardCGE(table, factors=factors)
    model = economy.build()
    economy.apply_closure(model)

    absent = element(getattr(model, variable), index)
    assert absent.fixed and absent.value == 0
    assert absent.lb == absent.ub == 0
    scenario = Scenario(name="zero flow", economy=economy, model=model)
    shock_index = index or None
    # A scenario cannot give the flow a value, and the message says why.
    with pytest.raises(ComponentError, match="fixed at 0 by equal lower and upper bounds"):
        scenario.set(variable, shock_index, 1)
    assert absent.fixed and absent.value == 0 and not scenario._before
    scenario.set(variable, shock_index, 0)
    scenario.undo(variable, shock_index)
    assert absent.fixed and absent.value == 0 and not scenario._before
    equations = getattr(model, equation)
    if index:
        assert (index[0] if len(index) == 1 else index) not in equations
    else:
        assert len(equations) == 0
    assert degrees_of_freedom(model) == 0          # one unknown and one equation left together
    assert largest_residual(model) < 1e-9          # the base year still solves the model

    # Every flow that the base year does have keeps the lower bound of the textbook.
    present = [item for _, item in elements(getattr(model, variable)) if not item.fixed]
    assert all(item.lb == LOWER_BOUND for item in present)


@requires_solver
@pytest.mark.parametrize("case", STANDARD_CASES)
def test_a_sam_with_an_absent_flow_is_solved_exactly(case):
    table, factors, variable, index, _, output_changes = STANDARD_CASES[case]
    base = StandardCGE(table, factors=factors).solve(solver=SOLVER)
    reform = base.scenario("no tariffs")
    reform.tariff("BRD", 0).tariff("MLK", 0)
    result = reform.solve(solver=SOLVER)

    assert result.value(variable, *index) == 0.0
    assert result.summary().loc[0, "largest_residual"] < 1e-8
    assert abs(next(iter(result.accounting_residuals.values()))) < 1e-7

    comparison = result.compare(base)
    output = comparison[comparison["component"] == "Z"].set_index("index_1")["pct_change"]
    assert output["BRD"] == pytest.approx(output_changes[0], abs=5e-4)
    assert output["MLK"] == pytest.approx(output_changes[1], abs=5e-4)
    absent = comparison[comparison["component"] == variable]
    for position, label in enumerate(index, start=1):
        absent = absent[absent[f"index_{position}"] == label]
    assert math.isnan(absent["pct_change"].iloc[0])  # a change from zero has no percentage


@requires_solver
def test_the_simple_model_accepts_a_factor_that_one_sector_does_not_use():
    """With Cobb-Douglas functions throughout, output rises by 1.1 to the power of the capital
    share."""
    table = with_land(
        SimpleCGE.example().sam.astype(float),
        [("CAP", "MLK", -4), ("LND", "MLK", 4), ("HOH", "CAP", -4), ("HOH", "LND", 4)])
    base = SimpleCGE(table, factors=("CAP", "LAB", "LND")).solve(solver=SOLVER)
    assert base.raw.F["LND", "BRD"].fixed and ("LND", "BRD") not in base.raw.eqF

    more_capital = base.scenario("10% more capital")
    more_capital.endowment("CAP", change=0.10)
    result = more_capital.solve(solver=SOLVER)

    assert result.value("F", "LND", "BRD") == 0.0
    for good in ("BRD", "MLK"):
        capital_share = table.loc["CAP", good] / table.loc[["CAP", "LAB", "LND"], good].sum()
        assert result.value("Z", good) / base.value("Z", good) == pytest.approx(
            1.10 ** capital_share, rel=1e-8)


def test_a_sector_that_uses_no_factor_at_all_is_refused():
    table = changed(standard_sam(), [
        ("CAP", "BRD", -20), ("CAP", "MLK", 20), ("LAB", "BRD", -15), ("LAB", "MLK", 15),
        ("BRD", "HOH", -20), ("MLK", "HOH", 20), ("BRD", "GOV", -15), ("MLK", "GOV", 15)])
    message = r"value added of sector BRD \(Y0\[BRD\]\) must be positive"
    with pytest.raises(DataValidationError, match=message):
        StandardCGE(table).build()


def test_a_factor_that_no_sector_uses_is_refused():
    for model, table in ((StandardCGE, with_land(standard_sam(), [])),
                         (SimpleCGE, with_land(SimpleCGE.example().sam.astype(float), []))):
        with pytest.raises(DataValidationError, match="endowment of factor LND must be positive"):
            model(table, factors=("CAP", "LAB", "LND")).build()


def test_a_negative_flow_is_refused_with_its_name():
    table = changed(standard_sam(), [("MLK", "INV", -16), ("BRD", "INV", 16),
                                     ("BRD", "HOH", -16), ("MLK", "HOH", 16)])
    with pytest.raises(DataValidationError, match=r"Xv\[MLK\] is negative in the base year"):
        StandardCGE(table).build()


@pytest.mark.parametrize(
    "good, account, name", [("MLK", "imports", "M0"), ("MLK", "exports", "E0")])
def test_a_good_that_is_not_traded_is_refused_with_its_name(good, account, name):
    """The textbook model divides by base-year imports and exports; it has no non-traded goods."""
    if account == "imports":
        moves = [("EXT", "MLK", -11), ("TRF", "MLK", -2), ("GOV", "TRF", -2), ("INV", "GOV", -2),
                 ("MLK", "HOH", -13), ("INV", "HOH", 13), ("INV", "EXT", -11)]
    else:
        moves = [("MLK", "EXT", -4), ("INV", "EXT", 4), ("MLK", "INV", 4)]
    message = rf"{account} of good {good} \({name}\[{good}\]\) must be positive"
    with pytest.raises(DataValidationError, match=message):
        StandardCGE(changed(standard_sam(), moves)).build()
