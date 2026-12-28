"""The example scripts run from start to finish."""
import runpy
import shutil
from pathlib import Path

import pytest

from cge_core import StandardCGE
from cge_core.examples import ifpri_inspect, ifpri_replication, splcge, stdcge

from ._util import SOLVER, requires_solver

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@requires_solver
def test_simple_model_example(capsys):
    benchmark = splcge.main(SOLVER)
    assert benchmark.value("Z", "MLK") == pytest.approx(35.0, abs=1e-6)
    assert "Utility = 27.1441" in capsys.readouterr().out


@requires_solver
def test_standard_model_example_reports_the_welfare_gain_of_both_reforms(capsys):
    benchmark, no_tariffs, no_production_taxes = stdcge.main(SOLVER)
    output = capsys.readouterr().out
    assert "Abolish tariffs:          EV = +1.1450" in output
    assert "Abolish production taxes: EV = +4.8840" in output
    # At benchmark prices of 1 the equivalent variation is the gain in real consumption.
    assert stdcge.equivalent_variation(benchmark, benchmark) == 0
    assert stdcge.equivalent_variation(benchmark, no_production_taxes) > \
        stdcge.equivalent_variation(benchmark, no_tariffs) > 0


def test_ifpri_examples_explain_missing_data(monkeypatch, capsys, tmp_path):
    monkeypatch.delenv("IFPRI_SOURCE_DIR", raising=False)
    assert ifpri_inspect.main() == 1
    assert "IFPRI_SOURCE_DIR is not set" in capsys.readouterr().out
    assert ifpri_replication.main([str(tmp_path / "no_table.csv")]) == 1
    assert "Reference table not found" in capsys.readouterr().out
    reference_table = (EXAMPLES.parent / "validation" / "gams" / "ifpri_standard"
                       / "reference" / "full_precision_targets.csv")
    assert ifpri_replication.main([str(reference_table)]) == 1
    assert "IFPRI_SOURCE_DIR is not set" in capsys.readouterr().out


@requires_solver
@pytest.mark.parametrize("script", ["tariff_reform.py", "cameroon_experiment.py", "own_sam.py"])
def test_scripts_in_the_examples_folder_run(script, tmp_path, monkeypatch, capsys):
    shutil.copy(StandardCGE.EXAMPLE_SAM, tmp_path / "sam.csv")      # own_sam.py reads sam.csv
    monkeypatch.chdir(tmp_path)
    runpy.run_path(str(EXAMPLES / script), run_name="__main__")
    assert "optimal" in capsys.readouterr().out
