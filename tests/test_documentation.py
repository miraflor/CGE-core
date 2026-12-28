"""The code documents itself: these tests keep that documentation true."""
import ast
import importlib.util
import inspect
from pathlib import Path

import pytest
from pyomo.environ import Constraint, Objective, Param, Set, Var

from cge_core import CamCGE, IFPRICGE, SimpleCGE, StandardCGE

ROOT = Path(__file__).resolve().parents[1]
MODELS = {
    "simple": SimpleCGE.example,
    "standard": StandardCGE.example,
    "camcge": CamCGE.example,
    "ifpri": IFPRICGE.synthetic,
}
#: Names that existed until v0.8.0.  Guides and notebooks must not teach them.
REMOVED_NAMES = (
    "PyCGE(", "_pycge", "example_data", "solve_benchmark", "model_instance(",
    "model_drop_redundant", "model_calibrate", "model_sim(", "model_modify", "model_compare",
    "model_postprocess", "StdModelDef", "SplModelDef", "CamModelDef", "StdCGE()", "SplCGE()",
    "`StdCGE`", "`SplCGE`", "import SplCGE", "import StdCGE",
    "ModelSpec", "CoreEngine", "build_dataset", "derive_sets", "IFPRIEquilibrium",
    "IFPRIResult", "extract_ifpri_solution", "compare_ifpri_models", "compare_ifpri_scenarios",
    "summarize_ifpri_results", "build_and_solve_ifpri_scenarios", "module_adapter",
    "from cge_core import CGE", "out_dir=",
)
#: Pages whose subject is what changed, so they name what was removed.
PAGES_ABOUT_CHANGES = {"migration-v0.8.md", "extension-contract.md"}


def _symbol_lists():
    spec = importlib.util.spec_from_file_location(
        "symbol_lists", ROOT / "tools" / "symbol_lists.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _formula_functions(model, filename):
    path = ROOT / "cge_core" / "models" / model / filename
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.args.args
            and node.args.args[0].arg == "m"]


def test_symbol_lists_agree_with_the_declarations():
    # If this fails, run: python tools/symbol_lists.py
    assert _symbol_lists().stale_files() == []


@pytest.mark.parametrize("model", sorted(MODELS))
def test_every_equation_states_its_mathematics_and_its_symbols(model):
    functions = _formula_functions(model, "equations.py")
    assert functions
    for function in functions:
        text = ast.get_docstring(function)
        assert text, f"{model}: {function.name} has no documentation"
        assert ".. math::" in text, f"{model}: {function.name} does not state its equation"
        assert "where::" in text, f"{model}: {function.name} does not list its symbols"


@pytest.mark.parametrize("model", ["simple", "standard", "camcge"])
def test_every_calibration_formula_states_its_mathematics(model):
    functions = _formula_functions(model, "calibration.py")
    assert functions
    for function in functions:
        text = ast.get_docstring(function)
        assert text and ".. math::" in text, f"{model}: {function.name}"


@pytest.mark.parametrize("model", sorted(MODELS))
def test_every_equation_function_is_an_equation_of_the_model(model):
    economy = MODELS[model]()
    built = economy.build()
    in_model = {c.local_name for c in built.component_objects((Constraint, Objective))}
    in_file = {function.name for function in _formula_functions(model, "equations.py")}
    assert in_file == in_model


@pytest.mark.parametrize("model", sorted(MODELS))
def test_every_component_of_a_model_has_a_meaning(model):
    built = MODELS[model]().build()
    for component in built.component_objects((Set, Param, Var, Constraint, Objective)):
        assert (component.doc or "").strip(), f"{model}: {component.local_name} has no doc"


@pytest.mark.parametrize("model", ["simple", "standard", "camcge"])
def test_equations_are_declared_in_the_order_of_their_file(model):
    built = MODELS[model]().build()
    declared = [c.local_name for c in built.component_objects((Constraint, Objective))]
    written = [function.name for function in _formula_functions(model, "equations.py")]
    assert declared == written


def test_ifpri_calibration_steps_are_documented_and_called_once():
    """The main function calls each of the 21 steps once, and no private function is unused."""
    import re

    from cge_core.models.ifpri import calibration

    def calls(name, source):
        """Count the calls of ``name`` in ``source``, leaving out its own definition."""
        return len(re.findall(rf"(?<![A-Za-z0-9_])(?<!def ){name}\(", source))

    main = inspect.getsource(calibration.calibrate_ifpri_benchmark)
    private = [name for name, value in vars(calibration).items()
               if inspect.isfunction(value) and value.__module__ == calibration.__name__
               and name.startswith("_")]
    steps = [name for name in private if calls(name, main)]
    assert len(steps) == 21
    for name in steps:
        assert getattr(calibration, name).__doc__, name
        assert calls(name, main) == 1, name

    # Every other private function is a part of one step, a check, or arithmetic
    # that several steps share.  None of them may be left without a caller.
    module = inspect.getsource(calibration)
    for name in private:
        assert calls(name, module) >= 1, name


def test_guides_and_notebooks_do_not_teach_removed_names():
    pages = [ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md")),
             *sorted((ROOT / "notebooks").glob("*.ipynb")),
             *sorted((ROOT / "examples").rglob("*.py")),
             *sorted((ROOT / "validation").rglob("*.md"))]
    offenders = []
    for page in pages:
        if page.name in PAGES_ABOUT_CHANGES or "_build" in page.parts:
            continue
        text = page.read_text(encoding="utf-8")
        offenders += [f"{page.relative_to(ROOT)}: {name}" for name in REMOVED_NAMES if name in text]
    assert offenders == []


def test_the_equation_quoted_in_the_readme_is_the_one_in_the_code():
    import re

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    quoted = re.search(r"```python\n(def eqF\(m, h, i\):.*?)```", readme, re.S).group(1)
    source = (ROOT / "cge_core" / "models" / "simple" / "equations.py").read_text("utf-8")
    assert quoted.strip() in source


def test_every_function_of_the_library_says_what_it_does():
    undocumented = []
    for path in sorted((ROOT / "cge_core").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, (ast.FunctionDef, ast.ClassDef))
                    and not node.name.startswith("__") and ast.get_docstring(node) is None):
                undocumented.append(f"{path.relative_to(ROOT)}:{node.lineno} {node.name}")
    assert undocumented == []


def test_no_line_of_the_library_is_longer_than_100_characters():
    """A reader should not have to scroll sideways; ``pyproject.toml`` sets the same width."""
    too_long = [
        f"{path.relative_to(ROOT)}:{number} ({len(line)} characters)"
        for path in sorted((ROOT / "cge_core").rglob("*.py"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if len(line) > 100
    ]
    assert not too_long, too_long


def test_documentation_pages_refer_only_to_modules_that_exist():
    import re

    missing = []
    for page in sorted((ROOT / "docs" / "api").glob("*.md")):
        for module in re.findall(r"auto(?:module|class):: ([\w.]+)", page.read_text("utf-8")):
            parts = module.split(".")
            for cut in range(len(parts), 0, -1):
                if importlib.util.find_spec(".".join(parts[:cut])) is not None:
                    target = importlib.import_module(".".join(parts[:cut]))
                    for attribute in parts[cut:]:
                        target = getattr(target, attribute, None)
                    if target is None:
                        missing.append(f"{page.name}: {module}")
                    break
            else:
                missing.append(f"{page.name}: {module}")
    assert missing == []


def test_every_page_of_the_table_of_contents_exists():
    import re

    toc = (ROOT / "docs" / "_toc.yml").read_text(encoding="utf-8")
    for entry in re.findall(r"file: (\S+)", toc) + re.findall(r"root: (\S+)", toc):
        assert any((ROOT / "docs" / f"{entry}{suffix}").is_file()
                   for suffix in (".md", ".ipynb")), entry
