"""The standard CGE model (Hosoe, Gasawa and Hashimoto, chapter 6).

An open economy with goods BRD and MLK, factors CAP and LAB, a government,
investment and trade.  The oracles are the textbook SAM, which the benchmark
must reproduce, and the output of the textbook's GAMS program for the
abolition of import tariffs, kept in ``validation/gams/stdcge/listA1.csv``.
"""
import csv
from pathlib import Path

import pytest
from pyomo.environ import Constraint, Param, Var, value

from cge_core import StandardCGE
from cge_core.pyomo_tools import degrees_of_freedom
from cge_core.solver import solve_model

from ._util import SOLVER, requires_solver

GAMS_OUTPUT = Path(__file__).resolve().parents[1] / "validation" / "gams" / "stdcge" / "listA1.csv"

SAM_FLOWS = {
    ("Z", "BRD"): 73.0, ("Z", "MLK"): 72.0,
    ("Xp", "BRD"): 20.0, ("Xp", "MLK"): 30.0,
    ("M", "BRD"): 13.0, ("M", "MLK"): 11.0,
    ("E", "BRD"): 8.0, ("E", "MLK"): 4.0,
}
OTHER_LABELS = dict(
    household="HH", government="GOVT", investment="SAV-INV", rest_of_world="ROW",
    indirect_tax="ITAX", tariff="TARIFF",
)
RENAMED = dict(HOH="HH", GOV="GOVT", INV="SAV-INV", EXT="ROW", IDT="ITAX", TRF="TARIFF")


@pytest.fixture(scope="module")
def benchmark():
    return StandardCGE.example().solve(solver=SOLVER)


@pytest.fixture(scope="module")
def no_tariffs(benchmark):
    scenario = benchmark.scenario("abolish import tariffs")
    scenario.tariff("BRD", 0).tariff("MLK", 0)
    return scenario.solve(solver=SOLVER)


def relabelled_sam(tmp_path):
    """Write the textbook SAM with every institutional account under another label."""
    with StandardCGE.EXAMPLE_SAM.open(newline="", encoding="utf-8") as handle:
        rows = [[RENAMED.get(cell.strip(), cell) for cell in row] for row in csv.reader(handle)]
    path = tmp_path / "relabelled_sam.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows(rows)
    return path


def gams_numbers():
    """Return the numbers of the GAMS output file, keyed by table, row and column.

    The file holds small tables separated by blank lines.  A table starts
    with its name, such as ``"F(h,j)"``.  ``"dTd",0.05`` stands alone.
    """
    numbers = {}
    table = columns = None
    with GAMS_OUTPUT.open(newline="", encoding="utf-8") as handle:
        for row in csv.reader(handle):
            if not row:
                table = columns = None
            elif len(row) == 1:
                table = row[0].split("(")[0]
            elif row[0] == "":
                columns = row[1:]
            elif columns:
                for column, cell in zip(columns, row[1:]):
                    numbers[table, row[0], column] = float(cell)
            elif table:
                numbers[table, row[0]] = float(row[1])
            else:
                numbers[row[0]] = float(row[1])
    return numbers


# --------------------------------------------------------------------------
# Structure
# --------------------------------------------------------------------------

def test_model_has_48_equations_in_24_blocks():
    model = StandardCGE.example().build()
    blocks = list(model.component_objects(Constraint))
    assert len(blocks) == 24
    assert sum(len(block) for block in blocks) == 48


def test_fixing_the_numeraire_leaves_one_equation_too_many_and_the_closure_drops_it():
    economy = StandardCGE.example()
    model = economy.build()
    model.pf["LAB"].fix()
    assert degrees_of_freedom(model) == -1      # Walras' law: one equation is redundant

    economy.apply_closure(model)
    assert degrees_of_freedom(model) == 0
    assert model.pf["LAB"].fixed and value(model.pf["LAB"]) == 1.0
    assert not model.eqpf["LAB"].active


def test_variables_have_the_lower_bounds_of_the_reference_implementation():
    model = StandardCGE.example().build()
    for variable in model.component_objects(Var):
        expected = 0.0 if variable.local_name in {"Tz", "Tm"} else 1e-5
        for element in variable.values():
            assert value(element.lb) == pytest.approx(expected)


def test_only_policy_and_external_parameters_can_be_changed():
    model = StandardCGE.example().build()
    changeable = {p.local_name for p in model.component_objects(Param) if p.mutable}
    assert changeable == {"FF", "Sf", "tauz", "taum", "pWe", "pWm"}


def test_direct_tax_rate_is_calibrated_from_the_sam():
    model = StandardCGE.example().build()
    assert value(model.taud) == pytest.approx(23.0 / 90.0)


# --------------------------------------------------------------------------
# The benchmark
# --------------------------------------------------------------------------

@requires_solver
def test_benchmark_reproduces_the_sam(benchmark):
    for (name, index), expected in SAM_FLOWS.items():
        assert benchmark.value(name, index) == pytest.approx(expected, abs=1e-4)


@requires_solver
def test_the_solver_finds_the_sam_from_a_start_50_per_cent_away():
    economy = StandardCGE.example()
    model = economy.build()
    economy.apply_closure(model)
    for variable in model.component_data_objects(Var):
        if not variable.fixed:
            variable.set_value(variable.value * 1.5)
    solve_model(model, SOLVER)
    for (name, index), expected in SAM_FLOWS.items():
        assert value(getattr(model, name)[index]) == pytest.approx(expected, abs=1e-3)


@requires_solver
def test_the_dropped_labour_market_clears(benchmark):
    model = benchmark.raw
    demand = sum(value(model.F["LAB", i]) for i in model.i)
    assert demand == pytest.approx(value(model.FF["LAB"]), abs=1e-6)


# --------------------------------------------------------------------------
# Abolition of import tariffs, against the textbook's GAMS program
# --------------------------------------------------------------------------

@requires_solver
def test_tariff_abolition_reproduces_the_gams_output(benchmark, no_tariffs):
    def percentage_change(name, *index):
        return (no_tariffs.value(name, *index) / benchmark.value(name, *index) - 1) * 100

    def agrees(model_number, gams_number):
        # The GAMS file gives two decimal places.
        return abs(model_number - gams_number) <= 0.005 + 1e-9

    gams = gams_numbers()
    assert len(gams) == 11
    for good in ("BRD", "MLK"):
        assert agrees(percentage_change("Xp", good), gams["dXp", good])
        for factor in ("CAP", "LAB"):
            assert agrees(no_tariffs.value("F", factor, good), gams["F", factor, good])
            assert agrees(benchmark.value("beta", factor, good), gams["beta", factor, good])
    assert agrees(percentage_change("Td"), gams["dTd"])


@requires_solver
def test_tariff_abolition_raises_welfare_and_leaves_the_benchmark_unchanged(benchmark):
    before = {(name, index): number for (name, index), number in benchmark.state.variables.items()}
    model_before = {id(v): v.value for v in benchmark.raw.component_data_objects(Var)}

    scenario = benchmark.scenario("abolish import tariffs")
    scenario.tariff("BRD", 0).tariff("MLK", 0)
    result = scenario.solve(solver=SOLVER)

    assert result.objective > benchmark.objective
    assert dict(benchmark.state.variables) == before
    assert {id(v): v.value for v in benchmark.raw.component_data_objects(Var)} == model_before


# --------------------------------------------------------------------------
# A SAM of your own
# --------------------------------------------------------------------------

def test_a_relabelled_sam_gives_identical_parameters(tmp_path):
    relabelled = StandardCGE.from_sam(relabelled_sam(tmp_path), **OTHER_LABELS).build()
    reference = StandardCGE.example().build()

    assert sorted(relabelled.i) == ["BRD", "MLK"] and sorted(relabelled.h) == ["CAP", "LAB"]
    for name in ("taud", "ssp", "ssg"):
        assert value(getattr(relabelled, name)) == value(getattr(reference, name))
    for name in ("alpha", "tauz", "taum", "deltam", "gamma", "theta", "lambd", "mu"):
        for good in reference.i:
            assert value(getattr(relabelled, name)[good]) == value(getattr(reference, name)[good])


@requires_solver
def test_a_relabelled_sam_gives_the_same_equilibrium(tmp_path):
    economy = StandardCGE.from_sam(relabelled_sam(tmp_path), **OTHER_LABELS)
    benchmark = economy.solve(solver=SOLVER)
    for (name, index), expected in SAM_FLOWS.items():
        assert benchmark.value(name, index) == pytest.approx(expected, abs=1e-6)


def test_account_roles_are_checked_when_the_model_is_built():
    from cge_core import DataValidationError

    sam = StandardCGE.example().sam
    with pytest.raises(TypeError, match="unexpected keyword"):
        StandardCGE(sam, housholds="HOH").build()
    with pytest.raises(DataValidationError, match="not present"):
        StandardCGE(sam, household="HH").build()
    with pytest.raises(DataValidationError, match="two economic roles"):
        StandardCGE(sam, household="GOV").build()
    with pytest.raises(DataValidationError, match="non-empty"):
        StandardCGE(sam, household="   ").build()
