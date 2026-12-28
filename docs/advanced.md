# Advanced use

Most policy users will not need this page.

## The Pyomo model

A benchmark, a scenario and a result each give access to their Pyomo model:

```python
base.raw
scenario.raw
result.raw
```

Use `value()`, `summary()` and `compare()` for ordinary reading. They return the numbers as they were when the model was solved. Use `raw` when you need the model itself, for example to look at one equation. `scenario.raw` is the model that the scenario changes and solves. `result.raw` is a copy made when the scenario was solved, so it stays as it was.

```python
base.raw.eqpzs["BRD"].pprint()
```

## Building a model without solving it

```python
from cge_core import StandardCGE
from cge_core.pyomo_tools import degrees_of_freedom, equation_residuals

economy = StandardCGE.example()
model = economy.build()            # every variable at its base-year value
economy.apply_closure(model)       # numeraire fixed, redundant equation dropped

degrees_of_freedom(model)          # 0: as many unknowns as equations
equation_residuals(model)          # how far each equation is from holding
```

## Changing the closure

A closure states which variables are given. To exchange a given variable for a solved one, both must be variables of the model. Fix the first and release the second, so that the model keeps as many unknowns as equations:

```python
from cge_core import IFPRICGE

base = IFPRICGE.synthetic().solve()

scenario = base.scenario("fixed exchange rate")
scenario.set("EXR", None, 1.1)      # the exchange rate is now given
scenario.raw.FSAV.unfix()           # foreign saving is now solved by the model
result = scenario.solve()
```

`scenario.set()` on a variable fixes it. `scenario.unfix()` releases only a variable that the same scenario fixed, so releasing a variable that the closure of the model fixed is done on `scenario.raw`, as above. If the exchange leaves the model with more or fewer unknowns than equations, `scenario.solve()` reports it before the solver runs.

A quantity that a model declares as a parameter cannot become an unknown in this way. The standard model declares foreign saving as a parameter, for example. Such a change belongs in the model definition.

## IFPRI, step by step

`cge_core.models.ifpri` also offers the steps of the IFPRI model one at a time: read the data, calibrate, build, close, solve, and compare with reference values. See {doc}`IFPRI`.

## Choosing the solver

Ordinary use is:

```python
base = StandardCGE.example().solve()
```

A solver can be named, for example to reproduce a result exactly:

```python
base = StandardCGE.example().solve(solver="ipopt")
```

`cge doctor` shows which solver CGE-Core finds on your machine.
