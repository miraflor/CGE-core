r"""Equations of the IFPRI standard CGE model.

Source: Lofgren, H., Harris, R. L. and Robinson, S. (2002), *A Standard
Computable General Equilibrium (CGE) Model in GAMS*, IFPRI.  The equations
below were written from the published mathematical statement of the model.
They are arranged in the blocks of that statement: prices, production and
trade, institutions, and the constraints of the whole system.

How the model differs from the textbook models in this package:

* Activities and commodities are distinct.  An activity may produce several
  commodities, and several activities may produce the same commodity.
* Households may consume part of their own output at home.
* Moving a commodity to its buyer uses trade and transport services.
* Households demand commodities through a linear expenditure system.
* A commodity need not be both imported and produced at home, nor both
  exported and sold at home.  Each equation applies only to the commodities
  it has meaning for.

Upper-case symbols are variables and lower-case symbols are parameters, as in
the published model.  The functions are Pyomo constraint rules: ``m`` is the
model and the remaining arguments are the index (``a`` activity, ``c``
commodity, ``f`` factor, ``h`` household, ``i`` institution).  A second index
of the same kind ends in ``p``, for prime: ``cp`` in the code is :math:`c'` in
the formula.

Two kinds of symbol are written differently in the code and in the formulas.
A bar over a symbol is ``bar`` in its name: :math:`\overline{mps}` is
``mpsbar``.  The transfers :math:`trnsfr_{i,GOV}`, :math:`trnsfr_{i,ROW}`,
:math:`trnsfr_{ROW,f}` and :math:`trnsfr_{GOV,ROW}` are the parameters
``tr_i_gov``, ``tr_i_row``, ``tr_row_f`` and ``tr_gov_row``.

Each docstring ends with a list of the symbols in its formula.  The meanings
are copied from the declarations in ``model.py``.  A meaning therefore keeps
the index letter of the declaration (``commodity c``), also where the formula
uses another letter for the same position (``c'``).
"""
from pyomo.environ import value

from .calibration import NEGLIGIBLE


def is_active(amount):
    """Return whether a base-year value is different from zero."""
    return abs(float(amount)) > NEGLIGIBLE


# --------------------------------------------------------------------------
# Price block
# --------------------------------------------------------------------------

def pm_definition(m, c):
    r"""Import price of commodity c, in domestic currency.

    The world price, raised by the tariff and converted at the exchange
    rate, plus the cost of the trade inputs used per unit imported.

    .. math::
        PM_c = pwm_c \, (1 + tm_c) \, EXR + \sum_{c'} PQ_{c'} \, icm_{c',c}

    where::

        PM   import price of commodity c, in domestic currency
        pwm  world price of imports of commodity c, in foreign currency
        tm   tariff rate on imports of commodity c
        EXR  exchange rate: domestic currency per unit of foreign currency
        PQ   price of composite commodity c
        icm  commodity c' used as trade input per unit of c imported
    """
    return m.PM[c] == m.pwm[c] * (1.0 + m.tm[c]) * m.EXR + sum(
        m.PQ[cp] * m.icm[cp, c] for cp in m.C
    )


def pe_definition(m, c):
    r"""Export price of commodity c, in domestic currency.

    The world price, reduced by the export tax and converted at the exchange
    rate, less the cost of the trade inputs used per unit exported.

    .. math::
        PE_c = pwe_c \, (1 - te_c) \, EXR - \sum_{c'} PQ_{c'} \, ice_{c',c}

    where::

        PE   export price of commodity c, in domestic currency
        pwe  world price of exports of commodity c, in foreign currency
        te   tax rate on exports of commodity c
        EXR  exchange rate: domestic currency per unit of foreign currency
        PQ   price of composite commodity c
        ice  commodity c' used as trade input per unit of c exported
    """
    return m.PE[c] == m.pwe[c] * (1.0 - m.te[c]) * m.EXR - sum(
        m.PQ[cp] * m.ice[cp, c] for cp in m.C
    )


def pdd_definition(m, c):
    r"""Demand price of commodity c produced and sold at home.

    What the supplier receives plus the cost of the trade inputs used per
    unit sold.

    .. math::
        PDD_c = PDS_c + \sum_{c'} PQ_{c'} \, icd_{c',c}

    where::

        PDD  demand price of commodity c produced and sold at home
        PDS  supply price of commodity c produced and sold at home
        PQ   price of composite commodity c
        icd  commodity c' used as trade input per unit of c sold at home
    """
    return m.PDD[c] == m.PDS[c] + sum(
        m.PQ[cp] * m.icd[cp, c] for cp in m.C
    )


def pq_definition(m, c):
    r"""Value of the composite supply of commodity c.

    Spending on the composite, net of the sales tax, equals spending on
    domestic sales and on imports.

    .. math::
        PQ_c \, (1 - tq_c) \, QQ_c = PDD_c \, QD_c + PM_c \, QM_c

    where::

        PQ   price of composite commodity c
        tq   sales tax rate on commodity c
        QQ   composite supply of commodity c to the domestic market
        PDD  demand price of commodity c produced and sold at home
        QD   domestic sales of the domestic output of commodity c
        PM   import price of commodity c, in domestic currency
        QM   imports of commodity c
    """
    return m.PQ[c] * (1.0 - m.tq[c]) * m.QQ[c] == (
        m.PDD[c] * m.QD[c] + m.PM[c] * m.QM[c]
    )


def px_definition(m, c):
    r"""Value of the marketed output of commodity c: domestic sales plus exports.

    .. math::
        PX_c \, QX_c = PDS_c \, QD_c + PE_c \, QE_c

    where::

        PX   producer price of the marketed output of commodity c
        QX   marketed output of commodity c
        PDS  supply price of commodity c produced and sold at home
        QD   domestic sales of the domestic output of commodity c
        PE   export price of commodity c, in domestic currency
        QE   exports of commodity c
    """
    return m.PX[c] * m.QX[c] == m.PDS[c] * m.QD[c] + m.PE[c] * m.QE[c]


def pa_definition(m, a):
    r"""Price of activity a: the revenue from one unit of the activity.

    .. math::
        PA_a = \sum_c PXAC_{a,c} \, \theta_{a,c}

    where::

        PA     price of activity a: revenue per unit of the activity
        PXAC   producer price of commodity c from activity a
        theta  output of commodity c per unit of activity a
    """
    return m.PA[a] == sum(m.PXAC[a, c] * m.theta[a, c] for c in m.C)


def pinta_definition(m, a):
    r"""Price of the aggregate intermediate input of activity a.

    .. math::
        PINTA_a = \sum_c PQ_c \, ica_{c,a}

    where::

        PINTA  price of the aggregate intermediate input of activity a
        PQ     price of composite commodity c
        ica    commodity c per unit of the aggregate intermediate input of activity a
    """
    return m.PINTA[a] == sum(m.PQ[c] * m.ica[c, a] for c in m.C)


def pva_definition(m, a):
    r"""Revenue and costs of activity a.

    Revenue net of the activity tax pays for value added and for
    intermediate inputs.

    .. math::
        PA_a \, (1 - ta_a) \, QA_a = PVA_a \, QVA_a + PINTA_a \, QINTA_a

    where::

        PA     price of activity a: revenue per unit of the activity
        ta     tax rate on the revenue of activity a
        QA     level of activity a
        PVA    price of value added of activity a
        QVA    quantity of value added of activity a
        PINTA  price of the aggregate intermediate input of activity a
        QINTA  aggregate intermediate input of activity a
    """
    return m.PA[a] * (1.0 - m.ta[a]) * m.QA[a] == (
        m.PVA[a] * m.QVA[a] + m.PINTA[a] * m.QINTA[a]
    )


def cpi_definition(m):
    r"""Consumer price index.

    .. math::
        CPI = \sum_c cwts_c \, PQ_c

    where::

        CPI   consumer price index
        cwts  weight of commodity c in the consumer price index
        PQ    price of composite commodity c
    """
    return m.CPI == sum(m.cwts[c] * m.PQ[c] for c in m.C)


def dpi_definition(m):
    r"""Producer price index of output sold at home.

    .. math::
        DPI = \sum_c dwts_c \, PDS_c

    where::

        DPI   producer price index of output sold at home
        dwts  weight of commodity c in the producer price index
        PDS   supply price of commodity c produced and sold at home
    """
    return m.DPI == sum(m.dwts[c] * m.PDS[c] for c in m.CD)


# --------------------------------------------------------------------------
# Production and trade block
# --------------------------------------------------------------------------

def leontief_intermediate(m, a):
    r"""Aggregate intermediate input of activity a: a fixed amount per unit of activity.

    .. math::
        QINTA_a = inta_a \, QA_a

    where::

        QINTA  aggregate intermediate input of activity a
        inta   aggregate intermediate input per unit of activity a
        QA     level of activity a
    """
    return m.QINTA[a] == m.inta[a] * m.QA[a]


def leontief_value_added(m, a):
    r"""Value added of activity a: a fixed amount per unit of activity.

    .. math::
        QVA_a = iva_a \, QA_a

    where::

        QVA  quantity of value added of activity a
        iva  value added per unit of activity a
        QA   level of activity a
    """
    return m.QVA[a] == m.iva[a] * m.QA[a]


def ces_value_added(m, a):
    r"""Value added function of activity a: a CES function of the factors it uses.

    .. math::
        QVA_a = \alpha^{va}_a \left(\sum_f \delta^{va}_{f,a} \,
            QF_{f,a}^{-\rho^{va}_a}\right)^{-1/\rho^{va}_a}

    where::

        deltava  weight of factor f in the value added function of activity a
        QF       quantity of factor f used by activity a
        rhova    exponent of the value added function of activity a
        QVA      quantity of value added of activity a
        alphava  scale of the value added function of activity a
    """
    aggregate = sum(
        m.deltava[f, a] * m.QF[f, a] ** (-m.rhova[a])
        for f in m.F if is_active(value(m.deltava[f, a]))
    )
    return m.QVA[a] == m.alphava[a] * aggregate ** (-1.0 / m.rhova[a])


def ces_value_added_foc(m, f, a):
    r"""Demand of activity a for factor f.

    The activity hires a factor until what it pays for one more unit equals
    the value that unit adds.  The price it pays is the average price of the
    factor times a factor specific to the activity.

    .. math::
        WF_f \, WFDIST_{f,a} = PVA_a \, (1 - tva_a) \, QVA_a
            \left(\sum_{f'} \delta^{va}_{f',a} \, QF_{f',a}^{-\rho^{va}_a}\right)^{-1}
            \delta^{va}_{f,a} \, QF_{f,a}^{-\rho^{va}_a - 1}

    where::

        deltava  weight of factor f in the value added function of activity a
        QF       quantity of factor f used by activity a
        rhova    exponent of the value added function of activity a
        WF       average price of factor f
        WFDIST   price activity a pays for factor f, relative to the average price of f
        PVA      price of value added of activity a
        tva      tax rate on the value added of activity a
        QVA      quantity of value added of activity a
    """
    aggregate = sum(
        m.deltava[fp, a] * m.QF[fp, a] ** (-m.rhova[a])
        for fp in m.F if is_active(value(m.deltava[fp, a]))
    )
    return m.WF[f] * m.WFDIST[f, a] == (
        m.PVA[a] * (1.0 - m.tva[a]) * m.QVA[a]
        * aggregate ** (-1.0)
        * m.deltava[f, a]
        * m.QF[f, a] ** (-m.rhova[a] - 1.0)
    )


def intermediate_demand(m, c, a):
    r"""Use of commodity c as an intermediate input by activity a.

    .. math::
        QINT_{c,a} = ica_{c,a} \, QINTA_a

    where::

        QINT   commodity c used as intermediate input by activity a
        ica    commodity c per unit of the aggregate intermediate input of activity a
        QINTA  aggregate intermediate input of activity a
    """
    return m.QINT[c, a] == m.ica[c, a] * m.QINTA[a]


def commodity_production(m, a, c):
    r"""Output of commodity c by activity a: marketed plus consumed at home.

    .. math::
        QXAC_{a,c} + \sum_h QHA_{a,c,h} = \theta_{a,c} \, QA_a

    where::

        QXAC   marketed output of commodity c from activity a
        QHA    home consumption by household h of commodity c from activity a
        theta  output of commodity c per unit of activity a
        QA     level of activity a
    """
    return m.QXAC[a, c] + sum(m.QHA[a, c, h] for h in m.H) == (
        m.theta[a, c] * m.QA[a]
    )


def output_aggregation(m, c):
    r"""Marketed output of commodity c: a CES function of what each activity supplies.

    .. math::
        QX_c = \alpha^{ac}_c \left(\sum_a \delta^{ac}_{a,c} \,
            QXAC_{a,c}^{-\rho^{ac}_c}\right)^{-1/\rho^{ac}_c}

    where::

        deltaac  weight of activity a in the output aggregation function of commodity c
        QXAC     marketed output of commodity c from activity a
        rhoac    exponent of the output aggregation function of commodity c
        QX       marketed output of commodity c
        alphaac  scale of the output aggregation function of commodity c
    """
    aggregate = sum(
        m.deltaac[a, c] * m.QXAC[a, c] ** (-m.rhoac[c])
        for a in m.A if is_active(value(m.deltaac[a, c]))
    )
    return m.QX[c] == m.alphaac[c] * aggregate ** (-1.0 / m.rhoac[c])


def output_aggregation_foc(m, a, c):
    r"""Producer price of commodity c from activity a.

    The price that makes buyers of the commodity take the output of each
    activity in the proportions given by the aggregation function.

    .. math::
        PXAC_{a,c} = PX_c \, QX_c
            \left(\sum_{a'} \delta^{ac}_{a',c} \, QXAC_{a',c}^{-\rho^{ac}_c}\right)^{-1}
            \delta^{ac}_{a,c} \, QXAC_{a,c}^{-\rho^{ac}_c - 1}

    where::

        deltaac  weight of activity a in the output aggregation function of commodity c
        QXAC     marketed output of commodity c from activity a
        rhoac    exponent of the output aggregation function of commodity c
        PXAC     producer price of commodity c from activity a
        PX       producer price of the marketed output of commodity c
        QX       marketed output of commodity c
    """
    aggregate = sum(
        m.deltaac[ap, c] * m.QXAC[ap, c] ** (-m.rhoac[c])
        for ap in m.A if is_active(value(m.deltaac[ap, c]))
    )
    return m.PXAC[a, c] == (
        m.PX[c] * m.QX[c] * aggregate ** (-1.0)
        * m.deltaac[a, c]
        * m.QXAC[a, c] ** (-m.rhoac[c] - 1.0)
    )


def cet_transformation(m, c):
    r"""Transformation function: marketed output of commodity c divided between two markets.

    Applies to a commodity that is both exported and sold at home.

    .. math::
        QX_c = \alpha^t_c \left(\delta^t_c \, QE_c^{\rho^t_c}
            + (1 - \delta^t_c) \, QD_c^{\rho^t_c}\right)^{1/\rho^t_c}

    where::

        QX      marketed output of commodity c
        alphat  scale of the output transformation function of commodity c
        deltat  weight of exports in the output transformation function of commodity c
        QE      exports of commodity c
        rhot    exponent of the output transformation function of commodity c
        QD      domestic sales of the domestic output of commodity c
    """
    return m.QX[c] == m.alphat[c] * (
        m.deltat[c] * m.QE[c] ** m.rhot[c]
        + (1.0 - m.deltat[c]) * m.QD[c] ** m.rhot[c]
    ) ** (1.0 / m.rhot[c])


def export_supply(m, c):
    r"""Supply of exports of commodity c.

    The split of output between exports and domestic sales that earns the
    highest revenue.

    .. math::
        QE_c = QD_c \left(\frac{PE_c}{PDS_c} \,
            \frac{1 - \delta^t_c}{\delta^t_c}\right)^{1/(\rho^t_c - 1)}

    where::

        QE      exports of commodity c
        QD      domestic sales of the domestic output of commodity c
        PE      export price of commodity c, in domestic currency
        PDS     supply price of commodity c produced and sold at home
        deltat  weight of exports in the output transformation function of commodity c
        rhot    exponent of the output transformation function of commodity c
    """
    return m.QE[c] == m.QD[c] * (
        (m.PE[c] / m.PDS[c]) * ((1.0 - m.deltat[c]) / m.deltat[c])
    ) ** (1.0 / (m.rhot[c] - 1.0))


def cet_single_destination(m, c):
    r"""Output of a commodity that has only one market: exports, or domestic sales.

    .. math::
        QX_c = QD_c + QE_c

    where::

        QX  marketed output of commodity c
        QD  domestic sales of the domestic output of commodity c
        QE  exports of commodity c
    """
    return m.QX[c] == m.QD[c] + m.QE[c]


def armington_aggregation(m, c):
    r"""Composite supply function: imports and domestic sales of commodity c combined.

    Applies to a commodity that is both imported and produced at home.

    .. math::
        QQ_c = \alpha^q_c \left(\delta^q_c \, QM_c^{-\rho^q_c}
            + (1 - \delta^q_c) \, QD_c^{-\rho^q_c}\right)^{-1/\rho^q_c}

    where::

        QQ      composite supply of commodity c to the domestic market
        alphaq  scale of the composite supply function of commodity c
        deltaq  weight of imports in the composite supply function of commodity c
        QM      imports of commodity c
        rhoq    exponent of the composite supply function of commodity c
        QD      domestic sales of the domestic output of commodity c
    """
    return m.QQ[c] == m.alphaq[c] * (
        m.deltaq[c] * m.QM[c] ** (-m.rhoq[c])
        + (1.0 - m.deltaq[c]) * m.QD[c] ** (-m.rhoq[c])
    ) ** (-1.0 / m.rhoq[c])


def armington_cost_minimization(m, c):
    r"""Demand for imports of commodity c.

    The mix of imports and domestic sales that makes the composite at the
    lowest cost.

    .. math::
        QM_c = QD_c \left(\frac{PDD_c}{PM_c} \,
            \frac{\delta^q_c}{1 - \delta^q_c}\right)^{1/(1 + \rho^q_c)}

    where::

        QM      imports of commodity c
        QD      domestic sales of the domestic output of commodity c
        PDD     demand price of commodity c produced and sold at home
        PM      import price of commodity c, in domestic currency
        deltaq  weight of imports in the composite supply function of commodity c
        rhoq    exponent of the composite supply function of commodity c
    """
    return m.QM[c] == m.QD[c] * (
        (m.PDD[c] / m.PM[c]) * (m.deltaq[c] / (1.0 - m.deltaq[c]))
    ) ** (1.0 / (1.0 + m.rhoq[c]))


def armington_single_source(m, c):
    r"""Composite supply of a commodity that has only one source: imports, or home output.

    .. math::
        QQ_c = QD_c + QM_c

    where::

        QQ  composite supply of commodity c to the domestic market
        QD  domestic sales of the domestic output of commodity c
        QM  imports of commodity c
    """
    return m.QQ[c] == m.QD[c] + m.QM[c]


def transaction_demand(m, c):
    r"""Demand for commodity c as a trade input.

    The services needed to move all imports, exports and domestic sales.

    .. math::
        QT_c = \sum_{c'} \left(icm_{c,c'} \, QM_{c'} + ice_{c,c'} \, QE_{c'}
            + icd_{c,c'} \, QD_{c'}\right)

    where::

        QT   commodity c used as trade input
        icm  commodity c' used as trade input per unit of c imported
        QM   imports of commodity c
        ice  commodity c' used as trade input per unit of c exported
        QE   exports of commodity c
        icd  commodity c' used as trade input per unit of c sold at home
        QD   domestic sales of the domestic output of commodity c
    """
    return m.QT[c] == sum(
        m.icm[c, cp] * m.QM[cp]
        + m.ice[c, cp] * m.QE[cp]
        + m.icd[c, cp] * m.QD[cp]
        for cp in m.C
    )


# --------------------------------------------------------------------------
# Institution block
# --------------------------------------------------------------------------

def factor_income_definition(m, f):
    r"""Income of factor f: what all activities pay for it.

    .. math::
        YF_f = \sum_a WF_f \, WFDIST_{f,a} \, QF_{f,a}

    where::

        YF      income of factor f
        WF      average price of factor f
        WFDIST  price activity a pays for factor f, relative to the average price of f
        QF      quantity of factor f used by activity a
    """
    return m.YF[f] == sum(
        m.WF[f] * m.WFDIST[f, a] * m.QF[f, a] for a in m.A
    )


def institution_factor_income_definition(m, i, f):
    r"""Income of institution i from factor f.

    Factor income, net of the factor tax and of what is transferred abroad,
    is divided among domestic institutions in fixed shares.

    .. math::
        YIF_{i,f} = shif_{i,f} \left((1 - tf_f) \, YF_f - trnsfr_{ROW,f} \, EXR\right)

    where::

        YIF       income of institution i from factor f
        shif      share of institution i in the income of factor f
        tf        tax rate on the income of factor f
        YF        income of factor f
        tr_row_f  income of factor f paid to the rest of the world, in foreign currency
        EXR       exchange rate: domestic currency per unit of foreign currency
    """
    return m.YIF[i, f] == m.shif[i, f] * (
        (1.0 - m.tf[f]) * m.YF[f] - m.tr_row_f[f] * m.EXR
    )


def institution_income_definition(m, i):
    r"""Income of institution i (a household or an enterprise).

    Factor income, transfers from other such institutions, transfers from
    the government (which rise with the consumer price index) and transfers
    from the rest of the world.

    .. math::
        YI_i = \sum_f YIF_{i,f} + \sum_{i'} TRII_{i,i'}
            + trnsfr_{i,GOV} \, CPI + trnsfr_{i,ROW} \, EXR

    where::

        YI        income of institution i
        YIF       income of institution i from factor f
        TRII      transfer from institution i' to institution i
        tr_i_gov  transfer from the government to institution i, at base-year consumer prices
        CPI       consumer price index
        tr_i_row  transfer from the rest of the world to institution i, in foreign currency
        EXR       exchange rate: domestic currency per unit of foreign currency
    """
    return m.YI[i] == (
        sum(m.YIF[i, f] for f in m.F)
        + sum(m.TRII[i, ip] for ip in m.INSDNG)
        + m.tr_i_gov[i] * m.CPI
        + m.tr_i_row[i] * m.EXR
    )


def interinstitution_transfer_definition(m, i, ip):
    r"""Transfer from institution i' to institution i.

    A fixed share of the income of i' that is left after direct tax and
    saving.

    .. math::
        TRII_{i,i'} = shii_{i,i'} \, (1 - MPS_{i'}) \, (1 - TINS_{i'}) \, YI_{i'}

    where::

        TRII  transfer from institution i' to institution i
        shii  share of the net income of institution i' transferred to institution i
        MPS   saving rate of institution i
        TINS  direct tax rate of institution i
        YI    income of institution i
    """
    return m.TRII[i, ip] == m.shii[i, ip] * (
        1.0 - m.MPS[ip]
    ) * (1.0 - m.TINS[ip]) * m.YI[ip]


def household_expenditure_definition(m, h):
    r"""Consumption spending of household h.

    Income left after direct tax, saving, and transfers to other
    institutions.

    .. math::
        EH_h = \left(1 - \sum_i shii_{i,h}\right) (1 - MPS_h) \, (1 - TINS_h) \, YI_h

    where::

        EH    consumption spending of household h
        shii  share of the net income of institution i' transferred to institution i
        MPS   saving rate of institution i
        TINS  direct tax rate of institution i
        YI    income of institution i
    """
    return m.EH[h] == (
        1.0 - sum(m.shii[i, h] for i in m.INSDNG)
    ) * (1.0 - m.MPS[h]) * (1.0 - m.TINS[h]) * m.YI[h]


def market_household_demand(m, c, h):
    r"""Spending of household h on marketed commodity c (linear expenditure system).

    The household buys a subsistence quantity of every commodity.  It spends
    what is left of its budget on each commodity in a fixed marginal share.

    .. math::
        PQ_c \, QH_{c,h} = PQ_c \, \gamma^m_{c,h} + \beta^m_{c,h}
            \left(EH_h - \sum_{c'} PQ_{c'} \, \gamma^m_{c',h}
            - \sum_{a} \sum_{c'} PXAC_{a,c'} \, \gamma^h_{a,c',h}\right)

    where::

        EH      consumption spending of household h
        PQ      price of composite commodity c
        gammam  subsistence quantity of marketed commodity c for household h
        PXAC    producer price of commodity c from activity a
        gammah  subsistence quantity of home-consumed commodity c from activity a, household h
        QH      consumption of marketed commodity c by household h
        betam   marginal share of marketed commodity c in the spending of household h
    """
    supernumerary = m.EH[h] - sum(
        m.PQ[cp] * m.gammam[cp, h] for cp in m.C
    ) - sum(
        m.PXAC[a, cp] * m.gammah[a, cp, h]
        for a in m.A for cp in m.C
    )
    return m.PQ[c] * m.QH[c, h] == (
        m.PQ[c] * m.gammam[c, h] + m.betam[c, h] * supernumerary
    )


def home_household_demand(m, a, c, h):
    r"""Home consumption by household h of commodity c from activity a.

    The same linear expenditure system as for marketed commodities, with
    home consumption valued at the producer price.

    .. math::
        PXAC_{a,c} \, QHA_{a,c,h} = PXAC_{a,c} \, \gamma^h_{a,c,h} + \beta^h_{a,c,h}
            \left(EH_h - \sum_{c'} PQ_{c'} \, \gamma^m_{c',h}
            - \sum_{a'} \sum_{c'} PXAC_{a',c'} \, \gamma^h_{a',c',h}\right)

    where::

        EH      consumption spending of household h
        PQ      price of composite commodity c
        gammam  subsistence quantity of marketed commodity c for household h
        PXAC    producer price of commodity c from activity a
        gammah  subsistence quantity of home-consumed commodity c from activity a, household h
        QHA     home consumption by household h of commodity c from activity a
        betah   marginal share of home-consumed commodity c from activity a, household h
    """
    supernumerary = m.EH[h] - sum(
        m.PQ[cp] * m.gammam[cp, h] for cp in m.C
    ) - sum(
        m.PXAC[ap, cp] * m.gammah[ap, cp, h]
        for ap in m.A for cp in m.C
    )
    return m.PXAC[a, c] * m.QHA[a, c, h] == (
        m.PXAC[a, c] * m.gammah[a, c, h]
        + m.betah[a, c, h] * supernumerary
    )


def investment_demand(m, c):
    r"""Investment demand for commodity c: the base-year quantity times an adjustment factor.

    .. math::
        QINV_c = IADJ \; \overline{qinv}_c

    where::

        QINV     investment demand for commodity c
        IADJ     investment adjustment factor
        qbarinv  base-year investment demand for commodity c
    """
    return m.QINV[c] == m.IADJ * m.qbarinv[c]


def government_demand(m, c):
    r"""Government consumption of commodity c: the base-year quantity times an adjustment factor.

    .. math::
        QG_c = GADJ \; \overline{qg}_c

    where::

        QG     government consumption of commodity c
        GADJ   government consumption adjustment factor
        qbarg  base-year government consumption of commodity c
    """
    return m.QG[c] == m.GADJ * m.qbarg[c]


def government_income_definition(m):
    r"""Government revenue: all taxes, its factor income, and transfers from abroad.

    .. math::
        YG = \sum_i TINS_i \, YI_i + \sum_f tf_f \, YF_f
            + \sum_a tva_a \, PVA_a \, QVA_a + \sum_a ta_a \, PA_a \, QA_a

    .. math::
        \quad + EXR \sum_c tm_c \, pwm_c \, QM_c + EXR \sum_c te_c \, pwe_c \, QE_c
            + \sum_c tq_c \, PQ_c \, QQ_c + \sum_f YIF_{GOV,f} + trnsfr_{GOV,ROW} \, EXR

    where::

        YG          government revenue
        TINS        direct tax rate of institution i
        YI          income of institution i
        tf          tax rate on the income of factor f
        YF          income of factor f
        tva         tax rate on the value added of activity a
        PVA         price of value added of activity a
        QVA         quantity of value added of activity a
        ta          tax rate on the revenue of activity a
        PA          price of activity a: revenue per unit of the activity
        QA          level of activity a
        tm          tariff rate on imports of commodity c
        pwm         world price of imports of commodity c, in foreign currency
        QM          imports of commodity c
        EXR         exchange rate: domestic currency per unit of foreign currency
        te          tax rate on exports of commodity c
        pwe         world price of exports of commodity c, in foreign currency
        QE          exports of commodity c
        tq          sales tax rate on commodity c
        PQ          price of composite commodity c
        QQ          composite supply of commodity c to the domestic market
        YIF         income of institution i from factor f
        tr_gov_row  transfer from the rest of the world to the government, in foreign currency
    """
    return m.YG == (
        sum(m.TINS[i] * m.YI[i] for i in m.INSDNG)
        + sum(m.tf[f] * m.YF[f] for f in m.F)
        + sum(m.tva[a] * m.PVA[a] * m.QVA[a] for a in m.A)
        + sum(m.ta[a] * m.PA[a] * m.QA[a] for a in m.A)
        + sum(m.tm[c] * m.pwm[c] * m.QM[c] for c in m.C) * m.EXR
        + sum(m.te[c] * m.pwe[c] * m.QE[c] for c in m.C) * m.EXR
        + sum(m.tq[c] * m.PQ[c] * m.QQ[c] for c in m.C)
        + sum(m.YIF["GOV", f] for f in m.F)
        + m.tr_gov_row * m.EXR
    )


def government_expenditure_definition(m):
    r"""Government expenditure: consumption plus transfers to domestic institutions.

    .. math::
        EG = \sum_c PQ_c \, QG_c + CPI \sum_i trnsfr_{i,GOV}

    where::

        EG        government expenditure
        PQ        price of composite commodity c
        QG        government consumption of commodity c
        tr_i_gov  transfer from the government to institution i, at base-year consumer prices
        CPI       consumer price index
    """
    return (m.EG == sum(m.PQ[c] * m.QG[c] for c in m.C)
            + sum(m.tr_i_gov[i] for i in m.INSDNG) * m.CPI)


# --------------------------------------------------------------------------
# System constraint block
# --------------------------------------------------------------------------

def factor_market_equilibrium(m, f):
    r"""Market for factor f: the demand of all activities equals supply.

    .. math::
        \sum_a QF_{f,a} = QFS_f

    where::

        QF   quantity of factor f used by activity a
        QFS  supply of factor f
    """
    return sum(m.QF[f, a] for a in m.A) == m.QFS[f]


def commodity_market_equilibrium(m, c):
    r"""Market for composite commodity c: supply equals the sum of all uses.

    .. math::
        QQ_c = \sum_a QINT_{c,a} + \sum_h QH_{c,h} + QG_c + QINV_c + qdst_c + QT_c

    where::

        QQ    composite supply of commodity c to the domestic market
        QINT  commodity c used as intermediate input by activity a
        QH    consumption of marketed commodity c by household h
        QG    government consumption of commodity c
        QINV  investment demand for commodity c
        qdst  change in stocks of commodity c
        QT    commodity c used as trade input
    """
    return m.QQ[c] == (
        sum(m.QINT[c, a] for a in m.A)
        + sum(m.QH[c, h] for h in m.H)
        + m.QG[c] + m.QINV[c] + m.qdst[c] + m.QT[c]
    )


def current_account_balance(m):
    r"""Current account of the rest of the world, in foreign currency.

    Spending on imports and factor income sent abroad equals export receipts,
    transfers from abroad and foreign saving.

    .. math::
        \sum_c pwm_c \, QM_c + \sum_f trnsfr_{ROW,f}
            = \sum_c pwe_c \, QE_c + \sum_i trnsfr_{i,ROW} + FSAV

    where::

        pwm       world price of imports of commodity c, in foreign currency
        QM        imports of commodity c
        tr_row_f  income of factor f paid to the rest of the world, in foreign currency
        pwe       world price of exports of commodity c, in foreign currency
        QE        exports of commodity c
        tr_i_row  transfer from the rest of the world to institution i, in foreign currency
        FSAV      foreign saving, in foreign currency
    """
    return (sum(m.pwm[c] * m.QM[c] for c in m.C)
            + sum(m.tr_row_f[f] for f in m.F)
            == sum(m.pwe[c] * m.QE[c] for c in m.C)
            + sum(m.tr_i_row[i] for i in m.INSD)
            + m.FSAV)


def government_balance(m):
    r"""Government budget: revenue equals expenditure plus saving.

    .. math::
        YG = EG + GSAV

    where::

        YG    government revenue
        EG    government expenditure
        GSAV  government saving
    """
    return m.YG == m.EG + m.GSAV


def direct_tax_definition(m, i):
    r"""Direct tax rate of institution i: its base-year rate.

    .. math::
        TINS_i = \overline{tins}_i

    where::

        TINS     direct tax rate of institution i
        tinsbar  base-year direct tax rate of institution i
    """
    return m.TINS[i] == m.tinsbar[i]


def adjusted_direct_tax_definition(m, i):
    r"""Direct tax rate of institution i, when all rates move together.

    Used instead of ``direct_tax_definition`` by a closure that holds
    government saving fixed and lets direct taxes adjust.

    .. math::
        TINS_i = \overline{tins}_i + DTINS

    where::

        TINS     direct tax rate of institution i
        tinsbar  base-year direct tax rate of institution i
        DTINS    change in the direct tax rate, common to all institutions
    """
    return m.TINS[i] == m.tinsbar[i] + m.DTINS


def savings_rate_definition(m, i):
    r"""Saving rate of institution i: its base-year rate plus a common change.

    .. math::
        MPS_i = \overline{mps}_i + DMPS \; mps01_i

    where::

        MPS     saving rate of institution i
        mpsbar  base-year saving rate of institution i
        DMPS    change in the saving rate, common to all institutions
        mps01   1 if the saving rate of institution i may change, otherwise 0
    """
    return m.MPS[i] == m.mpsbar[i] + m.DMPS * m.mps01[i]


def savings_investment_balance(m):
    r"""Saving equals investment.

    Saving of households and enterprises, of the government and of the rest
    of the world pays for investment and for changes in stocks.  By Walras'
    law this condition follows from all the others, so the variable WALRAS
    must be zero at a solution.

    .. math::
        \sum_i MPS_i \, (1 - TINS_i) \, YI_i + GSAV + EXR \, FSAV
            = \sum_c PQ_c \, QINV_c + \sum_c PQ_c \, qdst_c + WALRAS

    where::

        MPS     saving rate of institution i
        TINS    direct tax rate of institution i
        YI      income of institution i
        GSAV    government saving
        FSAV    foreign saving, in foreign currency
        EXR     exchange rate: domestic currency per unit of foreign currency
        PQ      price of composite commodity c
        QINV    investment demand for commodity c
        qdst    change in stocks of commodity c
        WALRAS  saving-investment imbalance; zero at a solution
    """
    return (sum(
        m.MPS[i] * (1.0 - m.TINS[i]) * m.YI[i]
        for i in m.INSDNG
    ) + m.GSAV + m.FSAV * m.EXR
        == sum(m.PQ[c] * m.QINV[c] for c in m.C)
        + sum(m.PQ[c] * m.qdst[c] for c in m.C)
        + m.WALRAS)


def total_absorption_definition(m):
    r"""Total absorption: the value of everything the economy uses.

    .. math::
        TABS = \sum_h \sum_c PQ_c \, QH_{c,h}
            + \sum_a \sum_c \sum_h PXAC_{a,c} \, QHA_{a,c,h}
            + \sum_c PQ_c \, QG_c + \sum_c PQ_c \, QINV_c + \sum_c PQ_c \, qdst_c

    where::

        TABS  total absorption
        PQ    price of composite commodity c
        QH    consumption of marketed commodity c by household h
        PXAC  producer price of commodity c from activity a
        QHA   home consumption by household h of commodity c from activity a
        QG    government consumption of commodity c
        QINV  investment demand for commodity c
        qdst  change in stocks of commodity c
    """
    return m.TABS == (
        sum(m.PQ[c] * m.QH[c, h] for c in m.C for h in m.H)
        + sum(m.PXAC[a, c] * m.QHA[a, c, h]
              for a in m.A for c in m.C for h in m.H)
        + sum(m.PQ[c] * m.QG[c] for c in m.C)
        + sum(m.PQ[c] * m.QINV[c] for c in m.C)
        + sum(m.PQ[c] * m.qdst[c] for c in m.C)
    )


def investment_absorption_share(m):
    r"""Share of investment and changes in stocks in total absorption.

    .. math::
        INVSHR \; TABS = \sum_c PQ_c \, QINV_c + \sum_c PQ_c \, qdst_c

    where::

        INVSHR  share of investment and stock changes in total absorption
        TABS    total absorption
        PQ      price of composite commodity c
        QINV    investment demand for commodity c
        qdst    change in stocks of commodity c
    """
    return (m.INVSHR * m.TABS
            == sum(m.PQ[c] * m.QINV[c] for c in m.C)
            + sum(m.PQ[c] * m.qdst[c] for c in m.C))


def government_absorption_share(m):
    r"""Share of government consumption in total absorption.

    .. math::
        GOVSHR \; TABS = \sum_c PQ_c \, QG_c

    where::

        GOVSHR  share of government consumption in total absorption
        TABS    total absorption
        PQ      price of composite commodity c
        QG      government consumption of commodity c
    """
    return (m.GOVSHR * m.TABS
            == sum(m.PQ[c] * m.QG[c] for c in m.C))


# --------------------------------------------------------------------------
# The objective that the closure adds
# --------------------------------------------------------------------------

def walras_squared_definition(m):
    r"""The square of the saving-investment imbalance.

    .. math::
        WALRASSQR = WALRAS^2

    where::

        WALRASSQR  square of the saving-investment imbalance
        WALRAS     saving-investment imbalance; zero at a solution
    """
    return m.WALRASSQR == m.WALRAS ** 2


def walras_objective(m):
    r"""Objective of the solver: make the saving-investment imbalance as small as possible.

    Every equation of the model stays in place and WALRAS is left free.  A
    solution of the model is a point where this objective is zero.

    .. math::
        \min \; WALRASSQR

    where::

        WALRASSQR  square of the saving-investment imbalance
    """
    return m.WALRASSQR


#: The constraints of the model before its closure, by block of the published statement.
EQUATION_GROUPS = {
    "price": (
        "pm_definition", "pe_definition", "pdd_definition",
        "pq_definition", "px_definition", "pa_definition",
        "pinta_definition", "pva_definition", "cpi_definition",
        "dpi_definition",
    ),
    "production_trade": (
        "leontief_intermediate", "leontief_value_added",
        "ces_value_added", "ces_value_added_foc",
        "intermediate_demand", "commodity_production",
        "output_aggregation", "output_aggregation_foc",
        "cet_transformation", "export_supply",
        "cet_single_destination", "armington_aggregation",
        "armington_cost_minimization", "armington_single_source",
        "transaction_demand",
    ),
    "institution": (
        "factor_income_definition", "institution_factor_income_definition",
        "institution_income_definition",
        "interinstitution_transfer_definition",
        "household_expenditure_definition", "market_household_demand",
        "home_household_demand", "investment_demand",
        "government_demand", "government_income_definition",
        "government_expenditure_definition",
    ),
    "system": (
        "factor_market_equilibrium", "commodity_market_equilibrium",
        "current_account_balance", "government_balance",
        "direct_tax_definition", "savings_rate_definition",
        "savings_investment_balance", "total_absorption_definition",
        "investment_absorption_share", "government_absorption_share",
    ),
}
