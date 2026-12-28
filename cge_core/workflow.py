"""Benchmark, scenario, solve, compare: the same four steps for every model.

    economy = StandardCGE.example()       an Economy: a model and its data
    base    = economy.solve()             an Equilibrium: the solved benchmark
    reform  = base.scenario("no tariff")  a Scenario: an independent copy to change
    reform.tariff("BRD", 0)
    result  = reform.solve()              a Result: the solved counterfactual
    result.compare(base)                  a table of every variable, before and after

``base.scenario(label)`` never changes the model: the label is only a name.
A model can also record experiments under a name.  ``base.experiment(name)``
returns a scenario with that experiment already applied.

A model gets these four steps by subclassing :class:`Economy` and defining two
methods: ``build()`` returns a Pyomo model whose variables start at the
benchmark, and ``apply_closure(model)`` fixes the variables the model treats
as given and drops the equation that Walras' law makes redundant.
"""
import copy
import math
import warnings
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping, Optional

import pandas as pd
from pyomo.environ import Param, Var, value

from cge_core.errors import ComponentError, DataValidationError, SolveError, WorkflowError
from cge_core.pyomo_tools import (
    degrees_of_freedom, element, elements, held_at_fixed_value, largest_residual,
    number, objective_value, validate_accounting, validate_solution,
)
from cge_core.solver import solve_model

#: A reference value this small or smaller counts as zero when a percentage change is taken.
NEGLIGIBLE_REFERENCE = 1e-12


class Economy:
    """A CGE model together with the data it is calibrated to.

    Subclasses set the attributes below and define ``build`` and
    ``apply_closure``.  Everything else on this page is shared by all models.
    """

    #: Name shown in summaries; defaults to the class name.
    name: Optional[str] = None
    #: The published model this implements, for example "Hosoe standard CGE".
    family: Optional[str] = None
    #: One sentence describing the closure, shown by ``Equilibrium.closure``.
    closure: str = ""
    #: Shocks with a name of their own: ``{"tariff": "taum"}`` makes
    #: ``scenario.tariff(good, 0)`` change the parameter ``taum``.
    shocks: Mapping[str, str] = MappingProxyType({})
    #: Recorded policy experiments: ``{NAME: function(model)}``, with the names
    #: in capital letters.  ``base.experiment(name)`` returns a scenario with
    #: that function applied to it.
    experiments: Mapping[str, Any] = MappingProxyType({})
    #: The good or factor whose price the model holds at one, where the user
    #: chooses it.  Results of two economies are compared only if it is the same.
    numeraire: Optional[str] = None
    #: Ipopt options this model needs, for example a tighter tolerance.
    solver_options: Mapping[str, Any] = MappingProxyType({})
    #: Tolerances of the check that every solution must pass, if the defaults
    #: do not suit the model: the arguments of ``pyomo_tools.validate_solution``.
    solution_tolerances: Mapping[str, float] = MappingProxyType({})
    #: How many unknowns the closure leaves to the objective instead of to an
    #: equation.  Zero for a square system, which is the usual case.
    unknowns_set_by_objective: int = 0
    #: Components a scenario must not change, whatever their kind.
    protected: frozenset = frozenset()
    #: If not ``None``, the only components a scenario may change.
    shockable: Optional[frozenset] = None

    def __init__(self, *, solver=None):
        """``solver`` names the solver to use; ``None`` lets CGE-Core choose one."""
        self.solver = solver
        if self.name is None:
            self.name = type(self).__name__
        if self.family is None:
            self.family = self.name

    def accounting_residuals(self, model):
        """Return ``{name: residual}`` of the identities that the closure leaves out.

        A closure drops one equation, because Walras' law makes it follow from
        the others.  At a correct solution the dropped equation holds too, so
        its residual must be zero within numerical tolerances. The workflow
        validates and records it with every successful solve.
        """
        return {}

    def accounting_scales(self, model):
        """Return ``{name: size}`` of the same identities: the largest term of each.

        A residual is small or large in relation to this size (see
        ``pyomo_tools.validate_accounting``).  An identity without a size is
        judged against the absolute tolerance alone.
        """
        return {}

    def normalization_anchor(self, model):
        """Return ``(component, index)`` of the numeraire of ``model``, or ``None``.

        The numeraire is the price that the closure holds fixed.  A CGE model
        determines relative prices only, so every other price is measured
        against this one.  ``index`` is ``None`` for a price without an index.
        The workflow records the numeraire with every solve, and ``compare``
        reports it.
        """
        return None

    def _check_scenario_change(self, model, component, amount):
        """Reject a change that has no meaning under the current model closure, if needed."""
        # Most models need no check beyond the shared component and bound checks.
        return None

    def build(self):
        """Return a new Pyomo model with every variable at its benchmark value."""
        raise NotImplementedError

    def apply_closure(self, model):
        """Fix what the model treats as given, so that it becomes square."""
        raise NotImplementedError

    def solve(self, *, solver=None):
        """Build the model, apply its closure, solve it, and return the benchmark."""
        model = _build(self)
        self.apply_closure(model)
        _require_complete_closure(self, model, "Benchmark")
        state = _solve_and_record(self, model, "benchmark", solver or self.solver)
        return Equilibrium(economy=self, model=model, state=state)


def _build(economy):
    """Build the model of an economy; report a division by zero as a problem in the data."""
    try:
        return economy.build()
    except ZeroDivisionError as exc:
        raise DataValidationError(
            "The model could not be calibrated: a formula divided by zero.  This "
            "usually means that a benchmark flow the model needs to be positive is "
            "zero in the data.  It can also mean an error in a model definition of "
            "your own.  The log names the parameter that failed."
        ) from exc


# --------------------------------------------------------------------------
# What a solved model looked like at the moment it was solved
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class _State:
    """Every number of a solved model, copied so later changes cannot alter it."""

    label: str
    variables: Mapping
    parameters: Mapping
    objective: Optional[float]
    solver: Mapping
    largest_residual: float
    accounting_residuals: Optional[Mapping] = None
    normalization: Optional[Mapping] = None

    def value(self, component, *index):
        """Return one variable or parameter value, or raise ``ComponentError``."""
        key = (component, tuple(index))
        for values in (self.variables, self.parameters):
            if key in values:
                return values[key]
        names = {name for name, _ in self.variables} | {name for name, _ in self.parameters}
        if component not in names:
            raise ComponentError(f"Component '{component}' is not present in this result.")
        shown = index if index else "scalar"
        raise ComponentError(f"Index {shown!r} does not identify a value of '{component}'.")


def _index_tuple(index):
    """Return an index as a tuple: () for none, (x,) for one, unchanged for several."""
    if index is None:
        return ()
    return index if isinstance(index, tuple) else (index,)


def _numbers(model, kind):
    """Return ``{(component name, index tuple): value}`` for all variables or parameters."""
    return {
        (component.name, _index_tuple(index)): number(item)
        for component in model.component_objects(kind, active=True)
        for index, item in elements(component)
    }


def _solve_and_record(economy, model, label, solver):
    """Solve ``model`` and return a :class:`_State` describing the solution."""
    solver_name, results = solve_model(model, solver, economy.solver_options)
    # The report of the solver is not taken on trust: the solution is checked,
    # and so is the identity that the closure leaves out.
    validate_solution(model, **economy.solution_tolerances)
    try:
        accounting = economy.accounting_residuals(model)
        validate_accounting(accounting, economy.accounting_scales(model),
                            **economy.solution_tolerances)
    except SolveError as exc:
        # The check names the identity only; add the name of the economy.
        raise SolveError(f"{economy.name}: {exc}") from exc
    return _State(
        label=label,
        variables=MappingProxyType(_numbers(model, Var)),
        parameters=MappingProxyType(_numbers(model, Param)),
        objective=objective_value(model),
        solver=MappingProxyType({
            "name": solver_name,
            "status": str(results.solver.status),
            "termination_condition": str(results.solver.termination_condition),
        }),
        largest_residual=largest_residual(model),
        accounting_residuals=MappingProxyType(accounting),
        normalization=_numeraire(economy, model),
    )


def _numeraire(economy, model):
    """Return the numeraire of a solved model as a record, or ``None`` if the economy names none.

    The record holds the ``component`` and ``index`` of the price, its
    ``value``, and whether the closure holds it ``fixed``.  It is not fixed
    when a change made on ``raw`` has released it, for example to give the
    model another numeraire.
    """
    named = economy.normalization_anchor(model)
    if named is None:
        return None
    component, index = named
    item = element(model.component(component), index)
    return MappingProxyType({"component": component, "index": _index_tuple(index),
                             "value": number(item), "fixed": item.fixed})


def _require_complete_closure(economy, model, what):
    """Raise ``WorkflowError`` unless the model has as many equations as unknowns."""
    unmatched_unknowns = degrees_of_freedom(model) - economy.unknowns_set_by_objective
    if unmatched_unknowns != 0:
        raise WorkflowError(
            f"{what} closure is incomplete: degrees of freedom = {unmatched_unknowns}.")


def _summary(economy, state):
    """Return the one-row table shown by ``summary()``."""
    return pd.DataFrame([{
        "model": economy.name,
        "family": economy.family,
        "state": state.label,
        "solver": state.solver["name"],
        "status": state.solver["status"],
        "termination": state.solver["termination_condition"],
        "objective": state.objective,
        "largest_residual": state.largest_residual,
    }])


# --------------------------------------------------------------------------
# The solved benchmark
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Equilibrium:
    """The solved benchmark of an economy.  Scenarios are created from it."""

    economy: Economy
    model: Any
    state: _State

    @property
    def raw(self):
        """The Pyomo model itself, for inspection beyond ``value()``."""
        return self.model

    @property
    def objective(self):
        """The value of the model's objective at the benchmark, or ``None`` without one."""
        return self.state.objective

    @property
    def closure(self):
        """One sentence describing which variables this model treats as given."""
        return self.economy.closure

    def value(self, component, *index):
        """Return one number: ``base.value("Z", "BRD")``, ``base.value("epsilon")``."""
        return self.state.value(component, *index)

    def summary(self):
        """Return a one-row table: model, solver, status, objective, largest residual."""
        return _summary(self.economy, self.state)

    @property
    def accounting_residuals(self):
        """Residuals at the benchmark of the identities that the closure leaves out."""
        return self.state.accounting_residuals or MappingProxyType({})

    def scenario(self, label):
        """Return an independent copy of the benchmark to change and solve.

        ``label`` is only a name: it never changes the model.  To run an
        experiment that the model records under a name, use :meth:`experiment`.

        The name of a recorded experiment is refused as a label.  In v0.8.0
        such a call ran the experiment.  If it now returned an unchanged copy
        of the benchmark, a script written for v0.8.0 would report "no effect"
        without any warning.
        """
        label = _label(label)
        if label.upper() in self.economy.experiments:
            raise WorkflowError(
                f"'{label}' is a recorded experiment of this model.  Use "
                f"base.experiment('{label}') to run it.  scenario() only gives a "
                "label to a scenario of your own, so choose another label for that."
            )
        return self._copy(label)

    def experiment(self, name):
        """Return a copy of the benchmark with the experiment recorded as ``name`` applied.

        The name may be written in small or capital letters.
        """
        label = _label(name)
        experiments = self.economy.experiments
        if label.upper() not in experiments:
            recorded = ", ".join(experiments) or "none"
            raise WorkflowError(
                f"Unknown recorded experiment {name!r}.  This model records: {recorded}.")
        scenario = self._copy(label)
        experiments[label.upper()](scenario.model)
        return scenario

    def _copy(self, label):
        """Return a scenario that holds its own copy of the benchmark model."""
        return Scenario(name=label, economy=self.economy, model=copy.deepcopy(self.model))


def _label(name):
    """Return a scenario or experiment name without surrounding spaces, or raise ``ValueError``."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Scenario name must be a non-empty string.")
    return name.strip()


# --------------------------------------------------------------------------
# A counterfactual being prepared
# --------------------------------------------------------------------------

class Scenario:
    """A copy of the benchmark that can be changed and solved, any number of times."""

    def __init__(self, *, name, economy, model):
        self.name = name
        self.economy = economy
        self.model = model
        self._before = {}             # (component, index) -> (value, was fixed)
        self._fixed_here = set()      # variables that were free until set() fixed them

    @property
    def raw(self):
        """The Pyomo model of this scenario."""
        return self.model

    def set(self, component, index, new_value):
        """Give a parameter a new value, or fix a variable at a new value.

        ``index`` is ``None`` for a scalar.  Fixing a variable that was free
        changes the closure.  To exchange one fixed variable for another, edit
        ``raw``; ``unfix`` only releases variables fixed by this scenario.

        A flow that the base year does not have cannot be given a value: the
        model holds it at zero and has no equation for it.  The same holds for
        a price that the model holds at a fixed value because its flow does
        not exist.  A quantity that is given from outside the model is
        different, even when it is zero in the base year: a scenario can give
        it a value.  An example is a government demand of the IFPRI model.

        The numeraire can be given another value.  Every price then changes
        in the same proportion and no quantity changes: this is a test of the
        model, not a policy experiment.  ``compare`` warns that the two
        solutions measure prices in different units.
        """
        kind, item = self._changeable(component, index)
        amount = _finite(new_value, component, index)
        self.economy._check_scenario_change(self.model, item.parent_component().name, amount)
        if kind is Var:
            if held_at_fixed_value(item) and amount != item.lb:
                raise ComponentError(
                    f"{item.name} is fixed at {item.lb:g} by equal lower and upper bounds.  "
                    "A scenario cannot give it another value.  If it belongs to a flow "
                    "that the base year does not have, put the flow in the input data "
                    "and build the model again."
                )
            _require_within_bounds(item, amount)
        key = (item.parent_component().name, item.index())
        before = (item.value, item.fixed if kind is Var else None)
        item.set_value(amount)
        if kind is Var:
            if not item.fixed:
                self._fixed_here.add(key)
            item.fix()
        self._before.setdefault(key, before)
        return self

    def undo(self, component, index=None):
        """Restore the value, and the fixed or free state, from before the first ``set``."""
        _, item = self._locate(component, index)
        key = (item.parent_component().name, item.index())
        if key not in self._before:
            raise ComponentError(f"No stored original value for {component}[{index}].")
        original_value, was_fixed = self._before.pop(key)
        item.set_value(original_value)
        if was_fixed is True:
            item.fix()
        elif was_fixed is False:
            item.unfix()
        self._fixed_here.discard(key)
        return self

    def unfix(self, component, index=None):
        """Release a variable that :meth:`set` fixed, keeping its current value.

        Variables fixed by the model's own closure cannot be released here;
        changing the closure itself is done on ``raw``, the Pyomo model.
        """
        kind, item = self._locate(component, index)
        if kind is Param:
            raise ComponentError(
                f"'{component}' is exogenous as a parameter: the model has no "
                "equation that could determine it, so it cannot be released."
            )
        key = (item.parent_component().name, item.index())
        if key not in self._fixed_here:
            raise ComponentError(
                f"{component}[{index}] was not fixed by set(); only variables "
                "fixed by this scenario can be unfixed."
            )
        item.unfix()
        self._fixed_here.remove(key)
        return self

    def scale(self, component, index, *, change):
        """Change the current value by a proportion: ``change=0.10`` adds ten per cent.

        The proportion applies to the value that the scenario has now, so two
        changes of ten per cent give 21 per cent.
        """
        _, item = self._locate(component, index)
        current = number(item)
        if current is None:
            raise ComponentError(f"{component}[{index}] has no numeric value.")
        return self.set(component, index, current * (1.0 + _finite(change, component, index)))

    def tariff(self, good, level=None, *, change=None):
        """Set the import tariff rate on ``good``, or change it by a proportion."""
        return self._shock("tariff", good, level, change)

    def production_tax(self, good, level=None, *, change=None):
        """Set the production tax rate on ``good``, or change it by a proportion."""
        return self._shock("production_tax", good, level, change)

    def endowment(self, factor, level=None, *, change=None):
        """Set the supply of ``factor``, or change it by a proportion."""
        return self._shock("endowment", factor, level, change)

    def solve(self, *, solver=None):
        """Solve the scenario and return a :class:`Result` that will not change.

        If the solve fails, every variable returns to the value it had before
        the call, so the scenario can be changed and solved again.  The result
        holds a copy of the solved model: later changes to the scenario do not
        reach it.
        """
        _require_complete_closure(self.economy, self.model, "Scenario")
        before = _variable_values(self.model)
        try:
            state = _solve_and_record(
                self.economy, self.model, self.name, solver or self.economy.solver)
        except BaseException:
            _restore(before)
            raise
        return Result(economy=self.economy, model=self.model.clone(), state=state)

    def _shock(self, concept, index, level, change):
        """Apply a named shock given either a level or a proportional change.

        ``change=-0.5`` means "half the current value"; ``change=0.10`` means
        "ten per cent more".
        """
        if concept not in self.economy.shocks:
            raise ComponentError(
                f"This model does not declare a '{concept}' shock; "
                "use set(component, index, value) instead."
            )
        component = self.economy.shocks[concept]
        if level is not None and change is not None:
            raise ValueError("Give either a level value or change=, not both.")
        if change is not None:
            return self.scale(component, index, change=change)
        if level is None:
            raise ValueError("A level value or change= is required.")
        return self.set(component, index, level)

    def _locate(self, component, index):
        """Return ``(kind, element)`` for a variable or parameter of this scenario."""
        found = self.model.component(component)
        if found is None:
            raise ComponentError(f"'{component}' does not exist in this model state.")
        if found.ctype not in (Var, Param):
            raise ComponentError(f"'{component}' is not a variable or parameter.")
        try:
            return found.ctype, element(found, index)
        except (KeyError, TypeError) as exc:
            raise ComponentError(f"'{index}' is not an index of '{component}'.") from exc

    def _changeable(self, component, index):
        """Like :meth:`_locate`, but refuse components a scenario must not change."""
        kind, item = self._locate(component, index)
        if kind is Param and not self.model.component(component).mutable:
            raise ComponentError(
                f"'{component}' is immutable: calibration fixes it, so a scenario "
                "cannot change it.  Change the input data and build the model again."
            )
        if component in self.economy.protected:
            raise ComponentError(f"'{component}' is declared benchmark-only.")
        shockable = self.economy.shockable
        if shockable is not None and component not in shockable:
            raise ComponentError(f"'{component}' is not declared shockable by this model.")
        return kind, item


def _variable_values(model):
    """Return what :func:`_restore` needs to put every variable back as it is now."""
    return [(item, item.value, item.stale) for item in model.component_data_objects(Var)]


def _restore(remembered):
    """Give every variable the value it had when :func:`_variable_values` was called."""
    for item, amount, stale in remembered:
        item.set_value(amount, skip_validation=True)
        item.stale = stale


def _finite(new_value, component, index):
    """Return ``new_value`` as a finite float, or raise ``ValueError`` naming the target."""
    message = f"VALUE for {component}[{index}] must be a finite numeric scalar."
    try:
        amount = float(new_value)
    except (TypeError, ValueError) as exc:
        raise ValueError(message) from exc
    if not math.isfinite(amount):
        raise ValueError(message)
    return amount


def _require_within_bounds(variable, amount):
    """Raise ``ValueError`` if ``amount`` lies outside the variable's bounds."""
    lower = value(variable.lb, exception=False)
    upper = value(variable.ub, exception=False)
    if lower is not None and amount < lower:
        raise ValueError(f"{variable.name}: value {amount} is below lower bound {lower}")
    if upper is not None and amount > upper:
        raise ValueError(f"{variable.name}: value {amount} is above upper bound {upper}")


# --------------------------------------------------------------------------
# A solved counterfactual
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Result:
    """A solved scenario.  Its numbers stay as they were when it was solved."""

    economy: Economy
    model: Any
    state: _State

    @property
    def name(self):
        """The name of the scenario that was solved."""
        return self.state.label

    @property
    def raw(self):
        """A copy of the solved Pyomo model, made when the scenario was solved.

        Changing it does not change the scenario or the numbers of this result.
        """
        return self.model

    @property
    def objective(self):
        """The value of the model's objective in this result, or ``None`` without one."""
        return self.state.objective

    @property
    def solver(self):
        """The solver's name, status and termination condition."""
        return self.state.solver

    def value(self, component, *index):
        """Return one number: ``result.value("Z", "BRD")``, ``result.value("epsilon")``."""
        return self.state.value(component, *index)

    def summary(self):
        """Return a one-row table: model, solver, status, objective, largest residual."""
        return _summary(self.economy, self.state)

    @property
    def accounting_residuals(self):
        """Residuals in this result of the identities that the closure leaves out."""
        return self.state.accounting_residuals or MappingProxyType({})

    def compare(self, reference):
        """Return a table of every variable in this result against ``reference``.

        ``reference`` is the benchmark or another result.  It usually comes
        from the same economy.  It may also come from a second economy of the
        same model with the same variables and the same numeraire, which is
        what a sensitivity analysis compares: one model calibrated twice.
        Whether the data of two economies are in the same units and at the
        same valuation is for the user to ensure.

        Each row holds the reference value, this value, the difference (this
        minus reference) and the percentage change.  The percentage change is
        NaN where the reference value is zero or negligibly small.  The same
        four numbers for the objective are in ``table.attrs["objective"]``.
        That mapping also has the key ``reference``, an older name of
        ``reference_value``.

        ``table.attrs["normalization"]`` records the numeraire of each of the
        two solutions, under the keys ``reference`` and ``result``: which
        price its closure holds fixed, and at what value.  A warning is given
        when the two solutions do not measure prices in the same unit,
        because the changes of prices in the table then include the change
        of unit.  The sentence of the warning is also under the key
        ``warning``, which is ``None`` otherwise.
        """
        if not isinstance(reference, (Equilibrium, Result)):
            raise TypeError("reference must be an Equilibrium or Result.")
        _require_comparable(self, reference)
        table = _comparison_table(self.state.variables, reference.state.variables)
        objective = _compare(self.objective, reference.objective)
        objective["reference"] = objective["reference_value"]
        table.attrs["objective"] = objective
        difference = _difference_of_unit(self.state, reference.state)
        table.attrs["normalization"] = {
            "reference": _plain(reference.state.normalization),
            "result": _plain(self.state.normalization),
            "warning": difference,
        }
        if difference:
            warnings.warn(difference, stacklevel=2)
        return table


def _require_comparable(result, reference):
    """Raise ``WorkflowError`` unless two results are of one model with the same variables.

    Results of two economies must also name the same numeraire.  Whether the
    data of the two economies are comparable is not checked.
    """
    mine, theirs = result.economy, reference.economy
    if mine is not theirs:
        if type(mine) is not type(theirs) or mine.name != theirs.name:
            raise WorkflowError(
                f"Cannot compare a result of {mine.name} with a result of "
                f"{theirs.name}: they are different models."
            )
        if mine.numeraire != theirs.numeraire:
            raise WorkflowError(
                "Cannot compare results that are measured in different units: one "
                f"economy holds the price of {mine.numeraire} at one, the other the "
                f"price of {theirs.numeraire}."
            )
    if set(result.state.variables) != set(reference.state.variables):
        raise WorkflowError(
            "Cannot compare these results: the two models do not have the same variables.")


def _plain(record):
    """Return a numeraire record as a dictionary that a table can carry, or ``None``."""
    return None if record is None else dict(record)


def _difference_of_unit(result, reference):
    """Return a sentence if two solutions measure prices in different units, otherwise ``None``.

    The numeraire is the unit in which a solution measures every other price.
    Two solutions have the same unit when the price that ``result`` holds
    fixed has the same value in ``reference``.  Every change of a price in
    the comparison table is then a change in relation to that price.

    The IFPRI experiment DEVAL passes this test although its closure differs
    from that of the benchmark.  It holds the producer price index fixed,
    where the benchmark holds the consumer price index fixed, and the
    producer price index has the same value in both solutions.  A scenario
    that doubles the numeraire does not pass: every price doubles, and no
    price has changed in relation to another.
    """
    numeraire = result.normalization
    if numeraire is None:
        return None
    component, index = numeraire["component"], numeraire["index"]
    name = component + (f"[{','.join(str(part) for part in index)}]" if index else "")
    if not numeraire["fixed"]:
        return (
            f"{name} is the numeraire of this model, and this result does not hold it "
            "fixed.  CGE-Core therefore does not know in which unit the prices of "
            "this result are measured.  The changes of prices and of amounts of money "
            "in this table may include a change of unit."
        )
    in_reference = reference.variables[component, index]
    if math.isclose(numeraire["value"], in_reference):      # equal to nine digits
        return None
    return (
        "The two solutions do not measure prices in the same unit: this result "
        f"holds {name} fixed at {numeraire['value']!r}, and {name} is {in_reference!r} "
        "in the reference.  The changes of prices and of amounts of money in this "
        "table include that difference."
    )


def _compare(current, reference):
    """Return reference, value, difference and percentage change of one number.

    A percentage change from zero has no meaning, so it is NaN.  A solver
    returns "zero" as a number such as 1e-17; ``NEGLIGIBLE_REFERENCE`` is the
    size below which a reference value counts as zero.
    """
    difference = percentage = None
    if current is not None and reference is not None:
        difference = current - reference
        percentage = (math.nan if abs(reference) <= NEGLIGIBLE_REFERENCE
                      else difference / reference * 100.0)
    return {"reference_value": reference, "value": current,
            "difference": difference, "pct_change": percentage}


def _comparison_table(current, reference):
    """Return one row per variable element: its index, then the four comparison numbers.

    Variables differ in how many index positions they have, so the table gets
    as many ``index_N`` columns as the widest variable needs, and shorter
    indexes leave the remaining columns empty.
    """
    keys = sorted(current, key=lambda key: (key[0], repr(key[1])))
    width = max((len(index) for _, index in keys), default=0)
    index_columns = [f"index_{position + 1}" for position in range(width)]
    rows = []
    for component, index in keys:
        row = {"component": component}
        row.update(zip(index_columns, index + ("",) * (width - len(index))))
        row.update(_compare(current[component, index], reference[component, index]))
        rows.append(row)
    columns = ["component", *index_columns, "reference_value", "value", "difference", "pct_change"]
    return pd.DataFrame(rows, columns=columns)
