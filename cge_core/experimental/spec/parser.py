"""Read the ``cge`` blocks of a Markdown file into a :class:`ModelDocument`.

The parser only recognises the form of each statement.  Whether the statements
agree with each other is checked afterwards, in ``validation.py``.
"""
import re
from collections import deque
from pathlib import Path

from .document import (
    DataDecl, DropStmt, EquationDecl, FixStmt, Location, ModelDocument, NAME_PATTERN,
    ParamDecl, SetDecl, ShockableDecl, VarDecl,
)
from .errors import CGESpecError

_NAME = NAME_PATTERN
_NUMBER = r"-?\d+(?:\.\d+)?"
_SET = re.compile(rf"^set\s+({_NAME})\s*=\s*\[(.*)\]\s*$")
_DATA = re.compile(rf'^data\s+({_NAME})\s*=\s*["\']([^"\']+)["\']\s*$')
_PARAM = re.compile(rf"^param\s+({_NAME})(?:\[([^\]]+)\])?\s*=\s*(.+)$")
_VAR = re.compile(
    rf"^var\s+({_NAME})(?:\[({_NAME})\s+in\s+({_NAME})\])?"
    rf"(?:\s*(>=|>)\s*({_NUMBER}))?"
    rf"(?:\s*(<=|<)\s*({_NUMBER}))?\s*$"
)
_EQUATION = re.compile(rf"^equation\s+({_NAME})\s*:\s*(.*)$")
_FIX = re.compile(r"^fix\s+(.+?)\s*=\s*(.+)$")
_DROP = re.compile(r"^drop\s+(.+?)\s*$")
_SHOCKABLE = re.compile(r"^shockable\s+(.+)$")
#: An equals sign that is not part of ``==``, ``>=``, ``<=`` or ``!=``.
_EQUALS = re.compile(r"(?<![<>=!])=(?!=)")


def parse_file(path):
    """Return the :class:`ModelDocument` of the Markdown file at ``path``."""
    path = Path(path)
    return parse_text(path.read_text(encoding="utf-8"), path=str(path))


def parse_text(text, *, path="<model>"):
    """Return the :class:`ModelDocument` of Markdown ``text``.

    ``path`` is used only in error messages.  Raises ``CGESpecError`` at the
    first line that is not a statement of the language.
    """
    document = ModelDocument(path=path)
    for block in _cge_blocks(text, path):
        document.executable_blocks.append("\n".join(raw for _, raw in block))
        lines = deque(block)
        while lines:
            line_number, raw = lines.popleft()
            statement = raw.strip()
            if not statement or statement.startswith("#"):
                continue
            indent = len(raw) - len(raw.lstrip())
            _read_statement(document, statement, Location(path, line_number, indent + 1), lines)
    return document


def _cge_blocks(text, path):
    """Yield each fenced ``cge`` block as a list of ``(line number, line)`` pairs."""
    block, start = None, 1
    for number, raw in enumerate(text.splitlines(), start=1):
        fence = raw.strip().startswith("```")
        if block is None:
            if raw.strip() == "```cge":
                block, start = [], number + 1
        elif fence:
            yield block
            block = None
        else:
            block.append((number, raw))
    if block is not None:
        raise CGESpecError("Unclosed fenced `cge` block.", path=path, line=start)


def _read_statement(document, statement, location, following_lines):
    """Add one statement to the document, or raise ``CGESpecError`` if it has no known form."""
    match = _EQUATION.match(statement)
    if match:
        # The equation may be written on the lines after its name, indented.
        expression = match.group(2).strip() or _indented_continuation(following_lines)
        document.equations.append(_equation(match.group(1), expression, location))
        return
    for pattern, read in _READERS:
        match = pattern.match(statement)
        if match:
            read(document, match, location)
            return
    raise CGESpecError(
        f"Unsupported CGE statement: {statement!r}",
        path=location.path, line=location.line, column=location.column,
    )


def _indented_continuation(lines):
    """Take the indented lines at the front of ``lines`` and return them joined by spaces.

    Blank lines are passed over.  The first line that is not indented ends
    the continuation and stays in ``lines``.
    """
    parts = []
    while lines:
        _, candidate = lines[0]
        if candidate.strip() and candidate == candidate.lstrip():
            break
        lines.popleft()
        if candidate.strip():
            parts.append(candidate.strip())
    return " ".join(parts)


def _equation(name, expression, location):
    """Split ``left = right`` at its one equals sign and return the :class:`EquationDecl`."""
    if any(operator in expression for operator in ("==", ">=", "<=", "!=")):
        raise CGESpecError(
            "Equations use one standalone `=`. Comparison operators "
            "(`==`, `>=`, `<=`, `!=`) are not supported.",
            path=location.path, line=location.line,
        )
    equals_signs = list(_EQUALS.finditer(expression))
    if len(equals_signs) != 1:
        raise CGESpecError(
            "Equation must contain exactly one standalone equality sign (`=`).",
            path=location.path, line=location.line,
        )
    split = equals_signs[0]
    return EquationDecl(
        name, expression[:split.start()].strip(), expression[split.end():].strip(), location)


def _comma_separated(text):
    """Return the non-empty parts of ``text`` between commas."""
    return tuple(part.strip() for part in text.split(",") if part.strip())


def _read_set(document, match, location):
    """Read ``set goods = FOOD, CLOTH``."""
    document.sets.append(SetDecl(match.group(1), _comma_separated(match.group(2)), location))


def _read_data(document, match, location):
    """Read ``data sam = "sam.csv"``."""
    document.data.append(DataDecl(match.group(1), match.group(2), location))


def _read_param(document, match, location):
    """Read ``param alpha[i in goods] = 0.5``."""
    document.parameters.append(
        ParamDecl(match.group(1), match.group(2), match.group(3).strip(), location))


def _read_var(document, match, location):
    """Read ``var p[i in goods] > 0``, with or without an index and bounds."""
    name, binder, set_name, lower_sign, lower, upper_sign, upper = match.groups()
    document.variables.append(VarDecl(
        name=name, binder=binder, set_name=set_name,
        lower=None if lower is None else float(lower), lower_strict=lower_sign == ">",
        upper=None if upper is None else float(upper), upper_strict=upper_sign == "<",
        location=location,
    ))


def _read_fix(document, match, location):
    """Read ``fix p[FOOD] = 1``."""
    document.fixes.append(FixStmt(match.group(1).strip(), match.group(2).strip(), location))


def _read_drop(document, match, location):
    """Read ``drop market``."""
    document.drops.append(DropStmt(match.group(1).strip(), location))


def _read_shockable(document, match, location):
    """Read ``shockable alpha, beta``."""
    document.shockables.append(ShockableDecl(_comma_separated(match.group(1)), location))


#: The form of each statement other than an equation, and the function that reads it.
_READERS = (
    (_SET, _read_set),
    (_DATA, _read_data),
    (_PARAM, _read_param),
    (_VAR, _read_var),
    (_FIX, _read_fix),
    (_DROP, _read_drop),
    (_SHOCKABLE, _read_shockable),
)
