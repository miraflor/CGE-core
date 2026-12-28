"""Solve the IFPRI test economy and compare every variable with the GAMS results.

The base case and each recorded experiment are solved from a starting point
moved away from the answer, then compared with the reference table.

You supply two things that are not part of an installed CGE-Core:

* the IFPRI data file ``test.dat``: set ``IFPRI_SOURCE_DIR`` to its folder;
* the reference table ``full_precision_targets.csv``, which is in the source
  repository under ``validation/gams/ifpri_standard/reference/``.

    python -m cge_core.examples.ifpri_replication [path/to/full_precision_targets.csv]

Without an argument, the script reads the table from the source repository
that this file belongs to.
"""
import sys
from pathlib import Path

from cge_core.models.ifpri import (
    IFPRI_POLICY_SCENARIOS,
    IfpriDataError,
    build_ifpri_base_solve_model,
    build_ifpri_scenario_model,
    calibrate_ifpri_benchmark,
    compare_ifpri_model_to_reference,
    load_ifpri_reference_targets,
    load_ifpri_test_data,
    perturb_ifpri_start,
    solve_ifpri_base,
)

REFERENCE_IN_REPOSITORY = (
    Path(__file__).resolve().parents[2]
    / "validation" / "gams" / "ifpri_standard" / "reference" / "full_precision_targets.csv"
)


def report(label, model, solve_report, reference):
    """Print how one solved model compares with the reference table."""
    comparison = compare_ifpri_model_to_reference(
        model, load_ifpri_reference_targets(reference, "NLP", label))
    print(f"Scenario: {label}")
    print(f"  Solver: {solve_report.solver}")
    print(f"  Termination: {solve_report.termination_condition}")
    print(f"  Degrees of freedom: {solve_report.degrees_of_freedom}")
    print(f"  Maximum equation residual: {solve_report.max_abs_equation_residual:.12g}")
    print(f"  Compared GAMS values: {comparison.compared_values}")
    print("  Maximum absolute GAMS difference: "
          f"{comparison.max_abs_difference:.12g} ({comparison.worst_absolute})")
    print("  Maximum relative GAMS difference: "
          f"{comparison.max_relative_difference:.12g} ({comparison.worst_relative})")


def main(arguments=None):
    """Solve the base case and every experiment, and print each comparison.  Return 0 on success."""
    arguments = sys.argv[1:] if arguments is None else arguments
    reference = Path(arguments[0]) if arguments else REFERENCE_IN_REPOSITORY
    if not reference.is_file():
        print(f"Reference table not found: {reference}")
        return 1
    try:
        dataset = load_ifpri_test_data()
    except IfpriDataError as exc:
        print(f"IFPRI data error: {exc}")
        return 1
    calibration = calibrate_ifpri_benchmark(dataset)

    model = build_ifpri_base_solve_model(dataset, calibration)
    perturb_ifpri_start(model, 1.02)
    report("BASE", model, solve_ifpri_base(model), reference)

    for scenario in IFPRI_POLICY_SCENARIOS:
        model = build_ifpri_scenario_model(dataset, scenario, calibration)
        perturb_ifpri_start(model, 1.01)
        report(scenario.value, model, solve_ifpri_base(model), reference)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
