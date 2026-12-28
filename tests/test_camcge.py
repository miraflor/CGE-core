"""The Cameroon model (Condon, Dahl and Devarajan 1987).

The oracle is the paper itself: the solution it prints for 1987 and the
tables of its policy experiments.  Those numbers are in
``validation/cam/replicate_base.py`` and ``replicate_experiments.py``.
"""
import csv

import pytest
from pyomo.environ import Param

from cge_core import CamCGE, DataValidationError
from cge_core.pyomo_tools import degrees_of_freedom
from validation.cam.make_data import DATA_DIR, validate_source_tables, write_data
from validation.cam.replicate_base import base_metrics, build_base, validate_base
from validation.cam.replicate_experiments import (
    experiment_1, experiment_2, experiment_3, snapshot,
)

from ._util import SOLVER, requires_solver


def _rows(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.reader(handle))


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------

def test_typed_tables_add_up_to_the_published_labour_supply():
    totals = validate_source_tables()
    assert totals["rural"] == pytest.approx(2270.04, abs=1e-9)
    assert totals["urban-unsk"] == pytest.approx(515.064, abs=1e-9)
    assert totals["urban-skil"] == pytest.approx(132.515, abs=1e-9)


def test_bundled_data_files_are_exactly_what_the_generator_writes(tmp_path):
    write_data(tmp_path)
    assert DATA_DIR == CamCGE.EXAMPLE_DATA
    bundled = sorted(path.name for path in DATA_DIR.glob("*.csv"))
    assert bundled == ["imat.csv", "io.csv", "wdist.csv", "xle.csv", "zz.csv"]
    assert sorted(path.name for path in tmp_path.glob("*.csv")) == bundled
    for name in bundled:
        assert _rows(tmp_path / name) == _rows(DATA_DIR / name), name


def test_a_data_folder_with_a_table_missing_is_refused(tmp_path):
    write_data(tmp_path)
    (tmp_path / "zz.csv").unlink()
    with pytest.raises(DataValidationError, match="missing required files: zz.csv"):
        CamCGE.from_data(tmp_path)


# --------------------------------------------------------------------------
# Structure
# --------------------------------------------------------------------------

def test_fixing_the_saving_rate_leaves_one_equation_too_many_and_the_closure_drops_it():
    economy = CamCGE.example()
    model = economy.build()
    model.mps.fix()
    assert degrees_of_freedom(model) == -1      # Walras' law: one equation is redundant

    economy.apply_closure(model)
    assert degrees_of_freedom(model) == 0
    assert model.mps.fixed and not model.caeq.active


def test_base_year_data_cannot_be_changed_by_a_scenario():
    model = CamCGE.example().build()
    changeable = {p.local_name for p in model.component_objects(Param) if p.mutable}
    assert {"er", "fsav", "gdtot", "tm", "te"} <= changeable
    for name in ("gr0", "cdtot0", "wa0", "mps0", "tm0", "xd0", "pd0", "pwe0", "pva0",
                 "xxd0", "ls0", "x0", "int0", "y0"):
        assert name not in changeable


# --------------------------------------------------------------------------
# The published solution and experiments
# --------------------------------------------------------------------------

@pytest.fixture(scope="module")
def solved():
    return build_base(SOLVER)


@requires_solver
def test_benchmark_reproduces_the_published_1987_solution(solved):
    benchmark, dof_before, dof_after = solved
    metrics = base_metrics(benchmark, dof_before, dof_after)
    validate_base(metrics)
    assert metrics["published_level_count"] == 98
    assert metrics["worst_level_difference"] < 5e-3
    assert abs(metrics["current_account_gap"]) < 1e-8
    assert benchmark.objective == pytest.approx(CamCGE.PUBLISHED_OBJECTIVE, abs=1e-3)


@requires_solver
def test_the_policy_experiments_reproduce_the_tables_of_the_paper(solved):
    benchmark = solved[0]
    base = snapshot(benchmark.raw)
    # Each function compares its results with the paper and raises on a mismatch.
    for experiment in (experiment_1, experiment_2, experiment_3):
        assert abs(experiment(benchmark, base, SOLVER)["gap"]) < 1e-8


@requires_solver
def test_oil_windfall_through_the_common_workflow(solved):
    benchmark = solved[0]
    windfall = benchmark.scenario("Oil windfall")
    windfall.set("fsav", None, 500)
    result = windfall.solve(solver=SOLVER)

    assert result.value("fsav") == 500
    assert benchmark.value("fsav") == pytest.approx(36.841)
    table = result.compare(benchmark)
    construction = table[(table.component == "xd") & (table.index_1 == "construct")].iloc[0]
    assert construction["pct_change"] == pytest.approx(23.2, abs=0.15)   # the paper: +23.2%
