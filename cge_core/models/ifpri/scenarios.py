"""The policy experiments recorded for the IFPRI test economy.

Each experiment changes something that is given from outside the model.  Some
also replace an assumption of the base closure (see ``closure.py``).  The
functions below state the change in full.

Every change is relative to the base year, whatever the model looks like when
the experiment is applied.
"""
from enum import Enum
from types import MappingProxyType

from .closure import ifpri_degrees_of_freedom
from .validation import IfpriDataError


class IfpriScenario(str, Enum):
    """Names of the recorded experiments."""

    TARCUT1 = "TARCUT1"
    TARCUT2 = "TARCUT2"
    FSAVINCR = "FSAVINCR"
    PWMINCR = "PWMINCR"
    DEVAL = "DEVAL"


IFPRI_POLICY_SCENARIOS = tuple(IfpriScenario)

IFPRI_SCENARIO_DESCRIPTIONS = MappingProxyType({
    IfpriScenario.TARCUT1: "50% tariff cut; flexible government savings",
    IfpriScenario.TARCUT2:
        "50% tariff cut; fixed government savings and uniform direct-tax adjustment",
    IfpriScenario.FSAVINCR: "10% increase in foreign savings",
    IfpriScenario.PWMINCR: "10% increase in world import prices",
    IfpriScenario.DEVAL: "10% devaluation under a fixed-exchange-rate closure",
})


def normalize_ifpri_scenario(scenario):
    """Return the :class:`IfpriScenario` named by ``scenario``, in any letter case."""
    if isinstance(scenario, IfpriScenario):
        return scenario
    try:
        return IfpriScenario(str(scenario).strip().upper())
    except ValueError as exc:
        allowed = ", ".join(item.value for item in IFPRI_POLICY_SCENARIOS)
        raise IfpriDataError(
            f"Unknown IFPRI scenario {scenario!r}; expected one of: {allowed}."
        ) from exc


def apply_ifpri_scenario(model, scenario):
    """Apply one recorded experiment to a model that has the base closure.

    Raises ``IfpriDataError`` if the model is then no longer square.
    """
    selected = normalize_ifpri_scenario(scenario)
    _EXPERIMENTS[selected](model)
    unexplained = ifpri_degrees_of_freedom(model)
    if unexplained != 0:
        raise IfpriDataError(
            f"IFPRI {selected.value} closure has {unexplained} degrees of freedom; expected 0."
        )
    model.scenario = selected


def halve_tariffs(model):
    """TARCUT1: every tariff rate falls to half its base-year value.

    The closure is unchanged, so the loss of tariff revenue lowers government
    saving.
    """
    base_year = model.calibration.taxes.import_
    for c in model.C:
        model.tm[c] = base_year[c] * 0.5


def halve_tariffs_and_raise_direct_taxes(model):
    """TARCUT2: tariff rates are halved and direct taxes replace the lost revenue.

    Government saving is held at its base-year value.  The direct tax rates
    of all households and enterprises rise by the same number of percentage
    points, DTINS, which the model determines.
    """
    halve_tariffs(model)
    model.GSAV.fix(model.calibration.institutions.government_saving)
    model.direct_tax_definition.deactivate()
    model.adjusted_direct_tax_definition.activate()
    model.DTINS.unfix()


def raise_foreign_saving(model):
    """FSAVINCR: foreign saving is 10% above its base-year value."""
    model.FSAV.set_value(1.1 * model.calibration.system.foreign_saving)


def raise_world_import_prices(model):
    """PWMINCR: the world price of every import is 10% above its base-year value."""
    base_year = model.calibration.prices.world_import
    for c in model.C:
        model.pwm[c] = base_year[c] * 1.1


def devalue(model):
    """DEVAL: the exchange rate is set 10% above its base-year value.

    The exchange rate is now given, so foreign saving adjusts to balance the
    current account.  The producer price index replaces the consumer price
    index as the numeraire.
    """
    calibration = model.calibration
    model.CPI.unfix()
    model.FSAV.unfix()
    model.DPI.fix(calibration.system.domestic_price_index)
    model.EXR.fix(1.1 * calibration.prices.exchange_rate)


_EXPERIMENTS = {
    IfpriScenario.TARCUT1: halve_tariffs,
    IfpriScenario.TARCUT2: halve_tariffs_and_raise_direct_taxes,
    IfpriScenario.FSAVINCR: raise_foreign_saving,
    IfpriScenario.PWMINCR: raise_world_import_prices,
    IfpriScenario.DEVAL: devalue,
}
