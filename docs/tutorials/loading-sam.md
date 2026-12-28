# Loading your own SAM

A social accounting matrix (SAM) records a balanced set of payments between production,
factors, institutions, investment, government, and the rest of the world.

For a SAM using the canonical Hosoe account names:

```python
from cge_core import StandardCGE

economy = StandardCGE.from_sam("sam.csv")
base = economy.solve()
```

For a country-specific SAM, state the **economic roles** explicitly:

```python
economy = StandardCGE.from_sam(
    "country_sam.csv",
    factors=["LAB", "CAP"],
    household="HH",
    government="GOVT",
    investment="SAVINV",
    rest_of_world="ROW",
    indirect_tax="PTAX",
    tariff="TARIFF",
)
base = economy.solve()
```

`from_sam()` reads the accounting table and checks it: the table must be square, every cell must be a number, and every account must balance. A balanced SAM is necessary, but it does not by itself guarantee that every empirical SAM matches the Hosoe model's structural assumptions. Single flows may be zero; the totals that calibration divides by may not. [Using your own SAM](../own_sam.md) lists both groups.

The model is calibrated directly from the table. No intermediate files are written.

The price of one factor is fixed at 1 as the numeraire. The default is the factor labelled `LAB`. If your SAM has no factor with that label, name the numeraire yourself: `StandardCGE.from_sam("country_sam.csv", factors=["WORK", "CAP"], numeraire="WORK", ...)`.
