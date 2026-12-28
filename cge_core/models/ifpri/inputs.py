"""Read from an IFPRI data file what calibration needs besides the SAM.

These are the elasticities, the shares that divide home consumption among
commodities, the quantities of factors, and the account of the SAM that
collects each tax.  The file gives them in three forms::

     PRODELAS(A)  = 0.7;                    one number for a whole set

    TABLE LESELAS1(C,H)  ...                a table with a number in every cell
                HURB      HRUR
    CAGR1       0.8       0.7
    ;

     TAXPAR('IMPTAX',C) = SAM('TAR',C);     the account that collects a tax

``data.py`` removes the comments of the file before this module reads it,
and reads the sets and the SAM itself.
"""
import re
from itertools import product

from .schema import (
    IfpriCalibrationInputs,
    IfpriElasticities,
    IfpriFactorQuantities,
    IfpriHomeConsumption,
    IfpriSam,
    IfpriSets,
    IfpriTaxData,
)
from .validation import IfpriDataError

#: How a number is written in the data file: ``5``, ``-1.8``, ``.5``, ``1e-3``.
NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?"

#: The tax types that the file must connect to an account of the SAM.
_TAX_TYPES = {"INSTAX", "FACTAX", "IMPTAX", "EXPTAX", "VATAX", "ACTTAX", "COMTAX"}


def parse_calibration_inputs(
    clean_text: str, sets: IfpriSets, sam: IfpriSam
) -> IfpriCalibrationInputs:
    """Return the ``IfpriCalibrationInputs`` that the data file states.

    ``clean_text`` is the text of the file without its comments.  ``sets``
    and ``sam`` are the sets and the SAM read from the same file.
    """
    # Numbers that the file gives once for a whole set.  They are read in a
    # fixed order, so that the first one missing is the one reported.
    sigma_q = _trade_elasticity(clean_text, "SIGMAQ")
    sigma_t = _trade_elasticity(clean_text, "SIGMAT")
    factor_sigma = _uniform_assignment(clean_text, "PRODELAS", "A")
    top_sigma = _uniform_assignment(clean_text, "PRODELAS2", "A")
    output_sigma = _uniform_assignment(clean_text, "ELASAC", "C")
    frisch = _uniform_assignment(clean_text, "FRISCH", "H")
    home_elasticity = _uniform_assignment(clean_text, "LESELAS2", "A,C,H")
    stated_factor_demand = _uniform_assignment(clean_text, "QFBASE", "F,A")

    # Tables with one column for each household.
    households, market_elasticity = _dense_two_dimensional_table(clean_text, "LESELAS1")
    _check_household_columns("LESELAS1", households, sets)
    households, home_shares = _home_share_table(clean_text, "SHRHOME")
    _check_household_columns("SHRHOME", households, sets)

    A, C, F, H = sets.activities, sets.commodities, sets.factors, sets.households
    return IfpriCalibrationInputs(
        elasticities=IfpriElasticities(
            # A trade elasticity applies to a commodity that is traded; the others get zero.
            armington={c: sigma_q if sam.value("ROW", c) != 0.0 else 0.0 for c in C},
            transformation={c: sigma_t if sam.value(c, "ROW") != 0.0 else 0.0 for c in C},
            factor_substitution=_same_for_all(A, factor_sigma),
            top_level_substitution=_same_for_all(A, top_sigma),
            output_aggregation=_same_for_all(C, output_sigma),
            market_expenditure={(c, h): market_elasticity[(c, h)] for c in C for h in H},
            home_expenditure=_same_for_all(product(A, C, H), home_elasticity),
            frisch=_same_for_all(H, frisch),
        ),
        # The file states no supply of factors.  Zero means "not stated":
        # calibration then takes the payments in the SAM as quantities.
        factor_quantities=IfpriFactorQuantities(
            supply=_same_for_all(F, 0.0),
            demand=_same_for_all(product(F, A), stated_factor_demand),
        ),
        home_consumption=IfpriHomeConsumption(value_shares=home_shares),
        taxes=_tax_data(clean_text, sets, sam),
    )


def _same_for_all(members, value):
    """Return ``{member: value}`` for every member: the file gives one number for all."""
    return {member: value for member in members}


# --------------------------------------------------------------------------
# One number for a whole set
# --------------------------------------------------------------------------

def _uniform_assignment(clean_text, name, domain):
    """Return the number of an assignment such as ``PRODELAS(A) = 0.8;``."""
    match = re.search(
        rf"(?mi)^\s*{re.escape(name)}\s*\(\s*{re.escape(domain)}\s*\)"
        rf"\s*=\s*({NUMBER})\s*;",
        clean_text,
    )
    if match is None:
        raise IfpriDataError(
            f"Required assignment {name}({domain}) was not found."
        )
    return float(match.group(1))


def _trade_elasticity(clean_text, elasticity_name):
    """Return the number of an assignment such as ``TRADELAS(C,'SIGMAQ')$CM(C) = 1.8;``.

    The file gives the two trade elasticities with a condition, written
    after the dollar sign: the number applies to the traded commodities.
    ``parse_calibration_inputs`` applies the condition from the SAM.
    """
    match = re.search(
        rf"(?mi)^\s*TRADELAS\s*\(\s*C\s*,\s*'{re.escape(elasticity_name)}'\s*\)"
        rf"[^=]*=\s*({NUMBER})\s*;",
        clean_text,
    )
    if match is None:
        raise IfpriDataError(
            f"Required TRADELAS value {elasticity_name} was not found."
        )
    return float(match.group(1))


# --------------------------------------------------------------------------
# Tables with a number in every cell
# --------------------------------------------------------------------------

def _dense_two_dimensional_table(clean_text, table_name):
    """Return the column headings and the cells of a table with a number in every cell.

    The cells are ``{(row, column): number}``.  Every row must have one
    number for each heading, so the numbers are matched to the headings by
    their position in the line.
    """
    lines = _table_lines(clean_text, table_name)
    headers = tuple(lines[0].split())
    values = {}
    for line in lines[1:]:
        tokens = line.split()
        if not tokens:
            continue
        row = tokens[0]
        numeric = tokens[1:]
        if len(numeric) != len(headers):
            raise IfpriDataError(
                f"Table {table_name} row {row} has {len(numeric)} values; "
                f"expected {len(headers)}."
            )
        for column, raw in zip(headers, numeric):
            try:
                values[(row, column)] = float(raw)
            except ValueError as exc:
                raise IfpriDataError(
                    f"Non-numeric value {raw!r} in table {table_name}."
                ) from exc
    return headers, values


def _home_share_table(clean_text, table_name):
    """Return the headings and the cells of ``SHRHOME``, keyed (activity, commodity, household).

    A row of this table is labelled with an activity and a commodity, joined
    by a full stop: ``AAGR1.CAGR1``.
    """
    headers, two_dimensional = _dense_two_dimensional_table(clean_text, table_name)
    values = {}
    for (row, household), value in two_dimensional.items():
        if "." not in row:
            raise IfpriDataError(
                f"Table {table_name} row {row!r} is not activity.commodity."
            )
        activity, commodity = row.split(".", 1)
        values[(activity, commodity, household)] = value
    return headers, values


def _table_lines(clean_text, table_name):
    """Return the lines of a table that are not blank, the line of headings first.

    The table ends at a line that holds only a semicolon.  It also ends at
    a line that starts with a star, or with ``TABLE``, ``PARAMETER``, ``SET``
    or ``DISPLAY``: the next statement of the file.
    """
    declaration = re.search(
        rf"(?mi)^\s*TABLE\s+{re.escape(table_name)}\s*\([^)]*\)[^\n]*\n",
        clean_text,
    )
    if declaration is None:
        raise IfpriDataError(f"Required table {table_name} was not found.")

    lines = []
    data_started = False
    for line in clean_text[declaration.end():].splitlines():
        stripped = line.strip()
        if stripped == ";":
            break
        if data_started and line.startswith("*"):
            break
        if data_started and re.match(
                r"(?i)^\s*(?:TABLE|PARAMETERS?|SETS?|DISPLAY)\b", line):
            break
        if stripped:
            data_started = True
            lines.append(line)
    if not lines:
        raise IfpriDataError(f"Table {table_name} has no data rows.")
    return lines


def _check_household_columns(table_name, columns, sets):
    """Raise ``IfpriDataError`` unless the columns of a table are the households."""
    if set(columns) != set(sets.households):
        raise IfpriDataError(
            f"{table_name} household columns do not match set H: "
            f"columns={list(columns)}, H={list(sets.households)}."
        )


# --------------------------------------------------------------------------
# Taxes
# --------------------------------------------------------------------------

def _tax_data(clean_text, sets, sam):
    """Return the account that collects each tax, and what every account paid of it.

    The payments are cells of the SAM: the row of the tax account, and the
    column of the account that pays.
    """
    sources = _tax_sources(clean_text)
    payments = {}
    for tax, (source, domain) in sources.items():
        for account in _domain_members(sets, domain):
            payments[(tax, account)] = sam.value(source, account)
    return IfpriTaxData(
        source_accounts={tax: source for tax, (source, _) in sources.items()},
        payments=payments,
    )


def _tax_sources(clean_text):
    """Return ``{tax type: (account of the SAM that collects it, set of the payers)}``.

    The file states this in assignments such as
    ``TAXPAR('IMPTAX',C) = SAM('TAR',C);``: the import tax is collected by
    the account ``TAR`` and paid by the commodities ``C``.
    """
    assignment = re.compile(
        r"(?mi)^\s*TAXPAR\s*\(\s*'(?P<tax>[A-Z]+)'\s*,\s*(?P<domain>[A-Z]+)\s*\)"
        r"\s*=\s*SAM\s*\(\s*'(?P<source>[^']+)'\s*,\s*(?P=domain)\s*\)\s*;"
    )
    result = {
        match.group("tax"): (match.group("source"), match.group("domain"))
        for match in assignment.finditer(clean_text)
    }
    missing = sorted(_TAX_TYPES - set(result))
    if missing:
        raise IfpriDataError(f"Missing TAXPAR mappings: {missing}")
    return result


def _domain_members(sets, domain):
    """Return the members of the set that pays a tax, by the name the file uses for the set."""
    domains = {
        "INSD": sets.domestic_institutions,
        "F": sets.factors,
        "C": sets.commodities,
        "A": sets.activities,
    }
    try:
        return domains[domain]
    except KeyError as exc:
        raise IfpriDataError(f"Unsupported TAXPAR domain {domain!r}.") from exc
