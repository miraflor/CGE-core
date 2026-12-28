r"""Equations of the simple CGE model (Hosoe, Gasawa and Hashimoto 2010, ch. 3-4).

A closed economy with one household, two goods and two factors.  Firms produce
with a Cobb-Douglas technology and no intermediate inputs.  The household owns
all factors and spends all its income on the two goods.

Each function is one equation of the textbook model ``splcge.gms``, under the
same name.  The textbook names an equation ``eq`` followed by the variable it
pairs the equation with.  This is why the production function is called
``eqpz`` and the goods market condition is called ``eqpx``.

The functions are Pyomo constraint rules: ``m`` is the model and the remaining
arguments are the index of the equation.

A sector that uses none of a factor in the base year has no demand equation
for it.  Its calibrated cost share is zero, so the input stays zero.
``model.py`` holds that variable at zero, and ``eqF`` returns
``Constraint.Skip``, which tells Pyomo to write no equation for that index.

Each docstring ends with a list of the symbols in its formula.  The meanings
are copied from the declarations in ``model.py``.  A meaning therefore keeps
the index letter of the declaration (``good i``), also where the formula
uses another letter for the same position (``j``).
"""
from pyomo.environ import Constraint, prod


def eqX(m, i):
    r"""Household demand for good i.

    The household spends the share alpha of its factor income on good i.

    .. math::
        X_i = \frac{\alpha_i}{p^x_i} \sum_h p^f_h \, FF_h

    where::

        X      household consumption of good i
        alpha  share of good i in household spending
        pf     price of factor h
        FF     household endowment of factor h
        px     demand price of good i
    """
    return m.X[i] == m.alpha[i] * sum(m.pf[h] * m.FF[h] / m.px[i] for h in m.h)


def eqpz(m, i):
    r"""Production function of sector i.

    .. math::
        Z_i = b_i \prod_h F_{h,i}^{\beta_{h,i}}

    where::

        Z     output of good i
        b     scale of the production function of sector i
        F     input of factor h in sector i
        beta  cost share of factor h in sector i
    """
    return m.Z[i] == m.b[i] * prod([m.F[h, i] ** m.beta[h, i] for h in m.h])


def eqF(m, h, i):
    r"""Demand of sector i for factor h.

    A profit-maximising sector hires each factor until the payment to it is
    the share beta of the value of output.

    A sector that uses none of the factor in the base year has no equation:
    ``model.py`` holds that input at zero.

    .. math::
        F_{h,i} = \frac{\beta_{h,i} \, p^z_i \, Z_i}{p^f_h}

    where::

        F     input of factor h in sector i
        beta  cost share of factor h in sector i
        pz    supply price of good i
        Z     output of good i
        pf    price of factor h
    """
    if m.F[h, i].fixed:
        return Constraint.Skip        # absent from the base year: held at zero
    return m.F[h, i] == m.beta[h, i] * m.pz[i] * m.Z[i] / m.pf[h]


def eqpx(m, i):
    r"""Market for good i: household demand equals output.

    .. math::
        X_i = Z_i

    where::

        X  household consumption of good i
        Z  output of good i
    """
    return m.X[i] == m.Z[i]


def eqpf(m, h):
    r"""Market for factor h: the demand of all sectors equals the endowment.

    By Walras' law one market condition follows from all the others.  The
    closure therefore drops this equation for one factor.

    .. math::
        \sum_j F_{h,j} = FF_h

    where::

        F   input of factor h in sector i
        FF  household endowment of factor h
    """
    return sum(m.F[h, j] for j in m.i) == m.FF[h]


def eqZ(m, i):
    r"""Price link for good i: with no taxes, buyers pay what sellers receive.

    .. math::
        p^x_i = p^z_i

    where::

        px  demand price of good i
        pz  supply price of good i
    """
    return m.px[i] == m.pz[i]


def obj(m):
    r"""Household utility, used as the objective of the solver.

    The demand equation ``eqX`` already describes a utility-maximising
    household, so once the model is square the equations alone determine the
    solution.  The objective gives the solver a well-defined problem and
    reports welfare.

    .. math::
        UU = \prod_i X_i^{\alpha_i}

    where::

        X      household consumption of good i
        alpha  share of good i in household spending
    """
    return prod([m.X[i] ** m.alpha[i] for i in m.i])
