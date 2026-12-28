"""The example economy of the IFPRI model that is part of CGE-Core.

The official IFPRI test data may not be passed on with this package.  This
small economy was written for CGE-Core and takes no number from those data.
With it, an installed copy and the automatic tests can calibrate and solve
the IFPRI model without the official file.

The economy has one activity, ``A``, and three commodities.  ``C`` is produced
at home, sold at home, exported and imported.  ``CEXP`` is produced only for
export, and ``CIMP`` is only imported.  One household, ``HH``, and the
government receive the income of labour and capital.  A tariff on imports of
``C`` is collected through the account ``TAXM``.
"""
from pathlib import Path
from types import MappingProxyType

from .schema import (
    IfpriCalibrationInputs,
    IfpriDataset,
    IfpriElasticities,
    IfpriFactorQuantities,
    IfpriHomeConsumption,
    IfpriSam,
    IfpriSets,
    IfpriTaxData,
)
from .validation import validate_dataset


def _frozen(values):
    """Return a copy of a mapping that cannot be changed, so the example data stay as written."""
    return MappingProxyType(dict(values))


def build_synthetic_ifpri_dataset() -> IfpriDataset:
    """Return the example economy as a checked ``IfpriDataset``."""
    accounts = (
        "A", "C", "CIMP", "CEXP", "LAB", "CAP", "HH", "GOV",
        "S-I", "DSTK", "TAXM", "ROW",
    )
    sets = IfpriSets(
        accounts=accounts,
        activities=("A",), agricultural_activities=(),
        commodities=("C", "CIMP", "CEXP"), agricultural_commodities=(),
        domestic_transaction_accounts=(), export_transaction_accounts=(),
        import_transaction_accounts=(), factors=("LAB", "CAP"),
        labor_factors=("LAB",), land_factors=(), capital_factors=("CAP",),
        institutions=("HH", "GOV", "ROW"),
        domestic_institutions=("HH", "GOV"),
        domestic_nongovernment_institutions=("HH",),
        enterprises=(), households=("HH",),
    )
    # The SAM: (row, column) is the payment of the column account to the row account.
    sam_values = _frozen({
        # The activity sells its two products ...
        ("A", "C"): 90.0, ("A", "CEXP"): 10.0,
        # ... and pays for its intermediate input and its factors.
        ("C", "A"): 20.0, ("LAB", "A"): 40.0, ("CAP", "A"): 40.0,
        # The household consumes and saves.
        ("C", "HH"): 55.0, ("CIMP", "HH"): 5.0, ("S-I", "HH"): 10.0,
        # Factor income goes to the household and to the government.
        ("HH", "LAB"): 35.0, ("GOV", "LAB"): 5.0,
        ("HH", "CAP"): 35.0, ("GOV", "CAP"): 5.0,
        # The government consumes and saves.
        ("C", "GOV"): 10.0, ("S-I", "GOV"): 0.7,
        # The tariff on imports of C is paid into TAXM, which pays the government.
        ("GOV", "TAXM"): 0.7, ("TAXM", "C"): 0.7,
        # Imports, exports and foreign saving.
        ("ROW", "C"): 7.0, ("ROW", "CIMP"): 15.0,
        ("C", "ROW"): 10.0, ("CEXP", "ROW"): 10.0,
        # Investment is paid from saving.
        ("S-I", "ROW"): 2.0, ("C", "S-I"): 2.7,
        ("CIMP", "S-I"): 10.0,
    })
    sam = IfpriSam(
        table_name="SYNTHETIC_SAM", accounts=accounts, values=sam_values, scale=1.0
    )
    elasticities = IfpriElasticities(
        armington=_frozen({"C": 2.0, "CIMP": 2.0, "CEXP": 2.0}),
        transformation=_frozen({"C": 2.0, "CIMP": 2.0, "CEXP": 2.0}),
        factor_substitution=_frozen({"A": 2.0}),
        top_level_substitution=_frozen({"A": 1.0}),
        output_aggregation=_frozen({"C": 2.0, "CIMP": 2.0, "CEXP": 2.0}),
        market_expenditure=_frozen({
            ("C", "HH"): 1.0, ("CIMP", "HH"): 1.0, ("CEXP", "HH"): 1.0,
        }),
        home_expenditure=_frozen({
            ("A", "C", "HH"): 1.0,
            ("A", "CIMP", "HH"): 1.0,
            ("A", "CEXP", "HH"): 1.0,
        }),
        frisch=_frozen({"HH": -2.0}),
    )
    # Zero means that no quantity is stated: calibration then takes the
    # payments of the SAM as the quantities of the factors.
    factor_quantities = IfpriFactorQuantities(
        supply=_frozen({"LAB": 0.0, "CAP": 0.0}),
        demand=_frozen({("LAB", "A"): 0.0, ("CAP", "A"): 0.0}),
    )
    # The household consumes none of its own output.
    home_consumption = IfpriHomeConsumption(value_shares=_frozen({}))
    taxes = IfpriTaxData(
        source_accounts=MappingProxyType({"IMPTAX": "TAXM"}),
        payments=_frozen({("IMPTAX", "C"): 0.7}),
    )
    dataset = IfpriDataset(
        source_path=Path(__file__).resolve(),
        sets=sets,
        sam=sam,
        inputs=IfpriCalibrationInputs(
            elasticities=elasticities,
            factor_quantities=factor_quantities,
            home_consumption=home_consumption,
            taxes=taxes,
        ),
    )
    validate_dataset(dataset)
    return dataset
