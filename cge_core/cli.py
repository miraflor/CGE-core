"""The ``cge`` command.

    cge doctor                  show which solver CGE-Core will use on this machine
    cge check MODEL.cge.md      read a model document and report any problem in it
    cge solve MODEL.cge.md      solve a model document and print its variables
"""
import argparse
import json
from pathlib import Path

from pyomo.environ import Var

from cge_core.errors import SolveError, WorkflowError
from cge_core.experimental.spec import (
    CGESpecError, compile_document, parse_file,
)
from cge_core.pyomo_tools import degrees_of_freedom, elements, number, validate_solution
from cge_core.solver import solve_model, solver_info


def doctor(_arguments):
    """Print which solver CGE-Core would use on this machine."""
    print(json.dumps(solver_info().as_dict(), indent=2))
    return 0


def check(arguments):
    """Read a model document and report whether it is valid, without solving it."""
    path = Path(arguments.path)
    document = parse_file(path)
    model = compile_document(document, base_dir=path.parent)
    _check_closure(model)
    count = sum(map(len, [
        document.sets, document.data, document.parameters, document.variables,
        document.equations, document.fixes, document.drops, document.shockables,
    ]))
    print(f"OK: {arguments.path} ({count} executable declarations/statements)")
    return 0


def solve(arguments):
    """Solve a model document and print the value of every variable."""
    path = Path(arguments.path)
    model = compile_document(parse_file(path), base_dir=path.parent)
    _check_closure(model)
    solver_name, _ = solve_model(model, arguments.solver)
    validate_solution(model)
    print(f"Solved {path.name} with {solver_name}")
    for variable in model.component_objects(Var, active=True):
        for index, item in elements(variable):
            label = variable.name if index is None else f"{variable.name}[{index}]"
            print(f"{label} = {number(item):.8g}")
    return 0


def _check_closure(model):
    """Raise ``WorkflowError`` unless the model has one equation for each free variable.

    Equal counts are necessary for a solution.  They do not show that the
    equations are independent of each other.
    """
    unmatched = degrees_of_freedom(model)
    if unmatched:
        raise WorkflowError(
            "The model is not square: the number of free variables minus the "
            f"number of equations is {unmatched}.")


def main(argv=None):
    """Run the command named on the command line and return its exit code."""
    parser = argparse.ArgumentParser(prog="cge", description="CGE-Core utilities")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "doctor", help="show solver/backend diagnostics").set_defaults(run=doctor)
    check_command = commands.add_parser("check", help="parse and validate a .cge.md file")
    check_command.add_argument("path")
    check_command.set_defaults(run=check)
    solve_command = commands.add_parser("solve", help="compile and solve a .cge.md file")
    solve_command.add_argument("path")
    solve_command.add_argument("--solver", default=None)
    solve_command.set_defaults(run=solve)

    arguments = parser.parse_args(argv)
    try:
        return arguments.run(arguments)
    except (CGESpecError, SolveError, WorkflowError, OSError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
