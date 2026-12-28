"""The Cameroon model, assembled: sets, data, parameters, variables, equations.

This file is the table of contents of the model.  Every symbol is declared
here on one line with its meaning.  The formulas are in two other files:

``calibration.py``  how each parameter is computed from the base year;
``equations.py``    the equilibrium conditions.

Source: Condon, T., Dahl, H. and Devarajan, S. (1987), "Implementing a
Computable General Equilibrium Model on GAMS: The Cameroon Model", World Bank
DRD Discussion Paper 290; GAMS Model Library ``camcge.gms`` (SEQ=81).

Names follow the GAMS source, except where that name is taken in Python or by
this file: imports ``m`` are ``mq`` here (``m`` is the model), intermediate use
``int`` is ``intm``, investment demand ``id`` is ``idv``, the capital stock
``k`` is ``kap``, and the set of non-traded sectors ``in`` is ``iN``.
"""
import csv
import math
from pathlib import Path

import pandas as pd
from pyomo.environ import ConcreteModel, Constraint, Objective, Param, Set, Var, maximize, value

from cge_core.errors import DataValidationError
from cge_core.sam import cells
from cge_core.pyomo_tools import largest_term, residual
from cge_core.workflow import Economy

from . import calibration, equations

#: The data tables of the model, one CSV file each, named as in the GAMS source.
TABLES = ("io", "imat", "wdist", "xle", "zz")

#: The labour categories of the model: the columns of the tables ``wdist`` and ``xle``.
LABOUR_CATEGORIES = ("rural", "urban-unsk", "urban-skil")

#: The rows that the table ``zz`` must have.  Each row is one item of data
#: about every sector; ``build`` below gives the meaning of each row.
ZZ_ROWS = ("m0", "e0", "xd0", "k", "depr", "rhoc", "rhot", "eta", "pd0",
           "tm0", "itax", "cles", "gles", "kio", "dstr", "dst", "id")

#: Smallest value of the variables that carry a lower bound in the GAMS source.
LOWER_BOUND = .01

#: Starting values that the GAMS source gives as numbers instead of formulas.
START_TARIFF_REVENUE = 76.548
START_INDIRECT_TAX_REVENUE = 102.45
START_SAVINGS = 280.98


def read_tables(folder):
    """Read the five data tables of the model from the CSV files in ``folder``.

    Each file holds one table.  Its first row and first column are labels.
    Returns ``{table name: pandas.DataFrame}``.
    """
    folder = Path(folder)
    missing = sorted(f"{name}.csv" for name in TABLES if not (folder / f"{name}.csv").is_file())
    if missing:
        raise DataValidationError(
            "Data directory is missing required files: " + ", ".join(missing))
    tables = {name: _read_table(folder / f"{name}.csv") for name in TABLES}
    validate_tables(tables)
    return tables


def _read_table(path):
    """Return the table in one CSV file, after checking that the file has the shape of a table.

    pandas reads a file whose rows differ in length, or whose columns share a
    label, without an error: it fills the gaps and renames the second column.
    The rows are therefore counted here before pandas reads the file.
    """
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = [row for row in csv.reader(handle) if row]
        if not rows or len(rows[0]) < 2:
            raise ValueError("the file holds no table")
        if any(len(row) != len(rows[0]) for row in rows):
            raise ValueError("the rows do not all have the same number of cells")
        column_labels = rows[0][1:]
        if len(set(column_labels)) != len(column_labels):
            raise ValueError("two columns have the same label")
        return pd.read_csv(path, index_col=0)
    except (OSError, ValueError, csv.Error) as exc:
        raise DataValidationError(f"Invalid CAMCGE table {path}: {exc}") from exc


def validate_tables(tables):
    """Raise ``DataValidationError`` unless the five tables can be the data of the model.

    The tables must be complete.  ``build`` reads a cell that is not there as
    zero, so a table with a row or a column too few would give a different
    model and no error.
    """
    for name in TABLES:
        if name not in tables:
            raise DataValidationError(f"Missing CAMCGE table {name}.")
        _check_table(name, tables[name])

    missing_rows = set(ZZ_ROWS) - set(tables["zz"].index)
    if missing_rows:
        raise DataValidationError("CAMCGE zz is missing rows: " + ", ".join(sorted(missing_rows)))

    # The columns of zz are the sectors.  io and imat are tables of sector by
    # sector; wdist and xle are tables of sector by labour category.
    sectors = set(tables["zz"].columns)
    columns_of = {"io": sectors, "imat": sectors,
                  "wdist": set(LABOUR_CATEGORIES), "xle": set(LABOUR_CATEGORIES)}
    for name, expected_columns in columns_of.items():
        if set(tables[name].index) != sectors:
            raise DataValidationError(
                f"The rows of CAMCGE table {name} must be the sectors of table zz.")
        if set(tables[name].columns) != expected_columns:
            what = "the sectors of table zz" if expected_columns is sectors else (
                "the labour categories " + ", ".join(LABOUR_CATEGORIES))
            raise DataValidationError(f"The columns of CAMCGE table {name} must be {what}.")


def _check_table(name, table):
    """Raise ``DataValidationError`` unless one table has unique text labels and finite numbers."""
    if not isinstance(table, pd.DataFrame):
        raise DataValidationError(
            f"CAMCGE table {name} must be a pandas DataFrame; got {type(table).__name__}.")
    if table.empty:
        raise DataValidationError(f"CAMCGE table {name} is empty.")
    if not table.index.is_unique or not table.columns.is_unique:
        raise DataValidationError(f"CAMCGE table {name} has the same row or column label twice.")
    for label in (*table.index, *table.columns):
        if not isinstance(label, str) or not label.strip():
            raise DataValidationError(
                f"CAMCGE table {name} has a label that is empty or is not text: {label!r}.")
    for row, values in table.iterrows():
        for column, amount in values.items():
            is_real_number = pd.api.types.is_number(amount) and not isinstance(amount, complex)
            if not is_real_number or not math.isfinite(amount):
                raise DataValidationError(f"CAMCGE {name}[{row},{column}] is not a finite number.")


def build(tables):
    """Return the Cameroon model for the data in ``tables``, at its base-year values."""
    validate_tables(tables)
    m = ConcreteModel(name="CAMCGE Cameroon 1987")

    m.i = Set(initialize=list(tables["zz"].columns), doc="sectors")
    m.lc = Set(initialize=list(tables["wdist"].columns), doc="labour categories")
    m.zrow = Set(initialize=list(tables["zz"].index), doc="rows of the data table zz")

    # ---- Data tables --------------------------------------------------------
    m.io = Param(m.i, m.i, initialize=cells(tables["io"]), default=0,
                 doc="input of good i per unit of output of sector j")
    m.imat = Param(m.i, m.i, initialize=cells(tables["imat"]), default=0,
                   doc="share of good i in the capital goods bought by sector j")
    m.wdist = Param(m.i, m.lc, initialize=cells(tables["wdist"]), default=0,
                    doc="wage of labour category lc in sector i, relative to its average wage")
    m.xle = Param(m.i, m.lc, initialize=cells(tables["xle"]), default=0,
                  doc="base-year employment of labour category lc in sector i")
    m.zz = Param(m.zrow, m.i, initialize=cells(tables["zz"]), default=0,
                 doc="other data on sector i, one row per item")

    def from_zz(row):
        """Return a parameter rule that reads one row of the table ``zz``."""
        return lambda m, i: m.zz[row, i]

    m.it = Set(within=m.i, doc="traded sectors: those with imports in the base year",
               initialize=[i for i in m.i if value(m.zz['m0', i]) > 0])
    m.iN = Set(within=m.i, doc="non-traded sectors",
               initialize=[i for i in m.i if value(m.zz['m0', i]) == 0])
    m.LP = Set(dimen=2, doc="pairs (sector, labour category) with employment",
               initialize=[(i, lc) for i in m.i for lc in m.lc if value(m.wdist[i, lc]) > 0])

    # ---- Numbers given in the GAMS source instead of in a table -------------
    m.er = Param(initialize=.21, mutable=True,
                 doc="exchange rate: domestic currency per unit of foreign currency")
    m.gr0 = Param(initialize=179.00, doc="base-year government revenue")
    m.gdtot = Param(initialize=135.03, mutable=True,
                    doc="total volume of government consumption")
    m.cdtot0 = Param(initialize=947.98, doc="base-year total private consumption")
    m.fsav = Param(initialize=36.841, mutable=True, doc="foreign saving, in foreign currency")
    m.wa0 = Param(m.lc, initialize={'rural': .11, 'urban-unsk': .15678, 'urban-skil': 1.8657},
                  doc="base-year average wage of labour category lc")
    m.mps0 = Param(initialize=.09305, doc="base-year saving rate of households")

    # ---- Sector data and base-year values ------------------------------------
    m.depr = Param(m.i, initialize=from_zz('depr'), doc="depreciation rate of capital in sector i")
    m.rhoc = Param(m.i, initialize=calibration.rhoc,
                   doc="exponent of the composite good function of sector i")
    m.rhot = Param(m.i, initialize=calibration.rhot,
                   doc="exponent of the output transformation function of sector i")
    m.eta = Param(m.i, initialize=from_zz('eta'),
                  doc="price elasticity of world demand for exports of sector i")
    m.tm0 = Param(m.i, initialize=from_zz('tm0'),
                  doc="base-year tariff rate on imports of sector i")
    m.tm = Param(m.it, initialize=lambda m, i: m.tm0[i], mutable=True,
                 doc="tariff rate on imports of sector i")
    m.te = Param(m.i, initialize=0, mutable=True, doc="export duty rate on sector i")
    m.itax = Param(m.i, initialize=from_zz('itax'),
                   doc="indirect tax rate on the output of sector i")
    m.cles = Param(m.i, initialize=from_zz('cles'),
                   doc="share of sector i in private consumption spending")
    m.gles = Param(m.i, initialize=from_zz('gles'),
                   doc="share of sector i in government consumption")
    m.kio = Param(m.i, initialize=from_zz('kio'),
                  doc="share of sector i in total investment")
    m.dstr = Param(m.i, initialize=from_zz('dstr'),
                   doc="inventory investment per unit of output of sector i")
    m.m0 = Param(m.i, initialize=from_zz('m0'), doc="base-year imports of sector i")
    m.e0 = Param(m.i, initialize=from_zz('e0'), doc="base-year exports of sector i")
    m.xd0 = Param(m.i, initialize=from_zz('xd0'), doc="base-year output of sector i")
    m.kap = Param(m.i, initialize=from_zz('k'), mutable=True, doc="capital stock of sector i")
    m.pd0 = Param(m.i, initialize=from_zz('pd0'),
                  doc="base-year price of domestic sales of sector i")
    m.pm0 = Param(m.i, initialize=lambda m, i: m.pd0[i],
                  doc="base-year domestic price of imports of sector i")
    m.pe0 = Param(m.i, initialize=lambda m, i: m.pd0[i],
                  doc="base-year domestic price of exports of sector i")
    m.pwm = Param(m.it, initialize=calibration.pwm, mutable=True,
                  doc="world price of imports of sector i, in foreign currency")
    m.pwe0 = Param(m.it, initialize=calibration.pwe0,
                   doc="base-year world price of exports of sector i, in foreign currency")
    m.pva0 = Param(m.i, initialize=calibration.pva0, doc="base-year value added price of sector i")
    m.xxd0 = Param(m.i, initialize=calibration.xxd0, doc="base-year domestic sales of sector i")
    m.dst0 = Param(m.i, initialize=from_zz('dst'),
                   doc="base-year inventory investment in goods of sector i")
    m.id0 = Param(m.i, initialize=from_zz('id'),
                  doc="base-year investment demand for goods of sector i")
    m.ls0 = Param(m.lc, initialize=calibration.ls0, doc="supply of labour of category lc")

    # ---- Calibrated parameters ------------------------------------------------
    m.delta = Param(m.it, initialize=calibration.delta,
                    doc="weight of imports in the composite good of sector i")
    m.x0 = Param(m.i, initialize=calibration.x0,
                 doc="base-year supply of the composite good of sector i")
    m.ac = Param(m.it, initialize=calibration.ac,
                 doc="scale of the composite good function of sector i")
    m.int0 = Param(m.i, initialize=calibration.int0,
                   doc="base-year intermediate use of goods of sector i")
    m.gamma = Param(m.it, initialize=calibration.gamma,
                    doc="weight of exports in the output transformation of sector i")
    m.alphl = Param(m.LP, initialize=calibration.alphl,
                    doc="share of labour category lc in the value added of sector i")
    m.ad = Param(m.i, initialize=calibration.ad,
                 doc="scale of the production function of sector i")
    m.at = Param(m.it, initialize=calibration.at,
                 doc="scale of the output transformation function of sector i")
    m.y0 = Param(initialize=calibration.y0, doc="base-year private income")

    # ---- Variables: prices start at 1, everything else at its base-year value
    m.pd = Var(m.i, initialize=1, bounds=(LOWER_BOUND, None),
               doc="price of domestic sales of sector i")
    m.pm = Var(m.it, initialize=1, bounds=(LOWER_BOUND, None),
               doc="domestic price of imports of sector i")
    m.pe = Var(m.it, initialize=1, doc="domestic price of exports of sector i")
    m.pk = Var(m.i, initialize=1, bounds=(LOWER_BOUND, None),
               doc="price of a unit of capital installed in sector i")
    m.px = Var(m.i, initialize=1, bounds=(LOWER_BOUND, None),
               doc="average price of the output of sector i")
    m.p = Var(m.i, initialize=1, bounds=(LOWER_BOUND, None),
              doc="price of the composite good of sector i")
    m.pva = Var(m.i, initialize=lambda m, i: m.pva0[i], doc="value added price of sector i")
    m.pwe = Var(m.it, initialize=lambda m, i: m.pwe0[i], bounds=(LOWER_BOUND, None),
                doc="world price of exports of sector i, in foreign currency")
    m.x = Var(m.i, initialize=lambda m, i: m.x0[i], bounds=(LOWER_BOUND, None),
              doc="supply of the composite good of sector i")
    m.xd = Var(m.i, initialize=lambda m, i: m.xd0[i], bounds=(LOWER_BOUND, None),
               doc="output of sector i")
    m.xxd = Var(m.i, initialize=lambda m, i: m.xxd0[i],
                bounds=lambda m, i: (LOWER_BOUND if i in m.it else None, None),
                doc="domestic sales of sector i")
    m.e = Var(m.it, initialize=lambda m, i: m.e0[i], bounds=(LOWER_BOUND, None),
              doc="exports of sector i")
    m.mq = Var(m.it, initialize=lambda m, i: m.m0[i], bounds=(LOWER_BOUND, None),
               doc="imports of sector i")
    m.wa = Var(m.lc, initialize=lambda m, lc: m.wa0[lc], bounds=(LOWER_BOUND, None),
               doc="average wage of labour category lc")
    m.l = Var(m.LP, initialize=lambda m, i, lc: m.xle[i, lc], bounds=(LOWER_BOUND, None),
              doc="employment of labour category lc in sector i")
    m.intm = Var(m.i, initialize=lambda m, i: m.int0[i], bounds=(LOWER_BOUND, None),
                 doc="intermediate use of goods of sector i")
    # The GAMS source leaves private consumption without a lower bound.  The
    # bound here applies only to goods that households consume, and it is not
    # reached at any published solution.
    m.cd = Var(m.i, initialize=lambda m, i: m.cles[i] * m.cdtot0,
               bounds=lambda m, i: (LOWER_BOUND if value(m.cles[i]) > 0 else None, None),
               doc="private consumption of goods of sector i")
    m.gd = Var(m.i, initialize=lambda m, i: value(m.gdtot) if value(m.gles[i]) > 0 else 0,
               doc="government consumption of goods of sector i")
    m.idv = Var(m.i, initialize=lambda m, i: m.id0[i],
                doc="investment demand for goods of sector i")
    m.dst = Var(m.i, initialize=lambda m, i: m.dst0[i],
                doc="inventory investment in goods of sector i")
    m.y = Var(initialize=lambda m: m.y0, bounds=(LOWER_BOUND, None), doc="private income")
    m.gr = Var(initialize=lambda m: m.gr0, doc="government revenue")
    m.tariff = Var(initialize=START_TARIFF_REVENUE, doc="tariff revenue")
    m.indtax = Var(initialize=START_INDIRECT_TAX_REVENUE, doc="indirect tax revenue")
    m.duty = Var(initialize=0, doc="export duty revenue")
    m.mps = Var(initialize=lambda m: m.mps0, doc="saving rate of households")
    m.hhsav = Var(initialize=lambda m: value(m.mps0) * value(m.y0), doc="household saving")
    m.govsav = Var(initialize=lambda m: value(m.gr0) - value(m.gdtot), doc="government saving")
    m.deprecia = Var(doc="depreciation expenditure", initialize=lambda m: sum(
        value(m.depr[i]) * value(m.kap[i]) for i in m.i))
    m.savings = Var(initialize=START_SAVINGS, doc="total saving")
    m.dk = Var(m.i, doc="investment in sector i", initialize=lambda m, i: value(m.kio[i]) * (
        START_SAVINGS - sum(value(m.dst0[j]) for j in m.i)))

    # ---- Equations --------------------------------------------------------------
    m.pmdef = Constraint(m.it, rule=equations.pmdef, doc="domestic price of imports")
    m.pedef = Constraint(m.it, rule=equations.pedef, doc="domestic price of exports")
    m.absorption = Constraint(m.i, rule=equations.absorption, doc="value of the composite good")
    m.sales = Constraint(m.i, rule=equations.sales, doc="value of output")
    m.actp = Constraint(m.i, rule=equations.actp, doc="value added price")
    m.pkdef = Constraint(m.i, rule=equations.pkdef, doc="price of capital")
    m.activity = Constraint(m.i, rule=equations.activity, doc="production function")
    m.profitmax = Constraint(m.LP, rule=equations.profitmax, doc="labour demand")
    m.lmequil = Constraint(m.lc, rule=equations.lmequil, doc="labour market")
    m.cet = Constraint(m.it, rule=equations.cet, doc="output transformation function")
    m.edemand = Constraint(m.it, rule=equations.edemand, doc="world demand for exports")
    m.esupply = Constraint(m.it, rule=equations.esupply, doc="export supply")
    m.armington = Constraint(m.it, rule=equations.armington, doc="composite good function")
    m.costmin = Constraint(m.it, rule=equations.costmin, doc="import demand")
    m.xxdsn = Constraint(m.iN, rule=equations.xxdsn, doc="domestic sales of non-traded sectors")
    m.xsn = Constraint(m.iN, rule=equations.xsn, doc="composite good of non-traded sectors")
    m.inteq = Constraint(m.i, rule=equations.inteq, doc="intermediate use")
    m.dsteq = Constraint(m.i, rule=equations.dsteq, doc="inventory investment")
    m.cdeq = Constraint(m.i, rule=equations.cdeq, doc="private consumption")
    m.gdp = Constraint(rule=equations.gdp, doc="private income")
    m.hhsaveq = Constraint(rule=equations.hhsaveq, doc="household saving")
    m.greq = Constraint(rule=equations.greq, doc="government revenue")
    m.gruse = Constraint(rule=equations.gruse, doc="use of government revenue")
    m.gdeq = Constraint(m.i, rule=equations.gdeq, doc="government consumption")
    m.tariffdef = Constraint(rule=equations.tariffdef, doc="tariff revenue")
    m.indtaxdef = Constraint(rule=equations.indtaxdef, doc="indirect tax revenue")
    m.dutydef = Constraint(rule=equations.dutydef, doc="export duty revenue")
    m.depreq = Constraint(rule=equations.depreq, doc="depreciation expenditure")
    m.totsav = Constraint(rule=equations.totsav, doc="total saving")
    m.prodinv = Constraint(m.i, rule=equations.prodinv, doc="investment by sector")
    m.ieq = Constraint(m.i, rule=equations.ieq, doc="investment demand by good")
    m.caeq = Constraint(rule=equations.caeq, doc="current account")
    m.equil = Constraint(m.i, rule=equations.equil, doc="composite good market")
    m.obj = Objective(rule=equations.obj, sense=maximize, doc="utility of private consumption")
    return m


class CamCGE(Economy):
    """The 1987 Cameroon model of Condon, Dahl and Devarajan.

    ::

        base = CamCGE.example().solve()
        windfall = base.scenario("Oil windfall")
        windfall.set("fsav", None, 500)
        result = windfall.solve()
    """

    name = "CamCGE"
    family = "CAMCGE Cameroon 1987"
    closure = (
        "The saving rate of households is fixed, so saving determines investment.  "
        "The exchange rate and world import prices are given.  "
        "The current account equation is dropped (Walras' law)."
    )
    #: Value of the objective in the published 1987 solution.
    PUBLISHED_OBJECTIVE = 191.7346
    #: The data tables of the published model.
    EXAMPLE_DATA = Path(__file__).with_name("data")

    def __init__(self, tables, *, solver=None):
        """``tables`` is the result of :func:`read_tables`."""
        super().__init__(solver=solver)
        validate_tables(tables)
        self.tables = {name: table.copy(deep=True) for name, table in tables.items()}

    @classmethod
    def example(cls, *, solver=None):
        """Return the published model with its 1987 data."""
        return cls.from_data(cls.EXAMPLE_DATA, solver=solver)

    @classmethod
    def from_data(cls, data_dir, *, solver=None):
        """Return the model for the data tables in the CSV files of the folder ``data_dir``."""
        return cls(read_tables(data_dir), solver=solver)

    def build(self):
        """Return the Pyomo model of this economy, with every variable at its base-year value."""
        return build(self.tables)

    def accounting_residuals(self, m):
        """Report the current-account identity omitted under Walras' law."""
        return {"caeq": residual(m.caeq)}

    def accounting_scales(self, m):
        """Report the size of the current account: the largest of its terms."""
        return {"caeq": largest_term(m.caeq)}

    def apply_closure(self, m):
        """Fix the saving rate of households and drop the current account equation.

        The exchange rate and foreign saving are parameters, so they are
        given already.  With the saving rate given as well, the model has one
        equation more than it has unknowns.  By Walras' law the current
        account balance follows from the other equations, so it is the one
        that is dropped.
        """
        m.mps.fix()
        m.caeq.deactivate()
