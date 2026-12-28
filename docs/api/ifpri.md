# IFPRI API

`IFPRICGE` runs the IFPRI model through the common workflow. The package `cge_core.models.ifpri` also offers each step separately: read the data, calibrate, build, close, solve, and compare with reference values.

```{eval-rst}
.. automodule:: cge_core.models.ifpri
   :members:
   :exclude-members: IFPRICGE
   :show-inheritance:
```

## Calibration, step by step

```{eval-rst}
.. automodule:: cge_core.models.ifpri.calibration
   :members:
   :private-members:
   :member-order: bysource
```

## Closure and recorded experiments

```{eval-rst}
.. automodule:: cge_core.models.ifpri.closure
   :members:
   :member-order: bysource

.. automodule:: cge_core.models.ifpri.scenarios
   :members:
   :member-order: bysource
```

For the guide, see {doc}`../models/ifpri`, {doc}`../IFPRI` and {doc}`../validation/ifpri`.
