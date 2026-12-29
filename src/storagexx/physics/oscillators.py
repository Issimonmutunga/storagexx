"""Networks of coupled, damped, optionally nonlinear resonant modes.

A coupled-mode model is the small-network workhorse of the MVP (BLUEPRINT.md section 9). Each
mode ``i`` is a resonator with displacement ``x_i`` obeying::

    x_i'' + gamma_i x_i' + omega_i**2 x_i + beta_i x_i**3 = sum_j K_ij x_j + f_i(t)

* ``omega`` — natural angular frequencies (rad / unit time)
* ``gamma`` — damping rates
* ``beta``  — cubic (Kerr / Duffing-like) nonlinearity
* ``K``     — linear coupling matrix (diagonal ignored)
* ``f``     — external drive, a callable ``f(t) -> array of shape (n,)``
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.integrate import solve_ivp

Drive = Callable[[float], ArrayLike]


@dataclass(frozen=True)
class SimulationResult:
    """Trajectory of a :class:`CoupledModeNetwork` simulation.

    Attributes:
        t: Sample times, shape ``(n_samples,)``.
        x: Mode displacements, shape ``(n_modes, n_samples)``.
        v: Mode velocities, shape ``(n_modes, n_samples)``.
    """

    t: NDArray[np.float64]
    x: NDArray[np.float64]
    v: NDArray[np.float64]

    @property
    def dt(self) -> float:
        """Uniform sample spacing (requires evenly spaced ``t``)."""
        return float(self.t[1] - self.t[0])


@dataclass
class CoupledModeNetwork:
    """A small network of interacting resonant modes."""

    omega: NDArray[np.float64]
    gamma: NDArray[np.float64] | None = None
    beta: NDArray[np.float64] | None = None
    coupling: NDArray[np.float64] | None = None
    drive: Drive | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        self.omega = np.atleast_1d(np.asarray(self.omega, dtype=float))
        n = self.omega.size
        self.gamma = self._vector(self.gamma, n, "gamma")
        self.beta = self._vector(self.beta, n, "beta")
        if self.coupling is None:
            self.coupling = np.zeros((n, n))
        else:
            self.coupling = np.asarray(self.coupling, dtype=float)
            if self.coupling.shape != (n, n):
                raise ValueError(f"coupling must have shape ({n}, {n})")
        # Self-coupling is already expressed by omega; ignore the diagonal.
        self.coupling = self.coupling.copy()
        np.fill_diagonal(self.coupling, 0.0)

    @staticmethod
    def _vector(value: ArrayLike | None, n: int, name: str) -> NDArray[np.float64]:
        if value is None:
            return np.zeros(n)
        arr = np.broadcast_to(np.asarray(value, dtype=float), (n,)).copy()
        return arr

    @property
    def n_modes(self) -> int:
        return int(self.omega.size)

    def rhs(self, t: float, y: NDArray[np.float64]) -> NDArray[np.float64]:
        """First-order ODE right-hand side for state ``y = [x, v]``."""
        n = self.n_modes
        x, v = y[:n], y[n:]
        a = (
            -self.gamma * v
            - self.omega**2 * x
            - self.beta * x**3
            + self.coupling @ x
        )
        if self.drive is not None:
            a = a + np.asarray(self.drive(t), dtype=float)
        return np.concatenate([v, a])

    def simulate(
        self,
        duration: float,
        dt: float,
        x0: ArrayLike | None = None,
        v0: ArrayLike | None = None,
        *,
        rtol: float = 1e-8,
        atol: float = 1e-10,
    ) -> SimulationResult:
        """Integrate the network from ``t = 0`` to ``duration``, sampled every ``dt``."""
        n = self.n_modes
        x0 = np.zeros(n) if x0 is None else np.broadcast_to(np.asarray(x0, float), (n,))
        v0 = np.zeros(n) if v0 is None else np.broadcast_to(np.asarray(v0, float), (n,))
        t_eval = np.arange(0.0, duration, dt)
        sol = solve_ivp(
            self.rhs,
            (0.0, float(t_eval[-1])),
            np.concatenate([x0, v0]),
            t_eval=t_eval,
            method="DOP853",
            rtol=rtol,
            atol=atol,
            max_step=dt,
        )
        if not sol.success:
            raise RuntimeError(f"integration failed: {sol.message}")
        return SimulationResult(t=sol.t, x=sol.y[:n], v=sol.y[n:])

    def energy(self, result: SimulationResult) -> NDArray[np.float64]:
        """Total energy of the uncoupled-part Hamiltonian per sample (unit mass).

        ``E = sum_i (v_i**2 / 2 + omega_i**2 x_i**2 / 2 + beta_i x_i**4 / 4)``. Coupling
        energy is not included, so this is exactly conserved only when ``coupling`` is zero,
        ``gamma`` is zero and there is no drive.
        """
        om = self.omega[:, None]
        be = self.beta[:, None]
        e = 0.5 * result.v**2 + 0.5 * om**2 * result.x**2 + 0.25 * be * result.x**4
        return e.sum(axis=0)
