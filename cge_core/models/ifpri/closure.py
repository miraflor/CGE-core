"""The base closure of the IFPRI model: which variables are given.

The equations of a general equilibrium model do not determine every variable.
The model becomes solvable when enough variables are declared as given.  That
choice is the closure, and it is an economic assumption, not a technical one.

The base closure makes these assumptions:

* The consumer price index is the numeraire.  All prices are relative to it.
* Foreign saving is given.  The exchange rate adjusts to balance the current
  account.
* Investment is given.  The saving rates of households and enterprises all
  change by the same amount, so that saving pays for investment.
* Government consumption and tax rates are given.  Government saving adjusts.
* Labour moves between activities and its total supply is given.  One wage
  clears the labour market.
* Capital stays in the activity that uses it in the base year.  Each
  activity has its own return on capital.

The recorded experiments in ``scenarios.py`` change some of these assumptions.
"""
from pyomo.environ import Constraint, Objective, Var, value

from .validation import IfpriDataError

#: Lower bound given to every free variable that is positive in the base year.
#: It prevents the solver from reaching zero, where the CES functions have no derivative.
SMALLEST_POSITIVE = 1e-10

#: Variables that have meaning only for some indices, with the set of those
#: indices.  Example: ``PE``, the export price, has meaning only for the
#: commodities in ``CE``, the exported ones.  The closure fixes the other entries.
#: QG and QINV are the exception: where the commodity has a domestic market
#: (``CQ``), a scenario may give a demand that is zero in the base year a value.
INDICES_WITH_MEANING = {
    "PDD": "CD", "PDS": "CD", "PE": "CE", "PM": "CM", "PX": "CX",
    "PXAC": "QXAC_ACTIVE", "QD": "CD", "QE": "CE", "QG": "QG_ACTIVE",
    "QH": "QH_ACTIVE", "QHA": "QHA_ACTIVE", "QINT": "QINT_ACTIVE",
    "QINV": "QINV_ACTIVE", "QM": "CM", "QQ": "CQ", "QT": "CT", "QX": "CX",
    "QXAC": "QXAC_ACTIVE", "TRII": "TRII_ACTIVE", "YIF": "YIF_ACTIVE",
}

#: Variables that cannot be negative or zero wherever they are positive in the base year.
POSITIVE_VARIABLES = (
    "EXR", "PA", "PXAC", "PVA", "PINTA", "PX", "PDS", "PDD",
    "PE", "PM", "PQ", "WF", "WFDIST", "CPI", "DPI", "QA", "QVA",
    "QINTA", "QXAC", "QHA", "QX", "QD", "QE", "QM", "QQ", "QF",
    "QFS", "QINT", "QT", "QH", "QG", "QINV", "YF", "YIF", "YI",
    "TRII", "EH", "YG", "EG", "TABS", "INVSHR", "GOVSHR",
)


def apply_ifpri_base_closure(model):
    """Apply the base closure described at the top of this file to ``model``.

    Raises ``IfpriDataError`` if the model is then not square, which happens
    when the data contain a kind of factor this closure has no rule for.
    """
    cal = model.calibration
    _fix_entries_without_meaning(model)

    # Prices and the balances of the whole economy.
    model.CPI.fix(cal.system.consumer_price_index)
    model.FSAV.fix(cal.system.foreign_saving)
    model.IADJ.fix(1.0)
    model.GADJ.fix(1.0)
    model.DTINS.fix(0.0)

    # Walras' law: the saving-investment balance follows from all the other
    # equations.  The model keeps that equation, leaves WALRAS free in it, and
    # asks the solver for the smallest WALRAS squared.  Fixing WALRAS at zero
    # instead would give the solver one equation more than it has unknowns.
    model.WALRAS.unfix()
    model.walras_squared_definition.activate()
    model.walras_objective.activate()

    # Labour: the total supply is given, and so are the wage differences
    # between activities.
    for f in model.dataset.sets.labor_factors:
        model.QFS[f].fix(cal.quantities.factor_supply[f])
        for a in model.A:
            model.WFDIST[f, a].fix(cal.prices.factor_activity[(f, a)])

    # Capital: the quantity in each activity is given, and so is the average
    # return.  The return in each activity, relative to the average, adjusts.
    for f in model.dataset.sets.capital_factors:
        model.WF[f].fix(cal.prices.factor[f])
        for a in model.A:
            model.QF[f, a].fix(cal.quantities.factor_demand[(f, a)])

    _keep_positive_variables_positive(model)
    unexplained = ifpri_degrees_of_freedom(model)
    if unexplained != 0:
        raise IfpriDataError(
            f"IFPRI BASE closure has {unexplained} degrees of freedom; expected 0."
        )


def ifpri_degrees_of_freedom(model):
    """Return the number of unknowns that neither an equation nor the objective determines.

    Zero means the closure is complete.  The objective counts as one
    equation, because it determines WALRAS.
    """
    free_variables = sum(
        1 for item in model.component_data_objects(Var, active=True) if not item.fixed
    )
    equations = sum(1 for _ in model.component_data_objects(Constraint, active=True))
    objectives = sum(1 for _ in model.component_data_objects(Objective, active=True))
    return free_variables - equations - objectives


def _fix_entries_without_meaning(model):
    """Fix each variable entry that has no meaning in this economy.

    Such a quantity or price is fixed at zero.  The import price of a
    commodity that is not imported is fixed at 1, the value the published
    results report for it.  Both bounds of the entry are set to the fixed
    value, and ``Scenario.set`` refuses to change an entry with such bounds.

    Government and investment demand are the exception.  A commodity can
    have a domestic market although the government, or investment, does not
    buy it in the base year.  Its market balance and the expenditure
    equations include these demands all the same.  So a scenario may give
    such a demand a value.  It gets a lower bound of zero and no upper
    bound: a demand cannot be negative.
    """
    for name, index_set in INDICES_WITH_MEANING.items():
        meaningful = set(getattr(model, index_set))
        for index, entry in getattr(model, name).items():
            if index in meaningful:
                continue
            fixed_value = 1.0 if name == "PM" else 0.0
            entry.fix(fixed_value)
            if name in ("QG", "QINV") and index in model.CQ:
                entry.setlb(0.0)
                continue
            # No equation determines this entry, and nothing outside the model
            # may give it a value.
            entry.setlb(fixed_value)
            entry.setub(fixed_value)


def _keep_positive_variables_positive(model):
    """Give a small positive lower bound to every free, positive entry of a positive variable."""
    for name in POSITIVE_VARIABLES:
        component = getattr(model, name)
        entries = component.values() if component.is_indexed() else (component,)
        for entry in entries:
            if not entry.fixed and value(entry, exception=False) is not None and value(entry) > 0:
                entry.setlb(SMALLEST_POSITIVE)
