# Models and workflow

## The four models

```python
from cge_core import SimpleCGE, StandardCGE, CamCGE, IFPRICGE
```

All four are used in the same way: solve a benchmark, create a scenario, change it, solve it, compare.

### SimpleCGE

```python
base = SimpleCGE.example().solve()
scenario = base.scenario("More labor")
scenario.endowment("LAB", change=0.10)
result = scenario.solve()
```

### StandardCGE

```python
base = StandardCGE.example().solve()
scenario = base.scenario("Tariff abolition")
scenario.tariff("BRD", 0)
result = scenario.solve()
```

`StandardCGE.from_sam(...)` builds the model from a balanced SAM in one CSV file. Its keyword arguments name the accounts of that SAM which play each role.

### CamCGE

```python
base = CamCGE.example().solve()
scenario = base.scenario("Oil windfall")
scenario.set("fsav", None, 500)
result = scenario.solve()
```

### IFPRICGE

```python
base = IFPRICGE.synthetic().solve()
result = base.experiment("TARCUT1").solve()
```

`TARCUT1` is one of the recorded experiments of the IFPRI model. See {doc}`ifpri`.

```{eval-rst}
.. autoclass:: cge_core.SimpleCGE
   :members: example, from_sam

.. autoclass:: cge_core.StandardCGE
   :members: example, from_sam

.. autoclass:: cge_core.CamCGE
   :members: example, from_data

.. autoclass:: cge_core.IFPRICGE
   :members: synthetic, from_official_source
```

## The workflow

```{eval-rst}
.. automodule:: cge_core.workflow
   :members: Economy, Equilibrium, Scenario, Result
   :member-order: bysource
```
