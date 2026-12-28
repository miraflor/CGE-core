"""Checks that IFPRI input data describe an economy the model can be calibrated to.

:func:`validate_dataset` runs every check.  The first check that fails raises
``IfpriDataError`` with a message naming the item at fault.
"""
import math

from cge_core.errors import DataValidationError


class IfpriDataError(DataValidationError):
    """An IFPRI source file is missing, or its content cannot be used."""


def validate_dataset(dataset, balance_tolerance=1e-7):
    """Check the source file, the sets, the SAM and the calibration inputs."""
    require_source_file(dataset.source_path)
    validate_sets(dataset.sets)
    validate_sam(dataset.sam, dataset.sets.accounts, balance_tolerance)
    validate_inputs(dataset.inputs, dataset.sets, dataset.sam)


def require_source_file(path):
    """Return ``path`` if it is an existing file; otherwise raise ``IfpriDataError``."""
    if not path.exists():
        raise IfpriDataError(f"IFPRI data file not found: {path}")
    if not path.is_file():
        raise IfpriDataError(f"IFPRI data path is not a file: {path}")
    return path


# --------------------------------------------------------------------------
# Sets
# --------------------------------------------------------------------------

def validate_sets(sets):
    """Check that no set repeats a member and that every subset lies in its parent.

    The names in the messages (``AC``, ``A``, ``CTD`` ...) are the set names
    of the IFPRI data file.
    """
    fields = {
        "AC": sets.accounts,
        "A": sets.activities,
        "AAGR": sets.agricultural_activities,
        "C": sets.commodities,
        "CAGR": sets.agricultural_commodities,
        "CTD": sets.domestic_transaction_accounts,
        "CTE": sets.export_transaction_accounts,
        "CTM": sets.import_transaction_accounts,
        "F": sets.factors,
        "FLAB": sets.labor_factors,
        "FLND": sets.land_factors,
        "FCAP": sets.capital_factors,
        "INS": sets.institutions,
        "INSD": sets.domestic_institutions,
        "INSDNG": sets.domestic_nongovernment_institutions,
        "EN": sets.enterprises,
        "H": sets.households,
    }
    for name, members in fields.items():
        _require_unique(name, members)

    for name in ("AC", "A", "C", "F"):
        if not fields[name]:
            raise IfpriDataError(f"Set {name} is empty.")

    for name, parent in (
        ("A", "AC"), ("AAGR", "A"), ("C", "AC"), ("CAGR", "C"),
        ("CTD", "AC"), ("CTE", "AC"), ("CTM", "AC"),
        ("F", "AC"), ("FLAB", "F"), ("FLND", "F"), ("FCAP", "F"),
        ("INS", "AC"), ("INSD", "INS"), ("INSDNG", "INSD"),
        ("EN", "INSDNG"), ("H", "INSDNG"),
    ):
        _require_subset(name, fields[name], parent, fields[parent])


def _require_unique(name, members):
    """Raise ``IfpriDataError`` if a member appears twice in the set ``name``."""
    duplicates = sorted({member for member in members if members.count(member) > 1})
    if duplicates:
        raise IfpriDataError(f"Set {name} contains duplicate members: {duplicates}")


def _require_subset(name, members, parent_name, parent):
    """Raise ``IfpriDataError`` unless every member of the set ``name`` is in its parent set."""
    missing = sorted(set(members) - set(parent))
    if missing:
        raise IfpriDataError(
            f"Set {name} contains members not present in {parent_name}: {missing}"
        )


# --------------------------------------------------------------------------
# Social accounting matrix
# --------------------------------------------------------------------------

def validate_sam(sam, declared_accounts, balance_tolerance=1e-7):
    """Check the accounts and cells of the SAM, and that every account balances."""
    if not math.isfinite(balance_tolerance) or balance_tolerance < 0.0:
        raise IfpriDataError("SAM balance tolerance must be finite and nonnegative.")
    _check_sam_accounts(sam, declared_accounts)
    _check_sam_cells(sam)
    max_gap = sam.max_abs_imbalance()
    if max_gap > balance_tolerance:
        raise IfpriDataError(
            "SAM is not balanced within tolerance: "
            f"max absolute imbalance={max_gap:.12g}, "
            f"tolerance={balance_tolerance:.12g}."
        )


def _check_sam_accounts(sam, declared_accounts):
    """The SAM has accounts, each of them once, and all of them declared in the set ``AC``."""
    if not sam.accounts:
        raise IfpriDataError("The parsed SAM has no active accounts.")
    if len(set(sam.accounts)) != len(sam.accounts):
        raise IfpriDataError("The parsed SAM account list contains duplicates.")
    undeclared = sorted(set(sam.accounts) - set(declared_accounts))
    if undeclared:
        raise IfpriDataError(
            f"SAM accounts not declared in set AC: {undeclared}"
        )


def _check_sam_cells(sam):
    """Every cell of the SAM lies between two of its accounts and holds a finite number."""
    account_set = set(sam.accounts)
    for (row, column), value in sam.values.items():
        if row not in account_set or column not in account_set:
            raise IfpriDataError(
                f"SAM cell ({row}, {column}) lies outside the active SAM accounts."
            )
        if not math.isfinite(value):
            raise IfpriDataError(
                f"SAM cell ({row}, {column}) is not finite: {value!r}"
            )


# --------------------------------------------------------------------------
# Calibration inputs
# --------------------------------------------------------------------------

def validate_inputs(inputs, sets, sam, tolerance=1e-10):
    """Check elasticities, home consumption shares, factor quantities and tax data."""
    if not math.isfinite(tolerance) or tolerance < 0.0:
        raise IfpriDataError("Input tolerance must be finite and nonnegative.")
    _check_elasticities(inputs.elasticities, sets)
    _check_home_shares(inputs.home_consumption.value_shares, sets, sam, tolerance)
    _check_factor_quantities(inputs.factor_quantities, sets)
    _check_tax_data(inputs.taxes, sam)


def _check_elasticities(e, sets):
    """Every elasticity is given for its whole set, is finite, and has the right sign."""
    _check_elasticity_coverage(e, sets)
    _check_elasticity_signs(e)


def _check_elasticity_coverage(e, sets):
    """Each table of elasticities has one finite number for every member of its set."""
    expected_c = set(sets.commodities)
    expected_a = set(sets.activities)
    expected_h = set(sets.households)
    for name, mapping, expected in (
        ("armington", e.armington, expected_c),
        ("transformation", e.transformation, expected_c),
        ("factor_substitution", e.factor_substitution, expected_a),
        ("top_level_substitution", e.top_level_substitution, expected_a),
        ("output_aggregation", e.output_aggregation, expected_c),
        ("frisch", e.frisch, expected_h),
    ):
        if set(mapping) != expected:
            raise IfpriDataError(f"{name} coverage does not match its declared set.")
        _require_finite(name, mapping)

    # The expenditure elasticities of the LES have one entry for each
    # commodity and household, and for home consumption also for each activity.
    expected_market = {(c, h) for c in sets.commodities for h in sets.households}
    if set(e.market_expenditure) != expected_market:
        raise IfpriDataError("Market LES elasticity coverage is incomplete.")
    expected_home = {
        (a, c, h)
        for a in sets.activities
        for c in sets.commodities
        for h in sets.households
    }
    if set(e.home_expenditure) != expected_home:
        raise IfpriDataError("Home LES elasticity coverage is incomplete.")
    _require_finite("market_expenditure", e.market_expenditure)
    _require_finite("home_expenditure", e.home_expenditure)


def _check_elasticity_signs(e):
    """Each elasticity has the sign that its function needs.

    The trade elasticities may be zero.  The elasticities of the production
    functions and of household demand must be positive, and the Frisch
    parameter must be negative.
    """
    _require_nonnegative("Armington elasticity", e.armington)
    _require_nonnegative("Transformation elasticity", e.transformation)
    _require_positive("Factor-substitution elasticity", e.factor_substitution)
    _require_positive("Top-level substitution elasticity", e.top_level_substitution)
    _require_positive("Output-aggregation elasticity", e.output_aggregation)
    _require_positive("Market expenditure elasticity", e.market_expenditure)
    _require_positive("Home expenditure elasticity", e.home_expenditure)
    if any(value >= 0.0 for value in e.frisch.values()):
        raise IfpriDataError("Frisch parameters must be negative.")


def _check_home_shares(home_shares, sets, sam, tolerance):
    """Home consumption shares lie in [0, 1] and sum to 1 wherever home consumption exists.

    ``SHRHOME`` is the name of the table of these shares in the IFPRI data file.
    """
    _require_finite("home_share", home_shares)
    _check_home_share_keys(home_shares, sets)
    if any(value < -tolerance or value > 1.0 + tolerance
           for value in home_shares.values()):
        raise IfpriDataError("SHRHOME shares must lie between zero and one.")
    _check_home_share_sums(home_shares, sets, sam, tolerance)


def _check_home_share_keys(home_shares, sets):
    """Every share is given for an activity, a commodity and a household, in this order."""
    activities, commodities, households = (
        set(sets.activities), set(sets.commodities), set(sets.households))
    invalid_home_keys = [
        key
        for key in home_shares
        if not isinstance(key, tuple)
        or len(key) != 3
        or key[0] not in activities
        or key[1] not in commodities
        or key[2] not in households
    ]
    if invalid_home_keys:
        raise IfpriDataError(
            f"SHRHOME contains keys outside A x C x H: {invalid_home_keys}"
        )


def _check_home_share_sums(home_shares, sets, sam, tolerance):
    """The shares of an activity and a household sum to 1, or to 0 without home consumption.

    The SAM records home consumption as a payment of the household to the
    activity.  The shares divide that payment among the commodities.
    """
    for activity in sets.activities:
        for household in sets.households:
            home_value = sam.value(activity, household)
            shares = sum(
                home_shares.get(
                    (activity, commodity, household), 0.0
                )
                for commodity in sets.commodities
            )
            if home_value != 0.0 and abs(shares - 1.0) > tolerance:
                raise IfpriDataError(
                    f"SHRHOME shares for ({activity}, {household}) sum to "
                    f"{shares:.12g}, not one."
                )
            if home_value == 0.0 and abs(shares) > tolerance:
                raise IfpriDataError(
                    f"SHRHOME has shares for inactive pair ({activity}, {household})."
                )


def _check_factor_quantities(quantities, sets):
    """Physical factor quantities are given for every factor and activity, and are not negative."""
    if set(quantities.supply) != set(sets.factors):
        raise IfpriDataError("Physical factor-supply coverage is incomplete.")
    expected_demand = {(f, a) for f in sets.factors for a in sets.activities}
    if set(quantities.demand) != expected_demand:
        raise IfpriDataError("Physical factor-demand coverage is incomplete.")
    _require_finite("factor_supply", quantities.supply)
    _require_finite("factor_demand", quantities.demand)
    _require_nonnegative("Physical factor supply", quantities.supply)
    _require_nonnegative("Physical factor demand", quantities.demand)


def _check_tax_data(taxes, sam):
    """Every tax is collected by an account of the SAM and paid by accounts of the SAM.

    ``TAXPAR`` is the name of the table of tax payments in the IFPRI data file.
    """
    for tax_type, source in taxes.source_accounts.items():
        if source not in sam.accounts:
            raise IfpriDataError(
                f"Tax type {tax_type} refers to missing SAM account {source}."
            )
    unknown_tax_types = sorted(
        {tax_type for tax_type, _ in taxes.payments}
        - set(taxes.source_accounts)
    )
    if unknown_tax_types:
        raise IfpriDataError(
            f"Tax payments use unmapped tax types: {unknown_tax_types}"
        )
    unknown_tax_accounts = sorted(
        {account for _, account in taxes.payments}
        - set(sam.accounts)
    )
    if unknown_tax_accounts:
        raise IfpriDataError(
            f"Tax payments refer to missing SAM accounts: {unknown_tax_accounts}"
        )
    _require_finite("tax_payment", taxes.payments)


def _require_finite(name, values):
    """Raise ``IfpriDataError`` if any value is infinite or not a number."""
    for key, value in values.items():
        if not math.isfinite(value):
            raise IfpriDataError(f"{name}{key!r} is not finite: {value!r}")


def _require_nonnegative(name, values):
    """Raise ``IfpriDataError`` if any value is negative."""
    if any(value < 0.0 for value in values.values()):
        raise IfpriDataError(f"{name} values must be nonnegative.")


def _require_positive(name, values):
    """Raise ``IfpriDataError`` if any value is zero or negative."""
    if any(value <= 0.0 for value in values.values()):
        raise IfpriDataError(f"{name} values must be strictly positive.")
