"""The IFPRI standard CGE model, assembled: sets, parameters, variables, equations.

This file is the table of contents of the model.  Every symbol is declared
here on one line with its meaning.  The formulas are in other files:

``calibration.py``  how the base year and the parameters are computed from the data;
``equations.py``    the equilibrium conditions;
``closure.py``      which variables are given in the base case;
``scenarios.py``    the recorded policy experiments.

In the meanings below, ``a`` is an activity, ``c`` a commodity, ``f`` a
factor, ``h`` a household and ``i`` an institution.  A prime marks a second
index of the same kind.

Source: Lofgren, H., Harris, R. L. and Robinson, S. (2002), *A Standard
Computable General Equilibrium (CGE) Model in GAMS*, IFPRI.
"""
import functools
import math
from dataclasses import dataclass
from itertools import product
from types import MappingProxyType
from typing import Mapping

from pyomo.environ import (
    ConcreteModel, Constraint, NonNegativeReals, Objective, Param, Set, Var, minimize,
)

from cge_core.errors import ComponentError
from cge_core.pyomo_tools import equation_residuals, largest_term
from cge_core.workflow import Economy

from . import equations
from .calibration import NEGLIGIBLE, calibrate_ifpri_benchmark
from .closure import apply_ifpri_base_closure
from .data import load_ifpri_test_data
from .equations import EQUATION_GROUPS, is_active
from .scenarios import IFPRI_POLICY_SCENARIOS, apply_ifpri_scenario
from .synthetic import build_synthetic_ifpri_dataset
from .validation import IfpriDataError


def build_ifpri_benchmark_model(dataset, calibration=None):
    """Return the model for ``dataset`` with every variable at its base-year value.

    No solver is called.  At these values every equation holds;
    :func:`validate_ifpri_benchmark_model` checks that.  The model has no
    closure yet: :func:`~cge_core.models.ifpri.closure.apply_ifpri_base_closure`
    adds it.

    ``calibration`` may be passed to avoid computing it a second time.
    """
    cal = calibration or calibrate_ifpri_benchmark(dataset)
    # Only the fixed-coefficient top level of production is implemented.  The
    # data must still give every activity a top-level elasticity.
    if any(abs(dataset.inputs.elasticities.top_level_substitution[a]) <= NEGLIGIBLE
           for a in dataset.sets.activities):
        raise IfpriDataError("Top-level substitution elasticities must be nonzero.")

    m = ConcreteModel(name="IFPRI Standard CGE benchmark")
    m.dataset = dataset      # the data this model was built from
    m.calibration = cal      # the base year and the parameters computed from the data
    _declare_sets(m, dataset.sets, cal)
    _declare_parameters(m, dataset.sam, cal)
    _declare_variables(m, dataset.sam, cal)
    _declare_equations(m)
    return m


def _declare_sets(m, s, cal):
    """Declare the sets of the data, and the indices each equation applies to."""
    m.A = Set(initialize=s.activities, doc="activities")
    m.C = Set(initialize=s.commodities, doc="commodities")
    m.F = Set(initialize=s.factors, doc="factors of production")
    m.H = Set(initialize=s.households, doc="households")
    m.INSD = Set(initialize=s.domestic_institutions,
                 doc="domestic institutions: households, enterprises, government")
    m.INSDNG = Set(initialize=s.domestic_nongovernment_institutions,
                   doc="households and enterprises")
    _declare_commodity_roles(m, s.commodities, cal.quantities)
    _declare_active_flows(m, s, cal)


def _declare_commodity_roles(m, C, q):
    """Declare which commodities are imported, exported, and produced and sold at home.

    A commodity need not have all of these roles.  An equation of trade is
    written only for the commodities that have the role it describes.
    """
    imported = _nonzero(C, q.imports)
    exported = _nonzero(C, q.exports)
    sold_at_home = _nonzero(C, q.domestic_sales)
    m.CM = Set(initialize=imported, doc="commodities that are imported")
    m.CE = Set(initialize=exported, doc="commodities that are exported")
    m.CD = Set(initialize=sold_at_home, doc="commodities produced and sold at home")
    m.CX = Set(initialize=_nonzero(C, q.marketed_output),
               doc="commodities with marketed domestic output")
    m.CT = Set(initialize=_nonzero(C, q.transaction_demand),
               doc="commodities used as trade inputs")
    m.CMD = Set(initialize=[c for c in C if c in imported and c in sold_at_home],
                doc="commodities both imported and produced at home")
    m.CM_OR_CD = Set(initialize=[c for c in C if (c in imported) ^ (c in sold_at_home)],
                     doc="commodities either imported or produced at home, not both")
    m.CQ = Set(initialize=[c for c in C if c in sold_at_home or c in imported],
               doc="commodities supplied to the domestic market")
    m.CED = Set(initialize=[c for c in C if c in exported and c in sold_at_home],
                doc="commodities both exported and sold at home")
    m.CE_OR_CD = Set(initialize=[c for c in C if (c in exported) ^ (c in sold_at_home)],
                     doc="commodities either exported or sold at home, not both")


def _declare_active_flows(m, s, cal):
    """Declare the flows that the base year has: one set of indices for each kind of flow.

    Every variable has an entry for each index, also where the base year has
    no flow.  Such an entry has no equation, and the closure fixes it (see
    ``closure.py``).
    """
    q, prod, les, inst = cal.quantities, cal.production, cal.les, cal.institutions
    A, C, F, H = s.activities, s.commodities, s.factors, s.households
    INSD, INSDNG = s.domestic_institutions, s.domestic_nongovernment_institutions
    m.QF_ACTIVE = Set(
        dimen=2, initialize=_nonzero(product(F, A), q.factor_demand),
        doc="(f, a): activity a uses factor f")
    m.QINT_ACTIVE = Set(
        dimen=2, initialize=_nonzero(product(C, A), prod.intermediate_shares),
        doc="(c, a): activity a uses commodity c as an intermediate input")
    m.PRODUCTION_ACTIVE = Set(
        dimen=2, initialize=_nonzero(product(A, C), prod.yield_coefficient),
        doc="(a, c): activity a produces commodity c")
    m.QXAC_ACTIVE = Set(
        dimen=2, initialize=_nonzero(product(A, C), q.activity_commodity),
        doc="(a, c): activity a sells commodity c")
    m.QH_ACTIVE = Set(
        dimen=2, initialize=_nonzero(product(C, H), les.market_marginal_share),
        doc="(c, h): household h buys commodity c")
    m.QHA_ACTIVE = Set(
        dimen=3, initialize=_nonzero(product(A, C, H), les.home_marginal_share),
        doc="(a, c, h): household h consumes its own output of commodity c from a")
    m.QINV_ACTIVE = Set(initialize=_nonzero(C, q.investment),
                        doc="commodities bought as investment")
    m.QG_ACTIVE = Set(initialize=_nonzero(C, q.government),
                      doc="commodities bought by the government")
    m.YIF_ACTIVE = Set(
        dimen=2, initialize=_nonzero(product(INSD, F), inst.factor_income_share),
        doc="(i, f): institution i receives income of factor f")
    m.TRII_ACTIVE = Set(
        dimen=2, initialize=_nonzero(product(INSDNG, INSDNG), inst.interinstitution_share),
        doc="(i, i'): institution i' transfers income to institution i")


def _nonzero(candidates, base_year_values):
    """Return the candidates whose base-year value is not zero, in their given order."""
    return [item for item in candidates if is_active(base_year_values[item])]


def _given(*index_sets, values, doc):
    """Declare a parameter given from outside the model.  A scenario may change it."""
    return Param(*index_sets, initialize=values, default=0.0, mutable=True, doc=doc)


def _calibrated(*index_sets, values, doc):
    """Declare a parameter that calibration determines.  A scenario cannot change it."""
    return Param(*index_sets, initialize=values, default=0.0, doc=doc)


def _declare_parameters(m, sam, cal):
    """Declare every parameter with the value calibration gave it."""
    p, q, prod, tax = cal.prices, cal.quantities, cal.production, cal.taxes
    inst, les, system = cal.institutions, cal.les, cal.system

    # World prices and tax rates.
    m.pwm = _given(m.C, values=p.world_import,
                   doc="world price of imports of commodity c, in foreign currency")
    m.pwe = _given(m.C, values=p.world_export,
                   doc="world price of exports of commodity c, in foreign currency")
    m.tm = _given(m.C, values=tax.import_, doc="tariff rate on imports of commodity c")
    m.te = _given(m.C, values=tax.export, doc="tax rate on exports of commodity c")
    m.tq = _given(m.C, values=tax.commodity, doc="sales tax rate on commodity c")
    m.ta = _given(m.A, values=tax.activity, doc="tax rate on the revenue of activity a")
    m.tva = _given(m.A, values=tax.value_added, doc="tax rate on the value added of activity a")
    m.tf = _given(m.F, values=tax.factor, doc="tax rate on the income of factor f")

    # Production.
    m.theta = _calibrated(m.A, m.C, values=prod.yield_coefficient,
                          doc="output of commodity c per unit of activity a")
    m.ica = _calibrated(
        m.C, m.A, values=prod.intermediate_shares,
        doc="commodity c per unit of the aggregate intermediate input of activity a")
    m.iva = _calibrated(m.A, values=prod.value_added_coefficient,
                        doc="value added per unit of activity a")
    m.inta = _calibrated(m.A, values=prod.intermediate_coefficient,
                         doc="aggregate intermediate input per unit of activity a")
    m.rhova = _calibrated(m.A, values=prod.factor_exponent,
                          doc="exponent of the value added function of activity a")
    m.deltava = _calibrated(m.F, m.A, values=prod.factor_shares,
                            doc="weight of factor f in the value added function of activity a")
    m.alphava = _calibrated(m.A, values=prod.factor_scale,
                            doc="scale of the value added function of activity a")
    m.rhoac = _calibrated(m.C, values=prod.output_exponent,
                          doc="exponent of the output aggregation function of commodity c")
    m.deltaac = _calibrated(
        m.A, m.C, values=prod.output_shares,
        doc="weight of activity a in the output aggregation function of commodity c")
    m.alphaac = _calibrated(m.C, values=prod.output_scale,
                            doc="scale of the output aggregation function of commodity c")

    # Trade.
    m.rhoq = _calibrated(m.C, values=prod.armington_exponent,
                         doc="exponent of the composite supply function of commodity c")
    m.deltaq = _calibrated(m.C, values=prod.armington_share,
                           doc="weight of imports in the composite supply function of commodity c")
    m.alphaq = _calibrated(m.C, values=prod.armington_scale,
                           doc="scale of the composite supply function of commodity c")
    m.rhot = _calibrated(m.C, values=prod.cet_exponent,
                         doc="exponent of the output transformation function of commodity c")
    m.deltat = _calibrated(
        m.C, values=prod.cet_share,
        doc="weight of exports in the output transformation function of commodity c")
    m.alphat = _calibrated(m.C, values=prod.cet_scale,
                           doc="scale of the output transformation function of commodity c")
    m.icd = _calibrated(m.C, m.C, values=prod.transaction_domestic,
                        doc="commodity c' used as trade input per unit of c sold at home")
    m.icm = _calibrated(m.C, m.C, values=prod.transaction_import,
                        doc="commodity c' used as trade input per unit of c imported")
    m.ice = _calibrated(m.C, m.C, values=prod.transaction_export,
                        doc="commodity c' used as trade input per unit of c exported")

    # Price indices.
    m.cwts = _calibrated(m.C, values=system.consumer_price_weights,
                         doc="weight of commodity c in the consumer price index")
    m.dwts = _calibrated(m.C, values=system.domestic_price_weights,
                         doc="weight of commodity c in the producer price index")

    # Institutions.
    m.shif = _calibrated(m.INSD, m.F, values=inst.factor_income_share,
                         doc="share of institution i in the income of factor f")
    m.shii = _calibrated(
        m.INSDNG, m.INSDNG, values=inst.interinstitution_share,
        doc="share of the net income of institution i' transferred to institution i")
    m.tinsbar = _calibrated(m.INSDNG, values=tax.institution,
                            doc="base-year direct tax rate of institution i")
    m.mpsbar = _calibrated(m.INSDNG, values=inst.savings_rate,
                           doc="base-year saving rate of institution i")
    m.mps01 = _calibrated(m.INSDNG, values={i: 1.0 for i in m.INSDNG},
                          doc="1 if the saving rate of institution i may change, otherwise 0")

    # Transfers recorded in the SAM, at base-year prices.
    m.tr_row_f = _calibrated(
        m.F, values={f: sam.value("ROW", f) / p.exchange_rate for f in m.F},
        doc="income of factor f paid to the rest of the world, in foreign currency")
    m.tr_i_row = _calibrated(
        m.INSD, values={i: sam.value(i, "ROW") / p.exchange_rate for i in m.INSD},
        doc="transfer from the rest of the world to institution i, in foreign currency")
    m.tr_i_gov = _calibrated(
        m.INSD, values={i: sam.value(i, "GOV") / system.consumer_price_index for i in m.INSD},
        doc="transfer from the government to institution i, at base-year consumer prices")
    m.tr_gov_row = Param(
        initialize=sam.value("GOV", "ROW") / p.exchange_rate,
        doc="transfer from the rest of the world to the government, in foreign currency")

    # Household demand (linear expenditure system).
    m.betam = _calibrated(
        m.C, m.H, values=les.market_marginal_share,
        doc="marginal share of marketed commodity c in the spending of household h")
    m.betah = _calibrated(
        m.A, m.C, m.H, values=les.home_marginal_share,
        doc="marginal share of home-consumed commodity c from activity a, household h")
    m.gammam = _calibrated(m.C, m.H, values=les.market_subsistence,
                           doc="subsistence quantity of marketed commodity c for household h")
    m.gammah = _calibrated(
        m.A, m.C, m.H, values=les.home_subsistence,
        doc="subsistence quantity of home-consumed commodity c from activity a, household h")

    # Other final demand.
    m.qbarinv = _calibrated(m.C, values=q.investment,
                            doc="base-year investment demand for commodity c")
    m.qbarg = _calibrated(m.C, values=q.government,
                          doc="base-year government consumption of commodity c")
    m.qdst = _calibrated(m.C, values=q.stock_change, doc="change in stocks of commodity c")


def _declare_variables(m, sam, cal):
    """Declare every variable, starting at its base-year value."""
    p, q, tax = cal.prices, cal.quantities, cal.taxes
    inst, system = cal.institutions, cal.system

    # Prices.
    m.EXR = Var(initialize=p.exchange_rate,
                doc="exchange rate: domestic currency per unit of foreign currency")
    m.PA = Var(m.A, initialize=p.activity,
               doc="price of activity a: revenue per unit of the activity")
    m.PXAC = Var(m.A, m.C, initialize=p.activity_commodity,
                 doc="producer price of commodity c from activity a")
    m.PVA = Var(m.A, initialize=p.value_added, doc="price of value added of activity a")
    m.PINTA = Var(m.A, initialize=p.intermediate_aggregate,
                  doc="price of the aggregate intermediate input of activity a")
    m.PX = Var(m.C, initialize=p.marketed_output,
               doc="producer price of the marketed output of commodity c")
    m.PDS = Var(m.C, initialize=p.domestic_supply,
                doc="supply price of commodity c produced and sold at home")
    m.PDD = Var(m.C, initialize=p.domestic_demand,
                doc="demand price of commodity c produced and sold at home")
    m.PE = Var(m.C, initialize=p.export, doc="export price of commodity c, in domestic currency")
    m.PM = Var(m.C, initialize=p.import_, doc="import price of commodity c, in domestic currency")
    m.PQ = Var(m.C, initialize=p.composite, doc="price of composite commodity c")
    m.WF = Var(m.F, initialize=p.factor, doc="average price of factor f")
    m.WFDIST = Var(
        m.F, m.A, initialize=p.factor_activity,
        doc="price activity a pays for factor f, relative to the average price of f")
    m.CPI = Var(initialize=system.consumer_price_index, doc="consumer price index")
    m.DPI = Var(initialize=system.domestic_price_index,
                doc="producer price index of output sold at home")

    # Quantities.
    m.QA = Var(m.A, initialize=q.activity, doc="level of activity a")
    m.QVA = Var(m.A, initialize=q.value_added, doc="quantity of value added of activity a")
    m.QINTA = Var(m.A, initialize=q.intermediate_aggregate,
                  doc="aggregate intermediate input of activity a")
    m.QXAC = Var(m.A, m.C, initialize=q.activity_commodity,
                 doc="marketed output of commodity c from activity a")
    m.QHA = Var(m.A, m.C, m.H, initialize=q.home_consumption,
                doc="home consumption by household h of commodity c from activity a")
    m.QX = Var(m.C, initialize=q.marketed_output, doc="marketed output of commodity c")
    m.QD = Var(m.C, initialize=q.domestic_sales,
               doc="domestic sales of the domestic output of commodity c")
    m.QE = Var(m.C, initialize=q.exports, doc="exports of commodity c")
    m.QM = Var(m.C, initialize=q.imports, doc="imports of commodity c")
    m.QQ = Var(m.C, initialize=q.composite_supply,
               doc="composite supply of commodity c to the domestic market")
    m.QF = Var(m.F, m.A, initialize=q.factor_demand, doc="quantity of factor f used by activity a")
    m.QFS = Var(m.F, initialize=q.factor_supply, doc="supply of factor f")
    m.QINT = Var(m.C, m.A, initialize=q.intermediate,
                 doc="commodity c used as intermediate input by activity a")
    m.QT = Var(m.C, initialize=q.transaction_demand, doc="commodity c used as trade input")
    m.QH = Var(m.C, m.H, initialize=q.household_market,
               doc="consumption of marketed commodity c by household h")
    m.QG = Var(m.C, initialize=q.government, doc="government consumption of commodity c")
    m.QINV = Var(m.C, initialize=q.investment, doc="investment demand for commodity c")

    # Incomes, spending, tax and saving rates of institutions.
    m.YF = Var(m.F, initialize=inst.factor_income, doc="income of factor f")
    m.YIF = Var(m.INSD, m.F, initialize=inst.institution_factor_income,
                doc="income of institution i from factor f")
    m.YI = Var(m.INSDNG, initialize=inst.institution_income, doc="income of institution i")
    m.TRII = Var(
        m.INSDNG, m.INSDNG,
        initialize={(i, ip): sam.value(i, ip) for i in m.INSDNG for ip in m.INSDNG},
        doc="transfer from institution i' to institution i")
    m.EH = Var(m.H, initialize=inst.household_expenditure,
               doc="consumption spending of household h")
    m.YG = Var(initialize=inst.government_income, doc="government revenue")
    m.EG = Var(initialize=inst.government_expenditure, doc="government expenditure")
    m.TINS = Var(m.INSDNG, initialize=tax.institution, doc="direct tax rate of institution i")
    m.MPS = Var(m.INSDNG, initialize=inst.savings_rate, doc="saving rate of institution i")
    m.DMPS = Var(initialize=0.0, doc="change in the saving rate, common to all institutions")

    # The whole economy.
    m.IADJ = Var(initialize=1.0, doc="investment adjustment factor")
    m.GADJ = Var(initialize=1.0, doc="government consumption adjustment factor")
    m.FSAV = Var(initialize=system.foreign_saving, doc="foreign saving, in foreign currency")
    m.GSAV = Var(initialize=inst.government_saving, doc="government saving")
    m.WALRAS = Var(initialize=system.walras_residual,
                   doc="saving-investment imbalance; zero at a solution")
    m.TABS = Var(initialize=system.total_absorption, doc="total absorption")
    m.INVSHR = Var(initialize=system.investment_share,
                   doc="share of investment and stock changes in total absorption")
    m.GOVSHR = Var(initialize=system.government_share,
                   doc="share of government consumption in total absorption")

    # Used only by some closures.
    m.DTINS = Var(initialize=0.0,
                  doc="change in the direct tax rate, common to all institutions")
    m.WALRASSQR = Var(domain=NonNegativeReals, initialize=system.walras_residual ** 2,
                      doc="square of the saving-investment imbalance")


def _declare_equations(m):
    """Attach each equation of ``equations.py`` to the indices it applies to."""
    eq = equations

    # Price block.
    m.pm_definition = Constraint(m.CM, rule=eq.pm_definition, doc="import price")
    m.pe_definition = Constraint(m.CE, rule=eq.pe_definition, doc="export price")
    m.pdd_definition = Constraint(
        m.CD, rule=eq.pdd_definition, doc="demand price of domestic output")
    m.pq_definition = Constraint(m.CQ, rule=eq.pq_definition, doc="value of composite supply")
    m.px_definition = Constraint(m.CX, rule=eq.px_definition, doc="value of marketed output")
    m.pa_definition = Constraint(m.A, rule=eq.pa_definition, doc="activity price")
    m.pinta_definition = Constraint(
        m.A, rule=eq.pinta_definition, doc="price of the aggregate intermediate input")
    m.pva_definition = Constraint(
        m.A, rule=eq.pva_definition, doc="revenue and costs of an activity")
    m.cpi_definition = Constraint(rule=eq.cpi_definition, doc="consumer price index")
    m.dpi_definition = Constraint(rule=eq.dpi_definition, doc="producer price index")

    # Production and trade block.
    m.leontief_intermediate = Constraint(
        m.A, rule=eq.leontief_intermediate, doc="aggregate intermediate input per unit")
    m.leontief_value_added = Constraint(
        m.A, rule=eq.leontief_value_added, doc="value added per unit")
    m.ces_value_added = Constraint(m.A, rule=eq.ces_value_added, doc="value added function")
    m.ces_value_added_foc = Constraint(
        m.QF_ACTIVE, rule=eq.ces_value_added_foc, doc="factor demand")
    m.intermediate_demand = Constraint(
        m.QINT_ACTIVE, rule=eq.intermediate_demand, doc="intermediate input demand")
    m.commodity_production = Constraint(
        m.PRODUCTION_ACTIVE, rule=eq.commodity_production, doc="output of each commodity")
    m.output_aggregation = Constraint(
        m.CX, rule=eq.output_aggregation, doc="output aggregation function")
    m.output_aggregation_foc = Constraint(
        m.QXAC_ACTIVE, rule=eq.output_aggregation_foc, doc="producer price by activity")
    m.cet_transformation = Constraint(
        m.CED, rule=eq.cet_transformation, doc="output transformation function")
    m.export_supply = Constraint(m.CED, rule=eq.export_supply, doc="export supply")
    m.cet_single_destination = Constraint(
        m.CE_OR_CD, rule=eq.cet_single_destination, doc="output with one market")
    m.armington_aggregation = Constraint(
        m.CMD, rule=eq.armington_aggregation, doc="composite supply function")
    m.armington_cost_minimization = Constraint(
        m.CMD, rule=eq.armington_cost_minimization, doc="import demand")
    m.armington_single_source = Constraint(
        m.CM_OR_CD, rule=eq.armington_single_source, doc="composite supply with one source")
    m.transaction_demand = Constraint(
        m.CT, rule=eq.transaction_demand, doc="demand for trade inputs")

    # Institution block.
    m.factor_income_definition = Constraint(
        m.F, rule=eq.factor_income_definition, doc="factor income")
    m.institution_factor_income_definition = Constraint(
        m.YIF_ACTIVE, rule=eq.institution_factor_income_definition,
        doc="factor income of institutions")
    m.institution_income_definition = Constraint(
        m.INSDNG, rule=eq.institution_income_definition, doc="income of institutions")
    m.interinstitution_transfer_definition = Constraint(
        m.TRII_ACTIVE, rule=eq.interinstitution_transfer_definition,
        doc="transfers between institutions")
    m.household_expenditure_definition = Constraint(
        m.H, rule=eq.household_expenditure_definition, doc="household consumption spending")
    m.market_household_demand = Constraint(
        m.QH_ACTIVE, rule=eq.market_household_demand,
        doc="household demand for marketed commodities")
    m.home_household_demand = Constraint(
        m.QHA_ACTIVE, rule=eq.home_household_demand, doc="household home consumption")
    m.investment_demand = Constraint(
        m.QINV_ACTIVE, rule=eq.investment_demand, doc="investment demand")
    m.government_demand = Constraint(
        m.QG_ACTIVE, rule=eq.government_demand, doc="government consumption")
    m.government_income_definition = Constraint(
        rule=eq.government_income_definition, doc="government revenue")
    m.government_expenditure_definition = Constraint(
        rule=eq.government_expenditure_definition, doc="government expenditure")

    # System constraint block.
    m.factor_market_equilibrium = Constraint(
        m.F, rule=eq.factor_market_equilibrium, doc="factor markets")
    m.commodity_market_equilibrium = Constraint(
        m.CQ, rule=eq.commodity_market_equilibrium, doc="commodity markets")
    m.current_account_balance = Constraint(
        rule=eq.current_account_balance, doc="current account of the rest of the world")
    m.government_balance = Constraint(rule=eq.government_balance, doc="government budget")
    m.direct_tax_definition = Constraint(
        m.INSDNG, rule=eq.direct_tax_definition, doc="direct tax rates")
    m.savings_rate_definition = Constraint(
        m.INSDNG, rule=eq.savings_rate_definition, doc="saving rates")
    m.savings_investment_balance = Constraint(
        rule=eq.savings_investment_balance, doc="saving equals investment")
    m.total_absorption_definition = Constraint(
        rule=eq.total_absorption_definition, doc="total absorption")
    m.investment_absorption_share = Constraint(
        rule=eq.investment_absorption_share, doc="investment share of absorption")
    m.government_absorption_share = Constraint(
        rule=eq.government_absorption_share, doc="government share of absorption")

    # Used only by some closures.  They are declared here and deactivated;
    # the closure activates the ones it needs.
    m.walras_squared_definition = Constraint(
        rule=eq.walras_squared_definition, doc="square of the saving-investment imbalance")
    m.adjusted_direct_tax_definition = Constraint(
        m.INSDNG, rule=eq.adjusted_direct_tax_definition,
        doc="direct tax rates that move together")
    m.walras_objective = Objective(
        rule=eq.walras_objective, sense=minimize, doc="smallest saving-investment imbalance")
    m.walras_squared_definition.deactivate()
    m.adjusted_direct_tax_definition.deactivate()
    m.walras_objective.deactivate()


# --------------------------------------------------------------------------
# Checking that the model reproduces the base year
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class IfpriResidualReport:
    """How far the equations are from holding at the current variable values."""

    equation_count: int
    max_abs_residual: float
    worst_equation: str
    group_max_abs_residual: Mapping[str, float]


def ifpri_benchmark_residuals(model):
    """Return ``{equation label: left side minus right side}`` for every model equation."""
    names = [name for block in EQUATION_GROUPS.values() for name in block]
    return equation_residuals(model, names)


def summarize_ifpri_benchmark_residuals(model):
    """Return the number of equations, the largest residual and where it occurs."""
    residuals = ifpri_benchmark_residuals(model)
    if not residuals:
        return IfpriResidualReport(0, 0.0, "", MappingProxyType({}))
    worst = max(residuals, key=lambda label: abs(residuals[label]))
    largest_by_block = {
        block: max((abs(size) for size in equation_residuals(model, names).values()),
                   default=0.0)
        for block, names in EQUATION_GROUPS.items()
    }
    return IfpriResidualReport(
        equation_count=len(residuals),
        max_abs_residual=abs(residuals[worst]),
        worst_equation=worst,
        group_max_abs_residual=MappingProxyType(largest_by_block),
    )


def validate_ifpri_benchmark_model(model, tolerance=1e-8):
    """Raise ``IfpriDataError`` if any equation is further than ``tolerance`` from holding."""
    report = summarize_ifpri_benchmark_residuals(model)
    if not math.isfinite(report.max_abs_residual):
        raise IfpriDataError("The Pyomo benchmark contains a non-finite residual.")
    if report.max_abs_residual > tolerance:
        raise IfpriDataError(
            "Pyomo benchmark equation residual is too large: "
            f"{report.worst_equation}={report.max_abs_residual:.12g}; "
            f"tolerance={tolerance:.12g}."
        )
    return report


# --------------------------------------------------------------------------
# The model in the common workflow
# --------------------------------------------------------------------------

class IFPRICGE(Economy):
    """The IFPRI standard CGE model.

    ::

        base = IFPRICGE.synthetic().solve()
        reform = base.experiment("TARCUT1").solve()
        reform.compare(base)

    ``synthetic()`` gives a small invented economy that is part of CGE-Core.
    ``from_official_source(folder)`` reads the IFPRI test economy from a copy
    of its data file ``test.dat`` that you supply.  CGE-Core does not include
    that file.
    """

    name = "IFPRICGE"
    family = "IFPRI Standard CGE"
    closure = (
        "The consumer price index is the numeraire.  Foreign saving, investment and "
        "government consumption are given; the exchange rate, the saving rates and "
        "government saving adjust.  Labour moves between activities and its total "
        "supply is given.  Capital stays in its activity."
    )
    shocks = {"tariff": "tm"}
    #: The policy experiments recorded for the IFPRI test economy.
    experiments = {
        scenario.value: functools.partial(apply_ifpri_scenario, scenario=scenario)
        for scenario in IFPRI_POLICY_SCENARIOS
    }
    #: Tolerances tight enough to compare results with the published ones.
    solver_options = {"tol": 1e-10, "constr_viol_tol": 1e-9, "max_iter": 3000}
    #: The closure keeps every equation and lets the objective determine WALRAS.
    unknowns_set_by_objective = 1

    def __init__(self, dataset, *, source_kind, solver=None):
        """``dataset`` is an ``IfpriDataset``; ``source_kind`` records where it came from."""
        super().__init__(solver=solver)
        self.dataset = dataset
        self.source_kind = source_kind

    @classmethod
    def synthetic(cls, *, solver=None):
        """Return the invented example economy that is part of CGE-Core."""
        return cls(build_synthetic_ifpri_dataset(), source_kind="synthetic", solver=solver)

    @classmethod
    def from_official_source(cls, source=None, *, solver=None):
        """Return the economy described by ``test.dat`` in the folder ``source``.

        Without ``source``, the folder is the one named by the environment
        variable ``IFPRI_SOURCE_DIR``.
        """
        return cls(load_ifpri_test_data(source), source_kind="official-source", solver=solver)

    def build(self):
        """Return the Pyomo model at its base-year values.

        Raises ``IfpriDataError`` if an equation does not hold at those values.
        """
        model = build_ifpri_benchmark_model(self.dataset)
        validate_ifpri_benchmark_model(model)
        return model

    def accounting_residuals(self, model):
        """Report the relaxed Walras accounting residual in model units."""
        return {"WALRAS": float(model.WALRAS.value)}

    def accounting_scales(self, model):
        """Report the size of the saving-investment balance: the largest of its terms.

        WALRAS is the residual of that balance, so it is left out of the terms.
        """
        return {"WALRAS": largest_term(model.savings_investment_balance, exclude=model.WALRAS)}

    def normalization_anchor(self, model):
        """Return the price index that the closure holds fixed as the numeraire.

        The base closure fixes the consumer price index, ``CPI``.  The
        experiment DEVAL fixes the producer price index, ``DPI``, instead.
        """
        return ("DPI", None) if model.DPI.fixed and not model.CPI.fixed else ("CPI", None)

    def _check_scenario_change(self, model, component, amount):
        """Refuse a change to DTINS if no active equation uses the adjustment."""
        if component != "DTINS" or amount == model.DTINS.value:
            return
        adjustment = model.adjusted_direct_tax_definition
        # The base closure fixes DTINS, but no active equation reads it.
        # TARCUT2, or an equivalent closure chosen by the user, activates it.
        if not adjustment.active or not any(row.active for row in adjustment.values()):
            raise ComponentError(
                "DTINS cannot be changed under the current closure because the equation "
                "for the direct-tax adjustment is inactive.  Use an appropriate closure "
                "before changing DTINS."
            )

    def apply_closure(self, model):
        """Apply the base closure described in ``closure.py``."""
        apply_ifpri_base_closure(model)
