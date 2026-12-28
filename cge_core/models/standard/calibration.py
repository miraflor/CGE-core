r"""Calibration of the standard CGE model: parameters recovered from the base year.

Calibration answers one question: which parameter values make the model
reproduce the observed base-year economy exactly, when every price equals 1?
Each function below computes one base-year aggregate or one parameter.

A trailing ``0`` marks a base-year value (``Y0``, ``Z0``, ``Q0`` ...).  The
functions are Pyomo parameter rules: ``m`` is the model under construction and
the remaining arguments are the index.

Each docstring ends with a list of the symbols in its formula.  The meanings
are copied from the declarations in ``model.py``.  A meaning therefore keeps
the index letter of the declaration (``sector i``), also where the formula
uses another letter for the same position (``j``).
"""
from pyomo.environ import prod


# --------------------------------------------------------------------------
# Base-year aggregates
# --------------------------------------------------------------------------

def Y0(m, i):
    r"""Base-year value added of sector i: its payments to all factors.

    .. math::
        Y^0_i = \sum_h F^0_{h,i}

    where::

        F0  base-year input of factor h in sector i
    """
    return sum(m.F0[h, i] for h in m.h)


def Z0(m, j):
    r"""Base-year gross output of sector j: value added plus intermediate inputs.

    .. math::
        Z^0_j = Y^0_j + \sum_i X^0_{i,j}

    where::

        Y0  base-year value added of sector i
        X0  base-year use of good i as an input by sector j
    """
    return m.Y0[j] + sum(m.X0[i, j] for i in m.i)


def Q0(m, i):
    r"""Base-year supply of composite good i: the sum of all its uses.

    The composite good is what buyers at home purchase: a mix of the imported
    and the domestically produced variety of good i.

    .. math::
        Q^0_i = X^{p0}_i + X^{g0}_i + X^{v0}_i + \sum_j X^0_{i,j}

    where::

        Xp0  base-year household consumption of good i
        Xg0  base-year government consumption of good i
        Xv0  base-year investment demand for good i
        X0   base-year use of good i as an input by sector j
    """
    return m.Xp0[i] + m.Xg0[i] + m.Xv0[i] + sum(m.X0[i, j] for j in m.i)


def D0(m, i):
    r"""Base-year domestic sales of good i: output including production tax, less exports.

    .. math::
        D^0_i = (1 + \tau^z_i) \, Z^0_i - E^0_i

    where::

        tauz  production tax rate on good i
        Z0    base-year gross output of sector i
        E0    base-year exports of good i
    """
    return (1 + m.tauz[i]) * m.Z0[i] - m.E0[i]


# --------------------------------------------------------------------------
# Tax and saving rates
# --------------------------------------------------------------------------

def tauz(m, i):
    r"""Production tax rate on good i implied by the base year.

    .. math::
        \tau^z_i = \frac{T^{z0}_i}{Z^0_i}

    where::

        Tz0  base-year production tax paid by sector i
        Z0   base-year gross output of sector i
    """
    return m.Tz0[i] / m.Z0[i]


def taum(m, i):
    r"""Import tariff rate on good i implied by the base year.

    .. math::
        \tau^m_i = \frac{T^{m0}_i}{M^0_i}

    where::

        Tm0  base-year import tariff paid on good i
        M0   base-year imports of good i
    """
    return m.Tm0[i] / m.M0[i]


def taud(m):
    r"""Direct tax rate: base-year direct tax as a share of factor income.

    .. math::
        \tau^d = \frac{T^{d0}}{\sum_h FF_h}

    where::

        Td0  base-year direct tax paid by the household
        FF   household endowment of factor h
    """
    return m.Td0 / sum(m.FF[h] for h in m.h)


def ssp(m):
    r"""Household saving rate: base-year household saving as a share of factor income.

    .. math::
        ss^p = \frac{S^{p0}}{\sum_h FF_h}

    where::

        Sp0  base-year household saving
        FF   household endowment of factor h
    """
    return m.Sp0 / sum(m.FF[h] for h in m.h)


def ssg(m):
    r"""Government saving rate: base-year government saving as a share of tax revenue.

    .. math::
        ss^g = \frac{S^{g0}}{T^{d0} + \sum_i T^{z0}_i + \sum_i T^{m0}_i}

    where::

        Sg0  base-year government saving
        Td0  base-year direct tax paid by the household
        Tz0  base-year production tax paid by sector i
        Tm0  base-year import tariff paid on good i
    """
    return m.Sg0 / (m.Td0 + sum(m.Tz0[i] for i in m.i) + sum(m.Tm0[i] for i in m.i))


# --------------------------------------------------------------------------
# Production
# --------------------------------------------------------------------------

def beta(m, h, i):
    r"""Cost share of factor h in the value added of sector i.

    With a Cobb-Douglas function the share observed in the base year is the
    exponent of the factor.

    .. math::
        \beta_{h,i} = \frac{F^0_{h,i}}{\sum_k F^0_{k,i}}

    where::

        F0  base-year input of factor h in sector i
    """
    return m.F0[h, i] / sum(m.F0[k, i] for k in m.h)


def b(m, i):
    r"""Scale of the value added function of sector i.

    Chosen so that base-year factor inputs produce base-year value added.

    .. math::
        b_i = \frac{Y^0_i}{\prod_h \left(F^0_{h,i}\right)^{\beta_{h,i}}}

    where::

        Y0    base-year value added of sector i
        F0    base-year input of factor h in sector i
        beta  cost share of factor h in the value added of sector i
    """
    return m.Y0[i] / prod([m.F0[h, i] ** m.beta[h, i] for h in m.h])


def ax(m, i, j):
    r"""Input of good i needed per unit of output of sector j (fixed coefficient).

    .. math::
        ax_{i,j} = \frac{X^0_{i,j}}{Z^0_j}

    where::

        X0  base-year use of good i as an input by sector j
        Z0  base-year gross output of sector i
    """
    return m.X0[i, j] / m.Z0[j]


def ay(m, i):
    r"""Value added needed per unit of output of sector i (fixed coefficient).

    .. math::
        ay_i = \frac{Y^0_i}{Z^0_i}

    where::

        Y0  base-year value added of sector i
        Z0  base-year gross output of sector i
    """
    return m.Y0[i] / m.Z0[i]


# --------------------------------------------------------------------------
# Final demand
# --------------------------------------------------------------------------

def alpha(m, i):
    r"""Share of good i in household consumption spending.

    .. math::
        \alpha_i = \frac{X^{p0}_i}{\sum_j X^{p0}_j}

    where::

        Xp0  base-year household consumption of good i
    """
    return m.Xp0[i] / sum(m.Xp0[j] for j in m.i)


def mu(m, i):
    r"""Share of good i in government consumption spending.

    .. math::
        \mu_i = \frac{X^{g0}_i}{\sum_j X^{g0}_j}

    where::

        Xg0  base-year government consumption of good i
    """
    return m.Xg0[i] / sum(m.Xg0[j] for j in m.i)


def lambd(m, i):
    r"""Share of good i in investment spending, which equals total saving.

    The name is ``lambd`` because ``lambda`` is a reserved word in Python.

    .. math::
        \lambda_i = \frac{X^{v0}_i}{S^{p0} + S^{g0} + S^f}

    where::

        Xv0  base-year investment demand for good i
        Sp0  base-year household saving
        Sg0  base-year government saving
        Sf   foreign saving, in foreign currency
    """
    return m.Xv0[i] / (m.Sp0 + m.Sg0 + m.Sf)


# --------------------------------------------------------------------------
# Imports and the composite good (Armington)
# --------------------------------------------------------------------------

def eta(m, i):
    r"""Exponent of the composite good function, from the elasticity of substitution.

    .. math::
        \eta_i = \frac{\sigma_i - 1}{\sigma_i}

    where::

        sigma  elasticity of substitution between imports and domestic good i
    """
    return (m.sigma[i] - 1) / m.sigma[i]


def deltam(m, i):
    r"""Weight of imports in composite good i.

    Recovered from the condition that the base-year mix of imports and
    domestic sales minimises cost at base-year prices.  The import price
    includes the tariff.

    .. math::
        \delta^m_i = \frac{(1 + \tau^m_i) \left(M^0_i\right)^{1 - \eta_i}}
                          {(1 + \tau^m_i) \left(M^0_i\right)^{1 - \eta_i}
                           + \left(D^0_i\right)^{1 - \eta_i}}

    where::

        taum  import tariff rate on good i
        M0    base-year imports of good i
        eta   exponent of the composite good function of good i
        D0    base-year domestic sales of good i
    """
    return ((1 + m.taum[i]) * m.M0[i] ** (1 - m.eta[i])
            / ((1 + m.taum[i]) * m.M0[i] ** (1 - m.eta[i])
               + m.D0[i] ** (1 - m.eta[i])))


def deltad(m, i):
    r"""Weight of the domestic good in composite good i.

    .. math::
        \delta^d_i = \frac{\left(D^0_i\right)^{1 - \eta_i}}
                          {(1 + \tau^m_i) \left(M^0_i\right)^{1 - \eta_i}
                           + \left(D^0_i\right)^{1 - \eta_i}}

    where::

        D0    base-year domestic sales of good i
        eta   exponent of the composite good function of good i
        taum  import tariff rate on good i
        M0    base-year imports of good i
    """
    return (m.D0[i] ** (1 - m.eta[i])
            / ((1 + m.taum[i]) * m.M0[i] ** (1 - m.eta[i])
               + m.D0[i] ** (1 - m.eta[i])))


def gamma(m, i):
    r"""Scale of the composite good function of good i.

    Chosen so that base-year imports and domestic sales give the base-year
    supply of the composite good.

    .. math::
        \gamma_i = \frac{Q^0_i}
            {\left[\delta^m_i \left(M^0_i\right)^{\eta_i}
             + \delta^d_i \left(D^0_i\right)^{\eta_i}\right]^{1/\eta_i}}

    where::

        Q0      base-year supply of composite good i
        deltam  weight of imports in composite good i
        M0      base-year imports of good i
        eta     exponent of the composite good function of good i
        deltad  weight of the domestic good in composite good i
        D0      base-year domestic sales of good i
    """
    return m.Q0[i] / (
        m.deltam[i] * m.M0[i] ** m.eta[i]
        + m.deltad[i] * m.D0[i] ** m.eta[i]
    ) ** (1 / m.eta[i])


# --------------------------------------------------------------------------
# Exports and the transformation of output
# --------------------------------------------------------------------------

def phi(m, i):
    r"""Exponent of the output transformation function, from its elasticity.

    .. math::
        \phi_i = \frac{\psi_i + 1}{\psi_i}

    where::

        psi  elasticity of transformation between exports and domestic sales of good i
    """
    return (m.psi[i] + 1) / m.psi[i]


def xie(m, i):
    r"""Weight of exports in the output transformation of good i.

    Recovered from the condition that the base-year split of output between
    exports and domestic sales maximises revenue at base-year prices.

    .. math::
        \xi^e_i = \frac{\left(E^0_i\right)^{1 - \phi_i}}
                       {\left(E^0_i\right)^{1 - \phi_i} + \left(D^0_i\right)^{1 - \phi_i}}

    where::

        E0   base-year exports of good i
        phi  exponent of the output transformation function of good i
        D0   base-year domestic sales of good i
    """
    return m.E0[i] ** (1 - m.phi[i]) / (m.E0[i] ** (1 - m.phi[i]) + m.D0[i] ** (1 - m.phi[i]))


def xid(m, i):
    r"""Weight of domestic sales in the output transformation of good i.

    .. math::
        \xi^d_i = \frac{\left(D^0_i\right)^{1 - \phi_i}}
                       {\left(E^0_i\right)^{1 - \phi_i} + \left(D^0_i\right)^{1 - \phi_i}}

    where::

        D0   base-year domestic sales of good i
        phi  exponent of the output transformation function of good i
        E0   base-year exports of good i
    """
    return m.D0[i] ** (1 - m.phi[i]) / (m.E0[i] ** (1 - m.phi[i]) + m.D0[i] ** (1 - m.phi[i]))


def theta(m, i):
    r"""Scale of the output transformation function of good i.

    Chosen so that base-year exports and domestic sales give base-year gross
    output.

    .. math::
        \theta_i = \frac{Z^0_i}
            {\left[\xi^e_i \left(E^0_i\right)^{\phi_i}
             + \xi^d_i \left(D^0_i\right)^{\phi_i}\right]^{1/\phi_i}}

    where::

        Z0   base-year gross output of sector i
        xie  weight of exports in the output transformation of good i
        E0   base-year exports of good i
        phi  exponent of the output transformation function of good i
        xid  weight of domestic sales in the output transformation of good i
        D0   base-year domestic sales of good i
    """
    return m.Z0[i] / (
        m.xie[i] * m.E0[i] ** m.phi[i]
        + m.xid[i] * m.D0[i] ** m.phi[i]
    ) ** (1 / m.phi[i])
