"""Three independently inherited food efficiencies. No shared allocation budget."""
from typing import NamedTuple
import numpy as np


class Digestion(NamedTuple):
    algae: float
    fruit: float
    fungi: float


KINDS = Digestion._fields
INDEX = {name: i for i, name in enumerate(KINDS)}


def validate_diet(d):
    if d["enabled"] not in (0, 1) or not 0 <= d["upkeep"] <= 1e6:
        raise ValueError("Check diet switch and upkeep.")
    if any(not 0 <= v <= 100 for k, v in d.items() if k.endswith("_pct")):
        raise ValueError("Diet percentages must be between 0 and 100.")


def bounded(x):
    return min(1., max(0., float(x)))


class Diet:
    def __init__(self, d, seed):
        validate_diet(d)
        self.rng = np.random.default_rng([seed, 5])
        self.initial = [d[k + "_pct"] / 100 for k in KINDS]
        self.spread = d["spread_pct"] / 100
        self.chance = d["mutation_pct"] / 100
        self.strength = d["strength_pct"] / 100
        self.upkeep = d["upkeep"]

    def founder(self):
        return Digestion(*(bounded(x + self.rng.uniform(-self.spread, self.spread))
                           for x in self.initial))

    def inherit(self, parent, donor=None):
        values = []
        for i, x in enumerate(parent):
            if donor is not None and self.rng.random() < .5:
                x = donor[i]
            # Additive mutation allows a lost ability to evolve again.
            if self.rng.random() < self.chance:
                x = bounded(x + self.rng.normal(0., self.strength))
            values.append(x)
        return Digestion(*values)

    def cost(self, genes):
        a, f, m = genes
        return self.upkeep * (a*a + f*f + m*m)
