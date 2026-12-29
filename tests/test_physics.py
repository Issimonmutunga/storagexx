import ast
from pathlib import Path

import numpy as np
import pytest

from storagexx.physics import (
    CoupledModeNetwork,
    Mode,
    amplitude_spectrum,
    field,
    intensity,
    peak_frequencies,
    polarisation,
)

DT = 1e-3
T = np.arange(0.0, 4.0, DT)  # 4 s window -> 0.25 Hz bins


# --- fields -----------------------------------------------------------------------------


def test_superposition_is_linear():
    a, b = Mode(5.0, 1.0), Mode(11.0, 0.5, phase=0.3)
    np.testing.assert_allclose(field([a, b], T), a.evaluate(T) + b.evaluate(T))


def test_opposite_phase_modes_cancel():
    modes = [Mode(7.0, 1.0, 0.0), Mode(7.0, 1.0, np.pi)]
    np.testing.assert_allclose(field(modes, T), 0.0, atol=1e-12)


def test_negative_frequency_rejected():
    with pytest.raises(ValueError):
        Mode(-1.0)


def test_intensity_of_two_tones_contains_beat_frequency():
    e = field([Mode(20.0), Mode(23.0)], T)
    peaks = peak_frequencies(amplitude_spectrum(intensity(e), DT), max_peaks=6)
    assert np.any(np.isclose(peaks, 3.0))  # |f1 - f2|


# --- spectrum ---------------------------------------------------------------------------


def test_spectrum_recovers_tone_frequency_and_amplitude():
    s = amplitude_spectrum(Mode(12.0, 2.0).evaluate(T), DT)
    assert peak_frequencies(s, max_peaks=1)[0] == pytest.approx(12.0)
    assert s.amplitude_at(12.0) == pytest.approx(2.0, rel=1e-2)


# --- material ---------------------------------------------------------------------------


def test_linear_medium_is_proportional():
    e = field([Mode(5.0)], T)
    np.testing.assert_allclose(polarisation(e, (3.0,)), 3.0 * e)


def test_chi2_generates_sum_and_difference_frequencies():
    f1, f2 = 30.0, 42.0
    e = field([Mode(f1), Mode(f2)], T)
    s = amplitude_spectrum(polarisation(e, (0.0, 1.0)), DT)
    for f in (f1 + f2, f2 - f1, 2 * f1, 2 * f2):
        assert s.amplitude_at(f) > 0.2, f
    # A pure chi2 response carries no energy at the input frequencies.
    assert s.amplitude_at(f1) < 1e-3


def test_chi3_generates_third_harmonic():
    e = field([Mode(10.0)], T)
    s = amplitude_spectrum(polarisation(e, (0.0, 0.0, 1.0)), DT)
    assert s.amplitude_at(30.0) == pytest.approx(0.25, rel=1e-2)  # cos^3 -> 1/4 cos(3wt)


# --- coupled modes ----------------------------------------------------------------------


def test_free_oscillator_rings_at_natural_frequency():
    f0 = 8.0
    net = CoupledModeNetwork(omega=[2 * np.pi * f0])
    res = net.simulate(duration=4.0, dt=DT, x0=[1.0])
    peak = peak_frequencies(amplitude_spectrum(res.x[0], res.dt), max_peaks=1)[0]
    assert peak == pytest.approx(f0, abs=0.25)


def test_undamped_uncoupled_energy_is_conserved():
    net = CoupledModeNetwork(omega=[2 * np.pi * 3.0], beta=[50.0])
    res = net.simulate(duration=2.0, dt=DT, x0=[0.5])
    e = net.energy(res)
    assert np.ptp(e) / e[0] < 1e-6


def test_damping_dissipates_energy():
    net = CoupledModeNetwork(omega=[2 * np.pi * 3.0], gamma=[1.0])
    res = net.simulate(duration=2.0, dt=DT, x0=[1.0])
    e = net.energy(res)
    assert e[-1] < 0.25 * e[0]


def test_coupling_transfers_energy_between_modes():
    w = 2 * np.pi * 5.0
    k = 0.1 * w**2
    net = CoupledModeNetwork(omega=[w, w], coupling=[[0, k], [k, 0]])
    res = net.simulate(duration=4.0, dt=DT, x0=[1.0, 0.0])
    assert np.abs(res.x[1]).max() > 0.9  # second mode, initially at rest, gets excited


def test_coupling_shape_validated():
    with pytest.raises(ValueError):
        CoupledModeNetwork(omega=[1.0, 2.0], coupling=np.zeros((3, 3)))


# --- architecture -----------------------------------------------------------------------


def test_physics_never_imports_interpretation():
    physics_dir = Path(__file__).parents[1] / "src" / "storagexx" / "physics"
    for path in physics_dir.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            else:
                continue
            assert not any("interpretation" in n for n in names), path
