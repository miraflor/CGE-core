# Extension contract

This page states what another package may rely on when it uses CGE-Core. The contract is small on purpose. It is the workflow of benchmark, scenario and result, used without reading the internal state of those objects.

## Scope

```python
from cge_core import Economy, Equilibrium, Scenario, Result
from cge_core import SimpleCGE, StandardCGE, CamCGE, IFPRICGE
```

The contract applies to every model that is a subclass of `Economy`: the four bundled models and models of your own.

## Contract at a glance

```text
Economy
    |
    +-- solve()
            |
            v
       Equilibrium
          |  \
          |   +-- value(...)
          |   +-- objective
          |   +-- summary()
          |
          +-- scenario(name)
                  |
                  v
              Scenario
                |
                +-- set(...)  undo(...)  unfix(...)
                +-- solve()
                        |
                        v
                     Result
                       |
                       +-- value(...)
                       +-- objective
                       +-- summary()
                       +-- compare(...)
```

Another package can do this repeatedly:

```python
scenario.set("taum", "BRD", 0.0)
first = scenario.solve()

scenario.set("taum", "MLK", 0.0)
second = scenario.solve()
```

`first` keeps the numbers of the first solve after the same `Scenario` is changed and solved again.

## What is guaranteed

### 1. An economy can be solved any number of times

```python
economy = StandardCGE.example()
benchmark = economy.solve()
```

Each call to `solve()` builds a new model and returns a new `Equilibrium`. Two benchmarks of the same economy do not share state.

### 2. A benchmark can be read without Pyomo

```python
wage = benchmark.value("pf", "LAB")
utility = benchmark.objective
```

`value()` reads variables and parameters as they were when the model was solved.

### 3. A scenario is an independent copy

```python
scenario = benchmark.scenario("tariff reform")
```

Creating or changing a scenario does not change the benchmark. Several scenarios of one benchmark can exist at the same time.

### 4. A scenario accepts permitted changes

```python
scenario.set("taum", "BRD", 0.0)
```

For a changeable parameter, `set()` gives it the new value. For a variable, `set()` fixes the variable at the value. A parameter that calibration computes cannot be changed; the attempt raises `ComponentError`.

### 5. Solve, read, change, solve again

```python
result1 = scenario.solve()
x1 = result1.value("Z", "BRD")

scenario.set("taum", "MLK", 0.0)
result2 = scenario.solve()
x2 = result2.value("Z", "BRD")
```

Repeated `set()` -> `solve()` cycles are part of the contract. Previously returned `Result` objects remain unchanged.

### 6. Solved states can be compared

```python
changes = result2.compare(benchmark)
```

`Result.compare(reference)` accepts an `Equilibrium` or a `Result` of the same model. The direction is always:

```text
this result - reference
```

The table has the columns `component`, `index_1` (and further index columns as the model needs), `reference_value`, `value`, `difference` and `pct_change`. The percentage change is `NaN` where the reference value is zero or negligibly small. The same four numbers for the objective are in `DataFrame.attrs["objective"]`. `DataFrame.attrs["normalization"]` holds the numeraire of the reference and of the result, and the sentence of the warning that `compare` gives when the two do not measure prices in the same unit.

### 7. A model of your own takes part by two methods

```python
class MyModel(Economy):
    def build(self):
        ...                 # return a Pyomo model at its base-year values

    def apply_closure(self, model):
        ...                 # fix the given variables, drop the redundant equation
```

Everything on this page then applies to `MyModel`.

## Public boundary

| Name | Status |
|---|---|
| `cge_core.Economy` | part of the contract |
| `cge_core.Equilibrium` | part of the contract |
| `cge_core.Scenario` | part of the contract |
| `cge_core.Result` | part of the contract |
| `cge_core.SimpleCGE`, `StandardCGE`, `CamCGE`, `IFPRICGE` | part of the contract |
| `cge_core.sam` | public helper |
| the `.raw` Pyomo model | available for inspection; its content can change between versions |
| attributes whose name starts with `_`, and `Equilibrium.state` / `Result.state` | internal |

## What the contract leaves out

- a general object for exchanging one closure for another;
- registration of solvers or plug-ins;
- saving a solved model to a file and loading it again;
- models that step through time.

`Scenario.unfix()` releases a variable that the same scenario fixed with `set()`. It does not release a variable fixed by the closure of the model. Changing the closure of a model is done in the model, not through a scenario.

## Changes from v0.8.0

Until v0.8.0 this page described a different spelling: `CGE(model=StdCGE(), data=example_data("stdcge"))` followed by `solve_benchmark(numeraire=("pf", "LAB"), redundant=("eqpf", "LAB"))`. That spelling was removed. The objects it returned are the same as now.

```python
# until v0.8.0
from cge_core import CGE, example_data
from cge_core.models import StdCGE

benchmark = CGE(model=StdCGE(), data=example_data("stdcge")).solve_benchmark(
    numeraire=("pf", "LAB"), redundant=("eqpf", "LAB"))

# now
from cge_core import StandardCGE

benchmark = StandardCGE.example().solve()
```

The numeraire is chosen with `StandardCGE.from_sam(path, numeraire="CAP")`. The model drops the market equation of the same factor.

The tests in `tests/test_workflow.py` check every guarantee on this page.
