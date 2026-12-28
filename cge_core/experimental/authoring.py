"""Run a model of your own through the common workflow, without writing a class.

Write a Python file that defines two functions::

    def build_model(data):
        ...                      # return a Pyomo model at its benchmark values

    def apply_default_closure(model):
        ...                      # fix the given variables, drop the redundant equation

and, if you wish, these names:

    model_name      the name shown in summaries (default: the name of the file);
    benchmark_only  names of components a scenario must not change;
    shockable       the only components a scenario may change (default: no restriction).

Then::

    economy = model_from_module("my_model.py", data=my_data)
    base = economy.solve()
    result = base.scenario("experiment").set("tax", None, 0.1).solve()
    result.compare(base)
"""
import importlib
import importlib.util
from pathlib import Path
from types import ModuleType

from cge_core.workflow import Economy

__all__ = ["FunctionalEconomy", "model_from_module"]


class FunctionalEconomy(Economy):
    """The model defined by the functions of one Python module."""

    def __init__(self, module, data=None, *, solver=None):
        if not callable(getattr(module, "build_model", None)):
            raise TypeError("Custom model module must define build_model(data).")
        if not callable(getattr(module, "apply_default_closure", None)):
            raise TypeError("Custom model module must define apply_default_closure(model).")
        self.name = str(getattr(module, "model_name", module.__name__))
        super().__init__(solver=solver)
        self.module = module
        self.data = data
        self.protected = frozenset(getattr(module, "benchmark_only", ()))
        shockable = getattr(module, "shockable", None)
        self.shockable = None if shockable is None else frozenset(shockable)

    def build(self):
        """Return the Pyomo model that the module's ``build_model`` gives for the data."""
        return self.module.build_model(self.data)

    def apply_closure(self, model):
        """Apply the module's ``apply_default_closure`` to the model."""
        self.module.apply_default_closure(model)


def model_from_module(module_or_path, data=None, *, solver=None):
    """Return the :class:`FunctionalEconomy` of a module.

    ``module_or_path`` is a module object, the path of a ``.py`` file, or a
    module name that Python can import.
    """
    return FunctionalEconomy(_load(module_or_path), data=data, solver=solver)


def _load(module_or_path):
    """Return the module given as a module, as the path of a file, or as an importable name."""
    if isinstance(module_or_path, ModuleType):
        return module_or_path
    path = Path(str(module_or_path))
    if path.suffix == ".py" or path.exists():
        path = path.resolve()
        spec = importlib.util.spec_from_file_location(f"cge_user_model_{path.stem}", path)
        if spec is None or spec.loader is None:
            raise ImportError(f"Could not load model module from {path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    return importlib.import_module(str(module_or_path))
