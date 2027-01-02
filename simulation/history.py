"""One history per world. Event windows use simulated time only."""
from collections import deque
from simulation.diet import KINDS
import numpy as np

# A recent mean lifespan from fewer deaths than this is left blank.
MIN_DEATHS = 5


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
        web = getattr(world, 'web', None)
        totals = (self.births, self.deaths, *self.eaten.values(),
                  web.meals if web else 0, self.life_ticks)
        # Twelve 5-second intervals. Leave rates blank until a full minute exists.
        rates, recent = [None] * 6, None
        if len(self.window) == 12:
            delta = [v - old for v, old in zip(totals, self.window[0])]
            rates = delta[:6]
            if not web:
                rates[5] = None
            if delta[1] >= MIN_DEATHS:
                recent = delta[6] / (self.hz * delta[1])
        self.window.append(totals)
        data = traits(world)
        n = 9 * bool(world.genetics) + 3 * bool(world.diet)
        means = data.mean(axis=0).tolist() if data is not None else [None] * n
        lifespan = self.life_ticks / (self.hz * self.deaths) if self.deaths else None
        meat = ([web.records[o.uid].meat for o in world.organisms] if web else [])
        meat = 100 * sum(meat) / len(meat) if meat else None
        sizes = [len(o.brain.ids) for o in world.organisms]
        bounds = (min(sizes), sum(sizes)/len(sizes), max(sizes)) if sizes else (None,)*3
        self.rows.append((self.tick // self.hz, len(world.organisms), len(world.food),
                          *rates, recent, lifespan, *means, meat, *bounds))
