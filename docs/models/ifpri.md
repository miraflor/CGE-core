# IFPRI Standard CGE

The IFPRI model has richer institutions than the Hosoe models: several households, enterprises, home consumption, trade and transport margins, and a choice of macro closures.

Without the official data, use the invented example economy that is part of CGE-Core:

```python
from cge_core import IFPRICGE

base = IFPRICGE.synthetic().solve()
result = base.experiment("TARCUT1").solve()
result.compare(base)
```

`TARCUT1` is one of five recorded experiments. Some of them change the closure as well as a parameter, so each is written out in full in `cge_core/models/ifpri/scenarios.py`. A shock of your own is applied as in the other models. World prices and tax rates can be changed:

```python
reform = base.scenario("lower tariff on C")
reform.tariff("C", change=-0.25)
result = reform.solve()
```

## Flows that the base year does not have

A commodity that is not exported in the base year has no export equation. The model holds its export quantity `QE` at zero, and a scenario cannot give it a value: `set("QE", "CIMP", 0.5)` is refused, with a message that says why. The same holds for every quantity and price that belongs to a flow which the base year does not have, for example imports `QM`, domestic sales `QD`, intermediate inputs `QINT`, household demand `QH` and transfers between institutions `TRII`. To introduce such a flow, put it in the data and build the model again.

The import price `PM` of a commodity that is not imported is held at 1, the value that the published results show for it. A scenario cannot give it another value.

Government demand `QG` and investment demand `QINV` are the exception. A commodity can have a domestic market (it is then in the set `CQ`) although the government does not buy it in the base year. The market balance and the equation for government expenditure include this demand all the same, so a scenario may give it a value. In the example economy, `CIMP` is imported, and the government does not buy it:

```python
reform = base.scenario("new government consumption")
reform.set("QG", "CIMP", 0.5)
result = reform.solve()
```

Imports of `CIMP` rise from 15.000 to 15.430, and government expenditure rises from 10.000 to 10.496.

The rule for `QINV` is the same. Such a demand has these limits:

- It cannot be negative.
- It stays at the value that the scenario gives. The model has no demand equation for it, so it does not follow the scaling factors `GADJ` and `IADJ`.
- A commodity without a domestic market, for example one that is only exported, cannot receive a government or an investment demand.

## Direct-tax adjustment

The base closure fixes `DTINS` at zero, but no active equation uses it. A scenario cannot change it under that closure. The recorded experiment `TARCUT2` activates the equation for the common change in direct-tax rates, fixes government saving and lets `DTINS` adjust. To give `DTINS` a value of your own under that closure, release government saving on `scenario.raw` first so the model stays square. CGE-Core does not change the closure for you.

Replication with the official IFPRI data is a separate matter, because that data is not part of CGE-Core. See {doc}`../ifpri_cleanroom` and {doc}`../IFPRI`.
