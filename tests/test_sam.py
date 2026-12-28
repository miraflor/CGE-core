"""Reading a social accounting matrix and sorting its accounts into roles."""
import pytest

from cge_core import DataValidationError, StandardCGE, sam


def _write(tmp_path, text):
    path = tmp_path / "sam.csv"
    path.write_text(text, encoding="utf-8")
    return path


def test_read_sam_returns_a_table_indexed_by_account_on_both_axes():
    table = sam.read_sam(StandardCGE.EXAMPLE_SAM)
    assert list(table.index) == list(table.columns)
    assert list(table.index) == [
        "BRD", "MLK", "CAP", "LAB", "IDT", "TRF", "HOH", "GOV", "INV", "EXT"]
    assert table.at["BRD", "HOH"] == 20.0      # the household buys 20 of bread
    assert sam.cells(table)["BRD", "HOH"] == 20.0


def test_rows_may_be_in_a_different_order_from_columns(tmp_path):
    table = sam.read_sam(_write(tmp_path, "U,A,B\nB,2,0\nA,0,2\n"))
    assert list(table.index) == ["B", "A"]
    assert table.at["A", "B"] == 2.0


def test_an_unbalanced_sam_is_refused_and_the_account_is_named(tmp_path):
    with pytest.raises(DataValidationError, match="not balanced: account 'A'"):
        sam.read_sam(_write(tmp_path, "U,A,B\nA,0,1\nB,0,0\n"))


def test_balance_is_judged_relative_to_the_size_of_each_account(tmp_path):
    # The small account is entirely out of balance.  Next to the large one its
    # imbalance is negligible in absolute terms, and it must still be found.
    text = "U,BIG,SMALL\nBIG,1000000000000,0\nSMALL,1,0\n"
    with pytest.raises(DataValidationError, match="SMALL"):
        sam.read_sam(_write(tmp_path, text))


@pytest.mark.parametrize("text, message", [
    ("", "empty or malformed"),
    ("U,A,B\nA,0,1\n", "square"),
    ("U,A,A\nA,0,1\nA,1,0\n", "unique"),
    ("U,A,B\nA,0,x\nB,1,0\n", r"SAM\[A,B\] is not numeric"),
    ("U,A,B\nA,0,inf\nB,1,0\n", r"SAM\[A,B\] is not finite"),
    ("U,A,B\nA,0\nB,1,0\n", "same number of cells"),
    ("U,A,\nA,0,1\n,1,0\n", "cannot be empty"),
])
def test_a_malformed_file_is_refused_with_the_reason(tmp_path, text, message):
    with pytest.raises(DataValidationError, match=message):
        sam.read_sam(_write(tmp_path, text))


def test_a_missing_file_is_reported_as_a_data_error(tmp_path):
    with pytest.raises(DataValidationError, match="Could not read"):
        sam.read_sam(tmp_path / "no_such_file.csv")


# --------------------------------------------------------------------------
# Goods, factors and institutions
# --------------------------------------------------------------------------

INSTITUTIONS = ["HOH", "GOV", "INV", "EXT", "IDT", "TRF"]


@pytest.fixture(scope="module")
def table():
    return sam.read_sam(StandardCGE.EXAMPLE_SAM)


def test_accounts_that_are_neither_factor_nor_institution_are_goods(table):
    goods, factors = sam.split_accounts(table, ["LAB", "CAP"], INSTITUTIONS)
    assert goods == ["BRD", "MLK"]
    assert factors == ["CAP", "LAB"]        # in the order of the SAM, not of the argument


def test_a_named_account_must_be_in_the_sam(table):
    with pytest.raises(DataValidationError, match="not present"):
        sam.split_accounts(table, ["CAP", "LAB"], INSTITUTIONS + ["NOT_AN_ACCOUNT"])


def test_an_account_cannot_be_both_factor_and_institution(table):
    with pytest.raises(DataValidationError, match="both factor and"):
        sam.split_accounts(table, ["CAP", "LAB"], INSTITUTIONS + ["CAP"])


def test_an_account_cannot_be_named_twice(table):
    with pytest.raises(DataValidationError, match="Factor account labels"):
        sam.split_accounts(table, ["CAP", "CAP"], INSTITUTIONS)
    with pytest.raises(DataValidationError, match="Institutional account labels"):
        sam.split_accounts(table, ["CAP", "LAB"], INSTITUTIONS + ["HOH"])


def test_account_labels_must_not_be_blank(table):
    with pytest.raises(DataValidationError, match="non-empty"):
        sam.split_accounts(table, ["CAP", "LAB"], ["   "])


def test_some_account_must_be_left_to_be_a_good(table):
    with pytest.raises(DataValidationError, match="No goods"):
        sam.split_accounts(table, ["CAP", "LAB", "BRD", "MLK"], INSTITUTIONS)
