"""Find a nonlinear solver, and solve a model with it.

Every bundled model is solved by Ipopt.  Ipopt can be present in three forms,
tried in this order:

1. ``ipopt``    an Ipopt program on the system path;
2. ``cyipopt``  the Python binding of Ipopt;
3. ``ipoptnl``  the Ipopt program shipped in AMPL's open-source solver bundle,
                which is installed on first use when nothing else is present.

A user can also name a solver explicitly: ``StandardCGE.example().solve(solver="ipopt")``.
"""
from dataclasses import asdict, dataclass
from functools import lru_cache
import importlib.util
from pathlib import Path
import platform
from typing import Optional

from pyomo.common import Executable
from pyomo.environ import SolverFactory
from pyomo.opt import check_optimal_termination

from cge_core.errors import SolveError

#: Names under which Ipopt can be reached.  Solver options are Ipopt options,
#: so they are passed on only to these.
IPOPT_NAMES = frozenset({"ipopt", "ipoptnl", "cyipopt"})


class SolverResolutionError(RuntimeError):
    """No usable nonlinear solver could be found or installed."""


# --------------------------------------------------------------------------
# Solving
# --------------------------------------------------------------------------

def solve_model(model, solver=None, options=None, tee=False):
    """Solve ``model`` in place and return ``(solver name, solver results)``.

    ``solver`` names the solver to use; ``None`` lets :func:`resolve_solver`
    choose.  ``options`` is a mapping of Ipopt options, for example
    ``{"tol": 1e-10}``.  ``tee=True`` shows the solver's own log.

    Raises ``SolveError`` if no solver is usable, if the solver fails to run,
    or if it stops anywhere other than at an optimal solution.
    """
    try:
        name = resolve_solver(solver)
    except SolverResolutionError as exc:
        raise SolveError(str(exc)) from exc
    try:
        optimizer = SolverFactory(name)
        _set_options(optimizer, name, options)
        results = optimizer.solve(model, tee=tee)
    except Exception as exc:
        raise SolveError(f"Solver execution failed: {exc}") from exc
    if not check_optimal_termination(results):
        raise SolveError(
            "Solver did not reach an acceptable optimum: "
            f"status={results.solver.status}, "
            f"termination={results.solver.termination_condition}.",
            results=results,
        )
    return name, results


def _set_options(optimizer, name, options):
    """Pass Ipopt options to whichever form of Ipopt is in use."""
    if not options or name not in IPOPT_NAMES:
        return
    # The Python binding keeps its options in a different place from the
    # two command-line forms.
    target = optimizer.config.options if name == "cyipopt" else optimizer.options
    for option, setting in options.items():
        target[option] = setting


# --------------------------------------------------------------------------
# Finding a solver
# --------------------------------------------------------------------------

def resolve_solver(preferred: Optional[str] = None, *, install: bool = True) -> str:
    """Return the name of a solver that Pyomo can run on this machine.

    Without a preference the three forms of Ipopt are tried in the order
    given at the top of this module.  If none is installed, the Ipopt of the
    AMPL bundle is downloaded, unless ``install`` is ``False``.

    A preferred solver must be usable as named.  The one exception is
    ``preferred="ipopt"``: AMPL's Ipopt is accepted in its place, because it
    is the same solver.
    """
    if preferred:
        return _preferred_solver(preferred, install)
    if _probe("ipopt"):
        return "ipopt"
    if _probe("cyipopt"):
        return "cyipopt"
    if _activate_ampl_ipopt():
        return "ipoptnl"
    if not install:
        raise SolverResolutionError("No installed nonlinear solver is usable.")
    return _install_default_solver()


def _preferred_solver(preferred: str, install: bool) -> str:
    """Return the solver that the caller asked for, or raise ``SolverResolutionError``."""
    if _probe(preferred):
        return preferred
    if preferred == "ipopt":
        if _activate_ampl_ipopt():
            return "ipoptnl"
        if install:
            try:
                return _install_default_solver()
            except SolverResolutionError:
                pass    # the download failed: reported below, like any solver that is not usable
    raise SolverResolutionError(
        f"The requested solver {preferred!r} is not usable in this environment."
    )


@lru_cache(maxsize=None)
def _probe(name: str) -> bool:
    """Return whether Pyomo can run the named solver on this machine.

    The answer costs a search of the system path, so it is remembered.  The
    two functions that can change it clear the memory afterwards.
    """
    try:
        if not SolverFactory(name).available(exception_flag=False):
            return False
        if name == "cyipopt":
            # Pyomo can report cyipopt as present when it cannot be used: the
            # route through it also needs SciPy and the PyNumero bridge to the
            # AMPL solver library.
            if importlib.util.find_spec("scipy") is None:
                return False
            from pyomo.contrib.pynumero.asl import AmplInterface

            if not AmplInterface.available():
                return False
        return True
    except Exception:
        return False


def _forget_probe_results() -> None:
    """Discard remembered answers after something was installed or registered.

    The test suite replaces ``_probe`` with a plain function, which has
    nothing to forget, so the absence of a cache is tolerated.
    """
    clear = getattr(_probe, "cache_clear", None)
    if clear is not None:
        clear()


def _ampl_ipopt_path() -> Optional[Path]:
    """Return the path of AMPL's Ipopt program, or ``None`` if it is not installed."""
    try:
        from amplpy import modules

        executable = Path(modules.find("ipopt")).resolve()
    except Exception:
        return None
    return executable if executable.is_file() else None


def _activate_ampl_ipopt() -> bool:
    """Tell Pyomo where AMPL's Ipopt is, under the name ``ipoptnl``.

    AMPL's solver programs read a problem from an ``.nl`` file.  Pyomo runs
    such a program through its generic ``.nl`` interface, which looks the
    program up by name; registering the path under ``ipoptnl`` is what makes
    ``SolverFactory("ipoptnl")`` work.
    """
    executable = _ampl_ipopt_path()
    if executable is None:
        return False
    try:
        Executable("ipoptnl").set_path(str(executable))
    except Exception:
        return False
    _forget_probe_results()
    return _probe("ipoptnl")


def _install_default_solver() -> str:
    """Install AMPL's open-source solver bundle and return ``"ipoptnl"``."""
    try:
        from amplpy import modules
    except Exception as exc:
        raise SolverResolutionError(
            "CGE-Core could not prepare its default NLP solver because the "
            "solver-support dependency is missing."
        ) from exc

    try:
        installed = set(modules.installed())
    except Exception:
        installed = set()

    try:
        if "coin" not in installed:
            modules.install("coin")
    except Exception as exc:
        raise SolverResolutionError(
            "CGE-Core could not install its default open-source NLP solver. "
            "Check network access or choose an already installed solver."
        ) from exc

    _forget_probe_results()
    if _activate_ampl_ipopt():
        return "ipoptnl"

    raise SolverResolutionError(
        "CGE-Core installed the COIN solver bundle, but Pyomo could not use "
        "its Ipopt NL driver."
    )


# --------------------------------------------------------------------------
# Reporting what is available
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class SolverInfo:
    """What ``cge doctor`` prints: which solver would be used, and where."""

    selected: Optional[str]
    ipopt: bool
    cyipopt: bool
    python: str
    platform: str
    detail: str = ""

    def as_dict(self):
        """Return the fields as a dictionary, the form ``cge doctor`` prints."""
        return asdict(self)


def solver_info(preferred: Optional[str] = None) -> SolverInfo:
    """Report which solver would be used, for ``cge doctor``.

    Nothing is downloaded, and no error is raised: if no solver is usable,
    ``selected`` is ``None`` and ``detail`` holds the reason.
    """
    selected = None
    try:
        selected = resolve_solver(preferred, install=False)
        detail = "usable"
    except SolverResolutionError as exc:
        detail = str(exc)

    return SolverInfo(
        selected=selected,
        ipopt=_probe("ipopt") or _probe("ipoptnl"),
        cyipopt=_probe("cyipopt"),
        python=platform.python_version(),
        platform=platform.platform(),
        detail=detail,
    )
