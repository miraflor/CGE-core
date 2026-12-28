r"""Equations of the Cameroon model (Condon, Dahl and Devarajan 1987).

An open economy with eleven sectors and three categories of labour.

* Each sector produces with a Cobb-Douglas function of the labour categories
  it employs and of its own capital stock, which is given.
* In a traded sector, output is divided between exports and domestic sales by
  a constant elasticity of transformation (CET) function, and buyers at home
  purchase a composite of imports and domestic sales (Armington).  The other
  sectors sell their whole output at home.
* World demand for each export falls as its world price rises.
* Households save a given share of their income; investment equals total
  saving and is distributed among sectors in given shares.

Each function is one equation of ``camcge.gms`` (GAMS Model Library), under the
same name.  The functions are Pyomo constraint rules: ``m`` is the model and
the remaining arguments are the index (``i`` and ``j`` are sectors, ``lc`` is a
labour category).

Four symbols have another name in the code than in the formulas, because the
name of the GAMS source is taken in Python or by the model object ``m``:
imports :math:`m` are ``mq``, intermediate use :math:`int` is ``intm``,
investment demand :math:`id` is ``idv``, and the capital stock :math:`k` is
``kap``.

Each docstring ends with a list of the symbols in its formula.  The meanings
are copied from the declarations in ``model.py``.  A meaning therefore keeps
the index letter of the declaration (``sector i``), also where the formula
uses another letter for the same position (``j``).
"""
from pyomo.environ import prod, value


# --------------------------------------------------------------------------
# Prices
# --------------------------------------------------------------------------

def pmdef(m, i):
    r"""Domestic price of imports of sector i: the world price plus the tariff.

    .. math::
        p^m_i = pw^m_i \, er \, (1 + tm_i)

    where::

        pm   domestic price of imports of sector i
        pwm  world price of imports of sector i, in foreign currency
        er   exchange rate: domestic currency per unit of foreign currency
        tm   tariff rate on imports of sector i
    """
    return m.pm[i] == m.pwm[i] * m.er * (1 + m.tm[i])


def pedef(m, i):
    r"""Domestic price of exports of sector i: the world price less the export duty.

    .. math::
        p^e_i \, (1 + te_i) = pw^e_i \, er

    where::

        pe   domestic price of exports of sector i
        te   export duty rate on sector i
        pwe  world price of exports of sector i, in foreign currency
        er   exchange rate: domestic currency per unit of foreign currency
    """
    return m.pe[i] * (1 + m.te[i]) == m.pwe[i] * m.er


def absorption(m, i):
    r"""Value of the composite good of sector i: domestic sales plus imports.

    Only a traded sector has imports.

    .. math::
        p_i \, x_i = p^d_i \, xxd_i + p^m_i \, m_i

    where::

        p    price of the composite good of sector i
        x    supply of the composite good of sector i
        pd   price of domestic sales of sector i
        xxd  domestic sales of sector i
        pm   domestic price of imports of sector i
        mq   imports of sector i
    """
    return m.p[i] * m.x[i] == m.pd[i] * m.xxd[i] + (m.pm[i] * m.mq[i] if i in m.it else 0)


def sales(m, i):
    r"""Value of the output of sector i: domestic sales plus exports.

    Only a traded sector has exports.

    .. math::
        p^x_i \, xd_i = p^d_i \, xxd_i + p^e_i \, e_i

    where::

        px   average price of the output of sector i
        xd   output of sector i
        pd   price of domestic sales of sector i
        xxd  domestic sales of sector i
        pe   domestic price of exports of sector i
        e    exports of sector i
    """
    return m.px[i] * m.xd[i] == m.pd[i] * m.xxd[i] + (m.pe[i] * m.e[i] if i in m.it else 0)


def actp(m, i):
    r"""Value added price of sector i.

    The output price, net of indirect tax, pays for value added and for
    intermediate inputs.

    .. math::
        p^x_i \, (1 - itax_i) = p^{va}_i + \sum_j io_{j,i} \, p_j

    where::

        px    average price of the output of sector i
        itax  indirect tax rate on the output of sector i
        pva   value added price of sector i
        io    input of good i per unit of output of sector j
        p     price of the composite good of sector i
    """
    return m.px[i] * (1 - m.itax[i]) == m.pva[i] + sum(m.io[j, i] * m.p[j] for j in m.i)


def pkdef(m, i):
    r"""Price of a unit of capital installed in sector i.

    A unit of capital is a fixed bundle of goods, so its price is the cost of
    that bundle.

    .. math::
        p^k_i = \sum_j p_j \, imat_{j,i}

    where::

        pk    price of a unit of capital installed in sector i
        p     price of the composite good of sector i
        imat  share of good i in the capital goods bought by sector j
    """
    return m.pk[i] == sum(m.p[j] * m.imat[j, i] for j in m.i)


# --------------------------------------------------------------------------
# Output and factors of production
# --------------------------------------------------------------------------

def activity(m, i):
    r"""Production function of sector i.

    The product runs over the labour categories the sector employs.

    .. math::
        xd_i = ad_i \prod_{lc} l_{i,lc}^{\alpha_{i,lc}} \;
               k_i^{\,1 - \sum_{lc} \alpha_{i,lc}}

    where::

        xd     output of sector i
        ad     scale of the production function of sector i
        l      employment of labour category lc in sector i
        alphl  share of labour category lc in the value added of sector i
        kap    capital stock of sector i
    """
    return (m.xd[i] == m.ad[i]
            * prod([m.l[i, lc] ** m.alphl[i, lc]
                    for lc in m.lc if (i, lc) in m.LP])
            * m.kap[i] ** (1 - sum(m.alphl[i, lc]
                                   for lc in m.lc if (i, lc) in m.LP)))


def profitmax(m, i, lc):
    r"""Demand of sector i for labour of category lc.

    A profit-maximising sector pays each labour category its share alpha of
    value added.  The wage a sector pays is the average wage of the category
    times a sector-specific factor.

    .. math::
        wa_{lc} \, wdist_{i,lc} \, l_{i,lc} = xd_i \, p^{va}_i \, \alpha_{i,lc}

    where::

        wa     average wage of labour category lc
        wdist  wage of labour category lc in sector i, relative to its average wage
        l      employment of labour category lc in sector i
        xd     output of sector i
        pva    value added price of sector i
        alphl  share of labour category lc in the value added of sector i
    """
    return m.wa[lc] * m.wdist[i, lc] * m.l[i, lc] == m.xd[i] * m.pva[i] * m.alphl[i, lc]


def lmequil(m, lc):
    r"""Market for labour of category lc: employment in all sectors equals supply.

    .. math::
        \sum_i l_{i,lc} = ls^0_{lc}

    where::

        l    employment of labour category lc in sector i
        ls0  supply of labour of category lc
    """
    return sum(m.l[i, lc] for i in m.i if (i, lc) in m.LP) == m.ls0[lc]


# --------------------------------------------------------------------------
# Exports and the transformation of output
# --------------------------------------------------------------------------

def cet(m, i):
    r"""Transformation function: output of traded sector i divided between two markets.

    .. math::
        xd_i = at_i \left[\gamma_i \, e_i^{\rho^t_i}
            + (1 - \gamma_i) \, xxd_i^{\rho^t_i}\right]^{1/\rho^t_i}

    where::

        xd     output of sector i
        at     scale of the output transformation function of sector i
        gamma  weight of exports in the output transformation of sector i
        e      exports of sector i
        rhot   exponent of the output transformation function of sector i
        xxd    domestic sales of sector i
    """
    return m.xd[i] == m.at[i] * (
        m.gamma[i] * m.e[i] ** m.rhot[i]
        + (1 - m.gamma[i]) * m.xxd[i] ** m.rhot[i]
    ) ** (1 / m.rhot[i])


def edemand(m, i):
    r"""World demand for exports of sector i.

    Demand falls when the world price of the export rises above its base-year
    level.

    .. math::
        \frac{e_i}{e^0_i} = \left(\frac{pw^{e0}_i}{pw^e_i}\right)^{\eta_i}

    where::

        e     exports of sector i
        e0    base-year exports of sector i
        pwe0  base-year world price of exports of sector i, in foreign currency
        pwe   world price of exports of sector i, in foreign currency
        eta   price elasticity of world demand for exports of sector i
    """
    return m.e[i] / m.e0[i] == (m.pwe0[i] / m.pwe[i]) ** m.eta[i]


def esupply(m, i):
    r"""Supply of exports of sector i.

    The split of output between exports and domestic sales that earns the
    highest revenue.

    .. math::
        \frac{e_i}{xxd_i} = \left[\frac{p^e_i}{p^d_i} \,
            \frac{1 - \gamma_i}{\gamma_i}\right]^{1/(\rho^t_i - 1)}

    where::

        e      exports of sector i
        xxd    domestic sales of sector i
        pe     domestic price of exports of sector i
        pd     price of domestic sales of sector i
        gamma  weight of exports in the output transformation of sector i
        rhot   exponent of the output transformation function of sector i
    """
    return m.e[i] / m.xxd[i] == (
        m.pe[i] / m.pd[i] * (1 - m.gamma[i]) / m.gamma[i]
    ) ** (1 / (m.rhot[i] - 1))


# --------------------------------------------------------------------------
# Imports and the composite good
# --------------------------------------------------------------------------

def armington(m, i):
    r"""Composite good function: imports and domestic sales of traded sector i combined.

    .. math::
        x_i = ac_i \left[\delta_i \, m_i^{-\rho^c_i}
            + (1 - \delta_i) \, xxd_i^{-\rho^c_i}\right]^{-1/\rho^c_i}

    where::

        x      supply of the composite good of sector i
        ac     scale of the composite good function of sector i
        delta  weight of imports in the composite good of sector i
        mq     imports of sector i
        rhoc   exponent of the composite good function of sector i
        xxd    domestic sales of sector i
    """
    return m.x[i] == m.ac[i] * (
        m.delta[i] * m.mq[i] ** (-m.rhoc[i])
        + (1 - m.delta[i]) * m.xxd[i] ** (-m.rhoc[i])
    ) ** (-1 / m.rhoc[i])


def costmin(m, i):
    r"""Demand for imports of sector i.

    The mix of imports and domestic sales that makes the composite good at the
    lowest cost.

    .. math::
        \frac{m_i}{xxd_i} = \left[\frac{p^d_i}{p^m_i} \,
            \frac{\delta_i}{1 - \delta_i}\right]^{1/(1 + \rho^c_i)}

    where::

        mq     imports of sector i
        xxd    domestic sales of sector i
        pd     price of domestic sales of sector i
        pm     domestic price of imports of sector i
        delta  weight of imports in the composite good of sector i
        rhoc   exponent of the composite good function of sector i
    """
    return m.mq[i] / m.xxd[i] == (
        m.pd[i] / m.pm[i] * m.delta[i] / (1 - m.delta[i])
    ) ** (1 / (1 + m.rhoc[i]))


def xxdsn(m, i):
    r"""A non-traded sector sells its whole output at home.

    .. math::
        xxd_i = xd_i

    where::

        xxd  domestic sales of sector i
        xd   output of sector i
    """
    return m.xxd[i] == m.xd[i]


def xsn(m, i):
    r"""The composite good of a non-traded sector is its domestic sales alone.

    .. math::
        x_i = xxd_i

    where::

        x    supply of the composite good of sector i
        xxd  domestic sales of sector i
    """
    return m.x[i] == m.xxd[i]


# --------------------------------------------------------------------------
# Demand
# --------------------------------------------------------------------------

def inteq(m, j):
    r"""Intermediate use of goods of sector j by all sectors.

    .. math::
        int_j = \sum_i io_{j,i} \, xd_i

    where::

        intm  intermediate use of goods of sector i
        io    input of good i per unit of output of sector j
        xd    output of sector i
    """
    return m.intm[j] == sum(m.io[j, i] * m.xd[i] for i in m.i)


def dsteq(m, i):
    r"""Inventory investment in goods of sector i: proportional to output.

    .. math::
        dst_i = dstr_i \, xd_i

    where::

        dst   inventory investment in goods of sector i
        dstr  inventory investment per unit of output of sector i
        xd    output of sector i
    """
    return m.dst[i] == m.dstr[i] * m.xd[i]


def cdeq(m, i):
    r"""Private consumption of goods of sector i.

    Households spend their income, net of saving, in fixed shares.

    .. math::
        p_i \, cd_i = cles_i \, (1 - mps) \, y

    where::

        p     price of the composite good of sector i
        cd    private consumption of goods of sector i
        cles  share of sector i in private consumption spending
        mps   saving rate of households
        y     private income
    """
    return m.p[i] * m.cd[i] == m.cles[i] * (1 - m.mps) * m.y


# --------------------------------------------------------------------------
# Income, taxes and saving
# --------------------------------------------------------------------------

def gdp(m):
    r"""Private income: value added of all sectors, net of depreciation.

    .. math::
        y = \sum_i p^{va}_i \, xd_i - deprecia

    where::

        y         private income
        pva       value added price of sector i
        xd        output of sector i
        deprecia  depreciation expenditure
    """
    return m.y == sum(m.pva[i] * m.xd[i] for i in m.i) - m.deprecia


def hhsaveq(m):
    r"""Household saving: the share mps of private income.

    .. math::
        hhsav = mps \, y

    where::

        hhsav  household saving
        mps    saving rate of households
        y      private income
    """
    return m.hhsav == m.mps * m.y


def greq(m):
    r"""Government revenue: tariffs, export duties and indirect taxes.

    .. math::
        gr = tariff + duty + indtax

    where::

        gr      government revenue
        tariff  tariff revenue
        duty    export duty revenue
        indtax  indirect tax revenue
    """
    return m.gr == m.tariff + m.duty + m.indtax


def gruse(m):
    r"""Use of government revenue: consumption and saving.

    .. math::
        gr = \sum_i p_i \, gd_i + govsav

    where::

        gr      government revenue
        p       price of the composite good of sector i
        gd      government consumption of goods of sector i
        govsav  government saving
    """
    return m.gr == sum(m.p[i] * m.gd[i] for i in m.i) + m.govsav


def gdeq(m, i):
    r"""Government consumption of goods of sector i: a fixed share of its total.

    .. math::
        gd_i = gles_i \, gdtot

    where::

        gd     government consumption of goods of sector i
        gles   share of sector i in government consumption
        gdtot  total volume of government consumption
    """
    return m.gd[i] == m.gles[i] * m.gdtot


def tariffdef(m):
    r"""Tariff revenue, in domestic currency.

    .. math::
        tariff = er \sum_i tm_i \, m_i \, pw^m_i

    where::

        tariff  tariff revenue
        tm      tariff rate on imports of sector i
        mq      imports of sector i
        pwm     world price of imports of sector i, in foreign currency
        er      exchange rate: domestic currency per unit of foreign currency
    """
    return m.tariff == sum(m.tm[i] * m.mq[i] * m.pwm[i] for i in m.it) * m.er


def indtaxdef(m):
    r"""Indirect tax revenue: a share of the value of output of every sector.

    .. math::
        indtax = \sum_i itax_i \, p^x_i \, xd_i

    where::

        indtax  indirect tax revenue
        itax    indirect tax rate on the output of sector i
        px      average price of the output of sector i
        xd      output of sector i
    """
    return m.indtax == sum(m.itax[i] * m.px[i] * m.xd[i] for i in m.i)


def dutydef(m):
    r"""Export duty revenue.

    .. math::
        duty = \sum_i te_i \, e_i \, p^e_i

    where::

        duty  export duty revenue
        te    export duty rate on sector i
        e     exports of sector i
        pe    domestic price of exports of sector i
    """
    return m.duty == sum(m.te[i] * m.e[i] * m.pe[i] for i in m.it)


def depreq(m):
    r"""Depreciation expenditure: the cost of replacing worn-out capital.

    .. math::
        deprecia = \sum_i depr_i \, p^k_i \, k_i

    where::

        deprecia  depreciation expenditure
        depr      depreciation rate of capital in sector i
        pk        price of a unit of capital installed in sector i
        kap       capital stock of sector i
    """
    return m.deprecia == sum(m.depr[i] * m.pk[i] * m.kap[i] for i in m.i)


def totsav(m):
    r"""Total saving: households, government, depreciation and foreign saving.

    Foreign saving is converted to domestic currency.

    .. math::
        savings = hhsav + govsav + deprecia + fsav \, er

    where::

        savings   total saving
        hhsav     household saving
        govsav    government saving
        deprecia  depreciation expenditure
        fsav      foreign saving, in foreign currency
        er        exchange rate: domestic currency per unit of foreign currency
    """
    return m.savings == m.hhsav + m.govsav + m.deprecia + m.fsav * m.er


# --------------------------------------------------------------------------
# Investment
# --------------------------------------------------------------------------

def prodinv(m, i):
    r"""Investment in sector i.

    Saving that remains after inventory investment is distributed among
    sectors in fixed shares.

    .. math::
        p^k_i \, dk_i = kio_i \, savings - kio_i \sum_j dst_j \, p_j

    where::

        pk       price of a unit of capital installed in sector i
        dk       investment in sector i
        kio      share of sector i in total investment
        savings  total saving
        dst      inventory investment in goods of sector i
        p        price of the composite good of sector i
    """
    return (m.pk[i] * m.dk[i] == m.kio[i] * m.savings
            - m.kio[i] * sum(m.dst[j] * m.p[j] for j in m.i))


def ieq(m, i):
    r"""Investment demand for goods of sector i.

    The goods needed to build the new capital of all sectors.

    .. math::
        id_i = \sum_j imat_{i,j} \, dk_j

    where::

        idv   investment demand for goods of sector i
        imat  share of good i in the capital goods bought by sector j
        dk    investment in sector i
    """
    return m.idv[i] == sum(m.imat[i, j] * m.dk[j] for j in m.i)


# --------------------------------------------------------------------------
# Markets
# --------------------------------------------------------------------------

def caeq(m):
    r"""Current account, in foreign currency.

    Export receipts plus foreign saving pay for imports.  By Walras' law this
    condition follows from all the others, so the closure drops it.

    .. math::
        \sum_i pw^m_i \, m_i = \sum_i pw^e_i \, e_i + fsav

    where::

        pwm   world price of imports of sector i, in foreign currency
        mq    imports of sector i
        pwe   world price of exports of sector i, in foreign currency
        e     exports of sector i
        fsav  foreign saving, in foreign currency
    """
    return (sum(m.pwm[i] * m.mq[i] for i in m.it)
            == sum(m.pwe[i] * m.e[i] for i in m.it) + m.fsav)


def equil(m, i):
    r"""Market for the composite good of sector i: supply equals the sum of all uses.

    .. math::
        x_i = int_i + cd_i + gd_i + id_i + dst_i

    where::

        x     supply of the composite good of sector i
        intm  intermediate use of goods of sector i
        cd    private consumption of goods of sector i
        gd    government consumption of goods of sector i
        idv   investment demand for goods of sector i
        dst   inventory investment in goods of sector i
    """
    return m.x[i] == m.intm[i] + m.cd[i] + m.gd[i] + m.idv[i] + m.dst[i]


def obj(m):
    r"""Utility of private consumption, used as the objective of the solver.

    Once the model is square the equations alone determine the solution.  The
    objective gives the solver a well-defined problem and reports welfare.
    The product runs over the goods that households consume.

    .. math::
        \Omega = \prod_i cd_i^{\,cles_i}

    where::

        cd    private consumption of goods of sector i
        cles  share of sector i in private consumption spending
    """
    return prod([m.cd[i] ** m.cles[i] for i in m.i if value(m.cles[i]) > 0])
