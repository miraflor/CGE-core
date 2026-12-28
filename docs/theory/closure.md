# Closure, Numeraire and Walras' Law

A CGE model needs a **closure**: a statement of which variables are endogenous, which are fixed, and which equation determines each endogenous variable.

## Numeraire

Only relative prices matter in the model, so one price must be fixed as the numeraire.

The standard CGE example fixes the price of labour at 1:

```python
m.pf["LAB"].fix()
```

Another factor can be chosen with `StandardCGE.from_sam(path, numeraire="CAP")`.

## Checking that only relative prices matter

If the numeraire is doubled, every price must double and no quantity may change. This is the homogeneity test, a standard check of a CGE model. A failure means that an equation does not treat prices and amounts of money consistently.

```python
from cge_core import StandardCGE

base = StandardCGE.example().solve()
doubled = base.scenario("numeraire doubled")
doubled.set("pf", "LAB", 2)
table = doubled.solve().compare(base)

table[table["component"] == "Z"]     # output: unchanged, up to the tolerance of the solver
table[table["component"] == "pq"]    # prices: 100% higher
```

`compare` gives a warning here, because the two solutions do not measure prices in the same unit: the result holds `pf[LAB]` at 2, and `pf[LAB]` is 1 in the benchmark. The changes of prices in the table include that difference. The sentence of the warning is also in `table.attrs["normalization"]["warning"]`. The entries `reference` and `result` of the same mapping hold the numeraire of each solution.

There is no warning when a scenario fixes another price at the value that this price has in the reference. The IFPRI experiment `DEVAL` does this. It fixes the producer price index, where the benchmark fixes the consumer price index, and the producer price index has the same value in both solutions. Every change of a price in the table is then a change in relation to the producer price index.

## Walras' law

One market-clearing equation is redundant. If all other markets clear and every agent satisfies its budget constraint, the remaining market clears automatically.

After the numeraire is fixed, the standard model has one equation more than it has unknowns. The closure of the model therefore drops one market-clearing equation, the one of the numeraire factor:

```python
m.eqpf["LAB"].deactivate()
```

This makes the nonlinear system square for Ipopt. Both statements are in `apply_closure` of `cge_core/models/standard/model.py`.

The dropped market is not ignored economically: it should still clear at the solution. CGE-Core's regression tests check this consistency condition.

## Follow this block

- **Economic interpretation:** this page
- **Scalar degree-of-freedom accounting:** {doc}`../MODEL`
- **Workflow implementation:** {doc}`../workflow`
- **System architecture:** {doc}`../architecture`
