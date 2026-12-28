r"""Calibration of the simple CGE model: parameters recovered from the base year.

Calibration answers one question: which parameter values make the model
reproduce the observed base-year economy exactly, when every price equals 1?
Each function below computes one such parameter from base-year flows.

A trailing ``0`` marks a base-year flow read from the social accounting matrix
(``X0``, ``F0``, ``Z0``).  The functions are Pyomo parameter rules: ``m`` is the
model under construction and the remaining arguments are the index.

Each docstring ends with a list of the symbols in its formula.  The meanings
are copied from the declarations in ``model.py``.  A meaning therefore keeps
the index letter of the declaration (``good i``), also where the formula
uses another letter for the same position (``j``).
"""
from pyomo.environ import prod


def Z0(m, i):
    r"""Base-year output of good i.

    The model has no intermediate inputs, so the value of output equals the
    payments of the sector to all factors.

    .. math::
        Z^0_i = \sum_h F^0_{h,i}

    where::

        F0  base-year input of factor h in sector i
    """
    return sum(m.F0[h, i] for h in m.h)


def alpha(m, i):
    r"""Share of good i in household spending.

    With Cobb-Douglas utility the household spends a constant share of its
    income on each good, so the share observed in the base year is the
    exponent of that good in the utility function.

    .. math::
        \alpha_i = \frac{X^0_i}{\sum_j X^0_j}

    where::

        X0  base-year household consumption of good i
    """
    return m.X0[i] / sum(m.X0[j] for j in m.i)


def beta(m, h, i):
    r"""Cost share of factor h in sector i.

    With Cobb-Douglas production a sector pays each factor a constant share of
    its revenue, so the share observed in the base year is the exponent of that
    factor in the production function.

    .. math::
        \beta_{h,i} = \frac{F^0_{h,i}}{\sum_k F^0_{k,i}}

    where::

        F0  base-year input of factor h in sector i
    """
    return m.F0[h, i] / sum(m.F0[k, i] for k in m.h)


def b(m, i):
    r"""Scale of the production function of sector i.

    Chosen so that base-year factor inputs produce base-year output.

    .. math::
        b_i = \frac{Z^0_i}{\prod_h \left(F^0_{h,i}\right)^{\beta_{h,i}}}

    where::

        Z0    base-year output of good i
        F0    base-year input of factor h in sector i
        beta  cost share of factor h in sector i
    """
    return m.Z0[i] / prod([m.F0[h, i] ** m.beta[h, i] for h in m.h])
