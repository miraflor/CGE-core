"""Turn a model document into a Pyomo model.

The steps follow the order of the statements in the language: sets,
parameters, variables, equations, then the closure (``fix`` and ``drop``).
A variable starts at 1, or at the nearest of its bounds if 1 lies outside
them.  An error is reported with the line of the statement that caused it.
"""
import math
import re
from pathlib import Path

from pyomo.core.expr.visitor import identify_variables
from pyomo.environ import ConcreteModel, Constraint, Param, Set, Var, value

from .document import TARGET_PATTERN
from .errors import CGESpecError
from .expressions import evaluate
from .validation import validate_document

_TARGET = re.compile(TARGET_PATTERN)


def compile_document(document, *, base_dir=None):
    """Return the Pyomo model that ``document`` describes, with its closure applied.

    ``base_dir`` is the folder that the paths in ``data`` statements are
    relative to.  The model records three facts about its origin:

    ``_cge_spec_path``       the path of the document;
    ``_cge_shockable``       the names listed in ``shockable`` statements;
    ``_cge_external_data``   the full path of each file named in a ``data`` statement.

    A ``data`` statement only records where a file is.  The file is not read.
    """
    validate_document(document)
    model = ConcreteModel()
    _check_names_are_free(model, document)
    names = {}    # what each name means inside an expression
    _add_sets(model, names, document.sets)
    _add_parameters(model, names, document.parameters)
    _add_variables(model, names, document.variables)
    _add_equations(model, names, document.equations)
    _apply_closure(model, names, document.fixes, document.drops)

    model._cge_spec_path = document.path
    model._cge_shockable = frozenset(
        name for group in document.shockables for name in group.names)
    model._cge_external_data = {
        item.name: str((Path(base_dir or ".") / item.path).resolve()) for item in document.data
    }
    return model


def _error(message, statement):
    """Return a ``CGESpecError`` that names the line of ``statement``."""
    return CGESpecError(message, path=statement.location.path, line=statement.location.line)


def _check_names_are_free(model, document):
    """Raise ``CGESpecError`` if a declared name is one that the Pyomo model needs itself.

    A name with an underscore in front is kept for the facts that
    ``compile_document`` records on the model.  A name that the empty model
    already has, such as ``component``, is a method of Pyomo.
    """
    declared = (*document.sets, *document.parameters, *document.variables, *document.equations)
    for item in declared:
        if item.name.startswith("_") or hasattr(model, item.name):
            raise _error(f"Reserved model component name `{item.name}`.", item)


def _add_sets(model, names, sets):
    """Declare each set.  A set member written in an expression is its own value."""
    for item in sets:
        component = Set(initialize=list(item.members), ordered=True)
        setattr(model, item.name, component)
        names[item.name] = component
        for member in item.members:
            names.setdefault(member, member)


def _add_parameters(model, names, parameters):
    """Declare each parameter from all the statements that give it a value.

    A parameter without an index has one statement.  A parameter with an
    index has one statement for each of its elements.  Every parameter can be
    changed after the model is built, which is what a scenario needs.
    """
    statements_of = {}
    for item in parameters:
        statements_of.setdefault(item.name, []).append(item)
    for name, statements in statements_of.items():
        if all(item.index is None for item in statements):
            component = _scalar_parameter(name, statements, names)
        else:
            component = _indexed_parameter(name, statements, names)
        setattr(model, name, component)
        names[name] = component


def _scalar_parameter(name, statements, names):
    """Return the parameter of a name that is given a value without an index."""
    if len(statements) != 1:
        raise _error(f"Scalar parameter `{name}` is assigned more than once.", statements[0])
    return Param(initialize=_parameter_value(statements[0], names), mutable=True)


def _indexed_parameter(name, statements, names):
    """Return the parameter of a name that is given its values element by element."""
    if any(item.index is None for item in statements):
        raise _error(f"Parameter `{name}` mixes scalar and indexed assignments.", statements[0])
    values = {}
    for item in statements:
        if not all(part.strip() for part in item.index.strip().split(",")):
            raise _error(f"Parameter `{name}` has an empty index position.", item)
        key = _index(item.index, names)
        if key in values:
            raise _error(f"Duplicate assignment to `{name}[{item.index}]`.", item)
        values[key] = _parameter_value(item, names)
    return Param(list(values), initialize=values, mutable=True)


def _parameter_value(item, names):
    """Return the number that a parameter statement gives, which must be finite.

    The expression is text that the author of the document wrote, so its
    evaluation can fail in many ways.  Every failure is reported with the
    line of the statement.
    """
    try:
        amount = float(value(evaluate(item.expression, names)))
        if not math.isfinite(amount):
            raise ValueError("not finite")
        return amount
    except Exception as exc:
        raise _error(f"Invalid parameter `{item.name}`: {exc}", item) from exc


def _add_variables(model, names, variables):
    """Declare each variable with its bounds and its starting value."""
    for item in variables:
        lower, upper = _bounds(item)
        index_sets = [getattr(model, item.set_name)] if item.set_name else []
        component = Var(*index_sets, bounds=(lower, upper), initialize=_start(lower, upper))
        setattr(model, item.name, component)
        names[item.name] = component


def _bounds(item):
    """Return the lower and the upper bound of a variable; ``None`` where it has none.

    A solver knows only "greater than or equal".  A strict bound, written
    with ``>`` or ``<``, is therefore moved to the nearest number on the
    permitted side.
    """
    lower, upper = item.lower, item.upper
    if lower is not None and item.lower_strict:
        lower = math.nextafter(lower, math.inf)
    if upper is not None and item.upper_strict:
        upper = math.nextafter(upper, -math.inf)
    for bound in (lower, upper):
        if bound is not None and not math.isfinite(bound):
            raise _error(f"Invalid bounds for `{item.name}`: a bound is not finite.", item)
    if lower is not None and upper is not None and lower > upper:
        raise _error(
            f"Invalid bounds for `{item.name}`: the lower bound is above the upper bound.", item)
    return lower, upper


def _start(lower, upper):
    """Return the starting value of a variable: 1, or the nearest bound if 1 lies outside."""
    start = 1.0
    if lower is not None:
        start = max(start, lower)
    if upper is not None:
        start = min(start, upper)
    return start


def _add_equations(model, names, equations):
    """Declare each equation.  An equation must contain at least one variable."""
    for item in equations:
        try:
            left = evaluate(item.lhs, names)
            right = evaluate(item.rhs, names)
            difference = left - right
            has_variable = hasattr(difference, "is_expression_type") and any(
                True for _ in identify_variables(difference, include_fixed=True))
        except Exception as exc:
            raise _error(f"Could not compile equation `{item.name}`: {exc}", item) from exc
        if not has_variable:
            raise _error(
                f"Equation `{item.name}` contains no decision variable; "
                "parameter-only identities are not model constraints.", item)
        setattr(model, item.name, Constraint(expr=left == right))


def _apply_closure(model, names, fixes, drops):
    """Fix the variables named by ``fix`` and deactivate the equations named by ``drop``."""
    for item in fixes:
        try:
            _fix(_component(model, item.target, names), item, names)
        except Exception as exc:
            raise _error(f"Could not apply closure fix `{item.target}`: {exc}", item) from exc
    for item in drops:
        try:
            _component(model, item.target, names).deactivate()
        except Exception as exc:
            raise _error(f"Could not drop `{item.target}`: {exc}", item) from exc


def _fix(target, item, names):
    """Fix one element of a variable at the value that a ``fix`` statement gives.

    Raises ``ValueError`` with the reason if the value is not finite, if the
    statement names a whole indexed variable, or if the value lies outside
    the bounds of the variable.
    """
    amount = float(value(evaluate(item.expression, names)))
    if not math.isfinite(amount):
        raise ValueError("fixed value must be finite")
    if target.is_indexed():
        raise ValueError("fix must name a single variable element")
    below = target.lb is not None and amount < target.lb
    above = target.ub is not None and amount > target.ub
    if below or above:
        raise ValueError("fixed value is outside declared bounds")
    target.fix(amount)


def _component(model, target, names):
    """Return the model component that ``p`` or ``p[FOOD]`` refers to."""
    match = _TARGET.match(target.strip())
    if not match:
        raise ValueError(f"Bad target: {target!r}")
    name, index = match.groups()
    component = getattr(model, name)
    return component if index is None else component[_index(index, names)]


def _index(text, names):
    """Return the index written between square brackets, in the form Pyomo uses.

    ``FOOD`` gives ``"FOOD"`` and ``CAP, FOOD`` gives ``("CAP", "FOOD")``.  A
    part that is a declared name is replaced by the value of that name;
    any other part is taken as a set member.
    """
    parts = tuple(names.get(part.strip(), part.strip()) for part in text.strip().split(","))
    return parts if len(parts) > 1 else parts[0]
