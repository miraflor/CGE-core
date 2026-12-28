r"""Calibration of the Cameroon model: parameters recovered from the base year.

Calibration answers one question: which parameter values make the model
reproduce the observed base-year economy exactly?  Each function below
computes one base-year aggregate or one parameter from the data tables.

A trailing ``0`` marks a base-year value.  The functions are Pyomo parameter
rules: ``m`` is the model under construction and the remaining arguments are
the index (``i`` and ``j`` are sectors, ``lc`` is a labour category).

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
from pyomo.environ import prod


# --------------------------------------------------------------------------
# Elasticities
# --------------------------------------------------------------------------

def rhoc(m, i):
    r"""Exponent of the composite good function of sector i.

    The row ``rhoc`` of the data table ``zz`` holds the elasticity of
    substitution between imports and domestic sales, written :math:`\sigma^c_i`
    below.  The function uses the exponent derived from it.

    .. math::
        \rho^c_i = \frac{1}{\sigma^c_i} - 1

    where::

        zz  other data on sector i, one row per item
    """
    return 1 / m.zz['rhoc', i] - 1


def rhot(m, i):
    r"""Exponent of the output transformation function of sector i.

    The row ``rhot`` of the data table ``zz`` holds the elasticity of
    transformation between exports and domestic sales, written
    :math:`\sigma^t_i` below.  The function uses the exponent derived from it.

    .. math::
        \rho^t_i = \frac{1}{\sigma^t_i} + 1

    where::

        zz  other data on sector i, one row per item
    """
    return 1 / m.zz['rhot', i] + 1


# --------------------------------------------------------------------------
# Base-year prices
# --------------------------------------------------------------------------

def pwm(m, i):
    r"""World price of imports of sector i, in foreign currency.

    The domestic price of imports is the world price converted at the
    exchange rate, plus the tariff.  Solving for the world price:

    .. math::
        pw^m_i = \frac{p^{m0}_i}{(1 + tm^0_i) \, er}

    where::

        pm0  base-year domestic price of imports of sector i
        tm0  base-year tariff rate on imports of sector i
        er   exchange rate: domestic currency per unit of foreign currency
    """
    return m.pm0[i] / ((1 + m.tm0[i]) * m.er)


def pwe0(m, i):
    r"""Base-year world price of exports of sector i, in foreign currency.

    .. math::
        pw^{e0}_i = \frac{p^{e0}_i \, (1 + te_i)}{er}

    where::

        pe0  base-year domestic price of exports of sector i
        te   export duty rate on sector i
        er   exchange rate: domestic currency per unit of foreign currency
    """
    return m.pe0[i] * (1 + m.te[i]) / m.er


def pva0(m, i):
    r"""Base-year value added price of sector i.

    What remains of the output price after paying for intermediate inputs and
    the indirect tax.

    .. math::
        p^{va0}_i = p^{d0}_i - \sum_j io_{j,i} \, p^{d0}_j - itax_i

    where::

        pd0   base-year price of domestic sales of sector i
        io    input of good i per unit of output of sector j
        itax  indirect tax rate on the output of sector i
    """
    return m.pd0[i] - sum(m.io[j, i] * m.pd0[j] for j in m.i) - m.itax[i]


# --------------------------------------------------------------------------
# Base-year quantities
# --------------------------------------------------------------------------

def xxd0(m, i):
    r"""Base-year domestic sales of sector i: output less exports.

    .. math::
        xxd^0_i = xd^0_i - e^0_i

    where::

        xd0  base-year output of sector i
        e0   base-year exports of sector i
    """
    return m.xd0[i] - m.e0[i]


def ls0(m, lc):
    r"""Supply of labour of category lc: base-year employment in all sectors.

    .. math::
        ls_{lc} = \sum_i xle_{i,lc}

    where::

        xle  base-year employment of labour category lc in sector i
    """
    return sum(m.xle[i, lc] for i in m.i)


def x0(m, i):
    r"""Base-year supply of the composite good of sector i.

    The value of domestic sales plus, for a traded sector, the value of
    imports.  All base-year prices of composite goods equal 1.

    .. math::
        x^0_i = p^{d0}_i \, xxd^0_i + p^{m0}_i \, m^0_i

    where::

        pd0   base-year price of domestic sales of sector i
        xxd0  base-year domestic sales of sector i
        pm0   base-year domestic price of imports of sector i
        m0    base-year imports of sector i
    """
    return m.pd0[i] * m.xxd0[i] + (m.pm0[i] * m.m0[i] if i in m.it else 0)


def int0(m, i):
    r"""Base-year intermediate use of goods of sector i by all sectors.

    .. math::
        int^0_i = \sum_j io_{i,j} \, xd^0_j

    where::

        io   input of good i per unit of output of sector j
        xd0  base-year output of sector i
    """
    return sum(m.io[i, j] * m.xd0[j] for j in m.i)


def y0(m):
    r"""Base-year private income: value added of all sectors, net of depreciation.

    .. math::
        y^0 = \sum_i \left(p^{va0}_i \, xd^0_i - depr_i \, k_i\right)

    where::

        pva0  base-year value added price of sector i
        xd0   base-year output of sector i
        depr  depreciation rate of capital in sector i
        kap   capital stock of sector i
    """
    return sum(m.pva0[i] * m.xd0[i] - m.depr[i] * m.kap[i] for i in m.i)


# --------------------------------------------------------------------------
# Imports and the composite good (Armington)
# --------------------------------------------------------------------------

def delta(m, i):
    r"""Weight of imports in the composite good of sector i.

    Recovered from the condition that the base-year mix of imports and
    domestic sales minimises cost at base-year prices.

    .. math::
        \delta_i = \frac{d_i}{1 + d_i}, \qquad
        d_i = \frac{p^{m0}_i}{p^{d0}_i}
              \left(\frac{m^0_i}{xxd^0_i}\right)^{1 + \rho^c_i}

    where::

        pm0   base-year domestic price of imports of sector i
        pd0   base-year price of domestic sales of sector i
        m0    base-year imports of sector i
        xxd0  base-year domestic sales of sector i
        rhoc  exponent of the composite good function of sector i
    """
    d = (m.pm0[i] / m.pd0[i]
         * (m.m0[i] / m.xxd0[i]) ** (1 + m.rhoc[i]))
    return d / (1 + d)


def ac(m, i):
    r"""Scale of the composite good function of sector i.

    Chosen so that base-year imports and domestic sales give the base-year
    supply of the composite good.

    .. math::
        ac_i = \frac{x^0_i}
            {\left[\delta_i \left(m^0_i\right)^{-\rho^c_i}
             + (1 - \delta_i) \left(xxd^0_i\right)^{-\rho^c_i}\right]^{-1/\rho^c_i}}

    where::

        x0     base-year supply of the composite good of sector i
        delta  weight of imports in the composite good of sector i
        m0     base-year imports of sector i
        rhoc   exponent of the composite good function of sector i
        xxd0   base-year domestic sales of sector i
    """
    return m.x0[i] / (
        m.delta[i] * m.m0[i] ** (-m.rhoc[i])
        + (1 - m.delta[i]) * m.xxd0[i] ** (-m.rhoc[i])
    ) ** (-1 / m.rhoc[i])


# --------------------------------------------------------------------------
# Exports and the transformation of output
# --------------------------------------------------------------------------

def gamma(m, i):
    r"""Weight of exports in the output transformation of sector i.

    Recovered from the condition that the base-year split of output between
    exports and domestic sales maximises revenue at base-year prices.

    .. math::
        \gamma_i = \frac{1}{1 + \dfrac{p^{d0}_i}{p^{e0}_i}
            \left(\dfrac{e^0_i}{xxd^0_i}\right)^{\rho^t_i - 1}}

    where::

        pd0   base-year price of domestic sales of sector i
        pe0   base-year domestic price of exports of sector i
        e0    base-year exports of sector i
        xxd0  base-year domestic sales of sector i
        rhot  exponent of the output transformation function of sector i
    """
    return 1 / (1 + m.pd0[i] / m.pe0[i] * (m.e0[i] / m.xxd0[i]) ** (m.rhot[i] - 1))


def at(m, i):
    r"""Scale of the output transformation function of sector i.

    Chosen so that base-year exports and domestic sales give base-year output.

    .. math::
        at_i = \frac{xd^0_i}
            {\left[\gamma_i \left(e^0_i\right)^{\rho^t_i}
             + (1 - \gamma_i) \left(xxd^0_i\right)^{\rho^t_i}\right]^{1/\rho^t_i}}

    where::

        xd0    base-year output of sector i
        gamma  weight of exports in the output transformation of sector i
        e0     base-year exports of sector i
        rhot   exponent of the output transformation function of sector i
        xxd0   base-year domestic sales of sector i
    """
    return m.xd0[i] / (
        m.gamma[i] * m.e0[i] ** m.rhot[i]
        + (1 - m.gamma[i]) * m.xxd0[i] ** m.rhot[i]
    ) ** (1 / m.rhot[i])


# --------------------------------------------------------------------------
# Production
# --------------------------------------------------------------------------

def alphl(m, i, lc):
    r"""Share of labour category lc in the value added of sector i.

    With a Cobb-Douglas function the share of value added paid to a labour
    category in the base year is the exponent of that category.

    .. math::
        \alpha_{i,lc} = \frac{wdist_{i,lc} \, wa^0_{lc} \, xle_{i,lc}}
                             {p^{va0}_i \, xd^0_i}

    where::

        wdist  wage of labour category lc in sector i, relative to its average wage
        wa0    base-year average wage of labour category lc
        xle    base-year employment of labour category lc in sector i
        pva0   base-year value added price of sector i
        xd0    base-year output of sector i
    """
    return m.wdist[i, lc] * m.wa0[lc] * m.xle[i, lc] / (m.pva0[i] * m.xd0[i])


def ad(m, i):
    r"""Scale of the production function of sector i.

    Chosen so that base-year employment and capital produce base-year output.
    Capital receives the share of value added that labour does not.

    .. math::
        ad_i = \frac{xd^0_i}
            {\prod_{lc} xle_{i,lc}^{\alpha_{i,lc}} \;
             k_i^{\,1 - \sum_{lc} \alpha_{i,lc}}}

    where::

        xd0    base-year output of sector i
        xle    base-year employment of labour category lc in sector i
        alphl  share of labour category lc in the value added of sector i
        kap    capital stock of sector i
    """
    return m.xd0[i] / (
        prod([m.xle[i, lc] ** m.alphl[i, lc]
              for lc in m.lc if (i, lc) in m.LP])
        * m.kap[i] ** (1 - sum(m.alphl[i, lc]
                               for lc in m.lc if (i, lc) in m.LP)))
