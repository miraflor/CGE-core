# Modelling workflow

## The steps

Every bundled model is used in the same way:

```text
choose a model
    ↓
solve the benchmark
    ↓
create a scenario
    ↓
apply a shock, or a recorded experiment
    ↓
solve the counterfactual
    ↓
read and compare results
```

Example:

```python
from cge_core import StandardCGE

base = StandardCGE.example().solve()

scenario = base.scenario("Tariff cut")
scenario.tariff("BRD", change=-0.50)

result = scenario.solve()
result.compare(base)
```

The IFPRI model has recorded experiments. Run one with `experiment`. `scenario` only gives a label to a scenario of your own, and it refuses the name of a recorded experiment:

```python
from cge_core import IFPRICGE

base = IFPRICGE.synthetic().solve()
result = base.experiment("TARCUT1").solve()
```

All models run through the same code, `cge_core/workflow.py`.

## Why solve the benchmark first?

Calibration computes the parameters of the model from the base-year data. Solving the benchmark confirms that the model reproduces those data. The benchmark is then the state with which a counterfactual is compared.

## Why is a scenario a copy?

An experiment must not change the benchmark or another experiment. `base.scenario(name)` therefore copies the solved benchmark model. Several scenarios of one benchmark can exist at the same time, and each starts from the benchmark solution.

## Closure

The closure states which variables are given and which equation Walras' law makes redundant. Each model defines its own closure in the method `apply_closure` of its `model.py`:

- `SimpleCGE` and `StandardCGE` fix the price of one factor (the numeraire, labour by default) and drop the market equation of that factor.
- `CamCGE` fixes the saving rate of households and drops the current account equation.
- `IFPRICGE` fixes the consumer price index, foreign saving, investment and government consumption. It keeps every equation and lets the solver make the saving-investment imbalance as small as possible. See `cge_core/models/ifpri/closure.py`.

`base.closure` gives the closure of a solved model in one sentence.

## Results

A `Result` holds the numbers of a successful solve. They do not change if the scenario is changed and solved again. Use `value()`, `summary()` and `compare()` to read them. `.raw` gives the Pyomo model when you need it.

`compare()` warns when the two solutions do not measure prices in the same unit, for example after a change of the numeraire. {doc}`theory/closure` explains this.
