"""Questions that several modules ask of a Pyomo model.

Pyomo stores a model as named components.  A component is either a single
element (the exchange rate) or one element per index (one price per good).
Every function here hides that difference, so the rest of the package can
treat the two cases alike.
"""
import math

from pyomo.core.expr.numeric_expr import LinearExpression, NegationExpression, SumExpression
from pyomo.environ import Constraint, Objective, Var, value

from cge_core.errors import DataValidationError, SolveError


def elements(component):
    """Yield ``(index, element)`` pairs; a single element has index ``None``."""
    if component.is_indexed():
        yield from component.items()
    else:
        yield None, component


def element(component, index):
    """Return one element of a component, or raise ``KeyError``.

    A component without an index accepts only ``None`` or ``""`` as its index.
    """
    if component.is_indexed():
        if index is None:
            raise KeyError(index)
        return component[index]
    if index not in (None, ""):
        raise KeyError(index)
    return component


def number(item):
    """Return the value of one element as a float, or ``None`` if it has none."""
    result = value(item, exception=False)
    return None if result is None else float(result)


def levels(parameter):
    """Return the numbers held by a parameter, in the form ``initialize=`` accepts.

    Used to start a variable at its benchmark value: ``Var(m.i,
    initialize=levels(m.Z0))`` starts output at observed base-year output.
    """
    if parameter.is_indexed():
        return {index: value(parameter[index]) for index in parameter.index_set()}
    return value(parameter)


def bound_or_hold_at_zero(variable, lower_bound):
    """Give a flow its lower bound, or hold it at zero where the base year has none of it.

    ``variable`` starts at its base-year values.  An element that starts at
    zero is a flow absent from the base year: a sector that uses no land, a
    government that buys no bread.  A model computes such a flow as a share of
    an income or of an output, and calibration makes that share zero, so the
    flow is zero at any prices.  Both bounds and the fixed value are zero here, and the
    rule of its equation returns ``Constraint.Skip``: one unknown and one
    equation leave the model together.

    Every other element gets ``lower_bound``, which keeps the solver away from
    zero, where the power functions of these models have no derivative.
    """
    for _, item in elements(variable):
        if item.value < 0:
            raise DataValidationError(
                f"{item.name} is negative in the base year ({item.value:g}).  "
                "This model has no negative flows."
            )
        if item.value == 0:
            item.setlb(0)
            item.setub(0)
            item.fix(0)
        else:
            item.setlb(lower_bound)


def held_at_fixed_value(item):
    """Return whether ``item`` is fixed and both of its bounds are the same number.

    A model can use these bounds to keep an entry at its given value.  For
    example, IFPRI holds the unused import price of a non-imported good at 1.
    """
    return item.fixed and item.lb is not None and item.lb == item.ub


def degrees_of_freedom(model):
    """Return the number of free variables minus the number of active equations.

    Zero means that the two counts are equal.  It does not show that the
    equations are independent, or that an equilibrium exists or is unique.
    """
    free_variables = sum(
        1 for item in model.component_data_objects(Var, active=True) if not item.fixed
    )
    equations = sum(
        1 for item in model.component_data_objects(Constraint, active=True) if item.equality
    )
    return free_variables - equations


def residual(constraint):
    """Return how far one constraint is from holding at the current values.

    For an equation this is left side minus right side.  For an inequality it
    is the size of the violation, and zero when the inequality holds.
    """
    body = _finite_value(constraint.body, constraint.name)
    if constraint.equality:
        return body - _finite_value(constraint.lower, constraint.name)
    if constraint.lower is not None and body < _finite_value(constraint.lower, constraint.name):
        return body - _finite_value(constraint.lower, constraint.name)
    if constraint.upper is not None and body > _finite_value(constraint.upper, constraint.name):
        return body - _finite_value(constraint.upper, constraint.name)
    return 0.0


def equation_residuals(model, names=None):
    """Return ``{label: residual}`` for the active constraints of a model.

    ``names`` restricts the report to the listed constraint components.  A
    label is the component name, followed by ``[index]`` for indexed ones.
    """
    if names is None:
        components = model.component_objects(Constraint, active=True)
    else:
        components = (getattr(model, name) for name in names)
    residuals = {}
    for component in components:
        # items() and not elements(): an equation without an index whose rule
        # returned Constraint.Skip has no element at all.
        for index, item in component.items():
            if not item.active:
                continue
            label = component.name if index is None else f"{component.name}[{index!r}]"
            residuals[label] = residual(item)
    return residuals


def largest_residual(model):
    """Return the largest absolute equation residual, or 0.0 for no equations."""
    sizes = [abs(size) for size in equation_residuals(model).values()]
    if not all(math.isfinite(size) for size in sizes):
        raise SolveError("Nonfinite constraint residual.")
    return max(sizes, default=0.0)


def objective_value(model):
    """Return the value of the model's active objective, or ``None`` without one."""
    for objective in model.component_data_objects(Objective, active=True):
        return number(objective)
    return None


def _finite_value(expression, label):
    """Return the value of ``expression`` as a float, or raise ``SolveError``.

    A value that cannot be computed, that is missing, or that is infinite or
    not a number is an error in a solution.  ``label`` names the value in
    the message.
    """
    try:
        amount = number(expression)
    except (ValueError, TypeError, ArithmeticError) as exc:
        raise SolveError(f"Cannot evaluate {label}: {exc}") from exc
    if amount is None or not math.isfinite(amount):
        raise SolveError(f"Nonfinite or undefined solution value: {label}.")
    return amount


def validate_solution(model, *, absolute_tolerance=1e-6, relative_tolerance=1e-8):
    """Check that a solution satisfies the model, whatever the solver reported.

    Every variable must lie within its bounds, every active constraint must
    hold, and every number must be finite.  Otherwise ``SolveError`` is raised.
    A bound or a constraint counts as violated when the violation exceeds ::

        absolute_tolerance + relative_tolerance * size

    ``size`` is the size of the numbers involved.  For a bound on a variable
    it is the larger of the value and the bound.  For a constraint it is the
    largest term on either of its sides (see :func:`largest_term`).

    The relative part lets the check follow the size of the numbers.  It does
    not make the check independent of the units of the data, because the
    absolute tolerance still decides for small quantities.
    An equation between two flows of 500 million cannot hold more exactly than
    the sixteen digits of a floating-point number allow, which is about 1e-7.
    An equation between two prices near one can.  Without the relative part,
    a correct solution of a model in large units would be refused.

    The check establishes that the solution is feasible.  It does not show
    that the equilibrium is unique.
    """
    for tolerance in (absolute_tolerance, relative_tolerance):
        if not math.isfinite(tolerance) or tolerance < 0:
            raise ValueError("Solution tolerances must be finite and nonnegative.")

    def check_bound(amount, bound, label, lower, constraint=None):
        """Check one bound of one variable or constraint."""
        if bound is None:
            return
        limit = _finite_value(bound, label)
        violation = limit - amount if lower else amount - limit
        if violation <= absolute_tolerance:
            return
        # Only a violation above the absolute tolerance needs a size to be judged against.
        size = max(abs(amount), abs(limit))
        if constraint is not None:
            size = max(size, largest_term(constraint))
        if violation > absolute_tolerance + relative_tolerance * size:
            raise SolveError(
                f"Infeasible solution: {label} violates bound {limit:g} by {violation:g}.")

    for item in model.component_data_objects(Var, active=True):
        amount = _finite_value(item, item.name)
        check_bound(amount, item.lb, item.name, True)
        check_bound(amount, item.ub, item.name, False)
    for item in model.component_data_objects(Constraint, active=True):
        amount = _finite_value(item.body, item.name)
        check_bound(amount, item.lower, item.name, True, item)
        check_bound(amount, item.upper, item.name, False, item)
    for item in model.component_data_objects(Objective, active=True):
        _finite_value(item, item.name)


def validate_accounting(residuals, scales, *, absolute_tolerance=1e-6, relative_tolerance=1e-8):
    """Raise ``SolveError`` if an accounting identity that the closure leaves out does not hold.

    ``residuals`` is ``{name: residual}`` and ``scales`` is ``{name: size}``,
    as the methods ``accounting_residuals`` and ``accounting_scales`` of an
    economy return them.  A residual may be as large as ::

        absolute_tolerance + relative_tolerance * size

    The size is the largest term of the identity, as it is for an equation
    in :func:`validate_solution`.  An identity without a size is judged
    against the absolute tolerance alone.
    """
    for tolerance in (absolute_tolerance, relative_tolerance):
        if not math.isfinite(tolerance) or tolerance < 0:
            raise ValueError("Solution tolerances must be finite and nonnegative.")
    for name, residual_value in residuals.items():
        amount = _finite_value(residual_value, f"accounting residual {name}")
        scale = _finite_value(scales.get(name, 0.0), f"accounting scale {name}")
        if scale < 0:
            raise SolveError(f"Invalid negative accounting scale: {name}.")
        tolerance = absolute_tolerance + relative_tolerance * scale
        if not math.isfinite(tolerance) or abs(amount) > tolerance:
            raise SolveError(
                f"Accounting identity {name}: residual {amount:g}, scale {scale:g}, "
                f"allowed tolerance {tolerance:g}."
            )


def largest_term(constraint, *, exclude=None):
    """Return the largest absolute value among the terms of a constraint.

    The terms are what the two sides of the constraint add or subtract:
    ``x + y == a*z`` has the terms ``x``, ``y`` and ``a*z``.  Their size is the
    scale against which a residual is small or large.  The residual itself
    cannot serve as that scale, because it is the small number being judged.
    ``exclude`` is a term to leave out: a variable that holds the residual
    of the constraint itself, such as ``WALRAS`` in the IFPRI model.
    """
    sizes = [0.0]
    for side in constraint.expr.args:
        sizes.extend(abs(_finite_value(term, constraint.name))
                     for term in _terms(side) if term is not exclude)
    return max(sizes)


def _terms(expression):
    """Yield the terms that an expression adds or subtracts."""
    if isinstance(expression, (SumExpression, LinearExpression)):
        for part in expression.args:
            yield from _terms(part)
    elif isinstance(expression, NegationExpression):
        yield from _terms(expression.args[0])
    else:
        yield expression
