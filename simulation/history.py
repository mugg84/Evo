"""One history per world. Event windows use simulated time only."""
from collections import deque
from simulation.diet import KINDS
from simulation.report_metrics import TRAITS
import numpy as np

# A recent mean lifespan from fewer deaths than this is left blank.
MIN_DEATHS = 5
# Trend columns after the time: these inherited means, then mean and highest generation.
TREND_TRAITS = ('swim_mean_pct', 'water_uptake_mean_pct', 'thermal_optimum_C',
                'thermal_tolerance_C', 'night_gene_mean_pct', 'smell_gene_mean_pct')


def trend(world, seconds):
    living = world.organisms
    # History is created before the world has every feature; World refreshes the first row.
    if not living or not hasattr(world, 'recognition'):
        return (seconds, *[None]*(len(TREND_TRAITS)+2))
    means = []
    for name in TREND_TRAITS:
        active, value = TRAITS[name]
        means.append(sum(value(world, o) for o in living)/len(living) if active(world) else None)
    generations = [world.lineage.records[o.uid].generation for o in living]
    return (seconds, *means, sum(generations)/len(generations), max(generations))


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
        self.trends = []  # Same times as rows.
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
        self.trends.append(trend(world, self.tick // self.hz))
