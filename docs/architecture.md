# Architecture

CGE-Core has four models and one workflow. Every model is run in the same way and by the same code. What differs between models is their economics: the data they read, the equations, and the closure.

```{mermaid} diagrams/cge-core-v080-public.mmd
:name: cge-core-v080-public-architecture
:alt: CGE-Core architecture. Four model classes, each built from a calibration file, an equations file and a model file, run through one workflow of Economy, Equilibrium, Scenario and Result, on top of Pyomo and the Ipopt solver.
```

Use the mouse wheel or a trackpad pinch gesture to **zoom**, drag to **pan**, or select **⛶** to see the diagram in full screen.

````{dropdown} Mermaid source
{download}`Download the .mmd source </diagrams/cge-core-v080-public.mmd>`

```{literalinclude} /diagrams/cge-core-v080-public.mmd
:language: text
```
````

## The workflow

```text
StandardCGE.example()            an Economy: a model and its data
        │
        └── solve()
              ↓
         Equilibrium             the solved benchmark
              │
              ├── scenario("A") → tariff / endowment / set → solve() → Result A
              │
              └── scenario("B") → tariff / endowment / set → solve() → Result B

Result A.compare(Equilibrium)
Result A.compare(Result B)
```

The whole workflow is in `cge_core/workflow.py`.

| Object | What it is |
| --- | --- |
| `Economy` | A model together with the data it is calibrated to. `SimpleCGE`, `StandardCGE`, `CamCGE` and `IFPRICGE` are its subclasses. |
| `Equilibrium` | The solved benchmark. It can be read, and scenarios are created from it. It is never changed. |
| `Scenario` | An independent copy of the benchmark model. Shocks are applied to it, and it can be solved any number of times. |
| `Result` | A solved scenario. Its numbers are copied at the moment of the solve, so later changes to the scenario do not alter it. |

## What a model supplies

A model takes part in the workflow by defining two methods:

- `build()` returns a Pyomo model in which every variable starts at its base-year value.
- `apply_closure(model)` fixes the variables that the model treats as given and drops the equation that Walras' law makes redundant.

A model can also define `accounting_residuals(model)` and `accounting_scales(model)`. The workflow then checks, after every solve, the identity that the closure leaves out. The scale of an identity is its largest term, not its residual. An identity without a scale is judged against the absolute tolerance alone.

A model can define `normalization_anchor(model)`, which names its numeraire: the price that the closure holds fixed. The workflow records that price and its value with every solve, and `compare()` reports both.

A model may also set these attributes:

| Attribute | Meaning |
| --- | --- |
| `shocks` | Shocks that have a name of their own. `{"tariff": "taum"}` makes `scenario.tariff("BRD", 0)` change the parameter `taum`. |
| `experiments` | Recorded policy experiments. `base.experiment("TARCUT1")` applies the experiment of that name. |
| `solver_options` | Ipopt options the model needs, for example a tighter tolerance. |
| `solution_tolerances` | Tolerances of the check that every solution must pass, if the defaults (`1e-6` absolute, `1e-8` relative to the largest term of an equation) do not suit the model. |
| `numeraire` | The good or factor whose price the model holds at one, where the user chooses it. `compare()` refuses two economies with different numeraires. |
| `closure` | One sentence that describes the closure. It is shown by `Equilibrium.closure`. |

## The files of a model

Each model is a folder under `cge_core/models/` with the same three files.

| File | Content |
| --- | --- |
| `calibration.py` | One function per calibrated parameter: how it is computed from the base-year data. |
| `equations.py` | One function per equation of the model, named as in the published source. |
| `model.py` | The table of contents of the model: every set, parameter, variable and equation declared on one line with its meaning. It also holds the closure and the model class. |

The IFPRI model has more files, because it reads a data format of its own and has recorded experiments: `data.py` and `inputs.py` (reading the data file), `schema.py` (the data classes), `validation.py` (checks of the data), `closure.py`, `scenarios.py`, and `replication.py` (step-by-step functions used to check the model against published results).

## How to read an equation

Every equation is a function whose text can be compared with the published equation. Its documentation gives a sentence, the mathematics, and the meaning of every symbol:

```python
def eqF(m, h, i):
    r"""Demand of sector i for factor h.

    A profit-maximising sector hires each factor until the payment to it is
    the share beta of the value of output.

    .. math::
        F_{h,i} = \frac{\beta_{h,i} \, p^z_i \, Z_i}{p^f_h}

    where::

        F     input of factor h in sector i
        beta  cost share of factor h in sector i
        pz    supply price of good i
        Z     output of good i
        pf    price of factor h
    """
    return m.F[h, i] == m.beta[h, i] * m.pz[i] * m.Z[i] / m.pf[h]
```

`m` is the Pyomo model. The remaining arguments are the index of the equation. The meaning of a symbol is written once, in `model.py`. The script `tools/symbol_lists.py` copies the meanings into the `where` lists, and a test fails if a list no longer agrees with the declaration.

## What a scenario may change

A parameter that is given from outside the model, such as a tax rate, a world price or an endowment, is declared as changeable in `model.py`. A scenario may give it a new value. A parameter that calibration computes from base-year data cannot be changed by a scenario, because changing it would mean a different economy. To use other base-year data, build the model again from that data.

`scenario.set(name, index, value)` on a variable fixes the variable at the value. Fixing a variable removes one unknown, so the model is then no longer square. `scenario.solve()` reports this before the solver runs.

## Solver

Model code calls `.solve()` and does not deal with solver installation. `cge_core/solver.py` looks for Ipopt in this order: an `ipopt` program on the system path; the Python binding `cyipopt`; the Ipopt program of AMPL's open-source solver bundle, which is installed on first use if nothing else is present. A solver can also be named: `solve(solver="ipopt")`.

A solve is accepted only if the solver reports an optimal solution. Anything else raises `SolveError`.

## The IFPRI model

`IFPRICGE` is used like the other models. It differs in these respects:

- **Data.** The official IFPRI test data file `test.dat` is not part of CGE-Core. `IFPRICGE.from_official_source(folder)` reads your own copy. `IFPRICGE.synthetic()` uses a small invented economy that is part of CGE-Core.
- **Closure.** The closure keeps every equation, leaves the variable `WALRAS` free in the saving-investment balance, and asks the solver for the smallest `WALRAS` squared. The other models drop one equation instead.
- **Recorded experiments.** `TARCUT1`, `TARCUT2`, `FSAVINCR`, `PWMINCR` and `DEVAL` change parameters and, in some cases, the closure. They are defined in `cge_core/models/ifpri/scenarios.py`.

See {doc}`IFPRI`.

## Experimental authoring

Two optional ways to write a model of your own are in `cge_core.experimental`:

- `cge_core.experimental.authoring` runs a model written as plain Python functions through the same workflow.
- `cge_core.experimental.spec` reads a model written as a Markdown file.

Both may change before version 1.0. The bundled models do not depend on them.

## The Standard CGE in economic blocks

| Block | Main role |
| --- | --- |
| Production and factors | Firms combine factors and intermediate inputs |
| Household | Factor income finances consumption, saving, and direct taxes |
| Government | Tax revenue finances government demand and saving |
| Investment | Domestic and foreign saving finance investment demand |
| Armington trade | Imports and domestic goods form composite supply |
| CET transformation | Output is allocated between domestic and export markets |
| Market clearing | Commodity and factor markets balance |
| External balance | Export receipts and foreign saving finance imports |
| Closure | A price anchor and independent equilibrium conditions complete the system |

## Trace economics to implementation

| Economic concept | Theory | Detailed equations | Public workflow |
| --- | --- | --- | --- |
| Production | {doc}`theory/production` | {doc}`MODEL` | `StandardCGE.example().solve()` |
| Final demand | {doc}`theory/final-demand` | {doc}`MODEL` | result inspection |
| Trade | {doc}`theory/trade` | {doc}`MODEL` | `scenario.tariff(...)` |
| Closure / Walras' law | {doc}`theory/closure` | {doc}`workflow` | defined by each model |
| SAM loading | {doc}`theory/sam` | {doc}`workflow` | `StandardCGE.from_sam(...)` |
| Policy simulation | {doc}`getting-started/first-simulation` | {doc}`workflow` | benchmark → scenario → result |
| IFPRI scenarios | {doc}`models/ifpri` | {doc}`IFPRI` | `IFPRICGE.synthetic().solve()` |
| The equations as code | {doc}`api/model-definitions` | {doc}`MODEL` | `.raw` gives the Pyomo model |

The intended reading path is:

**economic meaning → equation → the function of that equation → the workflow**.
