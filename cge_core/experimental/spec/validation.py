"""Check that the statements of a model document agree with each other.

The parser accepts each statement by its form alone.  This module checks what
only the whole document can show: that no name is declared twice, that a
variable's index set exists, and that the closure and the ``shockable``
statements refer to things that were declared.
"""
import re

from .document import NAME_PATTERN, TARGET_PATTERN
from .errors import CGESpecError

_NAME = re.compile("^%s$" % NAME_PATTERN)
_TARGET = re.compile(TARGET_PATTERN)


def validate_document(document):
    """Return ``document`` if it is consistent; otherwise raise ``CGESpecError``."""
    declared = {}    # name -> (kind, location) of every set, data file, parameter, variable
    _check_sets(document.sets, declared)
    for item in document.data:
        _declare(declared, item.name, "data", item.location)
    parameters = _check_parameters(document.parameters, declared)
    variables = _check_variables(document, declared)
    equations = _check_equations(document.equations, declared)
    _check_set_members_are_not_other_names(document.sets, declared)
    _check_closure(document, variables, equations)
    _check_shockables(document.shockables, variables | parameters)
    return document


def _error(message, location, *, with_column=False):
    """Return a ``CGESpecError`` that names the place ``location``."""
    column = location.column if with_column else 1
    return CGESpecError(message, path=location.path, line=location.line, column=column)


def _declare(declared, name, kind, location):
    """Record a new name, or raise if the name is already taken."""
    if name in declared:
        earlier_kind, earlier_location = declared[name]
        raise _error(
            f"Duplicate declaration `{name}`; already declared as {earlier_kind} "
            f"at line {earlier_location.line}.", location, with_column=True)
    declared[name] = (kind, location)


def _check_sets(sets, declared):
    """A set has at least one member, no member twice, and members that are names."""
    for item in sets:
        _declare(declared, item.name, "set", item.location)
        if not item.members or len(set(item.members)) != len(item.members):
            raise _error(f"Set `{item.name}` must contain unique members.", item.location)
        invalid_members = [member for member in item.members if not _NAME.match(member)]
        if invalid_members:
            raise _error(
                f"Set `{item.name}` contains member(s) that are not valid grammar-0 "
                f"identifiers: {invalid_members}.", item.location)


def _check_parameters(parameters, declared):
    """Return the parameter names.

    A parameter with an index is given one value per statement, so its name
    may appear in several statements.  It may not be the name of anything else.
    """
    names = set()
    for item in parameters:
        if item.name in names:
            continue
        if item.name in declared:
            raise _error(f"Duplicate declaration `{item.name}`.", item.location)
        declared[item.name] = ("parameter", item.location)
        names.add(item.name)
    return names


def _check_variables(document, declared):
    """Return the variable names.  The index set of a variable must be a declared set."""
    set_names = {item.name for item in document.sets}
    for item in document.variables:
        _declare(declared, item.name, "variable", item.location)
        if item.set_name and item.set_name not in set_names:
            raise _error(
                f"Unknown set `{item.set_name}` in variable `{item.name}`.", item.location)
    return {item.name for item in document.variables}


def _check_equations(equations, declared):
    """Return the equation names.  An equation's name belongs to nothing else."""
    names = set()
    for item in equations:
        if item.name in names:
            raise _error(f"Duplicate equation `{item.name}`.", item.location)
        if item.name in declared:
            kind, location = declared[item.name]
            raise _error(
                f"Equation `{item.name}` has the name of the {kind} declared "
                f"at line {location.line}.", item.location)
        names.add(item.name)
    return names


def _check_set_members_are_not_other_names(sets, declared):
    """A set member may not be spelt like a declared set, data file, parameter or variable.

    Inside an expression a bare word is either a declared name or a set
    member.  If one word could be both, ``q[FOOD]`` would be ambiguous.
    """
    for item in sets:
        for member in item.members:
            if member in declared:
                kind, location = declared[member]
                raise _error(
                    f"Set member `{member}` collides with declared {kind} `{member}` "
                    f"at line {location.line}.", item.location)


def _check_closure(document, variables, equations):
    """``fix`` names a declared variable; ``drop`` names a declared equation."""
    for item in document.fixes:
        match = _TARGET.match(item.target)
        if not match or match.group(1) not in variables:
            raise _error(
                f"Closure fix targets unknown variable `{item.target}`.", item.location)
    for item in document.drops:
        if item.target.split("[", 1)[0] not in equations:
            raise _error(
                f"Closure drop targets unknown equation `{item.target}`.", item.location)


def _check_shockables(shockables, components):
    """``shockable`` lists declared variables and parameters only."""
    for group in shockables:
        for name in group.names:
            if name not in components:
                raise _error(
                    f"Shockable declaration references unknown component `{name}`.",
                    group.location)
