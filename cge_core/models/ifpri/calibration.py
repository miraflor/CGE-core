r"""Calibration of the IFPRI model: the base year and the parameters, by arithmetic alone.

A social accounting matrix (SAM) records values: money paid by one account to
another.  The model works with prices and quantities.  Calibration separates
the two by a choice of units (the prices that producers receive are set to 1)
and then computes every share, scale and tax rate so that the model reproduces
the SAM exactly.  No solver is used.

:func:`calibrate_ifpri_benchmark` runs the steps in order.  Each step is one
function below; its arguments are exactly what it reads and its return values
are exactly what it computes.

Conventions used throughout this file:

* ``sam.value(row, column)`` is the payment of account ``column`` to account
  ``row``.
* ``A``, ``C``, ``F`` and ``H`` are the activities, commodities, factors and
  households.  ``ROW`` is the rest of the world, ``GOV`` the government,
  ``S-I`` the saving and investment account, ``DSTK`` the account of changes
  in stocks.
* A commodity or activity that does not exist in a given role has quantity 0
  and price 0 there.  This is why most formulas guard against a zero
  denominator.

Source of the model: Lofgren, H., Harris, R. L. and Robinson, S. (2002), *A
Standard Computable General Equilibrium (CGE) Model in GAMS*, IFPRI.
"""
import math

from .schema import (
    IfpriBenchmarkCalibration,
    IfpriBenchmarkPrices,
    IfpriBenchmarkQuantities,
    IfpriInstitutionCalibration,
    IfpriLesCalibration,
    IfpriProductionCalibration,
    IfpriSystemCalibration,
    IfpriTaxCalibration,
)
from .validation import IfpriDataError

#: Numbers smaller than this in absolute value are treated as zero.
NEGLIGIBLE = 1e-14


def calibrate_ifpri_benchmark(dataset):
    """Return the complete calibration of ``dataset`` as an :class:`IfpriBenchmarkCalibration`."""
    s, sam, inputs = dataset.sets, dataset.sam, dataset.inputs
    taxes, elasticities = inputs.taxes, inputs.elasticities
    A, C, F, H = s.activities, s.commodities, s.factors, s.households
    CTD = s.domestic_transaction_accounts
    CTE = s.export_transaction_accounts
    CTM = s.import_transaction_accounts
    exr = 1.0  # exchange rate: the unit of foreign currency is chosen so that it is 1

    # Prices and quantities of the base year.
    pa, qa, qva, pva = _activity_levels(sam, taxes, A, F)
    pxac, qxac, qha = _output_by_activity(sam, inputs.home_consumption.value_shares, A, C, H)
    qx, px = _marketed_output(sam, A, C)
    pe, qe, pwe = _exports(sam, taxes, C, CTE, exr)
    qd, pds, pdd = _domestic_sales(sam, C, CTD, qx, qe)
    pm, qm, pwm = _imports(sam, taxes, C, CTM, qd, pdd, exr)
    qq, pq = _composite_supply(sam, C, qd, qm)
    qinta, qint, ica, pinta = _intermediate_inputs(sam, A, C, pq)
    qf, qfs, wf, wfdist = _factors(sam, inputs.factor_quantities, A, F)
    qh, qg, qinv, qdst = _final_demand_quantities(sam, C, H, pq)

    # Parameters of production and trade.
    iva, inta, theta = _fixed_coefficients(sam, A, C, H, qa, qva, qinta, pxac, qha)
    rho_va, delta_va, alpha_va = _value_added_function(elasticities, A, F, qva, qf, wf, wfdist)
    rho_ac, delta_ac, alpha_ac = _output_aggregation_function(elasticities, A, C, qx, pxac, qxac)
    rho_q, delta_q, alpha_q = _composite_supply_function(elasticities, C, qm, qd, qq, pm, pdd)
    rho_t, delta_t, alpha_t = _output_transformation_function(
        elasticities, C, qe, qd, qx, pds, pe)
    icd, icm, ice, qt = _trade_inputs(sam, C, CTD, CTM, CTE, pq, qd, qm, qe)

    # Taxes, institutions and household demand.
    tax_rates = _tax_rates(sam, taxes, s, pva, qva, pq, qq)
    institutions = _institutions(sam, taxes, s)
    les = _household_demand_system(
        sam, inputs, A, C, H, institutions.household_expenditure, pq, pxac)

    # Price indices and aggregates of the whole economy.
    cwts, dwts, cpi, dpi = _price_indices(sam, A, C, H, CTE, pq, pds, qd)
    fsav, tabs, inv_share, gov_share = _macro_aggregates(sam, A, C, H, exr)

    return IfpriBenchmarkCalibration(
        prices=IfpriBenchmarkPrices(
            exchange_rate=exr,
            activity=pa,
            activity_commodity=pxac,
            value_added=pva,
            intermediate_aggregate=pinta,
            marketed_output=px,
            domestic_supply=pds,
            domestic_demand=pdd,
            export=pe,
            import_=pm,
            composite=pq,
            world_export=pwe,
            world_import=pwm,
            factor=wf,
            factor_activity=wfdist,
        ),
        quantities=IfpriBenchmarkQuantities(
            activity=qa,
            value_added=qva,
            activity_commodity=qxac,
            home_consumption=qha,
            marketed_output=qx,
            domestic_sales=qd,
            exports=qe,
            imports=qm,
            composite_supply=qq,
            factor_demand=qf,
            factor_supply=qfs,
            intermediate=qint,
            intermediate_aggregate=qinta,
            transaction_demand=qt,
            household_market=qh,
            government=qg,
            investment=qinv,
            stock_change=qdst,
        ),
        production=IfpriProductionCalibration(
            value_added_coefficient=iva,
            intermediate_coefficient=inta,
            intermediate_shares=ica,
            yield_coefficient=theta,
            factor_exponent=rho_va,
            factor_shares=delta_va,
            factor_scale=alpha_va,
            output_exponent=rho_ac,
            output_shares=delta_ac,
            output_scale=alpha_ac,
            armington_exponent=rho_q,
            armington_share=delta_q,
            armington_scale=alpha_q,
            cet_exponent=rho_t,
            cet_share=delta_t,
            cet_scale=alpha_t,
            transaction_domestic=icd,
            transaction_import=icm,
            transaction_export=ice,
        ),
        taxes=tax_rates,
        institutions=institutions,
        les=les,
        system=IfpriSystemCalibration(
            consumer_price_weights=cwts,
            domestic_price_weights=dwts,
            consumer_price_index=cpi,
            domestic_price_index=dpi,
            foreign_saving=fsav,
            total_absorption=tabs,
            investment_share=inv_share,
            government_share=gov_share,
            walras_residual=0.0,
        ),
    )


# --------------------------------------------------------------------------
# Arithmetic used by several steps
# --------------------------------------------------------------------------

def _ratio(numerator, denominator, *, label):
    """Return ``numerator / denominator``, with 0 / 0 defined as 0.

    A nonzero numerator over a zero denominator means the data contradict the
    accounting of the model, so it raises ``IfpriDataError`` naming ``label``.
    """
    if abs(denominator) <= NEGLIGIBLE:
        if abs(numerator) <= NEGLIGIBLE:
            return 0.0
        raise IfpriDataError(
            f"Cannot calibrate {label}: numerator={numerator:.12g}, "
            f"denominator={denominator:.12g}."
        )
    return numerator / denominator


def _ces_scale(output, terms, rho, *, label):
    r"""Return the scale of a constant elasticity of substitution (CES) function.

    The function is :math:`output = \alpha \left(\sum_k \delta_k x_k^{-\rho}\right)^{-1/\rho}`.
    ``terms`` holds the pairs :math:`(\delta_k, x_k)`; inputs with a zero
    weight or a zero quantity are omitted.
    """
    active = [(share, quantity) for share, quantity in terms
              if share > 0.0 and quantity > 0.0]
    if not active or output == 0.0:
        return 0.0
    if abs(rho) <= NEGLIGIBLE:
        raise IfpriDataError(f"Cobb-Douglas limit is not implemented for {label}.")
    aggregate = sum(share * quantity ** (-rho) for share, quantity in active)
    return output / aggregate ** (-1.0 / rho)


def _cet_scale(output, export, domestic, share, rho, *, label):
    r"""Return the scale of a constant elasticity of transformation (CET) function.

    The function is :math:`output = \alpha \left(\delta \, export^{\rho}
    + (1 - \delta) \, domestic^{\rho}\right)^{1/\rho}`.
    """
    if output == 0.0:
        return 0.0
    aggregate = share * export ** rho + (1.0 - share) * domestic ** rho
    if aggregate <= 0.0:
        raise IfpriDataError(f"Non-positive CET aggregate for {label}.")
    return output / aggregate ** (1.0 / rho)


# --------------------------------------------------------------------------
# Prices and quantities of the base year
# --------------------------------------------------------------------------

def _activity_levels(sam, taxes, A, F):
    r"""Level and value added of each activity.

    The price of an activity is set to 1, so its level equals the total of
    its column in the SAM.  Value added is the payment to all factors plus
    the tax on value added.

    .. math::
        PA_a = 1, \qquad QA_a = \sum_{r} SAM_{r,a}, \qquad
        QVA_a = \sum_f SAM_{f,a} + \text{value added tax}_a

    Returns ``pa``, ``qa``, ``qva`` and ``pva`` (the price of value added: 1
    where the activity has value added, otherwise 0).
    """
    pa = {a: 1.0 for a in A}
    qa = {a: sam.column_total(a) for a in A}
    qva = {
        a: sum(sam.value(f, a) for f in F) + taxes.payment("VATAX", a)
        for a in A
    }
    pva = {a: 1.0 if qva[a] != 0.0 else 0.0 for a in A}
    return pa, qa, qva, pva


def _output_by_activity(sam, home_shares, A, C, H):
    r"""Output of each commodity by each activity: marketed, and consumed at home.

    The producer price of marketed output is 1, so the marketed quantity is
    the SAM cell.  A household's home consumption from an activity is divided
    among commodities by the shares given in the data.

    .. math::
        QXAC_{a,c} = SAM_{a,c}, \qquad
        QHA_{a,c,h} = \text{home share}_{a,c,h} \; SAM_{a,h}

    Returns ``pxac``, ``qxac`` and ``qha``.
    """
    pxac = {(a, c): (1.0 if sam.value(a, c) != 0.0 else 0.0)
            for a in A for c in C}
    qxac = {(a, c): sam.value(a, c) for a in A for c in C}
    qha = {
        (a, c, h): home_shares.get((a, c, h), 0.0)
        * sam.value(a, h)
        for a in A for c in C for h in H
    }
    return pxac, qxac, qha


def _marketed_output(sam, A, C):
    r"""Marketed output of each commodity from all activities.

    .. math::
        QX_c = \sum_a SAM_{a,c}

    Returns ``qx`` and ``px`` (its price: 1 where the commodity is produced,
    otherwise 0).
    """
    qx = {c: sum(sam.value(a, c) for a in A) for c in C}
    px = {c: (1.0 if qx[c] != 0.0 else 0.0) for c in C}
    return qx, px


def _exports(sam, taxes, C, CTE, exr):
    r"""Exports of each commodity, and the world price they sell at.

    The SAM cell is what the rest of the world pays.  The exporter receives
    that amount less the export tax and less the trade inputs used in
    exporting.  With an export price of 1 this net amount is the quantity.

    .. math::
        QE_c = SAM_{c,ROW} - \text{export tax}_c - \sum_{cte} SAM_{cte,c},
        \qquad
        pwe_c = \frac{SAM_{c,ROW} / EXR}{QE_c}

    Returns ``pe``, ``qe`` and ``pwe``.
    """
    pe = {c: (1.0 if sam.value(c, "ROW") != 0.0 else 0.0) for c in C}
    qe = {
        c: (sam.value(c, "ROW") - taxes.payment("EXPTAX", c)
            - sum(sam.value(cte, c) for cte in CTE))
        if pe[c] else 0.0
        for c in C
    }
    pwe = {
        c: _ratio(sam.value(c, "ROW") / exr, qe[c], label=f"PWE[{c}]")
        if qe[c] else 0.0
        for c in C
    }
    return pe, qe, pwe


def _domestic_sales(sam, C, CTD, qx, qe):
    r"""Domestic sales of domestic output, at the supplier's and at the buyer's price.

    Output that is not exported is sold at home.  The supplier receives a
    price of 1.  The buyer also pays for the trade inputs used in bringing
    the commodity to the market.

    .. math::
        QD_c = QX_c - QE_c, \qquad PDS_c = 1, \qquad
        PDD_c = \frac{PDS_c \, QD_c + \sum_{ctd} SAM_{ctd,c}}{QD_c}

    Returns ``qd``, ``pds`` and ``pdd``.
    """
    qd = {c: max(0.0, qx[c] - qe[c]) for c in C}
    pds = {c: (1.0 if qd[c] != 0.0 else 0.0) for c in C}
    pdd = {
        c: _ratio(pds[c] * qd[c] + sum(sam.value(ctd, c) for ctd in CTD),
                  qd[c], label=f"PDD[{c}]") if qd[c] else 0.0
        for c in C
    }
    return qd, pds, pdd


def _imports(sam, taxes, C, CTM, qd, pdd, exr):
    r"""Imports of each commodity, and the world price they are bought at.

    Units of imports are chosen so that an import costs the buyer the same as
    the domestic variety.  The buyer pays the rest of the world, the tariff,
    and the trade inputs used in importing.

    .. math::
        PM_c = PDD_c, \qquad
        QM_c = \frac{SAM_{ROW,c} + \text{tariff}_c + \sum_{ctm} SAM_{ctm,c}}{PM_c},
        \qquad
        pwm_c = \frac{SAM_{ROW,c} / EXR}{QM_c}

    A commodity with no domestic variety has an import price of 1.

    Returns ``pm``, ``qm`` and ``pwm``.
    """
    pm = {c: (pdd[c] if qd[c] else 1.0) for c in C}
    qm = {
        c: _ratio(sam.value("ROW", c) + taxes.payment("IMPTAX", c)
                  + sum(sam.value(ctm, c) for ctm in CTM),
                  pm[c], label=f"QM[{c}]")
        if sam.value("ROW", c) != 0.0 else 0.0
        for c in C
    }
    pwm = {
        c: _ratio(sam.value("ROW", c) / exr, qm[c], label=f"PWM[{c}]")
        if qm[c] else 0.0
        for c in C
    }
    return pm, qm, pwm


def _composite_supply(sam, C, qd, qm):
    r"""Composite supply of each commodity to the domestic market, and its price.

    Buyers at home purchase a composite of the domestic and the imported
    variety.  Its price is what all domestic buyers pay, per unit.

    .. math::
        QQ_c = QD_c + QM_c, \qquad
        PQ_c = \frac{\sum_{r} SAM_{c,r} - SAM_{c,ROW}}{QQ_c}

    Returns ``qq`` and ``pq``.
    """
    qq = {c: qd[c] + qm[c] for c in C}
    pq = {
        c: _ratio(sam.row_total(c) - sam.value(c, "ROW"), qq[c],
                  label=f"PQ[{c}]") if qq[c] else 0.0
        for c in C
    }
    return qq, pq


def _intermediate_inputs(sam, A, C, pq):
    r"""Intermediate inputs of each activity, and their composition.

    .. math::
        QINT_{c,a} = \frac{SAM_{c,a}}{PQ_c}, \qquad
        QINTA_a = \sum_c QINT_{c,a}, \qquad
        ica_{c,a} = \frac{QINT_{c,a}}{QINTA_a}, \qquad
        PINTA_a = \sum_c ica_{c,a} \, PQ_c

    Returns ``qinta``, ``qint``, ``ica`` and ``pinta``.
    """
    def quantity(c, a):
        """Return the use of commodity ``c`` by activity ``a``: its value divided by its price."""
        if not pq[c]:
            return 0.0      # the commodity is not supplied to the domestic market
        return _ratio(sam.value(c, a), pq[c], label=f"QINT[{c},{a}]")

    qinta = {a: sum(quantity(c, a) for c in C) for a in A}
    qint = {(c, a): quantity(c, a) for c in C for a in A}
    ica = {(c, a): (_ratio(qint[(c, a)], qinta[a], label=f"ICA[{c},{a}]")
                    if qinta[a] else 0.0)      # an activity may use no intermediate inputs
           for c in C for a in A}
    pinta = {a: sum(ica[(c, a)] * pq[c] for c in C) for a in A}
    return qinta, qint, ica, pinta


def _factors(sam, factor_quantities, A, F):
    r"""Quantity of each factor used by each activity, and factor prices.

    The data may give physical quantities (for example workers).  For a
    factor without them, the payment in the SAM is used as the quantity, so
    its price is 1.  The price a given activity pays is the average price of
    the factor times a factor that is specific to the activity.

    .. math::
        WF_f = \frac{\sum_a SAM_{f,a}}{\sum_a QF_{f,a}}, \qquad
        WFDIST_{f,a} = \frac{SAM_{f,a} / QF_{f,a}}{WF_f}

    Returns ``qf``, ``qfs`` (total supply), ``wf`` and ``wfdist``.
    """
    qf = {}
    for f in F:
        stated_supply = factor_quantities.supply[f]
        stated = {a: factor_quantities.demand[(f, a)] for a in A}
        payments = sum(sam.value(f, a) for a in A)
        for a in A:
            qf[(f, a)] = _factor_quantity(stated[a], stated_supply, sam.value(f, a), payments)
    qfs = {f: sum(qf[(f, a)] for a in A) for f in F}

    # The price that activity a pays for factor f: its payment divided by the quantity it uses.
    wfa = {(f, a): (_ratio(sam.value(f, a), qf[(f, a)], label=f"WFA[{f},{a}]")
                    if qf[(f, a)] else 0.0)
           for f in F for a in A}
    # The average price of factor f, over all activities.
    wf = {f: (_ratio(sum(sam.value(f, a) for a in A), qfs[f], label=f"WF[{f}]")
              if qfs[f] else 0.0)
          for f in F}
    wfdist = {(f, a): (_ratio(wfa[(f, a)], wf[f], label=f"WFDIST[{f},{a}]")
                       if wfa[(f, a)] else 0.0)
              for f in F for a in A}
    return qf, qfs, wf, wfdist


def _factor_quantity(stated, stated_supply, payment, payments_to_factor):
    """Return the quantity of a factor that one activity uses.

    The data may state this quantity.  If they state only the total supply
    of the factor, the activity gets the part of that supply that equals its
    part of the payments to the factor.  Without either, the payment in the
    SAM is taken as the quantity, so that the price of the factor is 1.
    """
    if stated != 0.0:
        return stated
    if stated_supply != 0.0 and payments_to_factor != 0.0:
        return stated_supply * payment / payments_to_factor
    return payment


def _final_demand_quantities(sam, C, H, pq):
    r"""Quantities bought by households, government, investment and stocks.

    A SAM records spending.  Dividing spending on a commodity by the price of
    the composite commodity gives the quantity bought.

    .. math::
        QH_{c,h} = \frac{SAM_{c,h}}{PQ_c}, \qquad
        QG_c = \frac{SAM_{c,GOV}}{PQ_c}, \qquad
        QINV_c = \frac{SAM_{c,S\text{-}I}}{PQ_c}, \qquad
        qdst_c = \frac{SAM_{c,DSTK}}{PQ_c}

    Returns ``qh``, ``qg``, ``qinv`` and ``qdst``.
    """
    def deflate(column):
        """Return what the account ``column`` buys of each commodity, as a quantity."""
        return {c: (sam.value(c, column) / pq[c] if pq[c] else 0.0) for c in C}

    qh = {(c, h): (sam.value(c, h) / pq[c] if pq[c] else 0.0)
          for c in C for h in H}
    qg = deflate("GOV")
    qinv = deflate("S-I")    # goods bought as investment
    qdst = deflate("DSTK")   # goods added to or taken from stocks
    return qh, qg, qinv, qdst


# --------------------------------------------------------------------------
# Parameters of production and trade
# --------------------------------------------------------------------------

def _fixed_coefficients(sam, A, C, H, qa, qva, qinta, pxac, qha):
    r"""Fixed coefficients of each activity.

    One unit of an activity uses fixed amounts of value added and of the
    aggregate intermediate input, and yields fixed amounts of each commodity
    (marketed or consumed at home).

    .. math::
        iva_a = \frac{QVA_a}{QA_a}, \qquad
        inta_a = \frac{QINTA_a}{QA_a}, \qquad
        \theta_{a,c} = \frac{SAM_{a,c} + \sum_h QHA_{a,c,h}}{QA_a}

    Returns ``iva``, ``inta`` and ``theta``.
    """
    iva = {a: _ratio(qva[a], qa[a], label=f"IVA[{a}]") for a in A}
    inta = {a: _ratio(qinta[a], qa[a], label=f"INTA[{a}]") for a in A}
    theta = {
        (a, c): _ratio(sam.value(a, c) + sum(qha[(a, c, h)] for h in H),
                       qa[a], label=f"THETA[{a},{c}]")
        if pxac[(a, c)] else 0.0
        for a in A for c in C
    }
    return iva, inta, theta


def _value_added_function(elasticities, A, F, qva, qf, wf, wfdist):
    r"""Value added of each activity as a CES function of the factors it uses.

    The weights are recovered from the condition that base-year factor use
    minimises cost at base-year factor prices.

    .. math::
        \rho^{va}_a = \frac{1}{\sigma^{va}_a} - 1, \qquad
        \delta^{va}_{f,a} = \frac{WFDIST_{f,a} \, WF_f \, QF_{f,a}^{\,1 + \rho^{va}_a}}
            {\sum_{f'} WFDIST_{f',a} \, WF_{f'} \, QF_{f',a}^{\,1 + \rho^{va}_a}}

    The scale is the one that makes base-year factor use give base-year
    value added.

    Returns ``rho_va``, ``delta_va`` and ``alpha_va``.
    """
    rho_va = {a: 1.0 / elasticities.factor_substitution[a] - 1.0 for a in A}
    delta_va = {}
    alpha_va = {}
    for a in A:
        numerators = {
            f: wfdist[(f, a)] * wf[f] * qf[(f, a)] ** (1.0 + rho_va[a])
            if qf[(f, a)] > 0.0 else 0.0
            for f in F
        }
        denominator = sum(numerators.values())
        for f in F:
            delta_va[(f, a)] = _ratio(numerators[f], denominator,
                                      label=f"DELTAVA[{f},{a}]") if denominator else 0.0
        alpha_va[a] = _ces_scale(
            qva[a], ((delta_va[(f, a)], qf[(f, a)]) for f in F), rho_va[a],
            label=f"ALPHAVA[{a}]"
        )
    return rho_va, delta_va, alpha_va


def _output_aggregation_function(elasticities, A, C, qx, pxac, qxac):
    r"""Marketed output of each commodity as a CES function of what each activity supplies.

    Several activities may produce the same commodity.  Their outputs are
    imperfect substitutes, combined with an elasticity :math:`\sigma^{ac}_c`.

    .. math::
        \rho^{ac}_c = \frac{1}{\sigma^{ac}_c} - 1, \qquad
        \delta^{ac}_{a,c} = \frac{PXAC_{a,c} \, QXAC_{a,c}^{\,1/\sigma^{ac}_c}}
            {\sum_{a'} PXAC_{a',c} \, QXAC_{a',c}^{\,1/\sigma^{ac}_c}}

    Returns ``rho_ac``, ``delta_ac`` and ``alpha_ac``.
    """
    rho_ac = {c: (1.0 / elasticities.output_aggregation[c] - 1.0)
              if qx[c] else 0.0 for c in C}
    delta_ac = {}
    alpha_ac = {}
    for c in C:
        sigma = elasticities.output_aggregation[c]
        numerators = {a: (pxac[(a, c)] * qxac[(a, c)] ** (1.0 / sigma)
                          if qxac[(a, c)] > 0.0 else 0.0) for a in A}
        denominator = sum(numerators.values())
        for a in A:
            delta_ac[(a, c)] = _ratio(numerators[a], denominator,
                                      label=f"DELTAAC[{a},{c}]") if denominator else 0.0
        alpha_ac[c] = _ces_scale(
            qx[c], ((delta_ac[(a, c)], qxac[(a, c)]) for a in A), rho_ac[c],
            label=f"ALPHAAC[{c}]"
        ) if denominator else 0.0
    return rho_ac, delta_ac, alpha_ac


def _composite_supply_function(elasticities, C, qm, qd, qq, pm, pdd):
    r"""Composite supply as a CES function of imports and domestic sales (Armington).

    Defined only for a commodity that is both imported and produced at home.

    .. math::
        \rho^q_c = \frac{1}{\sigma^q_c} - 1, \qquad
        \delta^q_c = \frac{d_c}{1 + d_c}, \quad
        d_c = \frac{PM_c}{PDD_c} \left(\frac{QM_c}{QD_c}\right)^{1 + \rho^q_c}

    Returns ``rho_q``, ``delta_q`` and ``alpha_q``.
    """
    rho_q = {c: (1.0 / elasticities.armington[c] - 1.0)
             if qm[c] and qd[c] else 0.0 for c in C}
    delta_q = {}
    alpha_q = {}
    for c in C:
        if qm[c] and qd[c]:
            pre = (pm[c] / pdd[c]) * (qm[c] / qd[c]) ** (1.0 + rho_q[c])
            delta_q[c] = pre / (1.0 + pre)
            alpha_q[c] = _ces_scale(
                qq[c], ((delta_q[c], qm[c]), (1.0 - delta_q[c], qd[c])),
                rho_q[c], label=f"ALPHAQ[{c}]"
            )
        else:
            delta_q[c] = 0.0
            alpha_q[c] = 0.0
    return rho_q, delta_q, alpha_q


def _output_transformation_function(elasticities, C, qe, qd, qx, pds, pe):
    r"""Marketed output as a CET function of exports and domestic sales.

    Defined only for a commodity that is both exported and sold at home.

    .. math::
        \rho^t_c = \frac{1}{\sigma^t_c} + 1, \qquad
        \delta^t_c = \frac{1}{1 + \dfrac{PDS_c}{PE_c}
            \left(\dfrac{QE_c}{QD_c}\right)^{\rho^t_c - 1}}

    Returns ``rho_t``, ``delta_t`` and ``alpha_t``.
    """
    rho_t = {c: (1.0 / elasticities.transformation[c] + 1.0)
             if qe[c] and qd[c] else 0.0 for c in C}
    delta_t = {}
    alpha_t = {}
    for c in C:
        if qe[c] and qd[c]:
            delta_t[c] = 1.0 / (
                1.0 + pds[c] / pe[c] * (qe[c] / qd[c]) ** (rho_t[c] - 1.0)
            )
            alpha_t[c] = _cet_scale(qx[c], qe[c], qd[c], delta_t[c], rho_t[c],
                                    label=f"ALPHAT[{c}]")
        else:
            delta_t[c] = 0.0
            alpha_t[c] = 0.0
    return rho_t, delta_t, alpha_t


def _trade_inputs(sam, C, CTD, CTM, CTE, pq, qd, qm, qe):
    r"""Trade and transport services needed to move one unit of each commodity.

    Moving a commodity from producer to buyer uses services.  In the SAM a
    commodity pays a transaction account, and that account buys the service
    commodities.  The same calculation applies to commodities sold at home,
    imported and exported:

    .. math::
        ic_{ct,c} = \frac{\text{share}_{ct} \; \sum_{t} SAM_{t,c}}{PQ_{ct} \; Q_c}

    where :math:`t` runs over the transaction accounts of that direction,
    :math:`Q_c` is the quantity moved (``QD``, ``QM`` or ``QE``) and
    :math:`\text{share}_{ct}` is the share of service commodity :math:`ct`
    in what those accounts buy.

    Returns ``icd``, ``icm``, ``ice`` and ``qt`` (total demand for each
    commodity as a trade input).
    """
    def transaction_shares(transaction_accounts):
        """Return the share of each commodity in what the given accounts buy."""
        return {
            ct: sum(_ratio(sam.value(ct, account), sam.column_total(account),
                           label=f"transaction share[{ct},{account}]")
                    if sam.column_total(account) else 0.0
                    for account in transaction_accounts)
            for ct in C
        }

    def transaction_margins(shares, transaction_accounts, quantity):
        """Return the trade input of each commodity per unit of each commodity moved."""
        totals = {c: sum(sam.value(account, c) for account in transaction_accounts)
                  for c in C}
        margin = {}
        for ct in C:
            for c in C:
                movable = pq[ct] and quantity[c]
                margin[(ct, c)] = (shares[ct] * totals[c] / pq[ct] / quantity[c]
                                   if movable else 0.0)
        return margin

    sh_d = transaction_shares(CTD)
    sh_m = transaction_shares(CTM)
    sh_e = transaction_shares(CTE)
    icd = transaction_margins(sh_d, CTD, qd)   # on goods sold domestically
    icm = transaction_margins(sh_m, CTM, qm)   # on goods imported
    ice = transaction_margins(sh_e, CTE, qe)   # on goods exported

    qt = {
        ct: (sum(sam.value(ct, account) for account in CTD)
             + sum(sam.value(ct, account) for account in CTE)
             + sum(sam.value(ct, account) for account in CTM)) / pq[ct]
        if pq[ct] else 0.0
        for ct in C
    }
    return icd, icm, ice, qt


# --------------------------------------------------------------------------
# Taxes, institutions and household demand
# --------------------------------------------------------------------------

def _tax_rates(sam, taxes, s, pva, qva, pq, qq):
    r"""Tax rates: each tax paid in the base year, divided by its base.

    =================  ==============================================
    tax                base
    =================  ==============================================
    activity           total of the activity's column in the SAM
    value added        value added of the activity
    commodity (sales)  value of composite supply
    import             payment to the rest of the world for imports
    export             payment of the rest of the world for exports
    factor             total of the factor's column in the SAM
    institution        total of the institution's column in the SAM
    =================  ==============================================

    The rate of a tax on value added, on sales, on imports or on exports is
    zero where its base is zero: an activity without value added, a commodity
    without supply, without imports or without exports.
    """
    A, C, F = s.activities, s.commodities, s.factors
    INSDNG = s.domestic_nongovernment_institutions
    return IfpriTaxCalibration(
        activity={a: _ratio(taxes.payment("ACTTAX", a), sam.column_total(a),
                            label=f"TA[{a}]") for a in A},
        value_added={a: _ratio(taxes.payment("VATAX", a), pva[a] * qva[a],
                               label=f"TVA[{a}]") if qva[a] else 0.0 for a in A},
        commodity={c: _ratio(taxes.payment("COMTAX", c), pq[c] * qq[c],
                             label=f"TQ[{c}]") if qq[c] else 0.0 for c in C},
        import_={c: _ratio(taxes.payment("IMPTAX", c), sam.value("ROW", c),
                           label=f"TM[{c}]") if sam.value("ROW", c) else 0.0 for c in C},
        export={c: _ratio(taxes.payment("EXPTAX", c), sam.value(c, "ROW"),
                          label=f"TE[{c}]") if sam.value(c, "ROW") else 0.0 for c in C},
        factor={f: _ratio(taxes.payment("FACTAX", f), sam.column_total(f),
                          label=f"TF[{f}]") for f in F},
        institution={i: _ratio(taxes.payment("INSTAX", i), sam.column_total(i),
                               label=f"TINS[{i}]") for i in INSDNG},
    )


def _institutions(sam, taxes, s):
    r"""Incomes, transfers and saving of the institutions.

    A domestic institution other than the government receives factor income,
    transfers from other institutions, from the government and from the rest
    of the world.  From its income net of direct tax it saves a share, and
    transfers shares of the remainder to other institutions.

    .. math::
        shif_{i,f} = \frac{SAM_{i,f}}
            {\sum_r SAM_{f,r} - \text{factor tax}_f - SAM_{ROW,f}}, \qquad
        MPS_i = \frac{SAM_{S\text{-}I,i}}{\sum_r SAM_{r,i} - \text{direct tax}_i}

    .. math::
        shii_{i,i'} = \frac{SAM_{i,i'}}
            {\sum_r SAM_{r,i'} - \text{direct tax}_{i'} - SAM_{S\text{-}I,i'}}

    Household consumption spending ``eh`` is the household's purchases of
    commodities plus its home consumption.
    """
    A, C, F, H = s.activities, s.commodities, s.factors, s.households
    INSD = s.domestic_institutions
    INSDNG = s.domestic_nongovernment_institutions
    yi = {i: sam.column_total(i) for i in INSDNG}
    yf = {f: sum(sam.value(f, a) for a in A) for f in F}
    yif = {(i, f): sam.value(i, f) for i in INSD for f in F}

    def factor_income_at_home(f):
        """Return the income of factor ``f`` after its tax and its payments abroad."""
        return sam.row_total(f) - taxes.payment("FACTAX", f) - sam.value("ROW", f)

    def income_after_tax(i):
        """Return the income of institution ``i`` after direct tax."""
        return sam.column_total(i) - taxes.payment("INSTAX", i)

    def income_after_tax_and_saving(i):
        """Return what institution ``i`` has left to spend and to transfer."""
        return sam.column_total(i) - taxes.payment("INSTAX", i) - sam.value("S-I", i)

    shif = {(i, f): _ratio(sam.value(i, f), factor_income_at_home(f), label=f"SHIF[{i},{f}]")
            for i in INSD for f in F}
    shii = {(i, ip): _ratio(sam.value(i, ip), income_after_tax_and_saving(ip),
                            label=f"SHII[{i},{ip}]")
            for i in INSDNG for ip in INSDNG}
    mps = {i: _ratio(sam.value("S-I", i), income_after_tax(i), label=f"MPS[{i}]")
           for i in INSDNG}
    eh = {h: sum(sam.value(c, h) for c in C) + sum(sam.value(a, h) for a in A)
          for h in H}
    yg = sam.column_total("GOV")
    gsav = sam.value("S-I", "GOV")
    eg = yg - gsav
    return IfpriInstitutionCalibration(
        institution_income=yi,
        factor_income=yf,
        institution_factor_income=yif,
        factor_income_share=shif,
        interinstitution_share=shii,
        savings_rate=mps,
        household_expenditure=eh,
        government_income=yg,
        government_expenditure=eg,
        government_saving=gsav,
    )


def _household_demand_system(sam, inputs, A, C, H, eh, pq, pxac):
    r"""Parameters of the linear expenditure system (LES) of each household.

    A household first buys a subsistence quantity :math:`\gamma` of each
    commodity.  It spends what is left of its budget, the supernumerary
    income, in fixed marginal shares :math:`\beta`.

    The calibration starts from the budget share of each commodity and its
    expenditure elasticity, and has three parts, one function each:
    :func:`_les_budget_shares`, :func:`_les_marginal_shares` and
    :func:`_les_subsistence_quantities`.  Every formula is applied twice: to
    commodities bought on the market, valued at the price :math:`PQ`, and to
    home consumption of own output, valued at the producer price.
    """
    elasticities = inputs.elasticities
    _check_les_inputs(inputs, H, eh)
    market_budget, home_budget = _les_budget_shares(
        sam, inputs.home_consumption.value_shares, A, C, H, eh)
    norm_market, norm_home, beta_m, beta_h = _les_marginal_shares(
        elasticities, A, C, H, market_budget, home_budget)
    gamma_m, gamma_h = _les_subsistence_quantities(
        elasticities.frisch, A, C, H, eh, pq, pxac, market_budget, home_budget, beta_m, beta_h)
    subsistence_spending = {
        h: sum(gamma_h[(a, c, h)] * pxac[(a, c)] for a in A for c in C)
        + sum(gamma_m[(c, h)] * pq[c] for c in C)
        for h in H
    }
    _check_supernumerary_income(H, eh, subsistence_spending)
    implied_frisch = {h: -eh[h] / (eh[h] - subsistence_spending[h]) for h in H}
    return IfpriLesCalibration(
        market_budget_share=market_budget,
        home_budget_share=home_budget,
        normalized_market_elasticity=norm_market,
        normalized_home_elasticity=norm_home,
        market_marginal_share=beta_m,
        home_marginal_share=beta_h,
        market_subsistence=gamma_m,
        home_subsistence=gamma_h,
        subsistence_expenditure=subsistence_spending,
        implied_frisch=implied_frisch,
    )


def _les_budget_shares(sam, home_shares, A, C, H, eh):
    r"""Budget shares: what a household spends on each commodity, as a part of its spending.

    .. math::
        \text{budget share}_{c,h} = \frac{SAM_{c,h}}{EH_h}

    The SAM records home consumption as one payment of the household to the
    activity.  ``home_shares`` divides that payment among the commodities of
    the activity.

    Returns the shares of marketed commodities, keyed ``(c, h)``, and of home
    consumption, keyed ``(a, c, h)``.
    """
    market_budget = {(c, h): _ratio(sam.value(c, h), eh[h], label=f"BUDSHR[{c},{h}]")
                     for c in C for h in H}
    home_budget = {(a, c, h): _ratio(sam.value(a, h) * home_shares.get((a, c, h), 0.0),
                                     eh[h], label=f"BUDSHR2[{a},{c},{h}]")
                   for a in A for c in C for h in H}
    return market_budget, home_budget


def _les_marginal_shares(elasticities, A, C, H, market_budget, home_budget):
    r"""Marginal budget shares: how a household divides one more unit of spending.

    The expenditure elasticities are first rescaled, so that the marginal
    shares of a household sum to 1:

    .. math::
        \beta_{c,h} = \text{budget share}_{c,h} \;
            \frac{\text{elasticity}_{c,h}}
                 {\sum_{c'} \text{budget share}_{c',h} \, \text{elasticity}_{c',h}}

    Returns the rescaled elasticities and the marginal shares, each for
    marketed commodities and for home consumption.
    """
    weighted_elasticity = {
        h: (sum(market_budget[(c, h)] * elasticities.market_expenditure[(c, h)]
                for c in C)
            + sum(home_budget[(a, c, h)]
                  * elasticities.home_expenditure[(a, c, h)]
                  for a in A for c in C))
        for h in H
    }
    for h, total in weighted_elasticity.items():
        if not math.isfinite(total) or abs(total) <= NEGLIGIBLE:
            raise IfpriDataError(
                f"Cannot calibrate LES: household {h!r} has zero weighted elasticity.")
    norm_market = {(c, h): elasticities.market_expenditure[(c, h)]
                   / weighted_elasticity[h] for c in C for h in H}
    norm_home = {(a, c, h): elasticities.home_expenditure[(a, c, h)]
                 / weighted_elasticity[h] for a in A for c in C for h in H}
    beta_m = {(c, h): market_budget[(c, h)] * norm_market[(c, h)]
              for c in C for h in H}
    beta_h = {(a, c, h): home_budget[(a, c, h)] * norm_home[(a, c, h)]
              for a in A for c in C for h in H}
    return norm_market, norm_home, beta_m, beta_h


def _les_subsistence_quantities(frisch, A, C, H, eh, pq, pxac,
                                market_budget, home_budget, beta_m, beta_h):
    r"""Subsistence quantities: what a household buys before it divides the rest of its budget.

    The Frisch parameter is total spending divided by supernumerary income,
    with a minus sign, so it is a negative number.  It gives the subsistence
    quantities:

    .. math::
        \gamma_{c,h} = \frac{EH_h}{PQ_c}
            \left(\text{budget share}_{c,h} + \frac{\beta_{c,h}}{\text{frisch}_h}\right)

    A commodity that the household does not buy, or that has no price, has
    the subsistence quantity zero.
    """
    gamma_m = {
        (c, h): (eh[h] / pq[c])
        * (market_budget[(c, h)] + beta_m[(c, h)] / frisch[h])
        if market_budget[(c, h)] and pq[c] else 0.0
        for c in C for h in H
    }
    gamma_h = {
        (a, c, h): (eh[h] / pxac[(a, c)])
        * (home_budget[(a, c, h)] + beta_h[(a, c, h)] / frisch[h])
        if home_budget[(a, c, h)] and pxac[(a, c)] else 0.0
        for a in A for c in C for h in H
    }
    return gamma_m, gamma_h


def _check_les_inputs(inputs, H, eh):
    """Raise ``IfpriDataError`` unless the LES can be calibrated for every household.

    The calibration divides by the spending of a household and by its Frisch
    parameter.  The spending must be positive, and the Frisch parameter must
    be a finite number different from zero.
    """
    for h in H:
        if not math.isfinite(eh[h]) or eh[h] <= NEGLIGIBLE:
            raise IfpriDataError(
                f"Cannot calibrate LES: household {h!r} has nonpositive expenditure.")
        frisch = inputs.elasticities.frisch[h]
        if not math.isfinite(frisch) or abs(frisch) <= NEGLIGIBLE:
            raise IfpriDataError(
                f"Cannot calibrate LES: household {h!r} has invalid Frisch parameter.")


def _check_supernumerary_income(H, eh, subsistence_spending):
    """Raise ``IfpriDataError`` unless every household has spending left after subsistence.

    Total spending less subsistence spending is the supernumerary income.
    The LES divides it among the commodities, so it must be positive.
    """
    for h in H:
        remainder = eh[h] - subsistence_spending[h]
        if not math.isfinite(remainder) or remainder <= NEGLIGIBLE:
            raise IfpriDataError(
                f"Cannot calibrate LES: household {h!r} has nonpositive supernumerary income.")


# --------------------------------------------------------------------------
# Price indices and aggregates of the whole economy
# --------------------------------------------------------------------------

def _price_indices(sam, A, C, H, CTE, pq, pds, qd):
    r"""The two price indices of the model, and their weights.

    The consumer price index weights each commodity by its share in the
    spending of all households on marketed commodities.  The producer price
    index weights each commodity by its share in domestic sales of domestic
    output.

    .. math::
        CPI = \sum_c cwts_c \, PQ_c, \qquad DPI = \sum_c dwts_c \, PDS_c

    Returns ``cwts``, ``dwts``, ``cpi`` and ``dpi``.
    """
    market_hh_total = sum(sam.value(c, h) for c in C for h in H)
    cwts = {c: _ratio(sum(sam.value(c, h) for h in H), market_hh_total,
                      label=f"CWTS[{c}]") for c in C}
    # Domestic sales of domestic output, at producer prices: the output of the
    # commodity less its exports, which are valued here without the trade
    # inputs that bring them to the border.
    domestic_values = {
        c: sum(sam.value(a, c) for a in A)
        - (sam.value(c, "ROW") - sum(sam.value(cte, c) for cte in CTE))
        for c in C
    }
    domestic_total = sum(domestic_values.values())
    dwts = {c: _ratio(domestic_values[c], domestic_total, label=f"DWTS[{c}]")
            for c in C}
    cpi = sum(cwts[c] * pq[c] for c in C)
    # A commodity that is not sold at home has no supply price to add.
    dpi = sum(dwts[c] * pds[c] for c in C if qd[c])
    return cwts, dwts, cpi, dpi


def _macro_aggregates(sam, A, C, H, exr):
    r"""Foreign saving, total absorption, and the shares of investment and government in it.

    Absorption is everything the economy uses: household consumption (bought
    and home-produced), government consumption, investment and changes in
    stocks.

    Returns ``fsav``, ``tabs``, ``inv_share`` and ``gov_share``.
    """
    market_hh_total = sum(sam.value(c, h) for c in C for h in H)
    fsav = sam.value("S-I", "ROW") / exr
    tabs = (market_hh_total
            + sum(sam.value(a, h) for a in A for h in H)
            + sum(sam.value(c, "GOV") for c in C)
            + sum(sam.value(c, "S-I") for c in C)
            + sum(sam.value(c, "DSTK") for c in C))
    inv_share = _ratio(sam.column_total("S-I"), tabs, label="INVSHR")
    gov_share = _ratio(sum(sam.value(c, "GOV") for c in C), tabs, label="GOVSHR")
    return fsav, tabs, inv_share, gov_share


# --------------------------------------------------------------------------
# Checking a calibration
# --------------------------------------------------------------------------

def validate_ifpri_calibration(dataset, calibration, tolerance=1e-8):
    """Raise ``IfpriDataError`` unless the calibration reproduces the base year.

    The checks are identities the calibrated functions must satisfy: supply
    balances, share parameters that sum to 1, each CES and CET function giving
    back base-year output, the LES giving back the Frisch parameter, and
    price-index weights that sum to 1.
    """
    def check(actual, expected, label):
        """Raise ``IfpriDataError`` naming ``label`` unless the two numbers agree."""
        if not math.isclose(actual, expected, rel_tol=tolerance, abs_tol=tolerance):
            raise IfpriDataError(
                f"Calibration identity {label} failed: "
                f"actual={actual:.12g}, expected={expected:.12g}."
            )

    _check_supply_balances(dataset.sets, calibration.quantities, check)
    _check_value_added_functions(dataset.sets, calibration, check, tolerance)
    _check_commodity_functions(dataset.sets, calibration, check)
    _check_household_demand(dataset, calibration.les, check)
    check(sum(calibration.system.consumer_price_weights.values()), 1.0,
          "consumer price weights")
    check(sum(calibration.system.domestic_price_weights.values()), 1.0,
          "domestic price weights")
    _check_prices_are_finite(calibration.prices)


def _check_supply_balances(s, q, check):
    """Output is exported or sold at home; composite supply is domestic sales plus imports."""
    for c in s.commodities:
        check(q.marketed_output[c], q.domestic_sales[c] + q.exports[c],
              f"marketed output[{c}]")
        check(q.composite_supply[c], q.domestic_sales[c] + q.imports[c],
              f"composite supply[{c}]")


def _check_value_added_functions(s, calibration, check, tolerance):
    """Factor weights sum to 1 and the CES function gives back base-year value added."""
    q, prod = calibration.quantities, calibration.production
    for a in s.activities:
        if q.value_added[a] > tolerance:
            check(sum(prod.factor_shares[(f, a)] for f in s.factors), 1.0,
                  f"factor shares[{a}]")
            rho = prod.factor_exponent[a]
            aggregate = sum(
                prod.factor_shares[(f, a)]
                * q.factor_demand[(f, a)] ** (-rho)
                for f in s.factors if q.factor_demand[(f, a)] > 0.0
            ) ** (-1.0 / rho)
            check(prod.factor_scale[a] * aggregate, q.value_added[a],
                  f"value-added CES[{a}]")


def _check_commodity_functions(s, calibration, check):
    """Output aggregation, Armington and CET functions give back base-year quantities."""
    for c in s.commodities:
        _check_output_aggregation(c, s.activities, calibration, check)
        _check_armington(c, calibration, check)
        _check_cet(c, calibration, check)


def _check_output_aggregation(c, activities, calibration, check):
    """The outputs of commodity ``c`` by the activities aggregate to its marketed output."""
    q, prod = calibration.quantities, calibration.production
    producers = [a for a in activities if q.activity_commodity[(a, c)] > 0.0]
    if not producers:
        return
    check(sum(prod.output_shares[(a, c)] for a in activities), 1.0, f"output shares[{c}]")
    rho = prod.output_exponent[c]
    aggregate = sum(
        prod.output_shares[(a, c)]
        * q.activity_commodity[(a, c)] ** (-rho)
        for a in producers
    ) ** (-1.0 / rho)
    check(prod.output_scale[c] * aggregate, q.marketed_output[c], f"output aggregation[{c}]")


def _check_armington(c, calibration, check):
    """Imports and domestic sales of commodity ``c`` aggregate to its composite supply."""
    q, prod = calibration.quantities, calibration.production
    if not (q.imports[c] > 0.0 and q.domestic_sales[c] > 0.0):
        return      # with one source only, the model uses no Armington function
    rho = prod.armington_exponent[c]
    share = prod.armington_share[c]
    aggregate = (
        share * q.imports[c] ** (-rho)
        + (1.0 - share) * q.domestic_sales[c] ** (-rho)
    ) ** (-1.0 / rho)
    check(prod.armington_scale[c] * aggregate, q.composite_supply[c],
          f"Armington aggregation[{c}]")


def _check_cet(c, calibration, check):
    """Exports and domestic sales of commodity ``c`` are the transformation of its output."""
    q, prod = calibration.quantities, calibration.production
    if not (q.exports[c] > 0.0 and q.domestic_sales[c] > 0.0):
        return      # with one destination only, the model uses no CET function
    rho = prod.cet_exponent[c]
    share = prod.cet_share[c]
    aggregate = (
        share * q.exports[c] ** rho
        + (1.0 - share) * q.domestic_sales[c] ** rho
    ) ** (1.0 / rho)
    check(prod.cet_scale[c] * aggregate, q.marketed_output[c], f"CET transformation[{c}]")


def _check_household_demand(dataset, les, check):
    """Budget shares and marginal shares sum to 1; the LES gives back the Frisch parameter."""
    s = dataset.sets
    for h in s.households:
        check(
            sum(les.market_budget_share[(c, h)] for c in s.commodities)
            + sum(les.home_budget_share[(a, c, h)]
                  for a in s.activities for c in s.commodities),
            1.0, f"LES budget shares[{h}]"
        )
        check(
            sum(les.market_marginal_share[(c, h)] for c in s.commodities)
            + sum(les.home_marginal_share[(a, c, h)]
                  for a in s.activities for c in s.commodities),
            1.0, f"LES marginal shares[{h}]"
        )
        check(les.implied_frisch[h], dataset.inputs.elasticities.frisch[h],
              f"Frisch parameter[{h}]")


def _check_prices_are_finite(prices):
    """Raise ``IfpriDataError`` if a calibrated price is infinite or not a number."""
    for mapping_name, mapping in (
        ("activity prices", prices.activity),
        ("composite prices", prices.composite),
        ("factor prices", prices.factor),
    ):
        for key, price in mapping.items():
            if not math.isfinite(price):
                raise IfpriDataError(
                    f"Non-finite calibrated {mapping_name}[{key!r}]={price!r}."
                )
