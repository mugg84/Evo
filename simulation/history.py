"""One history per world. Event windows use simulated time only."""
from collections import deque
from simulation.diet import KINDS
import numpy as np


def traits(world):
    living = world.organisms
    if not living:
        return None
    parts = []
    if world.genetics:
        parts.append(np.asarray([o.body.genes for o in living]))
    if world.diet:
        parts.append(np.asarray([o.digestion for o in living]) * 100)
    return np.column_stack(parts) if parts else None


class History:
    def __init__(self, world):
        self.tick = 0
        self.hz = world.ticks_per_second
        self.births = self.deaths = self.life_ticks = 0
        self.eaten = dict.fromkeys(KINDS, 0)
        self.window = deque(maxlen=12)
        self.rows = []
        self.sample(world)

    def death(self, organism):
        self.deaths += 1
        self.life_ticks += self.tick - organism.born_tick

    def sample(self, world):
        totals = (self.births, self.deaths, *self.eaten.values())
        # Twelve 5-second intervals. Leave rates blank until a full minute exists.
        rates = ([v - old for v, old in zip(totals, self.window[0])]
                 if len(self.window) == 12 else [None] * 5)
        self.window.append(totals)
        data = traits(world)
        n = 9 * bool(world.genetics) + 3 * bool(world.diet)
        means = data.mean(axis=0).tolist() if data is not None else [None] * n
        lifespan = self.life_ticks / (self.hz * self.deaths) if self.deaths else None
        sizes = [len(o.brain.ids) for o in world.organisms]
        bounds = (min(sizes), sum(sizes)/len(sizes), max(sizes)) if sizes else (None,)*3
        self.rows.append((self.tick // self.hz, len(world.organisms), len(world.food),
                          *rates, lifespan, *means, *bounds))
