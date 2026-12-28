"""Keep the ``where:`` list of every equation docstring consistent with the model.

Every equation and calibration formula in ``cge_core/models`` is a function
whose docstring ends with a list of the symbols the formula uses:

    where::

        F     input of factor h in sector i
        beta  cost share of factor h in sector i

The meaning of a symbol is written once, as the ``doc=`` of its declaration in
the model's ``model.py``.  This script copies those meanings into the lists, so
a list can never say something different from the declaration.

The two colons after ``where`` and the blank line are reStructuredText.  They
make the documentation pages show the list as written, one symbol per line.

    python tools/symbol_lists.py            rewrite every list
    python tools/symbol_lists.py --check    report lists that are out of date

The test suite runs the check, so a stale list fails the tests.
"""
import ast
import sys
from pathlib import Path

from pyomo.environ import Param, Var

ROOT = Path(__file__).resolve().parents[1]
INDENT = " " * 8
#: The files of a model package that hold its formulas.
FORMULA_FILES = ("calibration.py", "equations.py")


def models():
    """Return ``{model package directory: built Pyomo model}`` for the bundled models."""
    from cge_core import CamCGE, IFPRICGE, SimpleCGE, StandardCGE

    economies = {
        "simple": SimpleCGE.example(),
        "standard": StandardCGE.example(),
        "camcge": CamCGE.example(),
        "ifpri": IFPRICGE.synthetic(),
    }
    built = {}
    for folder, economy in economies.items():
        model = economy.build()
        economy.apply_closure(model)
        built[ROOT / "cge_core" / "models" / folder] = model
    return built


def meanings(model):
    """Return ``{symbol: meaning}`` for every variable and parameter of a model."""
    return {
        component.local_name: (component.doc or "").strip()
        for kind in (Var, Param)
        for component in model.component_objects(kind)
    }


def symbols_used(function, known):
    """Return the model symbols a function reads through ``m.``, in order of first use."""
    used = []
    statements = function.body[1:] if ast.get_docstring(function) else function.body
    nodes = [node for statement in statements for node in ast.walk(statement)]
    for node in sorted(
        (n for n in nodes if isinstance(n, ast.Attribute)),
        key=lambda n: (n.lineno, n.col_offset),
    ):
        if (isinstance(node.value, ast.Name) and node.value.id == "m"
                and node.attr in known and node.attr not in used):
            used.append(node.attr)
    return used


def where_lines(function, known):
    """Return the lines of the ``where:`` list a function's docstring should have."""
    used = symbols_used(function, known)
    if not used:
        return []
    width = max(len(name) for name in used)
    return ["    where::", ""] + [
        f"{INDENT}{name:<{width}}  {known[name]}".rstrip() for name in used
    ]


def formula_functions(tree):
    """Return the top-level functions that take the model ``m`` as first argument."""
    return [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.args.args
        and node.args.args[0].arg == "m" and ast.get_docstring(node)
    ]


def refreshed(source, known):
    """Return ``source`` with every ``where:`` list rewritten from ``known``."""
    lines = source.split("\n")
    # Work from the bottom up, so earlier line numbers stay valid.
    for function in reversed(formula_functions(ast.parse(source))):
        docstring = function.body[0]
        first, last = docstring.lineno - 1, docstring.end_lineno - 1
        body = lines[first:last + 1]
        closing = body[-1]
        if closing.strip() != '"""':
            raise ValueError(
                f"{function.name}: the docstring must close with \"\"\" on a line of its own."
            )
        kept = body[:-1]
        for position, line in enumerate(kept):
            if line.strip() in ("where:", "where::"):
                kept = kept[:position]
                break
        while kept and not kept[-1].strip():
            kept.pop()
        block = where_lines(function, known)
        lines[first:last + 1] = kept + ([""] + block if block else []) + [closing]
    return "\n".join(lines)


def stale_files():
    """Return the model source files whose ``where:`` lists are out of date."""
    stale = []
    for folder, model in models().items():
        known = meanings(model)
        for path in (folder / name for name in FORMULA_FILES):
            source = path.read_text(encoding="utf-8")
            if refreshed(source, known) != source:
                stale.append(path)
    return stale


def main(arguments):
    """Rewrite every list, or with ``--check`` only report the lists that are out of date."""
    if "--check" in arguments:
        stale = stale_files()
        for path in stale:
            print(f"out of date: {path.relative_to(ROOT)}")
        return 1 if stale else 0
    for folder, model in models().items():
        known = meanings(model)
        for path in (folder / name for name in FORMULA_FILES):
            source = path.read_text(encoding="utf-8")
            updated = refreshed(source, known)
            if updated != source:
                path.write_text(updated, encoding="utf-8")
                print(f"rewrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
