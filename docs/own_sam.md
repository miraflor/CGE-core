# Bring your own SAM

A **social accounting matrix (SAM)** is a square accounting table. Rows record receipts and columns record expenditures. For every account, total receipts and total expenditures must balance.

`StandardCGE.from_sam()` reads one balanced SAM from a CSV file and builds the Hosoe Standard model from it.

## Canonical account labels

The bundled economy uses:

- factors: `CAP`, `LAB`
- household: `HOH`
- government: `GOV`
- saving/investment: `INV`
- rest of world: `EXT`
- indirect/production tax: `IDT`
- tariff: `TRF`

With those labels:

```python
from cge_core import StandardCGE

economy = StandardCGE.from_sam("sam.csv")
base = economy.solve()
```

## Country-specific labels

State economic roles explicitly instead of relying on naming heuristics:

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
```

The price of one factor is fixed at 1 as the numeraire. By default this is the factor labelled `LAB`. If your SAM has no account with that label, name the factor:

```python
economy = StandardCGE.from_sam(
    "country_sam.csv",
    factors=["WORK", "CAPITAL"],
    numeraire="WORK",
    household="HH",
    government="GOVT",
    investment="SAVINV",
    rest_of_world="ROW",
    indirect_tax="PTAX",
    tariff="TARIFF",
)
```

CGE-Core checks square structure, numeric/finite entries, unique labels, and accounting balance, then derives the goods set from accounts that are neither declared factors nor institutions.

## Zeros in your SAM

A balanced SAM is not automatically a valid base year for this model. The model computes most flows as a fixed share of an income or of an output, and calibration divides by some totals.

A flow may be zero where the model can simply leave it out. A sector may use none of one factor or none of one good. The household, the government or investment may buy none of one good. The direct tax, household saving or government saving may be absent. Such a flow is fixed at zero, and `set()` refuses to give it a value. To introduce it, put it in the SAM and build the model again. It is exactly zero in every result, and `compare()` shows its percentage change as NaN.

These amounts must be positive, because a parameter is divided by them: the value added and output of every sector, the imports and exports of every good, the endowment of every factor, household expenditure, government expenditure, government revenue and total saving. The textbook model has no non-traded goods. A SAM without one of these amounts, or with a negative flow, is refused with a message that names it.

## Units

Choose the unit of the SAM so that its numbers are neither very small nor very large. The variables of the model have a lower bound of 0.00001 (0.001 in `SimpleCGE`). A positive flow near that bound cannot be reproduced, and the solve stops with `Infeasible solution`. Very large numbers make the solver fail to converge; with the textbook example this happens when the flows exceed about one billion. Measuring in millions or billions of currency units usually gives numbers of a suitable size.

After every solve, CGE-Core checks the solution and the accounting identity that the closure leaves out. A residual passes when it is at most `1e-6 + 1e-8 × size`, where `size` is the largest term of the equation. The second part of this limit grows with the numbers of the SAM. The first part does not. So the check depends on the unit of the SAM: with very small numbers the fixed part `1e-6` is large compared with the flows, and the check is weaker. If a solution fails the check, look at the data, or choose another unit for the SAM. Do not widen the tolerances until an inconsistent solution passes.
