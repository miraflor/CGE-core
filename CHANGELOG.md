# Changelog

## v0.9.0 — One workflow, one equation per function

The usual interface is unchanged: `SimpleCGE`, `StandardCGE`, `CamCGE`, `IFPRICGE`, `solve`, `scenario`, `tariff`, `production_tax`, `endowment`, `set`, `compare`, `from_sam`. One call has a new spelling: a recorded IFPRI experiment is run with `base.experiment("TARCUT1")`. The code below the interface was rewritten so that it can be read next to the published models. On the bundled data the numbers are unchanged: the Simple, Standard and Cameroon models reproduce v0.8.0 exactly, and the IFPRI model to about 1e-10.

### Checks on data and on solutions

- A solution is checked, whatever the solver reports. Every variable must lie within its bounds, every equation must hold and every number must be finite; otherwise `SolveError` is raised. An equation counts as violated when its residual exceeds `1e-6 + 1e-8 × size`, where `size` is the largest term of that equation. The limit grows with the numbers of the model, but its fixed part `1e-6` does not, so the check still depends on the units of the SAM. v0.8.0 accepted the report of the solver alone. For a SAM whose flows are near 0.00001, the lower bound of the variables, it returned a wrong solution marked optimal. A model can set its own `solution_tolerances`.
- A flow that the base year does not have is exactly zero in `SimpleCGE` and `StandardCGE`: a factor input, an intermediate input, household, government or investment demand for a good, the direct tax, household saving, government saving. The variable is fixed at zero with both bounds zero and has no equation. `set()` refuses to give it a value, with a message that says why; to introduce the flow, put it in the SAM and build the model again. v0.8.0 kept it at the lower bound, which left a residual of 0.00001 in one equation of `StandardCGE`; `SimpleCGE` could not solve such a SAM.
- `IFPRICGE`: a quantity or price that belongs to a flow which the base year does not have keeps its fixed value, and `set()` refuses to change it, with a message that says why. So a scenario cannot create, for example, exports of a commodity that the model has no export equation for. Government and investment demand of a commodity with a domestic market are the exception: a scenario may give them a value that is not negative, although they are zero in the base year.
- What calibration divides by must be positive, and a SAM without it is refused with a message that names it: the value added and output of every sector, the endowment of every factor, household and government expenditure, government revenue, total saving, and in `StandardCGE` the imports and exports of every good (the textbook model has no non-traded goods). A negative flow is refused in the same way.
- Tables are checked wherever they enter. A table passed to `SimpleCGE(...)` or `StandardCGE(...)` is checked for balance like a file. `check_balanced` refuses an empty table, labels that are not unique or do not match, and cells that are not finite numbers. The Cameroon tables are checked for missing rows, duplicate columns and cells that are not finite numbers.
- A failed solve leaves the scenario as it was: every variable returns to its value before the call. A result keeps a copy of the solved model, so later changes to the scenario do not reach it.
- `compare()` accepts a reference from the same economy, or from a second economy of the same model with the same variables and the same numeraire: one model calibrated twice, as in a sensitivity analysis. It refuses results of different models, and two economies with different numeraires. Whether the data of two economies are in the same units and at the same valuation is for the user to ensure.
- Every solve records the numeraire: the price that the closure holds fixed, and its value. `compare()` puts the records of both solutions in `table.attrs["normalization"]`. It gives a warning when the two solutions do not measure prices in the same unit, which is the case when the price that the result holds fixed has another value in the reference. The changes of prices in the table then include the change of unit. The sentence of the warning is also in `table.attrs["normalization"]["warning"]`.
- A scenario may change the numeraire with `set()` or `scale()`, as in v0.8.0. Doubling it doubles every price and changes no quantity; this is the homogeneity test of a model, and `docs/theory/closure.md` shows it. The recorded IFPRI experiment `DEVAL` fixes the producer price index where the benchmark fixes the consumer price index. The producer price index has the same value in both solutions, so this comparison gives no warning.
- `Scenario.scale(component, index, change=...)` is new. It changes the current value by a proportion, so two changes of 10% give 21%. `tariff(..., change=...)` and the other named shocks use it. `set()`, `undo()` and `scale()` accept `None` or `""` as the index of a component without an index.
- `base.accounting_residuals` and `result.accounting_residuals` are new. They hold the residual of the equation that the closure leaves out: the market of the numeraire factor, the Cameroon current account, or the IFPRI variable `WALRAS`. A solve succeeds only when this residual is within the same limit, with the largest term of that equation as the size.
- `.cge.md` documents: a second assignment to the same parameter element, bounds that contradict each other, a fixed value outside its bounds and a reserved name are refused with the line of the document. A parameter may be computed from other parameters. `cge check` compiles the document and compares the number of equations with the number of unknowns. A code block is read only if it is marked exactly `cge`.
- `cge doctor` reports the installed solvers without downloading one.

### Structure

- Every equation is a function of its own in `cge_core/models/<model>/equations.py`, named as in the published source, with the mathematics and the meaning of every symbol in its documentation. Every calibrated parameter is a function in `calibration.py`. `model.py` declares each symbol once with its meaning.
- One workflow for all four models, `cge_core/workflow.py` (`Economy`, `Equilibrium`, `Scenario`, `Result`). The IFPRI model no longer has classes of its own for these.
- The models are built as Pyomo `ConcreteModel`s directly from one SAM file (or, for Cameroon, five tables). The folders of `set-*.csv` and `param-*.csv` files are gone.
- `tools/symbol_lists.py` copies the meaning of each symbol from its declaration into the `where` list of every formula that uses it. A test fails when a list is out of date.

### Removed

- The step-by-step `PyCGE` interface (`model_data`, `model_instance`, `model_drop_redundant`, `model_calibrate`, `model_sim`, `model_modify_*`, `model_solve`, `model_compare`, `model_postprocess`), saving and loading with dill, and its CSV and print output. `dill` is no longer a dependency.
- `CGE(model=..., data=...).solve_benchmark(numeraire=..., redundant=...)`, `example_data`, `cge_core.models.SplCGE` / `StdCGE` and the model-definition classes. Use `StandardCGE.example().solve()` or `StandardCGE.from_sam(path, numeraire="LAB").solve()`. `docs/developer/extension-contract.md` shows the change.
- `cge_core.sam.build_dataset` and `derive_sets` (`split_accounts` now sorts the accounts into goods and factors); `StandardCGE.from_sam(out_dir=...)`, `.close()` and use as a context manager (no temporary files are written); the `solver_manager` argument.
- IFPRI: `IFPRIEquilibrium`, `IFPRIScenario`, `IFPRIResult`; the reporting functions `extract_ifpri_solution`, `compare_ifpri_models`, `compare_ifpri_scenarios`, `summarize_ifpri_results`; `build_and_solve_ifpri_scenarios`; `apply_ifpri_scenario_closure` (now `apply_ifpri_scenario`, applied to a model that has the base closure). The module `cge_core.models.ifpri.solve` is split into `closure` and `replication`.
- `cge_core.experimental.authoring.module_adapter` (now `cge_core.experimental.authoring`) and its `Functional*` result classes; `set(..., fix=False)`.
- The example scripts `ifpri_solve_base` and `ifpri_solve_scenarios` (now `python -m cge_core.examples.ifpri_replication`).

### Changed

- Cameroon data files are named `io.csv`, `imat.csv`, `wdist.csv`, `xle.csv`, `zz.csv`. The sets are read from the labels of the tables.
- `cge_core.sam.read_sam(path)` makes the same checks as before but returns a `pandas.DataFrame` indexed by account on both axes. Before, it returned the pair `(labels, {(row, column): value})`; `list(table.index)` and `cge_core.sam.cells(table)` give those two objects.
- The second parameter of `tariff()`, `production_tax()` and `endowment()` is named `level` (before: `value_`). Calls that give it by position, as all the guides do, are unaffected.
- The constructors `SimpleCGE(...)`, `StandardCGE(...)` and `CamCGE(...)` take the SAM table, or the Cameroon tables, instead of a data directory. `example()`, `from_sam()` and `from_data()` are called as before. `SimpleCGE.from_sam()` is new.
- `summary()` has the columns `model, family, state, solver, status, termination, objective, largest_residual` for every model.
- `base.closure` is one sentence for every model. Before, it was a mapping with the keys `numeraire` and `dropped_equation` for the Hosoe and Cameroon models, and a sentence for IFPRI.
- `compare()`: the percentage change is NaN where the reference value is at most 1e-12 in absolute value (before: exactly zero for the Hosoe and Cameroon models).
- A scenario may change exactly the parameters it could change in v0.8.0. Base-year values (`Z0`, `F0`, `sam` and the like) are now immutable Pyomo parameters instead of mutable parameters protected by a list. The message of the refusal differs, and these parameters can no longer be assigned on `.raw` either.
- IFPRI scenarios and scenarios of custom models written with `cge_core.experimental.authoring` have `set()`, `undo()` and `unfix()` like every other scenario. `unfix()` releases only variables that the same scenario fixed, as before.
- IFPRI: a recorded experiment is run with `base.experiment("TARCUT1")`. `base.scenario(label)` only gives a label to a scenario of your own. With the name of a recorded experiment it raises an error that names `experiment()`: in v0.8.0 that call ran the experiment, and it must not return the unchanged benchmark unnoticed. An unknown experiment name is refused too.
- IFPRI: the field `IfpriLesCalibration.supernumerary_income` is named `subsistence_expenditure`, which is what it holds. The amount is unchanged.
- IFPRI: `result.compare(base)` returns the table that every model returns: `component`, the index columns, `reference_value`, `value`, `difference`, `pct_change`. Before, its columns were `scenario`, `component`, `index_1` to `index_3`, `base_value`, `scenario_value`, `difference`, `pct_change`, `base_fixed`, `scenario_fixed`. `summary()` no longer has the columns `degrees_of_freedom` and `max_abs_equation_residual`; the latter is now `largest_residual`.
- IFPRI: a scenario from `base.experiment("TARCUT1")` starts at the solved benchmark, like every other scenario. Before, it started at the calibrated base year. The two solutions agree to about 1e-10.
- IFPRI: world prices and tax rates (`pwm`, `pwe`, `tm`, `te`, `tq`, `ta`, `tva`, `tf`) can be changed with `scenario.set()` and `scenario.tariff()`.
- A failed solve raises `SolveError` in every model (IFPRI raised `IfpriDataError`). `IfpriDataError` is now a `DataValidationError`.
- A solve is accepted by one rule in every model: Pyomo's `check_optimal_termination`, which requires solver status `ok` and an optimal termination condition. Before, the IFPRI functions also accepted status `warning` with an optimal termination condition.
- `IFPRICGE.from_official_source()` without an argument reads the folder named by the environment variable `IFPRI_SOURCE_DIR`, as `load_ifpri_test_data()` does.
- Experimental `.cge.md` code: the module `cge_core.experimental.spec.ast` is named `document`, and the parameter `doc` of `validate_document` and `compile_document` is named `document`. The names exported by `cge_core.experimental.spec` are unchanged.

### Fixed

- IFPRI: `set()` refuses to change `DTINS` when its direct-tax adjustment equation is inactive, instead of accepting a change with no economic effect. `TARCUT2` is unchanged.
- A refusal to change a variable outside its bounds now names the entry. A fixed variable with equal bounds is refused without assuming that it represents an absent flow.
- Control Room: a new label for a good or a factor is compared with the existing labels in upper case, the form in which labels are stored. Typing `lab` no longer adds a second `LAB`.
- IFPRI solver tolerances (`tol`, `constr_viol_tol`, `max_iter`) were applied only when the solver was reached under the name `ipopt`. They were skipped for the Ipopt of the AMPL bundle (`ipoptnl`), which is what a fresh installation uses, and for `cyipopt`.
- `StandardCGE.from_sam` could not be used for a SAM without a factor labelled `LAB`, because the numeraire was fixed in code. `from_sam` and `SimpleCGE.from_sam` now take `numeraire=`.
- `.cge.md`: an equation with the name of a variable replaced the variable without an error. It is now refused.
- `.cge.md`: `sum(...)` and `prod(...)` stored their value under an internal name such as `_agg_0`. A parameter of that name was overwritten, and the expression gave a wrong number without an error. Such names are now reserved and the internal ones cannot collide.
- `.cge.md`: `sum(i in set, expression)` with a space after the comma, the form the documentation shows, did not compile.
- `cge solve` reported a failed solve as a solver-resolution error.
- The example scripts for the IFPRI replication found the reference table only inside a source checkout.
- The GAMS output for the standard model, `validation/gams/stdcge/listA1.csv`, was not used by any test. `tests/test_standard_model.py` now checks the model against it.
- The synthetic IFPRI economy existed twice, in the package and in the tests. The tests now use the one in the package.
- `validation/cam` scripts use the solver the library chooses instead of naming `cyipopt`.
- README: placeholder lines removed.
- `docs/tutorials/tariff-reform.md`: the example asked for the exchange rate with a good as index and raised `ComponentError`.
- `validation/v0.6-baseline.json` named test files that no longer existed.
- `CONTRIBUTING.md` described three continuous-integration jobs and Python 3.9 to 3.12; the workflow has four jobs and tests Python 3.9 to 3.14.

## v0.8.0 (2026) — One architecture, one namespace, one course

CGE-Core 0.8.0 consolidates the v0.7 practitioner architecture without changing
the validated economic model equations.

- Re-home the inherited PyCGE engine as `cge_core._pycge` while retaining
  top-level `PyCGE` for intentional advanced use.
- Remove historical redirect modules and parallel namespaces from the active
  package (`engine`, `api`, `solvers`, `samtools`, `ifpri`, `spec`, `authoring`,
  old model-definition paths, and the legacy `cam` package).
- Make `cge_core.models.ifpri` the canonical IFPRI implementation namespace.
- Make `cge_core.experimental.authoring` and `cge_core.experimental.spec` the
  only homes of experimental authoring interfaces.
- Keep exactly one seven-notebook course in `notebooks/`; historical filenames
  remain available through earlier Git tags rather than redirect notebooks.
- Consolidate shared mutation, comparison, account-mapping, and model helper
  logic introduced by the v0.8 reengineering.
- Add regression tests that prevent obsolete redirect surfaces and duplicate
  notebook sequences from returning.
- Add a v0.8 migration guide and align packaging, solver documentation, CI,
  Control Room metadata, and release-wheel links with 0.8.0.

## v0.7.0 (2026) — Practitioner-first modelling architecture

CGE-Core 0.7.0 makes the ordinary workflow about economics rather than repository, solver,
and framework setup while preserving the model-specific scientific implementations and
validation boundaries.

### Practitioner API

- Add `SimpleCGE`, `StandardCGE`, `CamCGE`, and `IFPRICGE` model façades.
- Let bundled models declare their canonical closure so a first solve does not require users
  to manually name the numeraire and redundant equation.
- Add semantic Standard-CGE helpers for tariffs, production taxes and factor endowments.
- Keep advanced generic component changes available through `Scenario.set()`.
- Keep benchmark and sibling scenarios isolated; solved results remain numerical snapshots.

### Data and model access

- Add `StandardCGE.from_sam()` so a balanced SAM can be supplied as one file with explicit
  economic account roles.
- Package CAMCGE as a first-class installed model while preserving its own closure and
  published replication targets.
- Add an independently authored, redistributable synthetic IFPRI-format economy for public
  CI, notebooks and tutorials.
- Preserve the separate official-source IFPRI replication lane and its external-data boundary.

### Solver, distribution and user experience

- Centralize solver discovery and automatic first-use setup below the ordinary `.solve()`
  interface.
- Keep explicit solver choice available for advanced use without requiring beginners to
  manage solver installation or executable paths.
- Distribute v0.7.0 to ordinary users as a compact GitHub Release wheel rather than making
  pip download the complete repository source archive.
- Keep documentation, notebooks, tests, CI configuration, and other repository-only material
  outside the installed wheel.
- Replace infrastructure-heavy Colab material with canonical notebooks that contain one
  wheel-install cell and no Git checkout/reset, repository `chdir`, `sys.path`, PATH injection
  or solver-name plumbing.
- Retain earlier notebook filenames only as clean redirect notebooks so old links do not
  strand users.
- Keep the mature Control Room while generating v0.7.0 practitioner-API code.

### Learning and documentation

The canonical notebook path is:

1. `01_first_cge.ipynb`
2. `02_policy_experiments.ipynb`
3. `03_your_own_sam.ipynb`
4. `04_camcge.ipynb`
5. `05_ifpri.ipynb`
6. `06_build_a_model.ipynb`
7. `90_internals.ipynb`

All seven canonical notebooks are executed end-to-end in CI on Python 3.11 and Python 3.13.
Documentation is organized around first solve, policy experiments, SAM use, model choice,
IFPRI clean-room boundaries, model authoring, validation, and advanced internals.

### Authoring

- Add function-based custom-model authoring without requiring inheritance from a CGE-Core
  class.
- Add an experimental deterministic `.cge.md` syntax in which only fenced `cge` blocks are
  executable and Markdown prose is inert.

### Scientific scope

v0.7.0 is principally an architecture, packaging and usability release. It does not claim a
new economic model merely because the public API changed. Hosoe, CAMCGE and IFPRI retain
distinct equations, closures, provenance and validation evidence.

---

## Earlier releases

Detailed historical changelog text remains preserved in the repository tags for the releases
below.

### v0.6.0 — Public scientific API and isolated scenario workflow

Introduced the `CGE → Equilibrium → Scenario → Result` lifecycle for the Hosoe models,
isolated scenario state, immutable result snapshots, stable comparison semantics,
outward-facing API migration, and a protected downstream interface while retaining `PyCGE`
as the lower-level compatibility path.

### v0.5.0 — CAMCGE benchmark and adversarial-review hardening

Added the published Cameroon CAMCGE replication benchmark and three policy experiments,
strengthened solver probing, packaging/CI metadata, validation documentation, and correctness
linting.

### v0.4.0 — IFPRI Standard CGE replication

Added the independent Python/Pyomo IFPRI Standard CGE implementation, recorded BASE and five
policy scenarios, reporting/validation machinery, official-source comparison targets, and an
independently authored public synthetic IFPRI-format economy with an explicit clean-room
boundary.

### v0.3.0 — Programmatic API, generic SAMs and project hardening

Moved engine misuse to typed exceptions, logging-based progress, DataFrame comparisons,
generic SAM tooling and stronger benchmark/shock/closure validation.

### v0.2.3 — Documentation harmonization

Reworked model and engine documentation in an equation-oriented scientific style, added
crosswalks, attribution and code-hygiene improvements without changing numerical behavior.

### v0.2.2 — Correctness hardening

Strengthened SAM validation, transactional redundant-equation handling, solver-state integrity,
reversible shocks, persistence, comparison/export behavior and package data paths.

### v0.2.1 — Packaging, robustness and test coverage

Migrated packaging to `pyproject.toml`, fixed comparison/objective-sign and guard-state defects,
cleaned dependencies, expanded tests and added multi-lane CI.

### v0.2.0 — CGE-Core fork of PyCGE

Renamed the fork, corrected the local-IPOPT degrees-of-freedom/Walras-law workflow, fixed
silent comparison/export defects, replaced NumPy expression products with Pyomo-native
products, and established the first regression suite against the Hosoe reference model.
