# IFPRI Standard CGE replication

CGE-Core includes an independently written Python/Pyomo implementation of the
**IFPRI Standard CGE test economy**. With the externally supplied IFPRI test
data, it reproduces the BASE benchmark and five recorded policy simulations to
numerical solver tolerance.

This is a precise, bounded claim. It does **not** mean that CGE-Core reproduces
every country application, database, closure, or later variant built with the
IFPRI Standard CGE framework.

## What is and is not distributed

The repository contains the clean-room Python equations, calibration,
closures, scenario definitions, tests, and full-precision validation targets.
It does not contain the official IFPRI source package or `test.dat`.

Point `IFPRI_SOURCE_DIR` to the folder containing your separately obtained
`test.dat`:

```powershell
$env:IFPRI_SOURCE_DIR = "C:\path\to\ifpri-test-folder"
```

```bat
set IFPRI_SOURCE_DIR=C:\path\to\ifpri-test-folder
```

The directory is resolved only at runtime. The source file is parsed and
validated but is neither copied into CGE-Core nor added to package artifacts.

If `IFPRI_SOURCE_DIR` is set but the directory does not contain `test.dat`,
the external replication tests fail deliberately rather than silently
skipping. Correct or unset the environment variable before rerunning them.

## The usual way: the common workflow

```python
from cge_core import IFPRICGE

economy = IFPRICGE.from_official_source()      # reads test.dat from IFPRI_SOURCE_DIR
base = economy.solve()

results = {name: base.experiment(name).solve() for name in IFPRICGE.experiments}
results["TARCUT1"].compare(base)
```

`IFPRICGE.synthetic()` gives the invented example economy that is part of CGE-Core, for use without the official data.

The recorded experiments are:

| Name       | What changes |
| ---------- | ------------ |
| `TARCUT1`  | Every tariff rate falls to half; government saving adjusts |
| `TARCUT2`  | Every tariff rate falls to half; government saving is held, and all direct tax rates rise by the same amount |
| `FSAVINCR` | Foreign saving is 10% higher |
| `PWMINCR`  | World import prices are 10% higher |
| `DEVAL`    | The exchange rate is fixed 10% higher; foreign saving adjusts; the producer price index is the numeraire |

Each experiment is one short function in `cge_core/models/ifpri/scenarios.py`. A shock of your own is applied as in every model, for example `scenario.tariff("CIND", change=-0.25)` or `scenario.set("pwe", "CAGR1", 1.6)`. World prices and tax rates can be changed.

`result.compare(base)` returns one row per variable element with the reference value, the value, the difference (result minus benchmark) and the percentage change. The percentage change is not defined where the benchmark value is zero. Write a table to a file with pandas:

```python
results["DEVAL"].compare(base).to_csv("deval_changes.csv", index=False)
```

## The steps one at a time

The same steps can be taken separately. The tests that compare the model with the GAMS results use them, so that they can look at the model between steps.

### Read the data and calibrate

```python
from cge_core.models.ifpri import (
    calibrate_ifpri_benchmark,
    load_ifpri_test_data,
    validate_ifpri_calibration,
)

dataset = load_ifpri_test_data()
calibration = calibrate_ifpri_benchmark(dataset)
validate_ifpri_calibration(dataset, calibration)
```

The loader checks the sets, the balance of the SAM, the elasticities, the home-consumption shares, the factor quantities and the tax accounts. Calibration is arithmetic only: it computes base-year prices and quantities and every parameter before any solver is used. Each step of it is one function in `cge_core/models/ifpri/calibration.py`.

### Build, close and solve the base case

```python
from cge_core.models.ifpri import (
    build_ifpri_base_solve_model,
    perturb_ifpri_start,
    solve_ifpri_base,
)

base_model = build_ifpri_base_solve_model(dataset, calibration)
perturb_ifpri_start(base_model, 1.02)
base_report = solve_ifpri_base(base_model)

print(base_report.termination_condition)
print(base_report.max_abs_equation_residual)
```

The base closure fixes the consumer price index as numeraire, foreign saving, investment and government consumption; gives labour a fixed total supply and capital a fixed place; and minimises the square of the saving-investment imbalance. It is described in `cge_core/models/ifpri/closure.py`. `perturb_ifpri_start` moves the starting point away from the answer, so that the solver has work to do. A solve is accepted only if the solver reports an optimal solution.

### Build and solve an experiment

```python
from cge_core.models.ifpri import build_ifpri_scenario_model, solve_ifpri_scenario

model = build_ifpri_scenario_model(dataset, "TARCUT1", calibration)
report = solve_ifpri_scenario(model)
```

### Compare with the GAMS reference

In a copy of the source repository, the table of reference values can be used directly:

```python
from pathlib import Path

from cge_core.models.ifpri import (
    compare_ifpri_model_to_reference,
    load_ifpri_reference_targets,
)

reference = Path(
    "validation/gams/ifpri_standard/reference/full_precision_targets.csv"
)
targets = load_ifpri_reference_targets(reference, "NLP", "BASE")
comparison = compare_ifpri_model_to_reference(base_model, targets)

print(comparison.compared_values)
print(comparison.max_abs_difference)
print(comparison.max_relative_difference)
```

The script `python -m cge_core.examples.ifpri_replication` does this for the base case and every experiment.

The tests that need the official data check the base case and all five experiments against the reference values. GitHub Actions cannot use the official `test.dat`, so the public tests run the same calibration, equations, closures, experiments and solver on the invented example economy. The two groups of tests carry different marks, so that a run without the official data cannot be mistaken for a replication.

## Clean-room boundary

The Python equations were implemented independently from public mathematical
descriptions. Official GAMS source files remain outside the repository and are
used only to produce or verify external reference results. The public synthetic
fixture is independently authored and is not copied or derived from the
official IFPRI test dataset.
