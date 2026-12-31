"""Oxygen in model units. One unit supplies one second of reference demand."""
import numpy as np

CAPACITY = 12.0
DEFAULTS = dict(respiratory_swing_pct=15.)


def basal_factor(extraction, swing):
    """Equal air/water allocation is neutral. Matching the medium saves energy."""
    return 1. + swing * (1. - 2. * extraction)


def oxygen_delta(extraction, rate, dt):
    demand = .52 + .74 * rate / (1. + rate)
    return (2. * extraction - demand) * dt / CAPACITY


class Respiration:
    def __init__(self, genetics, seed):
        self.genetics = genetics
        self.rng = np.random.default_rng([seed, 73])

    def founder(self):
        spread = .5 * self.genetics.variation if self.genetics else 0.
        return float(self.rng.uniform(.5-spread, .5+spread))

    def inherit(self, parent, child):
        share = parent.aquatic
        if self.genetics and self.rng.random() < self.genetics.chance:
            share += self.rng.normal(0., self.genetics.strength)
        child.aquatic = float(min(1., max(0., share)))
        # Offspring start at the parent's saturation, avoiding a free refill.
        child.oxygen = parent.oxygen

    @staticmethod
    def exchange(organism, water, energy_rate, dt):
        # Demand includes maintenance, digestion, turning and terrain-adjusted effort.
        # Bound demand so an expensive body can still survive in its preferred habitat.
        extraction = organism.aquatic if water else 1. - organism.aquatic
        delta = oxygen_delta(extraction, energy_rate, dt)
        organism.oxygen = min(1., max(0., organism.oxygen + delta))
