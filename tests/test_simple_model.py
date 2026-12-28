"""The simple CGE model (Hosoe, Gasawa and Hashimoto, chapters 3-4).

A closed economy with goods BRD and MLK and factors CAP and LAB.  In the
textbook SAM the household consumes 15 of BRD and 35 of MLK and owns 25 of
each factor.  A correct model returns these numbers with all prices at 1.
"""
import pytest
from pyomo.environ import Constraint, Var, value

from cge_core import SimpleCGE, sam
from cge_core.pyomo_tools import degrees_of_freedom
from cge_core.solver import solve_model

from ._util import SOLVER, requires_solver

QUANTITIES = {("X", "BRD"): 15.0, ("X", "MLK"): 35.0, ("Z", "BRD"): 15.0, ("Z", "MLK"): 35.0}
PRICES = [("px", "BRD"), ("px", "MLK"), ("pz", "BRD"), ("pz", "MLK"), ("pf", "CAP"), ("pf", "LAB")]


@pytest.fixture(scope="module")
def benchmark():
    return SimpleCGE.example().solve(solver=SOLVER)


# --------------------------------------------------------------------------
# Structure
# --------------------------------------------------------------------------

def test_model_has_fourteen_equations_in_six_blocks():
    model = SimpleCGE.example().build()
    blocks = list(model.component_objects(Constraint))
    assert [block.local_name for block in blocks] == ["eqX", "eqpz", "eqF", "eqpx", "eqpf", "eqZ"]
    assert sum(len(block) for block in blocks) == 14


def test_fixing_the_numeraire_leaves_one_equation_too_many_and_the_closure_drops_it():
    economy = SimpleCGE.example()
    model = economy.build()
    assert degrees_of_freedom(model) == 0       # no numeraire yet: prices have no level

    model.pf["LAB"].fix()
    assert degrees_of_freedom(model) == -1      # Walras' law: one equation is redundant

    economy.apply_closure(model)
    assert degrees_of_freedom(model) == 0
    assert model.pf["LAB"].fixed and value(model.pf["LAB"]) == 1.0
    assert not model.eqpf["LAB"].active


def test_every_variable_has_the_lower_bound_of_the_reference_implementation():
    model = SimpleCGE.example().build()
    for variable in model.component_data_objects(Var):
        assert value(variable.lb) == pytest.approx(1e-3)


def test_the_textbook_sam_is_balanced_and_the_household_owns_25_of_each_factor():
    table = sam.read_sam(SimpleCGE.EXAMPLE_SAM)       # read_sam refuses an unbalanced table
    assert list(table.loc["HOH"]) == [0, 0, 25, 25, 0]


# --------------------------------------------------------------------------
# Solutions
# --------------------------------------------------------------------------

@requires_solver
def test_benchmark_reproduces_the_sam_with_all_prices_at_one(benchmark):
    for (name, index), expected in QUANTITIES.items():
        assert benchmark.value(name, index) == pytest.approx(expected, abs=1e-6)
    for name, index in PRICES:
        assert benchmark.value(name, index) == pytest.approx(1.0, abs=1e-6)


@requires_solver
def test_the_solver_finds_the_sam_from_a_start_50_per_cent_away():
    economy = SimpleCGE.example()
    model = economy.build()
    economy.apply_closure(model)
    for variable in model.component_data_objects(Var):
        if not variable.fixed:
            variable.set_value(variable.value * 1.5)
    solve_model(model, SOLVER)
    for (name, index), expected in QUANTITIES.items():
        assert value(getattr(model, name)[index]) == pytest.approx(expected, abs=1e-4)


@requires_solver
def test_the_dropped_labour_market_clears(benchmark):
    model = benchmark.raw
    demand = sum(value(model.F["LAB", i]) for i in model.i)
    assert demand == pytest.approx(value(model.FF["LAB"]), abs=1e-6)


@requires_solver
def test_goods_markets_clear_and_factor_payments_exhaust_the_value_of_output(benchmark):
    model = benchmark.raw
    for i in model.i:
        assert value(model.X[i]) == pytest.approx(value(model.Z[i]), abs=1e-6)
    output = sum(value(model.pz[i] * model.Z[i]) for i in model.i)
    payments = sum(value(model.pf[h] * model.F[h, i]) for h in model.h for i in model.i)
    assert payments == pytest.approx(output, abs=1e-6)


@requires_solver
def test_more_capital_raises_utility(benchmark):
    scenario = benchmark.scenario("10% more capital")
    scenario.endowment("CAP", change=0.10)
    assert scenario.solve(solver=SOLVER).objective > benchmark.objective


@requires_solver
def test_a_sam_with_other_labels_gives_the_same_economy(tmp_path):
    text = SimpleCGE.EXAMPLE_SAM.read_text(encoding="utf-8")
    for old, new in (("HOH", "FAMILY"), ("LAB", "WORK"), ("CAP", "MACHINES")):
        text = text.replace(old, new)
    path = tmp_path / "sam.csv"
    path.write_text(text, encoding="utf-8")

    economy = SimpleCGE.from_sam(
        path, factors=["MACHINES", "WORK"], household="FAMILY", numeraire="WORK")
    relabelled = economy.solve(solver=SOLVER)
    assert relabelled.value("Z", "BRD") == pytest.approx(15.0, abs=1e-6)
    assert relabelled.value("pf", "WORK") == 1.0
