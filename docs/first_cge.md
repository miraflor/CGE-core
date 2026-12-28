# Your first CGE

A computable general equilibrium model is a simultaneous system. Production, household demand, intermediate input demand, trade, taxes, saving, factor markets, commodity markets, and accounting identities must be mutually consistent at one set of prices and quantities.

The bundled `StandardCGE` is the small open-economy model associated with Hosoe, Gasawa and Hashimoto.

```python
from cge_core import StandardCGE

base = StandardCGE.example().solve()
base.summary()
```

## What the benchmark means

The benchmark is the equilibrium to which the model is calibrated. It is not a forecast. The SAM supplies the observed base-year accounting flows; calibration recovers the parameters that make those flows satisfy the model at the benchmark.

Read quantities and prices directly:

```python
base.value("Z", "BRD")      # gross output
base.value("M", "BRD")      # imports
base.value("E", "BRD")      # exports
base.value("Xp", "BRD")     # household consumption
base.value("pq", "BRD")     # composite-good price
base.value("pf", "LAB")     # labor-factor price / numeraire
```

## Closure is part of the model

A CGE needs a numeraire price and, because of Walras' law, one redundant market-clearing condition is omitted. The bundled model declares its closure, so you do not have to state it before the first solve.

```python
base.closure
```

`base.closure` is one sentence that names the variables the model treats as given. The closure remains an economic assumption of the model. Its exact steps are the lines of `apply_closure` in `cge_core/models/standard/model.py`.

## The next step

A policy experiment starts from this protected benchmark, creates an independent scenario, changes an admissible exogenous assumption, solves the full system again, and compares the new equilibrium with the benchmark.
