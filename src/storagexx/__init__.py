"""storagexx: a research platform for emergent computation in electromagnetic systems.

The package is split in two on purpose (see BLUEPRINT.md, section 5):

* :mod:`storagexx.physics` answers *what happens when these electromagnetic states interact?*
* :mod:`storagexx.interpretation` answers *can the resulting behaviour perform a useful
  computation?*

Physics code must never import from ``interpretation``. Keeping that boundary is how we avoid
programming the desired answer into the simulation and mistaking it for emergent computation.
"""

__version__ = "0.1.0.dev0"
