# Reading CGE-Core if you know OG-Core

CGE-Core follows several documentation conventions familiar from
[OG-Core](https://github.com/PSLmodels/OG-Core) (DeBacker & Evans), including
calibrated-parameter transparency and a strict separation of *model algebra*
from *solution workflow*. The two frameworks nevertheless solve structurally
different problems. This note maps one onto the other so an OG-Core reader can
orient quickly.

## What kind of model this is

| | OG-Core | CGE-Core |
| --- | --- | --- |
| Model class | Dynamic overlapping-generations, general equilibrium | Static, single-period computable general equilibrium |
| Reference | DeBacker & Evans, *OG-Core* theory docs | Hosoe, Gasawa & Hashimoto (2010), Ch. 3–6 |
| Households | Many age cohorts, lifetime optimization | One representative household, Cobb-Douglas utility |
| Firms | CES production, dynamic capital accumulation | Cobb-Douglas value added + Leontief intermediates; Armington/CET trade |
| Government | Rich tax functions (`tax.py`), debt dynamics | Flat direct tax, production tax, tariff; savings-driven closure |
| Solution | Steady state (`SS.py`) + transition path (`TPI.py`) via fixed-point iteration | One square nonlinear system solved simultaneously by IPOPT |
| Data anchor | Calibrated `Specifications` object | A balanced social accounting matrix (SAM) |

The deeper difference is computational. OG-Core computes equilibrium by
iterating on aggregates until household and firm behavior is consistent with
prices. CGE-Core hands a square simultaneous equilibrium system to a nonlinear
solver. Walras' law therefore appears concretely in the Hosoe models as a
closure requirement: one redundant market-clearing equation is removed and
one price is chosen as numeraire.

## Public workflow mapping

| OG-Core role | OG-Core interface | CGE-Core public interface |
| --- | --- | --- |
| Model specification | `Specifications` plus model modules | `StandardCGE` / `SimpleCGE`, built from a SAM |
| Benchmark solution | `SS.run_SS(p)` | `economy.solve()` |
| Reform specification | `Specifications.update_specifications(...)` | `benchmark.scenario(...)` then `Scenario.set(...)` |
| Counterfactual solution | `SS.run_SS(...)` or transition machinery | `Scenario.solve()` |
| Read outputs | dictionaries / output utilities | `Equilibrium.value(...)`, `Result.value(...)`, `Result.objective` |
| Compare reform with reference | output tables / plots | `Result.compare(benchmark)` |
| Data helpers | `utils.py` and calibration inputs | `cge_core.sam` |

## Workflow correspondence

OG-Core:

```python
p = Specifications()
p.update_specifications(reform)
ss_output = SS.run_SS(p)
```

CGE-Core:

```python
from cge_core import StandardCGE

benchmark = StandardCGE.from_sam("sam.csv").solve()

scenario = benchmark.scenario("tariff abolition")
scenario.set("taum", "BRD", 0.0)

result = scenario.solve()
comparison = result.compare(benchmark)
```

Two conventions are worth flagging because they have no direct OG-Core
analogue. Both are part of the closure that each model defines:

1. **Numeraire.** All prices are relative. The standard Hosoe model fixes the
   price of labour at 1. Another factor can be chosen with `numeraire="CAP"`.
2. **Redundant market equation.** Walras' law makes one market-clearing
   equation redundant. The model drops the market equation of the numeraire
   factor, so that the solved system is square.

The test suite also checks the dropped market after solution as an
internal-consistency test, loosely analogous to resource-constraint checks on
OG-Core output.

## Where the code is

The workflow above is `cge_core/workflow.py`. Each model is a folder under
`cge_core/models/` with one file of calibration formulas, one file of
equations and one file that declares every symbol. `benchmark.raw` gives the
Pyomo model.

## Docstring conventions

Every calibration formula and every equation is a function of its own, with
a docstring in the style of OG-Core: a sentence, the mathematics, and the
meaning of each symbol.

```python
def eqF(m, h, i):
    r"""Demand of sector i for factor h.

    A cost-minimising sector pays each factor the share beta of the value of
    its value added.

    .. math::
        F_{h,i} = \frac{\beta_{h,i} \, p^y_i \, Y_i}{p^f_h}

    where::

        F     input of factor h in sector i
        beta  cost share of factor h in the value added of sector i
        py    price of the value added of sector i
        Y     value added of sector i
        pf    price of factor h
    """
    return m.F[h, i] == m.beta[h, i] * m.py[i] * m.Y[i] / m.pf[h]
```

The function name (`eqF`) is the name of the equation in the GAMS Model
Library source (`stdcge.gms`, SEQ=276), so each equation can be checked
against the published program; `docs/MODEL.md` collects the full equation
table.
