"""Read an IFPRI Standard CGE data file: its sets and its social accounting matrix.

CGE-Core does not contain the official IFPRI data.  A user who has the file
``test.dat`` names its folder, in the environment variable
``IFPRI_SOURCE_DIR`` or as an argument, and this module reads it.  The file is
written for GAMS.  GAMS is not run: the parts that the model needs are read
as text.  Those parts look like this::

    SETS
     A(AC)  activities                 a set: its name, then its members
     /                                 between two slashes, one member on
     AAGR      agriculture             each line; text after a member is
     ANAGR     other activities        an explanation and is ignored
     /

    TABLE TESTSAM(AC,ACP)              a table: a line of column headings,
               AAGR     ANAGR          then one line for each row; a number
    CAGR                   50          ends where its column heading ends
    LAB          62        55
     +         CAGR       LAB          a line with "+" starts more columns
    HH                     117
    ;                                  a semicolon ends the table

     SAM(AC,ACP) = 0.1*TESTSAM(AC,ACP);    a scale for the whole table

    * a comment line                   ignored, like everything between
    $ontext ... $offtext               $ontext and $offtext

``inputs.py`` reads the other parts of the file: the elasticities, the home
consumption shares and the accounts that collect each tax.
"""
import os
import re
from pathlib import Path
from typing import Optional, Union

from .inputs import NUMBER, parse_calibration_inputs
from .schema import IfpriDataset, IfpriSam, IfpriSets
from .validation import IfpriDataError, require_source_file, validate_dataset

#: The sets that are read from the file, and the name each has in ``IfpriSets``.
_SETS = {
    "AC": "accounts",
    "A": "activities",
    "AAGR": "agricultural_activities",
    "C": "commodities",
    "CAGR": "agricultural_commodities",
    "CTD": "domestic_transaction_accounts",
    "CTE": "export_transaction_accounts",
    "CTM": "import_transaction_accounts",
    "F": "factors",
    "FLAB": "labor_factors",
    "FLND": "land_factors",
    "FCAP": "capital_factors",
    "INS": "institutions",
    "INSD": "domestic_institutions",
    "INSDNG": "domestic_nongovernment_institutions",
    "EN": "enterprises",
    "H": "households",
}

#: The table that holds the social accounting matrix, and the label of its totals.
_SAM_TABLE = "TESTSAM"
_TOTAL = "TOTAL"

#: A number in a table may end this many characters away from the end of its column heading.
_ALIGNMENT_TOLERANCE = 2

_NUMBER = re.compile(NUMBER)

# Paths may be passed as text or as pathlib objects (also on Python 3.9).
PathLike = Union[str, os.PathLike]


def load_ifpri_test_data(source_dir: Optional[PathLike] = None) -> IfpriDataset:
    """Read and check ``test.dat`` in ``source_dir``, and return it as an ``IfpriDataset``.

    Without ``source_dir``, the folder is the one named by the environment
    variable ``IFPRI_SOURCE_DIR``.
    """
    return parse_ifpri_test_dat(resolve_ifpri_source(source_dir))


def resolve_ifpri_source(
    source_dir: Optional[PathLike] = None, filename: str = "test.dat"
) -> Path:
    """Return the path of the data file, or raise ``IfpriDataError`` if there is none."""
    if source_dir is None:
        raw = os.environ.get("IFPRI_SOURCE_DIR")
        if not raw:
            raise IfpriDataError(
                "IFPRI_SOURCE_DIR is not set. Point it to the external folder "
                "containing test.dat, or pass source_dir explicitly."
            )
        source_dir = raw
    source_path = Path(source_dir).expanduser() / filename
    return require_source_file(source_path)


def parse_ifpri_test_dat(path: PathLike) -> IfpriDataset:
    """Read the data file at ``path`` and return it as a checked ``IfpriDataset``."""
    source_path = require_source_file(Path(path).expanduser())
    # The official file is older than UTF-8.  Latin-1 reads every byte.
    clean_text = _without_comments(source_path.read_text(encoding="latin-1"))
    members = {name: _read_set(clean_text, name) for name in _SETS}
    sam = _read_sam(clean_text)
    sets = IfpriSets(**{field: members[name] for name, field in _SETS.items()})
    inputs = parse_calibration_inputs(clean_text, sets, sam)
    dataset = IfpriDataset(source_path=source_path, sets=sets, sam=sam, inputs=inputs)
    validate_dataset(dataset)
    return dataset


def _without_comments(text):
    """Return the text without comment lines and without ``$ontext`` ... ``$offtext`` blocks.

    A comment line has a star as its first character that is not a space.
    """
    kept = []
    in_text_block = False
    for line in text.splitlines():
        marker = line.strip().lower()
        if marker.startswith("$ontext"):
            in_text_block = True
            continue
        if marker.startswith("$offtext"):
            in_text_block = False
            continue
        if in_text_block or line.lstrip().startswith("*"):
            continue
        kept.append(line)
    return "\n".join(kept)


def _read_set(clean_text, name):
    """Return the members of the set ``name``, in the order of the file.

    The members stand between two slashes, one on each line.  Only the first
    word of a line is the member; the rest of the line explains it.
    """
    declaration = re.compile(
        rf"(?ms)^\s*{re.escape(name)}(?:\([^)]*\))?\b"      # the name, perhaps with its domain
        rf"[^\n]*?(?:\n\s*)?/\s*(.*?)\s*/"                  # explanation, then the members
    )
    match = declaration.search(clean_text)
    if match is None:
        raise IfpriDataError(f"Required set {name} was not found in the data file.")
    members = []
    for line in match.group(1).splitlines():
        stripped = line.strip()
        if stripped:
            members.append(stripped.split()[0])
    return tuple(members)


def _read_sam(clean_text):
    """Return the social accounting matrix of the file as an ``IfpriSam``.

    The row and the column of totals are left out, and every cell is
    multiplied by the scale that the file gives for the table.
    """
    rows, columns, raw_values = _read_table(clean_text, _SAM_TABLE)
    scale = _sam_scale(clean_text, _SAM_TABLE)
    active_rows = tuple(row for row in rows if row != _TOTAL)
    active_columns = tuple(column for column in columns if column != _TOTAL)
    if set(active_rows) != set(active_columns):
        raise IfpriDataError(
            "The active SAM row and column memberships differ after removing TOTAL."
        )
    scaled_values = {
        (row, column): value * scale
        for (row, column), value in raw_values.items()
        if row != _TOTAL and column != _TOTAL
    }
    # The rows of a table in several blocks can come in another order than
    # its columns.  The order of the columns is taken as the order of the accounts.
    return IfpriSam(table_name=_SAM_TABLE, accounts=active_columns,
                    values=scaled_values, scale=scale)


def _read_table(clean_text, table_name):
    """Return the rows, the columns and the cells of one square GAMS table.

    The cells are ``{(row, column): number}``.  A cell that the file leaves
    blank is not in the result.

    A table can come in several blocks, each with its own line of headings.
    A line of headings starts with a space; a line of a row starts with the
    label of the row.
    """
    headings, right_edges = [], []      # the line of headings above the rows being read
    rows, columns, values = [], [], {}
    for line in _table_body(clean_text, table_name).splitlines():
        if not line.strip():
            continue
        if line[0].isspace():
            words = [word for word in re.finditer(r"\S+", line) if word.group() != "+"]
            if not words:
                continue
            headings = [word.group() for word in words]
            right_edges = [word.end() for word in words]
            for column in headings:
                if column not in columns:
                    columns.append(column)
            continue
        if not headings:
            raise IfpriDataError(
                f"Encountered a row in {table_name} before a column heading."
            )
        words = list(re.finditer(r"\S+", line))
        row = words[0].group()
        if row not in rows:
            rows.append(row)
        for word in words[1:]:
            column = _column_of(word, row, headings, right_edges, table_name)
            values[(row, column)] = float(word.group())

    if set(rows) != set(columns):
        missing_rows = sorted(set(columns) - set(rows))
        missing_columns = sorted(set(rows) - set(columns))
        raise IfpriDataError(
            f"Table {table_name} is not square. Missing rows={missing_rows}; "
            f"missing columns={missing_columns}."
        )
    return tuple(rows), tuple(columns), values


def _column_of(word, row, headings, right_edges, table_name):
    """Return the heading of the column that one number of a row belongs to.

    GAMS writes a number so that it ends where the heading of its column
    ends.  The column is therefore the one whose heading ends nearest to the
    end of the number.  This finds the right column also where the cells to
    the left of the number are blank.
    """
    text = word.group()
    if _NUMBER.fullmatch(text) is None:
        raise IfpriDataError(f"Unexpected token {text!r} in table {table_name}.")
    nearest = min(range(len(right_edges)),
                  key=lambda position: abs(right_edges[position] - word.end()))
    if abs(right_edges[nearest] - word.end()) > _ALIGNMENT_TOLERANCE:
        raise IfpriDataError(
            f"Could not align value {text!r} in row {row} "
            f"with a column of table {table_name}."
        )
    return headings[nearest]


def _table_body(clean_text, table_name):
    """Return the lines of a table: from after its ``TABLE`` line to its semicolon."""
    declaration = re.search(
        rf"(?mi)^\s*TABLE\s+{re.escape(table_name)}\s*\([^)]*\)[^\n]*\n",
        clean_text,
    )
    if declaration is None:
        raise IfpriDataError(f"Required table {table_name} was not found.")
    remainder = clean_text[declaration.end():]
    terminator = re.search(r"(?m)^\s*;\s*$", remainder)
    if terminator is None:
        raise IfpriDataError(f"Table {table_name} has no terminating semicolon.")
    return remainder[:terminator.start()]


def _sam_scale(clean_text, table_name):
    """Return the number that the file multiplies the table by; 1 if it gives none.

    The file states the scale in an assignment such as
    ``SAM(AC,ACP) = 0.1*TESTSAM(AC,ACP);``.
    """
    assignment = re.compile(
        rf"(?mi)^\s*SAM\s*\([^)]*\)\s*=\s*"
        rf"({NUMBER})\s*\*\s*"
        rf"{re.escape(table_name)}\s*\([^)]*\)\s*;"
    )
    match = assignment.search(clean_text)
    return float(match.group(1)) if match else 1.0
