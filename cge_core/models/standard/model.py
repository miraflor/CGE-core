"""The standard CGE model, assembled: sets, base-year data, parameters, variables, equations.

This file is the table of contents of the model.  Every symbol is declared
here on one line with its meaning.  The formulas are in two other files:

``calibration.py``  how each parameter is computed from the base year;
``equations.py``    the equilibrium conditions.

Source: Hosoe, N., Gasawa, K. and Hashimoto, H. (2010), *Textbook of Computable
General Equilibrium Modelling*, Palgrave Macmillan, chapters 5-6; GAMS Model
Library ``stdcge.gms``.  First ported to Pyomo by C. Burtwistle and J. Fung
(NIST, 2017, PyCGE, public domain).
"""
from pathlib import Path

from pyomo.environ import (
    ConcreteModel, Constraint, NonNegativeReals, Objective, Param, PositiveReals,
    Set, Var, maximize,
)

from cge_core.errors import ComponentError, DataValidationError
from cge_core.pyomo_tools import bound_or_hold_at_zero, largest_term, levels, residual
from cge_core.sam import check_balanced, cells, read_sam, split_accounts
from cge_core.workflow import Economy

from . import calibration, equations

#: Smallest value a quantity or price may take.  It prevents the solver from
#: reaching zero, where the power functions have no derivative.  Value from PyCGE.
LOWER_BOUND = 1e-5

#: Elasticity of substitution between imports and the domestic good, and
#: elasticity of transformation between exports and domestic sales.  The
#: textbook assumes 2 for every good.
SIGMA = 2
PSI = 2


def build(sam, factors=("CAP", "LAB"), household="HOH", government="GOV",
          investment="INV", rest_of_world="EXT", indirect_tax="IDT", tariff="TRF"):
    """Return the standard CGE model calibrated to ``sam``, at its base-year values.

    ``sam`` is a table from :func:`cge_core.sam.read_sam`.  The remaining
    arguments name the factor accounts and the six institutional accounts of
    that table; every other account is a good.
    """
    institutions = [household, government, investment, rest_of_world, indirect_tax, tariff]
    check_balanced(sam)
    goods, factors = split_accounts(sam, factors, institutions)
    m = ConcreteModel(name="Hosoe standard CGE")

    # Labels of the institutional accounts in the SAM.
    m.HOH, m.GOV, m.INV = household, government, investment
    m.EXT, m.IDT, m.TRF = rest_of_world, indirect_tax, tariff

    m.i = Set(initialize=goods, doc="goods; each good is produced by one sector")
    m.h = Set(initialize=factors, doc="factors of production")
    m.u = Set(initialize=list(sam.index), doc="accounts of the social accounting matrix")

    # ---- Base year: flows read from the social accounting matrix ----------
    m.sam = Param(m.u, m.u, initialize=cells(sam), doc="payment of account v to account u")
    m.Td0 = Param(initialize=lambda m: m.sam[m.GOV, m.HOH],
                  doc="base-year direct tax paid by the household")
    m.Tz0 = Param(m.i, initialize=lambda m, i: m.sam[m.IDT, i],
                  doc="base-year production tax paid by sector i")
    m.Tm0 = Param(m.i, initialize=lambda m, i: m.sam[m.TRF, i],
                  doc="base-year import tariff paid on good i")
    m.F0 = Param(m.h, m.i, initialize=lambda m, h, i: m.sam[h, i],
                 doc="base-year input of factor h in sector i")
    m.X0 = Param(m.i, m.i, initialize=lambda m, i, j: m.sam[i, j],
                 doc="base-year use of good i as an input by sector j")
    m.M0 = Param(m.i, initialize=lambda m, i: m.sam[m.EXT, i],
                 doc="base-year imports of good i")
    m.Xp0 = Param(m.i, initialize=lambda m, i: m.sam[i, m.HOH],
                  doc="base-year household consumption of good i")
    m.Xg0 = Param(m.i, initialize=lambda m, i: m.sam[i, m.GOV],
                  doc="base-year government consumption of good i")
    m.Xv0 = Param(m.i, initialize=lambda m, i: m.sam[i, m.INV],
                  doc="base-year investment demand for good i")
    m.E0 = Param(m.i, initialize=lambda m, i: m.sam[i, m.EXT],
                 doc="base-year exports of good i")
    m.Sp0 = Param(initialize=lambda m: m.sam[m.INV, m.HOH], doc="base-year household saving")
    m.Sg0 = Param(initialize=lambda m: m.sam[m.INV, m.GOV], doc="base-year government saving")

    # ---- Base-year aggregates ------------------------------------------------
    m.Y0 = Param(m.i, initialize=calibration.Y0, doc="base-year value added of sector i")
    m.Z0 = Param(m.i, initialize=calibration.Z0, doc="base-year gross output of sector i")
    m.Q0 = Param(m.i, initialize=calibration.Q0, doc="base-year supply of composite good i")

    # ---- What the base year must have, so that every parameter is defined ----
    # A single flow may be zero (see "Flows absent from the base year" below).
    # These amounts may not: each is the denominator of a calibrated parameter.
    required = {}
    for i in m.i:
        required.update({
            f"value added of sector {i} (Y0[{i}])": m.Y0[i],
            f"gross output of sector {i} (Z0[{i}])": m.Z0[i],
            f"imports of good {i} (M0[{i}])": m.M0[i],
            f"exports of good {i} (E0[{i}])": m.E0[i],
            f"domestic sales of good {i} (D0[{i}])": m.Z0[i] + m.Tz0[i] - m.E0[i],
        })
    for h in m.h:
        required[f"endowment of factor {h}"] = m.sam[m.HOH, h]
    required.update({
        "household expenditure": sum(m.Xp0[i] for i in m.i),
        "government expenditure": sum(m.Xg0[i] for i in m.i),
        "government revenue": m.Td0 + sum(m.Tz0[i] + m.Tm0[i] for i in m.i),
        "total saving": m.Sp0 + m.Sg0 + m.sam[m.INV, m.EXT],
    })
    for label, amount in required.items():
        if amount <= 0:
            raise DataValidationError(f"Cannot calibrate StandardCGE: {label} must be positive.")

    # ---- Given from outside the model.  A scenario may change these. ------
    m.FF = Param(m.h, initialize=lambda m, h: m.sam[m.HOH, h], mutable=True,
                 doc="household endowment of factor h")
    m.Sf = Param(initialize=lambda m: m.sam[m.INV, m.EXT], mutable=True,
                 doc="foreign saving, in foreign currency")
    m.tauz = Param(m.i, initialize=calibration.tauz, mutable=True,
                   doc="production tax rate on good i")
    m.taum = Param(m.i, initialize=calibration.taum, mutable=True,
                   doc="import tariff rate on good i")
    m.pWe = Param(m.i, initialize=1, mutable=True,
                  doc="world price of exports of good i, in foreign currency")
    m.pWm = Param(m.i, initialize=1, mutable=True,
                  doc="world price of imports of good i, in foreign currency")

    # ---- Calibrated parameters ----------------------------------------------
    m.D0 = Param(m.i, initialize=calibration.D0, doc="base-year domestic sales of good i")
    m.sigma = Param(m.i, initialize=SIGMA,
                    doc="elasticity of substitution between imports and domestic good i")
    m.psi = Param(m.i, initialize=PSI,
                  doc="elasticity of transformation between exports and domestic sales of good i")
    m.eta = Param(m.i, initialize=calibration.eta,
                  doc="exponent of the composite good function of good i")
    m.phi = Param(m.i, initialize=calibration.phi,
                  doc="exponent of the output transformation function of good i")
    m.alpha = Param(m.i, initialize=calibration.alpha,
                    doc="share of good i in household consumption spending")
    m.beta = Param(m.h, m.i, initialize=calibration.beta,
                   doc="cost share of factor h in the value added of sector i")
    m.b = Param(m.i, initialize=calibration.b,
                doc="scale of the value added function of sector i")
    m.ax = Param(m.i, m.i, initialize=calibration.ax,
                 doc="input of good i per unit of output of sector j")
    m.ay = Param(m.i, initialize=calibration.ay,
                 doc="value added per unit of output of sector i")
    m.mu = Param(m.i, initialize=calibration.mu,
                 doc="share of good i in government consumption spending")
    m.lambd = Param(m.i, initialize=calibration.lambd,
                    doc="share of good i in investment spending")
    m.deltam = Param(m.i, initialize=calibration.deltam,
                     doc="weight of imports in composite good i")
    m.deltad = Param(m.i, initialize=calibration.deltad,
                     doc="weight of the domestic good in composite good i")
    m.gamma = Param(m.i, initialize=calibration.gamma,
                    doc="scale of the composite good function of good i")
    m.xie = Param(m.i, initialize=calibration.xie,
                  doc="weight of exports in the output transformation of good i")
    m.xid = Param(m.i, initialize=calibration.xid,
                  doc="weight of domestic sales in the output transformation of good i")
    m.theta = Param(m.i, initialize=calibration.theta,
                    doc="scale of the output transformation function of good i")
    m.ssp = Param(initialize=calibration.ssp, doc="household saving rate out of factor income")
    m.ssg = Param(initialize=calibration.ssg, doc="government saving rate out of tax revenue")
    m.taud = Param(initialize=calibration.taud, doc="direct tax rate on factor income")

    # ---- Variables: quantities start at base-year values, prices at 1 ------
    m.Y = _positive(m.i, start=levels(m.Y0), doc="value added of sector i")
    m.F = _flow(m.h, m.i, start=levels(m.F0), doc="input of factor h in sector i")
    m.X = _flow(m.i, m.i, start=levels(m.X0), doc="use of good i as an input by sector j")
    m.Z = _positive(m.i, start=levels(m.Z0), doc="gross output of sector i")
    m.Xp = _flow(m.i, start=levels(m.Xp0), doc="household consumption of good i")
    m.Xg = _flow(m.i, start=levels(m.Xg0), doc="government consumption of good i")
    m.Xv = _flow(m.i, start=levels(m.Xv0), doc="investment demand for good i")
    m.E = _positive(m.i, start=levels(m.E0), doc="exports of good i")
    m.M = _positive(m.i, start=levels(m.M0), doc="imports of good i")
    m.Q = _positive(m.i, start=levels(m.Q0), doc="supply of composite good i")
    m.D = _positive(m.i, start=levels(m.D0), doc="domestic sales of good i")
    m.pf = _positive(m.h, start=1, doc="price of factor h")
    m.py = _positive(m.i, start=1, doc="price of the value added of sector i")
    m.pz = _positive(m.i, start=1, doc="price of the gross output of sector i")
    m.pq = _positive(m.i, start=1, doc="price of composite good i")
    m.pe = _positive(m.i, start=1, doc="price of exports of good i, in domestic currency")
    m.pm = _positive(m.i, start=1, doc="price of imports of good i, in domestic currency")
    m.pd = _positive(m.i, start=1, doc="price of domestic sales of good i")
    m.epsilon = _positive(
        start=1, doc="exchange rate: domestic currency per unit of foreign currency")
    m.Sp = _flow(start=levels(m.Sp0), doc="household saving")
    m.Sg = _flow(start=levels(m.Sg0), doc="government saving")
    m.Td = _flow(start=levels(m.Td0), doc="direct tax revenue")
    # Abolishing a tax drives its revenue to exactly zero, so these two have no
    # positive lower bound.
    m.Tz = Var(m.i, initialize=levels(m.Tz0), within=NonNegativeReals,
               doc="production tax revenue from sector i")
    m.Tm = Var(m.i, initialize=levels(m.Tm0), within=NonNegativeReals,
               doc="import tariff revenue from good i")

    # ---- Flows absent from the base year -------------------------------------
    # Each of these flows is a fixed share of an income or of an output.  Where
    # the base year has none of it, the share is zero and the flow stays zero:
    # the variable is held at zero and its equation is omitted (equations.py).
    # Everywhere else the flow gets the lower bound of every other quantity.
    for flow in (m.F, m.X, m.Xp, m.Xg, m.Xv, m.Sp, m.Sg, m.Td):
        bound_or_hold_at_zero(flow, LOWER_BOUND)

    # ---- Equations ----------------------------------------------------------
    m.eqpy = Constraint(m.i, rule=equations.eqpy, doc="value added function")
    m.eqF = Constraint(m.h, m.i, rule=equations.eqF, doc="factor demand")
    m.eqX = Constraint(m.i, m.i, rule=equations.eqX, doc="intermediate input demand")
    m.eqY = Constraint(m.i, rule=equations.eqY, doc="value added demand")
    m.eqpzs = Constraint(m.i, rule=equations.eqpzs, doc="unit cost of output")
    m.eqTd = Constraint(rule=equations.eqTd, doc="direct tax revenue")
    m.eqTz = Constraint(m.i, rule=equations.eqTz, doc="production tax revenue")
    m.eqTm = Constraint(m.i, rule=equations.eqTm, doc="import tariff revenue")
    m.eqXg = Constraint(m.i, rule=equations.eqXg, doc="government demand")
    m.eqXv = Constraint(m.i, rule=equations.eqXv, doc="investment demand")
    m.eqSp = Constraint(rule=equations.eqSp, doc="household saving")
    m.eqSg = Constraint(rule=equations.eqSg, doc="government saving")
    m.eqXp = Constraint(m.i, rule=equations.eqXp, doc="household demand")
    m.eqpe = Constraint(m.i, rule=equations.eqpe, doc="export price")
    m.eqpm = Constraint(m.i, rule=equations.eqpm, doc="import price")
    m.eqepsilon = Constraint(rule=equations.eqepsilon, doc="balance of payments")
    m.eqpqs = Constraint(m.i, rule=equations.eqpqs, doc="composite good function")
    m.eqM = Constraint(m.i, rule=equations.eqM, doc="import demand")
    m.eqD = Constraint(m.i, rule=equations.eqD, doc="demand for domestic sales")
    m.eqpzd = Constraint(m.i, rule=equations.eqpzd, doc="output transformation function")
    m.eqE = Constraint(m.i, rule=equations.eqE, doc="export supply")
    m.eqDs = Constraint(m.i, rule=equations.eqDs, doc="supply of domestic sales")
    m.eqpqd = Constraint(m.i, rule=equations.eqpqd, doc="composite good market")
    m.eqpf = Constraint(m.h, rule=equations.eqpf, doc="factor market")
    m.obj = Objective(rule=equations.obj, sense=maximize, doc="household utility")
    return m


def _positive(*index_sets, start, doc):
    """Declare a variable that must stay above ``LOWER_BOUND``."""
    return Var(*index_sets, initialize=start, within=PositiveReals,
               bounds=(LOWER_BOUND, None), doc=doc)


def _flow(*index_sets, start, doc):
    """Declare a flow that the base year may not have.

    ``build`` gives it its lower bound, or holds it at zero, once all
    variables are declared: see "Flows absent from the base year" there.
    """
    return Var(*index_sets, initialize=start, doc=doc)


class StandardCGE(Economy):
    """The standard open-economy model of Hosoe, Gasawa and Hashimoto.

    ::

        base = StandardCGE.example().solve()
        reform = base.scenario("Tariff abolition")
        reform.tariff("BRD", 0)
        result = reform.solve()
        result.compare(base)
    """

    name = "StandardCGE"
    family = "Hosoe standard CGE"
    shocks = {"tariff": "taum", "production_tax": "tauz", "endowment": "FF"}
    #: The social accounting matrix of the textbook example.
    EXAMPLE_SAM = Path(__file__).with_name("sam.csv")

    def __init__(self, sam, *, factors=("CAP", "LAB"), numeraire="LAB", solver=None,
                 **accounts):
        """``sam`` is a table from :func:`cge_core.sam.read_sam`; see :meth:`from_sam`."""
        super().__init__(solver=solver)
        check_balanced(sam)
        self.sam = sam.copy(deep=True)
        self.factors = tuple(factors)
        self.accounts = accounts
        self.numeraire = numeraire
        self.closure = (
            f"The price of factor {numeraire} is fixed at 1 as the numeraire; "
            f"the market equation of {numeraire} is dropped (Walras' law).  "
            "Foreign saving and factor endowments are given."
        )

    @classmethod
    def example(cls, *, solver=None):
        """Return the textbook economy: goods BRD and MLK, factors CAP and LAB."""
        return cls.from_sam(cls.EXAMPLE_SAM, solver=solver)

    @classmethod
    def from_sam(cls, sam_path, *, factors=("CAP", "LAB"), household="HOH", government="GOV",
                 investment="INV", rest_of_world="EXT", indirect_tax="IDT", tariff="TRF",
                 numeraire="LAB", solver=None):
        """Return the model for the social accounting matrix in the CSV file ``sam_path``.

        The keyword arguments name the accounts of that SAM which play each
        role.  ``numeraire`` is the factor whose price is fixed at 1.  A CGE
        model determines only relative prices, so one price has to be given.
        """
        return cls(
            read_sam(sam_path), factors=factors, numeraire=numeraire, solver=solver,
            household=household, government=government, investment=investment,
            rest_of_world=rest_of_world, indirect_tax=indirect_tax, tariff=tariff,
        )

    def build(self):
        """Return the Pyomo model of this economy, with every variable at its base-year value."""
        return build(self.sam, self.factors, **self.accounts)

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
