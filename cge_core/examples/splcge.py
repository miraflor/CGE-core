"""The simple CGE model: solve the benchmark and print output, consumption and utility.

    python -m cge_core.examples.splcge
"""
from cge_core import SimpleCGE

GOODS = ("BRD", "MLK")


def main(solver=None):
    """Solve the benchmark and print its main numbers."""
    benchmark = SimpleCGE.example(solver=solver).solve()
    print("Using solver: %s" % benchmark.summary()["solver"][0])

    print("\n=== BENCHMARK EQUILIBRIUM ===")
    for good in GOODS:
        print("  Z[%s]  = %7.4f" % (good, benchmark.value("Z", good)))
    for good in GOODS:
        print("  X[%s]  = %7.4f" % (good, benchmark.value("X", good)))
    print("  Utility = %7.4f" % benchmark.objective)
    return benchmark


if __name__ == "__main__":
    main()
