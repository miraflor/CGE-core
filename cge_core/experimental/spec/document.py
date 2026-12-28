"""The statements of a model document: what the parser produces and the compiler reads.

A ``.cge.md`` file is ordinary Markdown.  The model is the lines inside the
fenced blocks marked ``cge``; everything else is explanation and is ignored.
Each kind of statement has one class in this file::

    set goods = [FOOD, MFG]              SetDecl
    data sam = "sam.csv"                 DataDecl
    param alpha[FOOD] = 0.5              ParamDecl
    var p[i in goods] > 0                VarDecl
    equation market: q[FOOD] = 60        EquationDecl
    fix p[FOOD] = 1                      FixStmt
    drop market                          DropStmt
    shockable alpha                      ShockableDecl

Every statement records its ``location`` in the file, so that an error
message can name the line.
"""
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

#: A name: a letter or underscore, then letters, digits and underscores.
NAME_PATTERN = r"[A-Za-z_][A-Za-z0-9_]*"
#: A name with an optional index after it, such as ``p`` or ``p[FOOD]``.
TARGET_PATTERN = r"^(%s)(?:\[([^\]]+)\])?$" % NAME_PATTERN


@dataclass(frozen=True)
class Location:
    """A position in a model document."""

    path: str
    line: int
    column: int = 1


@dataclass(frozen=True)
class SetDecl:
    """``set goods = [FOOD, MFG]``: a set and its members."""

    name: str
    members: Tuple[str, ...]
    location: Location


@dataclass(frozen=True)
class DataDecl:
    """``data sam = "sam.csv"``: a named reference to a data file."""

    name: str
    path: str
    location: Location


@dataclass(frozen=True)
class ParamDecl:
    """``param alpha[FOOD] = 0.5``: one value of a parameter.

    ``index`` is the text between the brackets, or ``None`` for a parameter
    without an index.  ``expression`` is the text after the equals sign.
    """

    name: str
    index: Optional[str]
    expression: str
    location: Location


@dataclass(frozen=True)
class VarDecl:
    """``var p[i in goods] > 0``: a variable, its index set and its bounds.

    ``lower_strict`` is true for ``>`` and false for ``>=``; ``upper_strict``
    is true for ``<`` and false for ``<=``.
    """

    name: str
    binder: Optional[str]
    set_name: Optional[str]
    lower: Optional[float]
    lower_strict: bool
    upper: Optional[float]
    upper_strict: bool
    location: Location


@dataclass(frozen=True)
class EquationDecl:
    """``equation market: q[FOOD] = 60``: an equation, as the text of its two sides."""

    name: str
    lhs: str
    rhs: str
    location: Location


@dataclass(frozen=True)
class FixStmt:
    """``fix p[FOOD] = 1``: the closure treats this variable as given."""

    target: str
    expression: str
    location: Location


@dataclass(frozen=True)
class DropStmt:
    """``drop market``: the closure leaves this equation out."""

    target: str
    location: Location


@dataclass(frozen=True)
class ShockableDecl:
    """``shockable alpha, endowment``: components a scenario may change."""

    names: Tuple[str, ...]
    location: Location


@dataclass
class ModelDocument:
    """Every statement of one model document, by kind, in the order written."""

    path: str
    sets: List[SetDecl] = field(default_factory=list)
    data: List[DataDecl] = field(default_factory=list)
    parameters: List[ParamDecl] = field(default_factory=list)
    variables: List[VarDecl] = field(default_factory=list)
    equations: List[EquationDecl] = field(default_factory=list)
    fixes: List[FixStmt] = field(default_factory=list)
    drops: List[DropStmt] = field(default_factory=list)
    shockables: List[ShockableDecl] = field(default_factory=list)
    #: The text of each ``cge`` block, unchanged.
    executable_blocks: List[str] = field(default_factory=list)

    @property
    def source_path(self):
        """The path of the file this document was read from."""
        return Path(self.path)
