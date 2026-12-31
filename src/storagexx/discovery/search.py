"""Self-training loop: a (mu + lambda) evolutionary search over candidate configurations."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

import numpy as np

from storagexx.discovery.evaluate import Environment, Evaluation, Weights, evaluate
from storagexx.discovery.space import Candidate, crossover, mutate, random_candidate


@dataclass(frozen=True)
class GenerationRecord:
    generation: int
    best: Evaluation
    median_fitness: float
    new_evaluations: list[Evaluation] = field(default_factory=list)


class EvolutionarySearch:
    """Keeps a population of evaluated candidates and improves it one generation per step.

    Each step breeds ``n_children`` candidates by tournament selection, crossover and
    mutation, evaluates the ones not seen before, and keeps the best ``pop_size`` of parents
    plus children (elitist, so the best fitness never decreases).
    """

    def __init__(
        self,
        env: Environment | None = None,
        weights: Weights | None = None,
        *,
        pop_size: int = 16,
        n_children: int = 16,
        seed: int = 0,
        mutation_rate: float = 0.3,
        focus: Callable[[Candidate], Candidate] | None = None,
    ) -> None:
        self.env = env or Environment()
        self.weights = weights or Weights()
        self.pop_size = pop_size
        self.n_children = n_children
        self.mutation_rate = mutation_rate
        self.focus = focus or (lambda c: c)
        self.rng = np.random.default_rng(seed)
        self.population: list[Evaluation] = []
        self.generation = 0
        self._seen: dict[tuple, Evaluation] = {}

    def resume(self, evaluations: list[Evaluation], generation: int) -> None:
        """Continue from stored evaluations (e.g. after a server restart)."""
        for e in evaluations:
            self._seen[e.candidate.key()] = e
        self.population = sorted(evaluations, key=lambda e: e.fitness, reverse=True)[
            : self.pop_size
        ]
        self.generation = generation

    def seed_candidates(self, candidates: Iterable[Candidate]) -> list[Evaluation]:
        """Evaluate given setups (e.g. a plan's suggestions) and let them join the population."""
        new = []
        pool = list(self.population)
        for c in candidates:
            e, fresh = self._evaluate(self.focus(c))
            if fresh:
                new.append(e)
            pool.append(e)
        unique = {e.candidate.key(): e for e in pool}
        self.population = sorted(unique.values(), key=lambda e: e.fitness, reverse=True)[
            : self.pop_size
        ]
        return new

    def _evaluate(self, c: Candidate) -> tuple[Evaluation, bool]:
        k = c.key()
        if k in self._seen:
            return self._seen[k], False
        e = evaluate(c, self.env, self.weights)
        self._seen[k] = e
        return e, True

    def _tournament(self, k: int = 3) -> Evaluation:
        idx = self.rng.choice(len(self.population), size=min(k, len(self.population)), replace=False)
        return max((self.population[i] for i in idx), key=lambda e: e.fitness)

    def step(self) -> GenerationRecord:
        new: list[Evaluation] = []
        if not self.population:
            candidates = [self.focus(random_candidate(self.rng)) for _ in range(self.pop_size)]
        else:
            candidates = []
            for _ in range(self.n_children):
                p1, p2 = self._tournament(), self._tournament()
                child = crossover(p1.candidate, p2.candidate, self.rng)
                candidates.append(self.focus(mutate(child, self.rng, self.mutation_rate)))
        pool = list(self.population)
        for c in candidates:
            e, fresh = self._evaluate(c)
            if fresh:
                new.append(e)
            pool.append(e)
        unique = {e.candidate.key(): e for e in pool}
        self.population = sorted(unique.values(), key=lambda e: e.fitness, reverse=True)[
            : self.pop_size
        ]
        self.generation += 1
        return GenerationRecord(
            generation=self.generation,
            best=self.population[0],
            median_fitness=float(np.median([e.fitness for e in self.population])),
            new_evaluations=new,
        )
