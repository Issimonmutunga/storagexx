"""Independent verification: compare decoded results against a digital reference."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass

import numpy as np
from numpy.typing import ArrayLike


@dataclass(frozen=True)
class ErrorStats:
    """Error statistics of decoded results against reference values.

    Attributes:
        n: Number of trials.
        rmse: Root-mean-square error.
        max_abs: Largest absolute error.
        bias: Mean signed error.
        effective_bits: ``log2(full_range / (rmse * sqrt(12)))`` — the resolution of an ideal
            uniform quantiser with the same RMS error over ``full_range``. ``inf`` if exact.
    """

    n: int
    rmse: float
    max_abs: float
    bias: float
    effective_bits: float

    def to_dict(self) -> dict[str, float]:
        return asdict(self)


def error_stats(decoded: ArrayLike, reference: ArrayLike, full_range: float) -> ErrorStats:
    d = np.asarray(decoded, dtype=float)
    r = np.asarray(reference, dtype=float)
    err = d - r
    rmse = float(np.sqrt(np.mean(err**2)))
    bits = float("inf") if rmse == 0 else float(np.log2(full_range / (rmse * np.sqrt(12.0))))
    return ErrorStats(
        n=int(err.size),
        rmse=rmse,
        max_abs=float(np.max(np.abs(err))),
        bias=float(np.mean(err)),
        effective_bits=bits,
    )


def is_linear(
    fn: Callable[[np.ndarray], float],
    n_samples: int,
    rng: np.random.Generator,
    *,
    trials: int = 10,
    rtol: float = 1e-9,
) -> bool:
    """Empirically check that ``fn`` is linear: ``fn(a*x + b*y) == a*fn(x) + b*fn(y)``.

    Used to confirm a decoder cannot itself be performing the computation under test.
    """
    for _ in range(trials):
        x, y = rng.normal(size=n_samples), rng.normal(size=n_samples)
        a, b = rng.normal(size=2)
        lhs = fn(a * x + b * y)
        rhs = a * fn(x) + b * fn(y)
        if not np.isclose(lhs, rhs, rtol=rtol, atol=rtol * (abs(rhs) + 1.0)):
            return False
    return True
