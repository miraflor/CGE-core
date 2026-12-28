"""The IFPRI standard CGE model (Lofgren, Harris and Robinson 2002).

``IFPRICGE`` runs the model through the common workflow.  The other names
are the separate steps: read the data, calibrate, build, close, solve, and
compare with reference values.
"""
from .calibration import calibrate_ifpri_benchmark, validate_ifpri_calibration
from .closure import apply_ifpri_base_closure, ifpri_degrees_of_freedom
from .data import load_ifpri_test_data, parse_ifpri_test_dat, resolve_ifpri_source
from .model import (
    IFPRICGE,
    IfpriResidualReport,
    build_ifpri_benchmark_model,
    ifpri_benchmark_residuals,
    summarize_ifpri_benchmark_residuals,
    validate_ifpri_benchmark_model,
)
from .replication import (
    IfpriReferenceComparison,
    IfpriSolveReport,
    build_ifpri_base_solve_model,
    build_ifpri_scenario_model,
    compare_ifpri_model_to_reference,
    load_ifpri_reference_targets,
    perturb_ifpri_start,
    solve_ifpri_base,
    solve_ifpri_scenario,
)
from .scenarios import (
    IFPRI_POLICY_SCENARIOS,
    IFPRI_SCENARIO_DESCRIPTIONS,
    IfpriScenario,
    apply_ifpri_scenario,
    normalize_ifpri_scenario,
)
from .schema import (
    IfpriBenchmarkCalibration,
    IfpriBenchmarkPrices,
    IfpriBenchmarkQuantities,
    IfpriCalibrationInputs,
    IfpriDataset,
    IfpriElasticities,
    IfpriFactorQuantities,
    IfpriHomeConsumption,
    IfpriInstitutionCalibration,
    IfpriLesCalibration,
    IfpriProductionCalibration,
    IfpriSam,
    IfpriSets,
    IfpriSystemCalibration,
    IfpriTaxCalibration,
    IfpriTaxData,
)
from .synthetic import build_synthetic_ifpri_dataset
from .validation import (
    IfpriDataError,
    validate_dataset,
    validate_inputs,
    validate_sam,
    validate_sets,
)

__all__ = [
    "IFPRICGE", "IFPRI_POLICY_SCENARIOS", "IFPRI_SCENARIO_DESCRIPTIONS",
    "IfpriBenchmarkCalibration", "IfpriBenchmarkPrices", "IfpriBenchmarkQuantities",
    "IfpriCalibrationInputs", "IfpriDataError", "IfpriDataset", "IfpriElasticities",
    "IfpriFactorQuantities", "IfpriHomeConsumption", "IfpriInstitutionCalibration",
    "IfpriLesCalibration", "IfpriProductionCalibration", "IfpriReferenceComparison",
    "IfpriResidualReport", "IfpriSam", "IfpriScenario", "IfpriSets", "IfpriSolveReport",
    "IfpriSystemCalibration", "IfpriTaxCalibration", "IfpriTaxData",
    "apply_ifpri_base_closure", "apply_ifpri_scenario", "build_ifpri_base_solve_model",
    "build_ifpri_benchmark_model", "build_ifpri_scenario_model",
    "build_synthetic_ifpri_dataset", "calibrate_ifpri_benchmark",
    "compare_ifpri_model_to_reference", "ifpri_benchmark_residuals",
    "ifpri_degrees_of_freedom", "load_ifpri_reference_targets", "load_ifpri_test_data",
    "normalize_ifpri_scenario", "parse_ifpri_test_dat", "perturb_ifpri_start",
    "resolve_ifpri_source", "solve_ifpri_base", "solve_ifpri_scenario",
    "summarize_ifpri_benchmark_residuals", "validate_dataset",
    "validate_ifpri_benchmark_model", "validate_ifpri_calibration", "validate_inputs",
    "validate_sam", "validate_sets",
]
