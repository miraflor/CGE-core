"""Read a social accounting matrix and check that a model can use it.

A social accounting matrix (SAM) is a square table of an economy's payments in
one year.  Every account (a good, a factor, the household, the government ...)
appears once as a row and once as a column.  The cell in row ``r`` and column
``c`` is the amount account ``c`` pays to account ``r``.  Because every payment
is someone's receipt, each account's row total equals its column total.

The file format is a CSV whose first row and first column hold the account
labels::

    U,BRD,MLK,CAP,LAB,HOH
    BRD,0,0,0,0,15
    MLK,0,0,0,0,35
    CAP,5,20,0,0,0
    LAB,10,15,0,0,0
    HOH,0,0,25,25,0
"""
import csv
import math
from pathlib import Path

import pandas as pd

from cge_core.errors import DataValidationError

#: Largest accepted difference between an account's row and column totals,
#: relative to the size of those totals.
BALANCE_TOLERANCE = 1e-8


def read_sam(path, tolerance=BALANCE_TOLERANCE):
    """Read a SAM from a CSV file and return it as a checked table.

    Returns a ``pandas.DataFrame`` indexed by account label on both axes, so
    ``table.at["LAB", "BRD"]`` is the payment of sector BRD to labour.

    Raises ``DataValidationError`` if the file is not a square table of finite
    numbers with matching, unique labels, or if any account does not balance.
    """
    path = Path(path)
    rows = _nonblank_rows(path)
    columns, row_names = _account_labels(rows)
    matrix = [
        _numeric_row(row_name, cells, columns)
        for row_name, cells in zip(row_names, (row[1:] for row in rows[1:]))
    ]
    table = pd.DataFrame(matrix, index=row_names, columns=columns, dtype=float)
    check_balanced(table, tolerance)
    return table


def _nonblank_rows(path):
    """Return the rows of the CSV file, ignoring completely blank lines."""
    try:
        with path.open(newline="", encoding="utf-8-sig") as handle:
            rows = [row for row in csv.reader(handle) if any(cell.strip() for cell in row)]
    except OSError as exc:
        raise DataValidationError(f"Could not read SAM file: {path}") from exc
    if len(rows) < 2 or len(rows[0]) < 2:
        raise DataValidationError(f"SAM file is empty or malformed: {path}")
    return rows


def _account_labels(rows):
    """Return (column labels, row labels) after checking they describe a square table."""
    columns = [cell.strip() for cell in rows[0][1:]]
    row_names = [row[0].strip() for row in rows[1:]]
    _check_labels(row_names, columns)
    if any(len(row) != len(columns) + 1 for row in rows[1:]):
        raise DataValidationError("Every SAM row must have the same number of cells.")
    return columns, row_names


def _check_labels(row_labels, column_labels):
    """Raise ``DataValidationError`` unless rows and columns have the same unique labels.

    Every account appears once as a row and once as a column, so the two
    lists must name the same accounts, each of them once.
    """
    for label in (*row_labels, *column_labels):
        if not isinstance(label, str):
            raise DataValidationError(f"SAM account label {label!r} is not text.")
    if not all(label.strip() for label in (*row_labels, *column_labels)):
        raise DataValidationError("SAM account labels cannot be empty.")
    if len(set(column_labels)) != len(column_labels) or len(set(row_labels)) != len(row_labels):
        raise DataValidationError("SAM row and column labels must be unique.")
    if set(row_labels) != set(column_labels):
        raise DataValidationError(
            "SAM must be square with the same account labels on rows and columns."
        )


def _numeric_row(row_name, cells, columns):
    """Return one row of the table as floats, naming the cell that is not a number."""
    numbers = []
    for column_name, cell in zip(columns, cells):
        try:
            amount = float(cell)
        except ValueError as exc:
            raise DataValidationError(
                f"SAM[{row_name},{column_name}] is not numeric: {cell!r}"
            ) from exc
        if not math.isfinite(amount):
            raise DataValidationError(f"SAM[{row_name},{column_name}] is not finite.")
        numbers.append(amount)
    return numbers


def check_balanced(table, tolerance=BALANCE_TOLERANCE):
    """Raise ``DataValidationError`` unless every account's receipts equal its payments.

    An unbalanced SAM cannot be reproduced by any equilibrium, so it is
    rejected before a model is built from it.  The imbalance of an account is
    measured relative to the size of its totals, so the same tolerance suits a
    SAM in units and a SAM in billions.

    The table itself is checked first, because a table that a program builds
    can have the faults that ``read_sam`` finds in a file: labels that do not
    match, or cells that are not finite numbers.
    """
    _check_is_a_table(table)
    _check_labels(list(table.index), list(table.columns))
    tolerance = _checked_tolerance(tolerance)
    for account in table.index:
        for column, amount in table.loc[account].items():
            _check_cell(account, column, amount)

    receipts = {account: sum(float(x) for x in table.loc[account, :]) for account in table.index}
    payments = {account: sum(float(x) for x in table.loc[:, account]) for account in table.index}
    imbalance = {account: receipts[account] - payments[account] for account in table.index}
    # Finite cells can still add up to more than a floating-point number holds.
    totals = (*receipts.values(), *payments.values(), *imbalance.values())
    if not all(math.isfinite(total) for total in totals):
        raise DataValidationError("SAM totals or imbalances are not finite.")

    relative = {
        account: abs(imbalance[account])
        / max(1.0, abs(receipts[account]), abs(payments[account]))
        for account in table.index
    }
    worst = max(relative, key=relative.get)
    if relative[worst] > tolerance:
        raise DataValidationError(
            f"SAM is not balanced: account {worst!r} has row minus column total "
            f"{imbalance[worst]:.12g} (relative imbalance {relative[worst]:.12g})."
        )


def _check_is_a_table(table):
    """Raise ``DataValidationError`` unless ``table`` is a DataFrame with at least one account."""
    if not isinstance(table, pd.DataFrame):
        raise DataValidationError(
            f"A SAM must be a pandas DataFrame; got {type(table).__name__}.")
    if table.empty:
        raise DataValidationError("The SAM is empty.")


def _checked_tolerance(tolerance):
    """Return the balance tolerance as a float, or raise ``DataValidationError``.

    It must be a finite number that is zero or larger.
    """
    message = f"The SAM tolerance must be a finite number, zero or larger; got {tolerance!r}."
    try:
        tolerance = float(tolerance)
    except (TypeError, ValueError) as exc:
        raise DataValidationError(message) from exc
    if not math.isfinite(tolerance) or tolerance < 0:
        raise DataValidationError(message)
    return tolerance


def _check_cell(row, column, amount):
    """Raise ``DataValidationError`` unless one cell of the table is a finite number."""
    if not isinstance(amount, (int, float)) and not pd.api.types.is_number(amount):
        raise DataValidationError(f"SAM[{row},{column}] is not numeric.")
    try:
        finite = math.isfinite(amount)
    except (TypeError, ValueError, OverflowError):
        # A complex number, or an integer too large for a floating-point number.
        finite = False
    if not finite:
        raise DataValidationError(f"SAM[{row},{column}] is not finite.")


def split_accounts(table, factors, institutions):
    """Sort the accounts of a SAM into goods and factors.

    The caller names the factor accounts and the institutional accounts
    (household, government, tax accounts ...).  Every remaining account is a
    good.  Returns ``(goods, factors)``, both in the order of the SAM's rows.

    Raises ``DataValidationError`` if a named account is missing, is named
    twice, or if no goods remain.
    """
    factors, institutions = list(factors), list(institutions)
    if any(not isinstance(label, str) or not label.strip() for label in factors + institutions):
        raise DataValidationError("Account labels must be non-empty strings.")
    if len(set(factors)) != len(factors):
        raise DataValidationError("Factor account labels must be unique.")
    if len(set(institutions)) != len(institutions):
        raise DataValidationError(
            "Institutional account labels must be unique; one SAM account cannot "
            "fill two economic roles."
        )
    accounts = list(table.index)
    missing = [label for label in factors + institutions if label not in accounts]
    if missing:
        raise DataValidationError(
            f"Accounts named but not present in the SAM: {missing}. "
            f"SAM accounts are: {accounts}."
        )
    overlap = set(factors) & set(institutions)
    if overlap:
        raise DataValidationError(
            f"Accounts listed as both factor and institution: {sorted(overlap)}."
        )
    goods = [label for label in accounts if label not in factors and label not in institutions]
    if not goods:
        raise DataValidationError(
            "No goods accounts remain after removing factors and institutions."
        )
    return goods, [label for label in accounts if label in factors]


def cells(table):
    """Return the SAM as ``{(row, column): amount}``, the form a Pyomo parameter takes."""
    return {(row, column): float(table.at[row, column])
            for row in table.index for column in table.columns}
