"""Checks of IFPRI input data: what is refused, and with which message."""
import math
from dataclasses import replace

import pytest

from cge_core import DataValidationError
from cge_core.models.ifpri import (
    IfpriDataError,
    build_synthetic_ifpri_dataset,
    validate_dataset,
    validate_inputs,
    validate_sam,
    validate_sets,
)

pytestmark = pytest.mark.public_ifpri


@pytest.fixture(scope="module")
def dataset():
    return build_synthetic_ifpri_dataset()


def _validate_inputs(dataset, **changes):
    validate_inputs(replace(dataset.inputs, **changes), dataset.sets, dataset.sam)


def test_data_errors_are_value_errors_of_cge_core():
    assert issubclass(IfpriDataError, DataValidationError)
    assert issubclass(IfpriDataError, ValueError)


def test_the_example_economy_passes_every_check(dataset):
    validate_dataset(dataset)


@pytest.mark.parametrize("field, key, bad_value, message", [
    ("armington", "C", -0.1, "nonnegative"),
    ("factor_substitution", "A", 0.0, "strictly positive"),
    ("home_expenditure", ("A", "C", "HH"), 0.0, "strictly positive"),
    ("frisch", "HH", 0.5, "must be negative"),
    ("armington", "C", math.nan, "not finite"),
])
def test_elasticities_outside_their_range_are_refused(dataset, field, key, bad_value, message):
    values = dict(getattr(dataset.inputs.elasticities, field))
    values[key] = bad_value
    elasticities = replace(dataset.inputs.elasticities, **{field: values})
    with pytest.raises(IfpriDataError, match=message):
        _validate_inputs(dataset, elasticities=elasticities)


def test_an_elasticity_missing_for_a_member_of_its_set_is_refused(dataset):
    values = dict(dataset.inputs.elasticities.armington)
    del values["CEXP"]
    elasticities = replace(dataset.inputs.elasticities, armington=values)
    with pytest.raises(IfpriDataError, match="armington coverage"):
        _validate_inputs(dataset, elasticities=elasticities)


@pytest.mark.parametrize("shares, message", [
    ({("A", "C", "HH"): math.nan}, "not finite"),
    ({("A", "C", "HH"): 1.1}, "between zero and one"),
    ({("A", "NOT_A_COMMODITY", "HH"): 0.5}, "outside A x C x H"),
    ({("A", "C", "HH"): 1.0}, "inactive pair"),      # this household consumes nothing at home
])
def test_home_consumption_shares_that_cannot_be_right_are_refused(dataset, shares, message):
    home = replace(dataset.inputs.home_consumption, value_shares=shares)
    with pytest.raises(IfpriDataError, match=message):
        _validate_inputs(dataset, home_consumption=home)


@pytest.mark.parametrize("field, key, bad_value, message", [
    ("supply", "LAB", -1.0, "nonnegative"),
    ("demand", ("CAP", "A"), math.inf, "not finite"),
])
def test_factor_quantities_that_cannot_be_right_are_refused(
        dataset, field, key, bad_value, message):
    values = dict(getattr(dataset.inputs.factor_quantities, field))
    values[key] = bad_value
    quantities = replace(dataset.inputs.factor_quantities, **{field: values})
    with pytest.raises(IfpriDataError, match=message):
        _validate_inputs(dataset, factor_quantities=quantities)


def test_a_tax_must_be_collected_and_paid_by_accounts_of_the_sam(dataset):
    taxes = dataset.inputs.taxes
    with pytest.raises(IfpriDataError, match="missing SAM account NOT_AN_ACCOUNT"):
        _validate_inputs(
            dataset, taxes=replace(taxes, source_accounts={"IMPTAX": "NOT_AN_ACCOUNT"}))
    with pytest.raises(IfpriDataError, match="unmapped tax types"):
        _validate_inputs(dataset, taxes=replace(taxes, payments={("EXPTAX", "C"): 1.0}))
    with pytest.raises(IfpriDataError, match="missing SAM accounts"):
        _validate_inputs(dataset, taxes=replace(taxes, payments={("IMPTAX", "NOWHERE"): 1.0}))


def test_tolerances_must_not_be_negative(dataset):
    with pytest.raises(IfpriDataError, match="balance tolerance"):
        validate_sam(dataset.sam, dataset.sets.accounts, balance_tolerance=-1.0)
    with pytest.raises(IfpriDataError, match="Input tolerance"):
        validate_inputs(dataset.inputs, dataset.sets, dataset.sam, tolerance=-1.0)


def test_an_unbalanced_sam_is_refused(dataset):
    values = dict(dataset.sam.values)
    values[("C", "HH")] += 1.0
    with pytest.raises(IfpriDataError, match="not balanced within tolerance"):
        validate_sam(replace(dataset.sam, values=values), dataset.sets.accounts)


def test_sets_must_be_free_of_repeats_and_lie_inside_their_parent_set(dataset):
    with pytest.raises(IfpriDataError, match="Set A contains duplicate members"):
        validate_sets(replace(dataset.sets, activities=("A", "A")))
    with pytest.raises(IfpriDataError, match="Set H contains members not present in INSDNG"):
        validate_sets(replace(dataset.sets, households=("HH", "ELSEWHERE")))
    with pytest.raises(IfpriDataError, match="Set F is empty"):
        validate_sets(replace(dataset.sets, factors=()))
