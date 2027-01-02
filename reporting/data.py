"""The facts every report is written from. Read-only.

A report covers an experiment (from its start) or, without one, everything the world has
recorded. Counters are cumulative in the samples; `total` turns them into amounts for the
covered period.
"""
import copy
from datetime import datetime

from simulation.timeline import measure
from version import VERSION

# History row columns (simulation/history.py).
ROW_T, ROW_ALIVE, ROW_FOOD, ROW_BIRTHS, ROW_DEATHS = range(5)


def clock(seconds):
    s = int(seconds)
    return f'{s//3600}:{s//60%60:02}:{s%60:02}'


def initial_config(config, changes):
    """The configuration before the recorded changes, by undoing them newest first."""
    result = copy.deepcopy(config)
    for c in reversed(changes):
        if c['previous'] is not None and c['section'] in result:
            result[c['section']][c['key']] = c['previous']
    return result


def total(series, get):
    """Growth of a cumulative counter across the samples.

    A counter that falls was restarted (species and diagnostic tracking restart when the
    trait set changes), so its new value is counted from zero.
    """
    amount, previous = 0, get(series[0])
    for sample in series[1:]:
        value = get(sample)
        amount += value-previous if value >= previous else value
        previous = value
    return amount


class Facts:
    def __init__(self, world, config, state='paused'):
        survey, history = world.survey, world.history
        self.world, self.config = world, config
        self.experiment = exp = getattr(world, 'experiment', None)
        self.state = 'extinct' if not world.organisms else state
        self.now = now = measure(world, survey)
        timeline = survey.timeline
        if exp:
            self.start = start = exp['start']
            self.changes = world.settings_history[exp['history_index']:]
            self.start_config = exp['start_config']
        else:
            self.start = start = timeline.samples[0]
            self.changes = [c for c in world.settings_history if c['tick'] >= start['tick']]
            self.start_config = initial_config(config, self.changes)
        between = [s for s in timeline.samples if start['tick'] < s['tick'] < now['tick']]
        self.series = [start, *between, *([now] if now['tick'] > start['tick'] else [])]
        self.interval = timeline.interval
        self.start_t, self.end_t = start['t'], now['t']
        self.duration = self.end_t-self.start_t
        # The last moment anything was alive: used for trait and diet comparisons.
        self.living = next((s for s in reversed(self.series) if s['alive']), None)
        self.seed = config['world']['random_seed']
        self.version = VERSION
        self.generated = datetime.now().strftime('%Y-%m-%d %H:%M')
        run = getattr(world, 'run', None) or {}
        self.world_created = run.get('created', '')
        self.name = exp['name'] if exp else f'World, seed {self.seed}'

        # Population and food every 5 s, from the world's own history.
        pop = [(start['t'], start['alive'], start['food'])]
        pop += [(r[ROW_T], r[ROW_ALIVE], r[ROW_FOOD]) for r in history.rows if r[ROW_T] > start['t']]
        if now['t'] > pop[-1][0]:
            pop.append((now['t'], now['alive'], now['food']))
        self.population = pop
        alive = [p[1] for p in pop]
        low, high = min(alive), max(alive)
        self.minimum = low, pop[alive.index(low)][0]
        self.maximum = high, pop[alive.index(high)][0]

        self.species_events = [e for e in timeline.species if e[0] >= start['t']]
        self.dropped_species_events = timeline.dropped_species
        self.restarts = [t/history.hz for t in timeline.restarts if t >= start['tick']]

    def total(self, key):
        return total(self.series, lambda s: s.get(key, 0))

    def total_of(self, get):
        return total(self.series, get)

    def intervals(self, get):
        """(end time, seconds covered, growth) between neighbouring samples."""
        result = []
        for a, b in zip(self.series, self.series[1:]):
            old, new = get(a), get(b)
            result.append((b['t'], b['t']-a['t'], new-old if new >= old else new))
        return result

    def trait(self, sample, name):
        return (sample or {}).get('traits', {}).get(name)
