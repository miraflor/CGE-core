r"""The standard CGE model: abolish import tariffs, abolish production taxes, compare.

The steps are those of every CGE-Core model: solve the benchmark, copy it into
a scenario, change something, solve, compare.

    python -m cge_core.examples.stdcge
"""
from math import prod

from cge_core import StandardCGE

GOODS = ("BRD", "MLK")


def equivalent_variation(benchmark, result):
    r"""Return the gain in household welfare, measured in money at benchmark prices.

    This is the Hicksian equivalent variation.  The household's utility is
    Cobb-Douglas, so the spending needed to reach utility U at benchmark
    prices (all equal to 1) is proportional to U:

    .. math::
        EV = \frac{U_1 - U_0}{\prod_i \alpha_i^{\alpha_i}}

    where::

        U_0    utility at the benchmark (the objective of the model)
        U_1    utility in the scenario
        alpha  share of good i in household spending
    """
    scale = prod(benchmark.value("alpha", good) ** benchmark.value("alpha", good)
                 for good in GOODS)
    return result.objective / scale - benchmark.objective / scale


def main(solver=None):
    """Solve the benchmark and the two experiments, and print the comparisons."""
    benchmark = StandardCGE.example(solver=solver).solve()
    print("Using solver: %s" % benchmark.summary()["solver"][0])

    # The two scenarios are separate copies of the benchmark.
    no_tariffs = benchmark.scenario("abolish import tariffs")
    no_production_taxes = benchmark.scenario("abolish production taxes")
    for good in GOODS:
        no_tariffs.tariff(good, 0)
        no_production_taxes.production_tax(good, 0)
    tariff_result = no_tariffs.solve()
    production_tax_result = no_production_taxes.solve()

    print("\n=== EXPERIMENT 1: ABOLISH IMPORT TARIFFS ===")
    print(tariff_result.compare(benchmark).to_string(index=False))
    print("\n=== EXPERIMENT 2: ABOLISH PRODUCTION TAXES ===")
    print(production_tax_result.compare(benchmark).to_string(index=False))

    print("\n=== WELFARE (Hicksian Equivalent Variation) ===")
    print("Abolish tariffs:          EV = %+.4f"
          % equivalent_variation(benchmark, tariff_result))
    print("Abolish production taxes: EV = %+.4f"
          % equivalent_variation(benchmark, production_tax_result))
    return benchmark, tariff_result, production_tax_result


if __name__ == "__main__":
    main()
