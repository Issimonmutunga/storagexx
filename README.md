# storagexx

A research platform for investigating **emergent computation in electromagnetic systems**:
whether interacting electromagnetic states can perform useful computation through their own
dynamics, rather than through explicitly sequenced digital instructions.

The full research programme, experiments and roadmap are in [BLUEPRINT.md](BLUEPRINT.md).

> Status: early scaffolding (Month 2 of the roadmap — simulation foundation). Nothing here
> demonstrates computation yet. We keep mathematical possibility, numerical simulation and
> experimentally demonstrated physics clearly separate.

## Layout

```
src/storagexx/
  physics/            # What happens when these electromagnetic states interact?
    fields.py         #   superposed oscillatory modes, intensity
    material.py       #   linear and nonlinear polarisation (chi1, chi2, chi3, ...)
    oscillators.py    #   coupled, damped, nonlinear resonant-mode networks
    spectrum.py       #   amplitude / phase spectra and peak finding
  interpretation/     # Can the resulting behaviour perform a useful computation?
tests/
```

**Architectural rule:** `physics` must never import from `interpretation`. A test enforces it.
This separation is how we avoid programming the answer into the simulation and mistaking it
for emergent computation.

## Getting started

Requires Python 3.11+.

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\Activate.ps1
```

```powershell
pip install -e ".[dev]"
```

```powershell
pytest
```

## Quick example

Two tones passing through a second-order (χ⁽²⁾) nonlinear medium produce sum and difference
frequencies — the physical starting point for Experiment 001 (emergent multiplication):

```python
import numpy as np
from storagexx.physics import Mode, field, polarisation, amplitude_spectrum, peak_frequencies

dt = 1e-3
t = np.arange(0, 4, dt)
e = field([Mode(30.0), Mode(42.0)], t)
p = polarisation(e, chi=(0.0, 1.0))           # pure chi2 response
print(peak_frequencies(amplitude_spectrum(p, dt), max_peaks=4))
# -> [ 0.25 72.   12.   60.  ]  strongest first: near-DC, sum (f1+f2), difference, 2*f1
```

Note that generating a sum frequency is not the same as multiplying two encoded numbers:
encoding, interaction and readout must jointly implement that mapping.

## Roadmap

See [BLUEPRINT.md §11](BLUEPRINT.md#11-roadmap-first-six-months). Next up:

- Meep-based 2D FDTD field engine alongside the coupled-mode model
- Encoding / decoding / verification modules in `interpretation`
- Experiment 001 harness with noise and precision sweeps
- Reproducible experiment records (config, seed, results)
