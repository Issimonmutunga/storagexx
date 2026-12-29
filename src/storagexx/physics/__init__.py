"""Physics engine: field representations, material response, coupled modes and spectra.

Nothing in this subpackage knows what task a simulation is meant to solve.
"""

from storagexx.physics.fields import Mode, field, intensity
from storagexx.physics.material import polarisation, quadratic_response
from storagexx.physics.measurement import add_noise, quantise
from storagexx.physics.oscillators import CoupledModeNetwork, SimulationResult
from storagexx.physics.spectrum import Spectrum, amplitude_spectrum, peak_frequencies

__all__ = [
    "CoupledModeNetwork",
    "Mode",
    "SimulationResult",
    "Spectrum",
    "add_noise",
    "amplitude_spectrum",
    "field",
    "intensity",
    "peak_frequencies",
    "polarisation",
    "quadratic_response",
    "quantise",
]
