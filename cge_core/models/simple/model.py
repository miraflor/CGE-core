"""The simple CGE model, assembled: sets, base-year data, parameters, variables, equations.

This file is the table of contents of the model.  Every symbol is declared
here on one line with its meaning.  The formulas are in two other files:

``calibration.py``  how each parameter is computed from the base year;
``equations.py``    the equilibrium conditions.

Source: Hosoe, N., Gasawa, K. and Hashimoto, H. (2010), *Textbook of Computable
General Equilibrium Modelling*, Palgrave Macmillan, chapters 3-4; GAMS Model
Library ``splcge.gms``.  First ported to Pyomo by C. Burtwistle and J. Fung
(NIST, 2017, PyCGE, public domain).
"""
from pathlib import Path

from pyomo.environ import (
    ConcreteModel, Constraint, Objective, Param, PositiveReals, Set, Var, maximize,
)

from cge_core.errors import ComponentError, DataValidationError
from cge_core.pyomo_tools import bound_or_hold_at_zero, largest_term, levels, residual
from cge_core.sam import check_balanced, cells, read_sam, split_accounts
from cge_core.workflow import Economy

from . import calibration, equations

#: Smallest value any variable may take.  It prevents the solver from reaching
#: zero, where the Cobb-Douglas functions have no derivative.  Value from PyCGE.
LOWER_BOUND = 1e-3


def build(sam, factors=("CAP", "LAB"), household="HOH"):
    """Return the simple CGE model calibrated to ``sam``, at its base-year values.

    ``sam`` is a table from :func:`cge_core.sam.read_sam`.  ``factors`` and
    ``household`` name the factor accounts and the household account of that
    table; every other account is a good.
    """
    check_balanced(sam)
    goods, factors = split_accounts(sam, factors, [household])
    m = ConcreteModel(name="Hosoe simple CGE")
    m.HOH = household  # label of the household account in the SAM

    m.i = Set(initialize=goods, doc="goods; each good is produced by one sector")
    m.h = Set(initialize=factors, doc="factors of production")
    m.u = Set(initialize=list(sam.index), doc="accounts of the social accounting matrix")

    # Base year: flows read from the social accounting matrix.
    m.sam = Param(m.u, m.u, initialize=cells(sam), doc="payment of account v to account u")
    m.X0 = Param(m.i, initialize=lambda m, i: m.sam[i, m.HOH],
                 doc="base-year household consumption of good i")
    m.F0 = Param(m.h, m.i, initialize=lambda m, h, i: m.sam[h, i],
                 doc="base-year input of factor h in sector i")
    m.Z0 = Param(m.i, initialize=calibration.Z0, doc="base-year output of good i")

    # What the base year must have, so that every parameter is defined.  A
    # sector may use none of one factor (see below), but it must produce
    # something, and every factor must be used by some sector.
    required = {f"output of good {i} (Z0[{i}])": m.Z0[i] for i in m.i}
    required.update({f"endowment of factor {h}": m.sam[m.HOH, h] for h in m.h})
    required["household consumption"] = sum(m.X0[i] for i in m.i)
    for label, amount in required.items():
        if amount <= 0:
            raise DataValidationError(f"Cannot calibrate SimpleCGE: {label} must be positive.")

    # Given from outside the model.  A scenario may change it.
    m.FF = Param(m.h, initialize=lambda m, h: m.sam[m.HOH, h], mutable=True,
                 doc="household endowment of factor h")

    # Calibrated parameters.
    m.alpha = Param(m.i, initialize=calibration.alpha,
                    doc="share of good i in household spending")
    m.beta = Param(m.h, m.i, initialize=calibration.beta,
                   doc="cost share of factor h in sector i")
    m.b = Param(m.i, initialize=calibration.b,
                doc="scale of the production function of sector i")

    # Variables: quantities start at their base-year values, prices at 1.
    m.X = _positive(m.i, start=levels(m.X0), doc="household consumption of good i")
    m.F = Var(m.h, m.i, initialize=levels(m.F0), doc="input of factor h in sector i")
    m.Z = _positive(m.i, start=levels(m.Z0), doc="output of good i")
    m.px = _positive(m.i, start=1, doc="demand price of good i")
    m.pz = _positive(m.i, start=1, doc="supply price of good i")
    m.pf = _positive(m.h, start=1, doc="price of factor h")

    # A factor input absent from the base year.  A sector that uses none of a
    # factor has a cost share of zero for it, so the input stays zero: the
    # variable is held at zero and its equation is omitted (equations.eqF).
    # Every other input gets the lower bound of all variables.
    bound_or_hold_at_zero(m.F, LOWER_BOUND)

    # Equations.
    m.eqX = Constraint(m.i, rule=equations.eqX, doc="household demand")
    m.eqpz = Constraint(m.i, rule=equations.eqpz, doc="production function")
    m.eqF = Constraint(m.h, m.i, rule=equations.eqF, doc="factor demand")
    m.eqpx = Constraint(m.i, rule=equations.eqpx, doc="goods market")
    m.eqpf = Constraint(m.h, rule=equations.eqpf, doc="factor market")
    m.eqZ = Constraint(m.i, rule=equations.eqZ, doc="price link")
    m.obj = Objective(rule=equations.obj, sense=maximize, doc="household utility")
    return m


def _positive(*index_sets, start, doc):
    """Declare a variable that must stay above ``LOWER_BOUND``."""
    return Var(*index_sets, initialize=start, within=PositiveReals,
               bounds=(LOWER_BOUND, None), doc=doc)


class SimpleCGE(Economy):
    """The simple closed-economy model of Hosoe, Gasawa and Hashimoto.

    ::

        base = SimpleCGE.example().solve()
        more_capital = base.scenario("10% more capital")
        more_capital.endowment("CAP", change=0.10)
        result = more_capital.solve()
    """

    name = "SimpleCGE"
    family = "Hosoe simple CGE"
    shocks = {"endowment": "FF"}
    #: The social accounting matrix of the textbook example.
    EXAMPLE_SAM = Path(__file__).with_name("sam.csv")

    def __init__(self, sam, *, factors=("CAP", "LAB"), household="HOH",
                 numeraire="LAB", solver=None):
        """``sam`` is a table from :func:`cge_core.sam.read_sam`; see :meth:`from_sam`."""
        super().__init__(solver=solver)
        check_balanced(sam)
        self.sam = sam.copy(deep=True)
        self.factors = tuple(factors)
        self.household = household
        self.numeraire = numeraire
        self.closure = (
            f"The price of factor {numeraire} is fixed at 1 as the numeraire; "
            f"the market equation of {numeraire} is dropped (Walras' law)."
        )

    @classmethod
    def example(cls, *, solver=None):
        """Return the textbook economy: goods BRD and MLK, factors CAP and LAB."""
        return cls.from_sam(cls.EXAMPLE_SAM, solver=solver)

    @classmethod
    def from_sam(cls, sam_path, *, factors=("CAP", "LAB"), household="HOH",
                 numeraire="LAB", solver=None):
        """Return the model for the social accounting matrix in the CSV file ``sam_path``.

        ``numeraire`` is the factor whose price is fixed at 1.  A CGE model
        determines only relative prices, so one price has to be given.
        """
        return cls(read_sam(sam_path), factors=factors, household=household,
                   numeraire=numeraire, solver=solver)

    def build(self):
        """Return the Pyomo model of this economy, with every variable at its base-year value."""
        return build(self.sam, self.factors, self.household)

    def accounting_residuals(self, m):
        """Report the factor market omitted under Walras' law."""
        item = m.eqpf[self.numeraire]
        return {item.name: residual(item)}

    def accounting_scales(self, m):
        """Report the size of that factor market: the largest of its terms."""
        item = m.eqpf[self.numeraire]
        return {item.name: largest_term(item)}

    def normalization_anchor(self, m):
        """Return the price of the numeraire factor, which the closure fixes at 1."""
        return "pf", self.numeraire

    def apply_closure(self, m):
        """Fix the price of the numeraire factor at 1 and drop that factor's market equation."""
        if self.numeraire not in m.h:
            raise ComponentError(
                f"The numeraire {self.numeraire!r} is not a factor of this SAM; "
                f"its factors are {list(m.h)}."
            )
        m.pf[self.numeraire].fix()
        m.eqpf[self.numeraire].deactivate()
