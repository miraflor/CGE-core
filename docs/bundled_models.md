# Choose a bundled model

CGE-Core gives four model families the same workflow while keeping their different economics: each model has its own data, equations and closure.

| Model | Best used for | Important boundary |
|---|---|---|
| `SimpleCGE` | learning factor/commodity equilibrium | no government, trade, intermediates |
| `StandardCGE` | static sectoral tax, tariff, world-price and endowment experiments | representative household, static model |
| `CamCGE` | reproduction of the published Cameroon model and its experiments | historical replication, not a generic country template |
| `IFPRICGE` | richer institutions and explicit macro-closure scenarios | public synthetic data and official-source evidence remain separate |

## SimpleCGE

```python
from cge_core import SimpleCGE
base = SimpleCGE.example().solve()
```

## StandardCGE

```python
from cge_core import StandardCGE
base = StandardCGE.example().solve()
```

The Hosoe Standard model includes intermediate inputs, factor demand, a representative household, government, production taxes, tariffs, Armington imports, CET exports, saving and investment.

## CamCGE

```python
from cge_core import CamCGE
base = CamCGE.example().solve()
```

CAMCGE has its own closure: the saving rate `mps` is fixed, so saving determines investment, and the current account equation `caeq` is the redundant one.

## IFPRICGE

```python
from cge_core import IFPRICGE
base = IFPRICGE.synthetic().solve()
```

Named scenarios include `TARCUT1`, `TARCUT2`, `FSAVINCR`, `PWMINCR`, and `DEVAL`. Some of them change the macro closure as well as a parameter, so each is defined in full in `cge_core/models/ifpri/scenarios.py`. `base.experiment("TARCUT1")` applies the experiment of that name.
