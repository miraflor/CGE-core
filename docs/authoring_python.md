# Build your own model in Python

CGE-Core does not require model authors to inherit from a framework class.

Create a normal Python module:

```python
from pyomo.environ import ConcreteModel, Constraint, Param, Set, Var

model_name = "MyCGE"
benchmark_only = {"sam0"}
shockable = {"tax", "endowment"}


def build_model(data):
    m = ConcreteModel()
    # declare sets, data, parameters, variables and equations
    return m


def apply_default_closure(model):
    # explicitly fix the numeraire / exogenous closure variables
    # and deactivate the model's redundant equation if applicable
    ...
```

Use it:

```python
from cge_core.experimental.authoring import model_from_module

economy = model_from_module("my_model.py", data=my_data)
base = economy.solve()
scenario = base.scenario("Policy")
scenario.set("tax", "AGR", 0.0)
result = scenario.solve()
```

The author writes **sets, calibration, variables, equations, closure, and what a scenario may change**. The objects returned are the same `Equilibrium`, `Scenario` and `Result` as for the bundled models.

See `examples/custom_python_model/model.py` for a complete tiny equilibrium.


## Shockability declaration

`shockable` is optional. If it is omitted, a scenario may change every variable and every parameter that Pyomo allows to change (`mutable=True`), except the names listed in `benchmark_only`. If it is declared, it is an allow-list. In particular, `shockable = set()` intentionally means that **nothing is shockable**.
