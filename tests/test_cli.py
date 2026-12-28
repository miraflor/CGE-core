"""The ``cge`` command, and model documents beyond the cases of ``test_cge_md.py``."""
import json
from pathlib import Path

import pytest

from cge_core import cli
from cge_core.experimental.spec import (
    CGESpecError, compile_document, parse_file, parse_text, validate_document,
)

from ._util import SOLVER, requires_solver

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "custom_markdown_model" / "two_good_exchange.cge.md"
PACKAGED_EXAMPLE = (
    ROOT / "cge_core" / "experimental" / "spec" / "examples" / "two_good_exchange.cge.md")


def test_the_example_document_in_the_package_is_the_one_in_the_examples_folder():
    assert PACKAGED_EXAMPLE.read_bytes() == EXAMPLE.read_bytes()


def test_doctor_prints_the_solver_situation_as_json(capsys):
    assert cli.main(["doctor"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert {"selected", "ipopt", "cyipopt", "python", "platform", "detail"} == set(report)


def test_check_counts_the_statements_of_a_document(capsys):
    assert cli.main(["check", str(EXAMPLE)]) == 0
    assert capsys.readouterr().out == (
        f"OK: {EXAMPLE} (14 executable declarations/statements)\n")


def test_check_reports_a_problem_with_its_line_and_exit_code_1(tmp_path, capsys):
    document = tmp_path / "bad.cge.md"
    document.write_text("```cge\nvar x >= 0\nvar x >= 0\n```\n", encoding="utf-8")
    with pytest.raises(SystemExit) as stopped:
        cli.main(["check", str(document)])
    assert stopped.value.code == 1
    message = capsys.readouterr().err
    assert message.startswith(f"error: {document}:3:1")
    assert "Duplicate declaration `x`; already declared as variable at line 2." in message


@requires_solver
def test_solve_prints_every_variable(capsys):
    assert cli.main(["solve", str(EXAMPLE), "--solver", SOLVER]) == 0
    assert capsys.readouterr().out.splitlines() == [
        f"Solved two_good_exchange.cge.md with {SOLVER}",
        "p[FOOD] = 1", "p[MFG] = 1.5", "q[FOOD] = 60", "q[MFG] = 40",
    ]


def test_a_solver_that_cannot_be_used_is_reported_with_exit_code_1(monkeypatch, capsys):
    from cge_core import solver as solvers

    monkeypatch.setattr(solvers, "_probe", lambda name: False)
    with pytest.raises(SystemExit) as stopped:
        cli.main(["solve", str(EXAMPLE), "--solver", "no_such_solver"])
    assert stopped.value.code == 1
    assert "not usable" in capsys.readouterr().err


# --------------------------------------------------------------------------
# Model documents
# --------------------------------------------------------------------------

def _document(body):
    return parse_text(f"```cge\n{body}\n```", path="model.cge.md")


def test_an_equation_may_not_have_the_name_of_a_variable():
    document = _document("var x >= 0\nequation x: x = 1")
    with pytest.raises(CGESpecError, match="has the name of the variable declared at line 2"):
        validate_document(document)


def test_an_equation_can_continue_on_indented_lines():
    document = _document(
        "var x >= 0\nvar y >= 0\nequation total:\n    x + y\n\n      = 3\nequation level: x = 1")
    assert [(e.name, e.lhs, e.rhs) for e in document.equations] == [
        ("total", "x + y", "3"), ("level", "x", "1")]


def test_sums_and_products_run_over_a_set():
    document = _document(
        "set g = [A, B]\nparam w[A] = 2\nparam w[B] = 3\nvar x[i in g] >= 0\n"
        "equation total: sum(i in g, w[i] * x[i]) = 12\n"
        "equation scale: prod(i in g, w[i]) * x[A] = 18\n")
    model = compile_document(validate_document(document))
    model.x["A"].set_value(3.0)
    model.x["B"].set_value(2.0)
    assert model.total.body() - model.total.upper() == pytest.approx(0.0)
    assert model.scale.body() - model.scale.upper() == pytest.approx(0.0)


def test_strict_bounds_exclude_the_bound_itself():
    model = compile_document(validate_document(_document(
        "var x > 0 < 1\nvar y >= 0 <= 1\nequation e: x + y = 1")))
    assert 0 < model.x.lb and model.x.ub < 1
    assert (model.y.lb, model.y.ub) == (0, 1)


def test_data_statements_record_a_path_and_read_nothing(tmp_path):
    document = _document('data sam = "tables/sam.csv"\nvar x >= 0\nequation e: x = 1')
    model = compile_document(validate_document(document), base_dir=tmp_path)
    assert model._cge_external_data == {"sam": str((tmp_path / "tables" / "sam.csv").resolve())}
    assert model._cge_spec_path == "model.cge.md"


@pytest.mark.parametrize("body, message", [
    ("set g = [A, A]", "must contain unique members"),
    ("set g = []", "must contain unique members"),
    ("set g = [A-1]", "not valid grammar-0"),
    ("param a = 1\nvar a >= 0", "Duplicate declaration `a`"),
    ("var x >= 0\nparam x = 1", "Duplicate declaration `x`"),
    ("var x[i in g] >= 0", "Unknown set `g`"),
    ("var x >= 0\nequation e: x = 1\nequation e: x = 2", "Duplicate equation `e`"),
    ("var x >= 0\nequation e: x = 1\nfix y = 1", "fix targets unknown variable"),
    ("var x >= 0\nequation e: x = 1\ndrop f", "drop targets unknown equation"),
    ("var x >= 0\nequation e: x = 1\nshockable z", "unknown component `z`"),
])
def test_inconsistent_documents_are_refused(body, message):
    with pytest.raises(CGESpecError, match=message):
        validate_document(_document(body))


@pytest.mark.parametrize("body, message", [
    ("param a = 1\nparam a = 2\nvar x >= 0\nequation e: x = a", "assigned more than once"),
    ("set g = [A]\nparam a = 1\nparam a[A] = 2\nvar x >= 0\nequation e: x = 1",
     "mixes scalar and indexed"),
    ("set g = [A]\nparam a[A,] = 2\nvar x >= 0\nequation e: x = 1", "empty index position"),
    ("var x >= 0\nequation e: x = undefined_name", "Could not compile equation `e`"),
    ("var x >= 0\nequation e: x = abs(1)", "Could not compile equation `e`"),
    ("var x >= 0\nequation e: x = 1\nfix x[A] = 1", "Could not apply closure fix"),
    ("var x >= 0\nequation e: x = 1\ndrop e[A]", "Could not drop"),
])
def test_documents_that_cannot_be_compiled_are_refused(body, message):
    with pytest.raises(CGESpecError, match=message):
        compile_document(validate_document(_document(body)))


def test_an_unclosed_block_and_an_unknown_statement_are_refused():
    with pytest.raises(CGESpecError, match="Unclosed"):
        parse_text("```cge\nvar x >= 0\n", path="open.cge.md")
    with pytest.raises(CGESpecError, match="Unsupported CGE statement") as raised:
        parse_text("text\n```cge\n  variable x\n```", path="unknown.cge.md")
    assert (raised.value.line, raised.value.column) == (3, 3)
    with pytest.raises(CGESpecError, match="exactly one standalone equality"):
        _document("var x >= 0\nequation e: x")


def test_expressions_are_not_executed_as_python():
    document = _document("var x >= 0\nequation e: x = __import__('os').getpid()")
    with pytest.raises(CGESpecError, match="Could not compile"):
        compile_document(validate_document(document))


def test_parse_file_reads_the_example():
    document = parse_file(EXAMPLE)
    assert [item.name for item in document.equations] == [
        "demand_food", "demand_mfg", "market_food", "market_mfg"]
    assert document.source_path == EXAMPLE
