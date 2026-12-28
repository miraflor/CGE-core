r"""Equations of the standard CGE model (Hosoe, Gasawa and Hashimoto 2010, ch. 5-6).

A small open economy with one household, a government, and trade.

* Each sector combines factors into value added with a Cobb-Douglas function,
  and combines value added with intermediate inputs in fixed proportions.
* Gross output is divided between exports and domestic sales by a constant
  elasticity of transformation (CET) function.
* Buyers at home purchase a composite good: imports and domestic sales
  combined by a constant elasticity of substitution (CES) function.  This is
  the Armington assumption.
* The government collects a direct tax, production taxes and import tariffs.
* Investment equals total saving: household, government and foreign.

Each function is one equation of the textbook model ``stdcge.gms``, under the
same name.  The textbook names an equation ``eq`` followed by the variable it
pairs the equation with.  This is why the value added function is called
``eqpy`` and the composite good function is called ``eqpqs``.

The functions are Pyomo constraint rules: ``m`` is the model and the remaining
arguments are the index of the equation.

A flow that the base year does not have has no equation.  Eight equations
give a flow as a fixed share of an income or of an output: ``eqF``, ``eqX``,
``eqXp``, ``eqXg``, ``eqXv``, ``eqTd``, ``eqSp`` and ``eqSg``.  If the flow is
zero in the base year, its calibrated share is zero and the flow stays zero.
``model.py`` then holds the variable at zero, and the rule below returns
``Constraint.Skip``, which tells Pyomo to write no equation for that index.
A sector that uses no land is the usual example.

Each docstring ends with a list of the symbols in its formula.  The meanings
are copied from the declarations in ``model.py``.  A meaning therefore keeps
the index letter of the declaration (``sector i``), also where the formula
uses another letter for the same position (``j``).
"""
from pyomo.environ import Constraint, prod


# --------------------------------------------------------------------------
# Production
# --------------------------------------------------------------------------

def eqpy(m, i):
    r"""Value added function of sector i.

    .. math::
        Y_i = b_i \prod_h F_{h,i}^{\beta_{h,i}}

    where::

        Y     value added of sector i
        b     scale of the value added function of sector i
        F     input of factor h in sector i
        beta  cost share of factor h in the value added of sector i
    """
    return m.Y[i] == m.b[i] * prod([m.F[h, i] ** m.beta[h, i] for h in m.h])


def eqF(m, h, i):
    r"""Demand of sector i for factor h.

    A cost-minimising sector pays each factor the share beta of the value of
    its value added.

    A sector that uses none of the factor in the base year has no equation:
    ``model.py`` holds that input at zero.

    .. math::
        F_{h,i} = \frac{\beta_{h,i} \, p^y_i \, Y_i}{p^f_h}

    where::

        F     input of factor h in sector i
        beta  cost share of factor h in the value added of sector i
        py    price of the value added of sector i
        Y     value added of sector i
        pf    price of factor h
    """
    if m.F[h, i].fixed:
        return Constraint.Skip        # absent from the base year: held at zero
    return m.F[h, i] == m.beta[h, i] * m.py[i] * m.Y[i] / m.pf[h]


def eqX(m, i, j):
    r"""Demand of sector j for good i as an intermediate input.

    A sector that uses none of the good in the base year has no equation:
    ``model.py`` holds that input at zero.

    .. math::
        X_{i,j} = ax_{i,j} \, Z_j

    where::

        X   use of good i as an input by sector j
        ax  input of good i per unit of output of sector j
        Z   gross output of sector i
    """
    if m.X[i, j].fixed:
        return Constraint.Skip        # absent from the base year: held at zero
    return m.X[i, j] == m.ax[i, j] * m.Z[j]


def eqY(m, i):
    r"""Demand of sector i for value added.

    .. math::
        Y_i = ay_i \, Z_i

    where::

        Y   value added of sector i
        ay  value added per unit of output of sector i
        Z   gross output of sector i
    """
    return m.Y[i] == m.ay[i] * m.Z[i]


def eqpzs(m, j):
    r"""Price of the output of sector j: with zero profit, price equals unit cost.

    .. math::
        p^z_j = ay_j \, p^y_j + \sum_i ax_{i,j} \, p^q_i

    where::

        pz  price of the gross output of sector i
        ay  value added per unit of output of sector i
        py  price of the value added of sector i
        ax  input of good i per unit of output of sector j
        pq  price of composite good i
    """
    return m.pz[j] == m.ay[j] * m.py[j] + sum(m.ax[i, j] * m.pq[i] for i in m.i)


# --------------------------------------------------------------------------
# Government: tax revenue
# --------------------------------------------------------------------------

def eqTd(m):
    r"""Direct tax revenue: a constant share of factor income.

    Without a direct tax in the base year there is no equation: ``model.py``
    holds the revenue at zero.

    .. math::
        T^d = \tau^d \sum_h p^f_h \, FF_h

    where::

        Td    direct tax revenue
        taud  direct tax rate on factor income
        pf    price of factor h
        FF    household endowment of factor h
    """
    if m.Td.fixed:
        return Constraint.Skip        # absent from the base year: held at zero
    return m.Td == m.taud * sum(m.pf[h] * m.FF[h] for h in m.h)


def eqTz(m, i):
    r"""Production tax revenue from sector i.

    .. math::
        T^z_i = \tau^z_i \, p^z_i \, Z_i

    where::

        Tz    production tax revenue from sector i
        tauz  production tax rate on good i
        pz    price of the gross output of sector i
        Z     gross output of sector i
    """
    return m.Tz[i] == m.tauz[i] * m.pz[i] * m.Z[i]


def eqTm(m, i):
    r"""Import tariff revenue from good i.

    .. math::
        T^m_i = \tau^m_i \, p^m_i \, M_i

    where::

        Tm    import tariff revenue from good i
        taum  import tariff rate on good i
        pm    price of imports of good i, in domestic currency
        M     imports of good i
    """
    return m.Tm[i] == m.taum[i] * m.pm[i] * m.M[i]


# --------------------------------------------------------------------------
# Final demand and saving
# --------------------------------------------------------------------------

def eqXg(m, i):
    r"""Government demand for good i.

    The government spends its tax revenue, net of its saving, in fixed shares.

    A good that the government does not buy in the base year has no equation:
    ``model.py`` holds that demand at zero.

    .. math::
        X^g_i = \frac{\mu_i}{p^q_i}
            \left(T^d + \sum_j T^z_j + \sum_j T^m_j - S^g\right)

    where::

        Xg  government consumption of good i
        mu  share of good i in government consumption spending
        Td  direct tax revenue
        Tz  production tax revenue from sector i
        Tm  import tariff revenue from good i
        Sg  government saving
        pq  price of composite good i
    """
    if m.Xg[i].fixed:
        return Constraint.Skip        # absent from the base year: held at zero
    return (m.Xg[i] == m.mu[i]
            * (m.Td
               + sum(m.Tz[j] for j in m.i)
               + sum(m.Tm[j] for j in m.i)
               - m.Sg)
            / m.pq[i])


def eqXv(m, i):
    r"""Investment demand for good i.

    Total saving, with foreign saving converted to domestic currency, is spent
    on investment goods in fixed shares.

    A good without investment demand in the base year has no equation:
    ``model.py`` holds that demand at zero.

    .. math::
        X^v_i = \frac{\lambda_i}{p^q_i}
            \left(S^p + S^g + \varepsilon \, S^f\right)

    where::

        Xv       investment demand for good i
        lambd    share of good i in investment spending
        Sp       household saving
        Sg       government saving
        epsilon  exchange rate: domestic currency per unit of foreign currency
        Sf       foreign saving, in foreign currency
        pq       price of composite good i
    """
    if m.Xv[i].fixed:
        return Constraint.Skip        # absent from the base year: held at zero
    return m.Xv[i] == m.lambd[i] * (m.Sp + m.Sg + m.epsilon * m.Sf) / m.pq[i]


def eqSp(m):
    r"""Household saving: a constant share of factor income.

    Without household saving in the base year there is no equation:
    ``model.py`` holds it at zero.

    .. math::
        S^p = ss^p \sum_h p^f_h \, FF_h

    where::

        Sp   household saving
        ssp  household saving rate out of factor income
        pf   price of factor h
        FF   household endowment of factor h
    """
    if m.Sp.fixed:
        return Constraint.Skip        # absent from the base year: held at zero
    return m.Sp == m.ssp * sum(m.pf[h] * m.FF[h] for h in m.h)


def eqSg(m):
    r"""Government saving: a constant share of tax revenue.

    Without government saving in the base year there is no equation:
    ``model.py`` holds it at zero.

    .. math::
        S^g = ss^g \left(T^d + \sum_j T^z_j + \sum_j T^m_j\right)

    where::

        Sg   government saving
        ssg  government saving rate out of tax revenue
        Td   direct tax revenue
        Tz   production tax revenue from sector i
        Tm   import tariff revenue from good i
    """
    if m.Sg.fixed:
        return Constraint.Skip        # absent from the base year: held at zero
    return m.Sg == m.ssg * (m.Td + sum(m.Tz[j] for j in m.i) + sum(m.Tm[j] for j in m.i))


def eqXp(m, i):
    r"""Household demand for good i.

    The household spends its factor income, net of saving and direct tax, in
    fixed shares.

    A good that the household does not buy in the base year has no equation:
    ``model.py`` holds that demand at zero.

    .. math::
        X^p_i = \frac{\alpha_i}{p^q_i}
            \left(\sum_h p^f_h \, FF_h - S^p - T^d\right)

    where::

        Xp     household consumption of good i
        alpha  share of good i in household consumption spending
        pf     price of factor h
        FF     household endowment of factor h
        Sp     household saving
        Td     direct tax revenue
        pq     price of composite good i
    """
    if m.Xp[i].fixed:
        return Constraint.Skip        # absent from the base year: held at zero
    return m.Xp[i] == m.alpha[i] * (sum(m.pf[h] * m.FF[h] for h in m.h) - m.Sp - m.Td) / m.pq[i]


# --------------------------------------------------------------------------
# Trade: prices and the balance of payments
# --------------------------------------------------------------------------

def eqpe(m, i):
    r"""Export price of good i in domestic currency.

    .. math::
        p^e_i = \varepsilon \, p^{We}_i

    where::

        pe       price of exports of good i, in domestic currency
        epsilon  exchange rate: domestic currency per unit of foreign currency
        pWe      world price of exports of good i, in foreign currency
    """
    return m.pe[i] == m.epsilon * m.pWe[i]


def eqpm(m, i):
    r"""Import price of good i in domestic currency, before the tariff.

    .. math::
        p^m_i = \varepsilon \, p^{Wm}_i

    where::

        pm       price of imports of good i, in domestic currency
        epsilon  exchange rate: domestic currency per unit of foreign currency
        pWm      world price of imports of good i, in foreign currency
    """
    return m.pm[i] == m.epsilon * m.pWm[i]


def eqepsilon(m):
    r"""Balance of payments, in foreign currency.

    Export receipts plus foreign saving pay for imports.

    .. math::
        \sum_i p^{We}_i \, E_i + S^f = \sum_i p^{Wm}_i \, M_i

    where::

        pWe  world price of exports of good i, in foreign currency
        E    exports of good i
        Sf   foreign saving, in foreign currency
        pWm  world price of imports of good i, in foreign currency
        M    imports of good i
    """
    return sum(m.pWe[i] * m.E[i] for i in m.i) + m.Sf == sum(m.pWm[i] * m.M[i] for i in m.i)


# --------------------------------------------------------------------------
# Trade: imports and the composite good (Armington)
# --------------------------------------------------------------------------

def eqpqs(m, i):
    r"""Composite good function: imports and domestic sales of good i combined.

    .. math::
        Q_i = \gamma_i \left[\delta^m_i \, M_i^{\eta_i}
            + \delta^d_i \, D_i^{\eta_i}\right]^{1/\eta_i}

    where::

        Q       supply of composite good i
        gamma   scale of the composite good function of good i
        deltam  weight of imports in composite good i
        M       imports of good i
        eta     exponent of the composite good function of good i
        deltad  weight of the domestic good in composite good i
        D       domestic sales of good i
    """
    return (m.Q[i] == m.gamma[i]
            * (m.deltam[i] * m.M[i] ** m.eta[i]
               + m.deltad[i] * m.D[i] ** m.eta[i])
            ** (1 / m.eta[i]))


def eqM(m, i):
    r"""Demand for imports of good i.

    The mix of imports and domestic sales that makes the composite good at the
    lowest cost.  The buyer pays the import price plus the tariff.

    .. math::
        M_i = \left[\frac{\gamma_i^{\eta_i} \, \delta^m_i \, p^q_i}
            {(1 + \tau^m_i) \, p^m_i}\right]^{1/(1 - \eta_i)} Q_i

    where::

        M       imports of good i
        gamma   scale of the composite good function of good i
        eta     exponent of the composite good function of good i
        deltam  weight of imports in composite good i
        pq      price of composite good i
        taum    import tariff rate on good i
        pm      price of imports of good i, in domestic currency
        Q       supply of composite good i
    """
    return (m.M[i]
            == (m.gamma[i] ** m.eta[i] * m.deltam[i]
                * m.pq[i]
                / ((1 + m.taum[i]) * m.pm[i]))
            ** (1 / (1 - m.eta[i])) * m.Q[i])


def eqD(m, i):
    r"""Demand for domestic sales of good i.

    The other half of the lowest-cost mix that makes the composite good.

    .. math::
        D_i = \left[\frac{\gamma_i^{\eta_i} \, \delta^d_i \, p^q_i}
            {p^d_i}\right]^{1/(1 - \eta_i)} Q_i

    where::

        D       domestic sales of good i
        gamma   scale of the composite good function of good i
        eta     exponent of the composite good function of good i
        deltad  weight of the domestic good in composite good i
        pq      price of composite good i
        pd      price of domestic sales of good i
        Q       supply of composite good i
    """
    return (m.D[i]
            == (m.gamma[i] ** m.eta[i] * m.deltad[i]
                * m.pq[i] / m.pd[i])
            ** (1 / (1 - m.eta[i])) * m.Q[i])


# --------------------------------------------------------------------------
# Trade: exports and the transformation of output (CET)
# --------------------------------------------------------------------------

def eqpzd(m, i):
    r"""Transformation function: gross output of good i divided between two markets.

    .. math::
        Z_i = \theta_i \left[\xi^e_i \, E_i^{\phi_i}
            + \xi^d_i \, D_i^{\phi_i}\right]^{1/\phi_i}

    where::

        Z      gross output of sector i
        theta  scale of the output transformation function of good i
        xie    weight of exports in the output transformation of good i
        E      exports of good i
        phi    exponent of the output transformation function of good i
        xid    weight of domestic sales in the output transformation of good i
        D      domestic sales of good i
    """
    return (m.Z[i] == m.theta[i]
            * (m.xie[i] * m.E[i] ** m.phi[i]
               + m.xid[i] * m.D[i] ** m.phi[i])
            ** (1 / m.phi[i]))


def eqE(m, i):
    r"""Supply of exports of good i.

    The split of output between exports and domestic sales that earns the
    highest revenue.  The producer's price includes the production tax.

    .. math::
        E_i = \left[\frac{\theta_i^{\phi_i} \, \xi^e_i \, (1 + \tau^z_i) \, p^z_i}
            {p^e_i}\right]^{1/(1 - \phi_i)} Z_i

    where::

        E      exports of good i
        theta  scale of the output transformation function of good i
        phi    exponent of the output transformation function of good i
        xie    weight of exports in the output transformation of good i
        tauz   production tax rate on good i
        pz     price of the gross output of sector i
        pe     price of exports of good i, in domestic currency
        Z      gross output of sector i
    """
    return (m.E[i]
            == (m.theta[i] ** m.phi[i] * m.xie[i]
                * (1 + m.tauz[i]) * m.pz[i] / m.pe[i])
            ** (1 / (1 - m.phi[i])) * m.Z[i])


def eqDs(m, i):
    r"""Supply of domestic sales of good i.

    The other half of the highest-revenue split of output.

    .. math::
        D_i = \left[\frac{\theta_i^{\phi_i} \, \xi^d_i \, (1 + \tau^z_i) \, p^z_i}
            {p^d_i}\right]^{1/(1 - \phi_i)} Z_i

    where::

        D      domestic sales of good i
        theta  scale of the output transformation function of good i
        phi    exponent of the output transformation function of good i
        xid    weight of domestic sales in the output transformation of good i
        tauz   production tax rate on good i
        pz     price of the gross output of sector i
        pd     price of domestic sales of good i
        Z      gross output of sector i
    """
    return (m.D[i]
            == (m.theta[i] ** m.phi[i] * m.xid[i]
                * (1 + m.tauz[i]) * m.pz[i] / m.pd[i])
            ** (1 / (1 - m.phi[i])) * m.Z[i])


# --------------------------------------------------------------------------
# Markets
# --------------------------------------------------------------------------

def eqpqd(m, i):
    r"""Market for composite good i: supply equals the sum of all uses.

    .. math::
        Q_i = X^p_i + X^g_i + X^v_i + \sum_j X_{i,j}

    where::

        Q   supply of composite good i
        Xp  household consumption of good i
        Xg  government consumption of good i
        Xv  investment demand for good i
        X   use of good i as an input by sector j
    """
    return m.Q[i] == m.Xp[i] + m.Xg[i] + m.Xv[i] + sum(m.X[i, j] for j in m.i)


def eqpf(m, h):
    r"""Market for factor h: the demand of all sectors equals the endowment.

    By Walras' law one market condition follows from all the others.  The
    closure therefore drops this equation for one factor.

    .. math::
        \sum_i F_{h,i} = FF_h

    where::

        F   input of factor h in sector i
        FF  household endowment of factor h
    """
    return sum(m.F[h, i] for i in m.i) == m.FF[h]


def obj(m):
    r"""Household utility, used as the objective of the solver.

    The demand equation ``eqXp`` already describes a utility-maximising
    household, so once the model is square the equations alone determine the
    solution.  The objective gives the solver a well-defined problem, and its
    value is the welfare level used to compare scenarios.

    .. math::
        UU = \prod_i \left(X^p_i\right)^{\alpha_i}

    where::

        Xp     household consumption of good i
        alpha  share of good i in household consumption spending
    """
    return prod([m.Xp[i] ** m.alpha[i] for i in m.i])
