# CGE-Core ↔ GAMS workflow crosswalk

This page helps a GAMS user find the CGE-Core counterpart of each step. It does not require Python to imitate GAMS.

| CGE-Core | GAMS idiom | What CGE-Core does for you |
|---|---|---|
| `StandardCGE.example()` or `StandardCGE.from_sam(path)` | sets, data, parameters and equations declared before `solve` | Reads the SAM and holds the model definition. |
| `economy.solve()` | `pf.fx("LAB") = 1;`, one market equation left out, first `solve` | Applies the closure of the model, solves the benchmark that reproduces the SAM, and returns it as an `Equilibrium`. |
| `Equilibrium` | benchmark `.l` levels kept in report parameters | Keeps the benchmark unchanged, whatever is done later. |
| `benchmark.scenario("tariff abolition")` | start of an experiment block | Creates an independent copy to change. |
| `scenario.set("taum", "BRD", 0)` | parameter assignment; for a variable, `.fx` | Applies a shock. |
| `scenario.unfix("epsilon")` | release a variable fixed earlier in the experiment | Releases a variable that this scenario fixed. |
| `result = scenario.solve()` | second `solve` | Solves the counterfactual and returns its numbers as a `Result`. |
| `result.value("Z", "BRD")` | `Z.l("BRD")` | Reads a solved level. |
| `result.compare(benchmark)` | report table written by hand | Computes differences (this result minus reference) and percentage changes. |
| several `Scenario` objects at once | no direct equivalent in a serial script | Each scenario is its own copy, so experiments do not affect each other. |

An equation of the GAMS program has the same name in CGE-Core. `eqF` of `stdcge.gms` is the function `eqF` in `cge_core/models/standard/equations.py`.

## Words

- **benchmark**: the static equilibrium that reproduces the SAM;
- **scenario / counterfactual / experiment**: a static solve after a change, starting from the benchmark;
- **baseline**: kept for a reference path over time in dynamic models, not used for the static benchmark.
