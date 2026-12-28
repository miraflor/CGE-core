# Developer reference

CGE-Core is organized as one workflow and four model folders.

```text
cge_core/
├── workflow.py          Economy → Equilibrium → Scenario → Result, for every model
├── solver.py            finds Ipopt and solves a model
├── sam.py               reads and checks a social accounting matrix
├── pyomo_tools.py       questions several modules ask of a Pyomo model
├── errors.py            the errors CGE-Core raises
├── cli.py               the `cge` command
├── models/
│   ├── simple/          Hosoe simple CGE
│   ├── standard/        Hosoe standard CGE
│   ├── camcge/          Cameroon model and its data tables
│   └── ifpri/           IFPRI standard CGE
├── examples/            scripts that run the bundled models
└── experimental/
    ├── authoring.py     a model written as plain Python functions
    └── spec/            a model written as a Markdown file
```

## The files of a model

```text
models/standard/
├── calibration.py       one function per calibrated parameter
├── equations.py         one function per equation
├── model.py             every symbol declared once; closure; the StandardCGE class
└── sam.csv              the textbook social accounting matrix
```

The IFPRI folder has additional files for its data format (`data.py`, `inputs.py`, `schema.py`, `validation.py`, `synthetic.py`), its closure and recorded experiments (`closure.py`, `scenarios.py`), and step-by-step functions for checking it against published results (`replication.py`).

## Where to make a change

- **An equation or a calibration formula:** `cge_core/models/<model>/equations.py` or `calibration.py`.
- **A symbol, its meaning, or whether a scenario may change it:** `cge_core/models/<model>/model.py`.
- **The closure of a model:** `apply_closure` in `model.py`; for IFPRI, `closure.py`.
- **How benchmarks, scenarios and results behave:** `cge_core/workflow.py`.
- **How a solver is found or run:** `cge_core/solver.py`.
- **Reading and checking a SAM:** `cge_core/sam.py`.
- **A model written with functions or as Markdown:** `cge_core/experimental/`.

## Rules the code follows

1. **One equation, one function.** The function has the name the equation has in the published source, and its documentation states the equation in mathematics.
2. **A meaning is written once.** The `doc=` of a declaration in `model.py` is the only place where the meaning of a symbol is written. After changing one, run `python tools/symbol_lists.py`; it copies the meanings into the `where` lists of the equation functions. The tests fail if a list is out of date.
3. **Changeable means declared changeable.** A parameter is declared `mutable=True` exactly when a scenario may change it.
4. **The numbers are protected.** Tests compare each model with its published source: the textbook SAM and GAMS output for the Hosoe models, the 1987 paper for Cameroon, and the GAMS reference table for IFPRI. A change that moves a validated number is a change of the model and must be justified as one.

## Adding a model

Subclass `Economy` and define `build()` and `apply_closure(model)`. See {doc}`extension-contract` for what the workflow then provides, and `cge_core/models/simple/model.py` for the smallest complete example.

The usual interface is:

```python
from cge_core import StandardCGE

base = StandardCGE.example().solve()
scenario = base.scenario("Tariff abolition")
scenario.tariff("BRD", 0)
result = scenario.solve()
result.compare(base)
```
