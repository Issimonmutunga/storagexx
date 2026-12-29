"""Frequency and phase analysis of sampled signals."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.fft import rfft, rfftfreq
from scipy.signal import find_peaks
from scipy.signal.windows import hann


@dataclass(frozen=True)
class Spectrum:
    """One-sided spectrum of a real signal.

    Attributes:
        frequency: Bin frequencies in hertz.
        amplitude: Window-corrected amplitude per bin (a pure tone of amplitude ``A`` that
            lands on a bin reads approximately ``A``).
        phase: Phase per bin, radians.
    """

    frequency: NDArray[np.float64]
    amplitude: NDArray[np.float64]
    phase: NDArray[np.float64]

    def amplitude_at(self, f: float) -> float:
        """Amplitude of the bin nearest to frequency ``f``."""
        return float(self.amplitude[np.argmin(np.abs(self.frequency - f))])


def amplitude_spectrum(signal: ArrayLike, dt: float, *, window: bool = True) -> Spectrum:
    """Compute the one-sided amplitude/phase spectrum of ``signal`` sampled every ``dt``."""
    x = np.asarray(signal, dtype=float)
    n = x.size
    w = hann(n, sym=False) if window else np.ones(n)
    coeffs = rfft(x * w)
    scale = 2.0 / w.sum()
    amp = np.abs(coeffs) * scale
    amp[0] /= 2.0  # DC bin is not doubled
    if n % 2 == 0:
        amp[-1] /= 2.0  # nor is the Nyquist bin
    return Spectrum(frequency=rfftfreq(n, dt), amplitude=amp, phase=np.angle(coeffs))


def peak_frequencies(
    spectrum: Spectrum,
    *,
    min_relative_height: float = 0.05,
    max_peaks: int | None = None,
) -> NDArray[np.float64]:
    """Frequencies of spectral peaks, strongest first.

    Args:
        spectrum: Output of :func:`amplitude_spectrum`.
        min_relative_height: Ignore peaks below this fraction of the strongest bin.
        max_peaks: Return at most this many peaks.
    """
    amp = spectrum.amplitude
    if amp.max() <= 0:
        return np.array([])
    idx, props = find_peaks(amp, height=min_relative_height * amp.max())
    order = np.argsort(props["peak_heights"])[::-1]
    idx = idx[order]
    if max_peaks is not None:
        idx = idx[:max_peaks]
    return spectrum.frequency[idx]
