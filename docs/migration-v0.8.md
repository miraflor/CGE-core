# Migrating to v0.8.0

v0.8.0 removes historical redirect modules from the active package. The
practitioner API remains unchanged: `SimpleCGE`, `StandardCGE`, `CamCGE`,
`IFPRICGE`, `CGE`, and `PyCGE` are still available from `cge_core`.

## Import-path changes

| Before v0.8 | v0.8 canonical location |
|---|---|
| `cge_core.api` | `cge_core.workflow` or top-level `cge_core` |
| `cge_core.engine` | top-level `cge_core.PyCGE` |
| `cge_core.modern_engine` | internal; use the public workflow |
| `cge_core.solvers` | `cge_core.solver` |
| `cge_core.samtools` | `cge_core.sam` |
| `cge_core.ifpri.*` | `cge_core.models.ifpri.*` |
| `cge_core.authoring.*` | `cge_core.experimental.authoring.*` |
| `cge_core.spec.*` | `cge_core.experimental.spec.*` |
| `cge_core.examples.*_model_def` | `cge_core.models.simple/standard` |
| `cam.cam_model_def` | `cge_core.models.camcge.model` |

The inherited PyCGE implementation now lives at `cge_core._pycge`; ordinary
advanced code should continue importing `PyCGE` from the package root.

## After v0.8.0: one workflow for all models

The revision that follows v0.8.0 keeps the usual interface (`SimpleCGE`, `StandardCGE`, `CamCGE`, `IFPRICGE`, `solve`, `scenario`, the shocks, `compare`, `from_sam`) and removes the layers below it. Some statements above on this page no longer hold for it: `CGE` and `PyCGE` are gone.

| v0.8.0 | Now |
|---|---|
| `PyCGE`, `cge_core._pycge`, `cge_core._engine`, `cge_core.model_spec` | removed; build and inspect a model with `economy.build()`, `economy.apply_closure(model)` and `.raw` |
| `CGE(model=StdCGE(), data=...).solve_benchmark(numeraire=..., redundant=...)` | `StandardCGE.example().solve()` or `StandardCGE.from_sam(path, numeraire="LAB").solve()` |
| `example_data("stdcge")` | `StandardCGE.EXAMPLE_SAM` (the path of one CSV file) |
| `cge_core.models.SplCGE`, `StdCGE`, `SplModelDef`, `StdModelDef`, `CamModelDef` | removed; the models are `cge_core.models.simple`, `standard`, `camcge`, each with `equations.py`, `calibration.py`, `model.py` |
| `cge_core.sam.build_dataset`, `derive_sets` | `cge_core.sam.read_sam`, `split_accounts` |
| `labels, values = cge_core.sam.read_sam(path)` | `table = cge_core.sam.read_sam(path)` returns a `pandas.DataFrame`; `labels = list(table.index)` and `values = cge_core.sam.cells(table)` |
| saving a solved model with dill; CSV and print output of the engine | removed; use `result.compare(base).to_csv(...)` |
| `StandardCGE.from_sam(..., out_dir=...)`, `.close()` | not needed: no temporary files are written |
| `IFPRIEquilibrium`, `IFPRIScenario`, `IFPRIResult` | `Equilibrium`, `Scenario`, `Result`, as for every model |
| `extract_ifpri_solution`, `compare_ifpri_models`, `compare_ifpri_scenarios`, `summarize_ifpri_results`, `build_and_solve_ifpri_scenarios` | `result.compare(base)`, `result.summary()`, `{name: base.experiment(name).solve() for name in IFPRICGE.experiments}` |
| `apply_ifpri_scenario_closure(model, scenario)` | `apply_ifpri_base_closure(model)` followed by `apply_ifpri_scenario(model, scenario)`; `build_ifpri_scenario_model(dataset, scenario)` still does both |
| `cge_core.models.ifpri.solve` | `cge_core.models.ifpri.closure` and `cge_core.models.ifpri.replication`; every other name exported by `cge_core.models.ifpri` in v0.8.0 that is not listed in this table is still exported and has the same meaning |
| `cge_core.experimental.authoring.module_adapter` | `cge_core.experimental.authoring` |
| Cameroon data files `param-io-.csv`, `set-i-.csv` ... | `io.csv`, `imat.csv`, `wdist.csv`, `xle.csv`, `zz.csv`; the sets are read from the labels of the tables |

## Notebook course

The active `notebooks/` directory now contains exactly seven notebooks:
`01` through `06`, plus `90_internals`. Redirect notebooks from earlier
releases are intentionally absent. Their historical contents remain available
through Git tags.

## Why the break

CGE-Core is still pre-1.0. v0.8 uses that window to establish one namespace,
one implementation location, and one course before those historical aliases
become long-term maintenance obligations.
