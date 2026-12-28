# Equations and calibration

Each model is a folder with three files. `equations.py` has one function per equation, under the name the equation has in the published source. `calibration.py` has one function per calibrated parameter. `model.py` declares every symbol once, with its meaning.

In the functions below, `m` is the Pyomo model and the remaining arguments are the index of the equation or parameter.

## Simple model

```{eval-rst}
.. automodule:: cge_core.models.simple.equations
   :members:
   :member-order: bysource

.. automodule:: cge_core.models.simple.calibration
   :members:
   :member-order: bysource
```

## Standard model

```{eval-rst}
.. automodule:: cge_core.models.standard.equations
   :members:
   :member-order: bysource

.. automodule:: cge_core.models.standard.calibration
   :members:
   :member-order: bysource
```

## Cameroon model

```{eval-rst}
.. automodule:: cge_core.models.camcge.equations
   :members:
   :member-order: bysource

.. automodule:: cge_core.models.camcge.calibration
   :members:
   :member-order: bysource
```

## IFPRI model

```{eval-rst}
.. automodule:: cge_core.models.ifpri.equations
   :members:
   :member-order: bysource
```

The calibration of the IFPRI model is documented in {doc}`ifpri`.

## From code back to economics

The equations correspond to the economic blocks documented in:

- {doc}`../theory/production`
- {doc}`../theory/final-demand`
- {doc}`../theory/trade`
- {doc}`../theory/closure`

For the table of all equations of the standard model next to the GAMS reference, see {doc}`../MODEL`.
