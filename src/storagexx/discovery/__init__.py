"""Computational Discovery Lab: self-training search for computing configurations.

The search optimises only what an experimenter controls (carriers, drive, readout window,
ADC). The decoder stays linear and every candidate carries a null control, so the optimiser
can never become the computational mechanism without that showing up in the data
(BLUEPRINT.md section 6).
"""

from storagexx.discovery.evaluate import Environment, Evaluation, Weights, evaluate
from storagexx.discovery.feasibility import assess, pareto_front
from storagexx.discovery.search import EvolutionarySearch, GenerationRecord, robust_seeds
from storagexx.discovery.space import Candidate
from storagexx.discovery.store import Store

__all__ = [
    "robust_seeds",
    "Candidate",
    "Environment",
    "Evaluation",
    "EvolutionarySearch",
    "GenerationRecord",
    "Store",
    "Weights",
    "assess",
    "evaluate",
    "pareto_front",
]
