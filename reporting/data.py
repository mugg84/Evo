"""The facts every report is written from. Read-only.

A report covers an experiment (from its start) or, without one, everything the world has
recorded. Counters are cumulative in the samples; `total` turns them into amounts for the
covered period.
"""
import copy
from datetime import datetime
import math

from reporting import events
from simulation import recent, report_metrics, selection
from simulation.diagnostics import COSTS, GAINS
from simulation.habitat_report import BANDS
from simulation.predation import STRATEGIES, MIN_FEEDS, Hunter
from simulation.timeline import measure
from version import VERSION

# History row columns (simulation/history.py).
ROW_T, ROW_ALIVE, ROW_FOOD, ROW_BIRTHS, ROW_DEATHS = range(5)


# Trait name -> (label, unit, factor from stored value). Order is the order of the tables.
TRAIT_LABELS = {
    'size': ('Size', '', 1), 'muscle': ('Muscle', '', 1), 'senses': ('Senses', '', 1),
    'vision': ('Field of vision', '', 1), 'agility': ('Agility', '', 1), 'aspect': ('Aspect', '', 1),
    'metabolism': ('Metabolism', '', 1), 'tail': ('Tail', '%', 100), 'fins': ('Fins', '%', 100),
    'algae_digestion_pct': ('Algae digestion', '%', 1), 'fruit_digestion_pct': ('Fruit digestion', '%', 1),
    'fungi_digestion_pct': ('Fungi digestion', '%', 1), 'meat_digestion_mean_pct': ('Meat digestion', '%', 1),
    'attack_mean_pct': ('Attack', '%', 1), 'armour_mean_pct': ('Armour', '%', 1),
    'swim_mean_pct': ('Swimming', '%', 1), 'water_uptake_mean_pct': ('Water oxygen uptake', '%', 1),
    'thermal_optimum_C': ('Temperature optimum', ' °C', 1), 'thermal_tolerance_C': ('Temperature tolerance', ' °C', 1),
    'night_gene_mean_pct': ('Night vision', '%', 1), 'smell_gene_mean_pct': ('Smell', '%', 1),
    'neurons': ('Hidden neurons', '', 1)}
# Traits that only matter while their feature is switched on.
LIMB_TRAITS = ('tail', 'fins')

CAUSE_LABELS = (('killed', 'Killed'), ('energy_empty', 'Starved'), ('oxygen_empty', 'Suffocated'),
                ('both_empty', 'Starved and suffocated'))
SOURCES = ('Algae', 'Fruit', 'Fungi', 'Meat')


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

        finest = [(s, a) for s, a, _ in pop]
        self.events = events.detect(finest, self.series, self.species_events, self.changes,
                                    history.hz, TRAIT_LABELS)
        if exp:
            self.events.insert(0, events.Event(self.start_t, 'experiment', 'Experiment started', 3))
        self.events += [events.Event(t, 'tracking', 'Species and diagnostic tracking restarted (trait set changed)', 2)
                        for t in self.restarts]
        self.events.sort(key=lambda e: e.t)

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

    # ----- derived measurements, shared by every report -----

    def causes(self):
        return [(label, self.total(key)) for key, label in CAUSE_LABELS]

    def energy_sources(self):
        """(source, energy eaten in the covered period)."""
        return [(label, self.total(key)) for label, key in zip(SOURCES, GAINS)]

    def costs(self):
        return [(key, self.total(key)) for key in COSTS]

    def mean_age_at_death(self):
        deaths = self.total('deaths')
        return self.total('life_ticks')/self.world.history.hz/deaths if deaths else None

    def completed(self):
        """(diet, lives ended, offspring of those lives) in the covered period."""
        if 'completed' not in self.now:
            return []
        return [(name, self.total_of(lambda s, i=i: s.get('completed', [[0, 0]]*4)[i][0]),
                 self.total_of(lambda s, i=i: s.get('completed', [[0, 0]]*4)[i][1]))
                for i, name in enumerate(STRATEGIES)]

    def habitat_count(self, key):
        return self.total_of(lambda s: s.get('habitat', {}).get(key, 0))

    def habitat_lives(self):
        """(swimming band, lives ended, offspring) in the covered period."""
        return [(b, self.habitat_count(b+'_lives'), self.habitat_count(b+'_offspring')) for b in BANDS]

    def trait_rows(self):
        """(name, label, unit, start (mean, sd), latest (mean, sd), change in the units shown).

        'Latest' is the last sample with anybody alive.
        """
        rows = []
        for name, (label, unit, scale) in TRAIT_LABELS.items():
            if name in LIMB_TRAITS and not (self.world.genetics and self.world.genetics.appendages):
                continue
            if name == 'metabolism' and not (self.world.genetics and self.world.genetics.metabolic):
                continue
            a, b = self.trait(self.start, name), self.trait(self.living, name)
            if a and b:
                a, b = (a[0]*scale, a[1]*scale), (b[0]*scale, b[1]*scale)
                rows.append((name, label, unit, a, b, b[0]-a[0]))
        return rows

    def changed_traits(self):
        """Trait rows, largest change first, measured against its event threshold."""
        def size(row):
            name, _, _, start, _, change = row
            return abs(change)/max(events.trait_floor(name), start[1])
        return sorted(self.trait_rows(), key=size, reverse=True)

    def distributions(self):
        """(label, unit, [minimum, 10%, median, 90%, maximum, mean, sd]) of the living now."""
        world = self.world
        result = []
        for name, (label, unit, scale) in TRAIT_LABELS.items():
            active, value = report_metrics.TRAITS[name]
            if not world.organisms or not active(world):
                continue
            if name in LIMB_TRAITS and not (world.genetics and world.genetics.appendages):
                continue
            data = sorted(value(world, o)*scale for o in world.organisms)
            n = len(data)
            mean = sum(data)/n
            sd = math.sqrt(sum((v-mean)**2 for v in data)/n)
            points = [data[round(q*(n-1))] for q in (0, .1, .5, .9, 1)]
            result.append((label, unit, [*points, mean, sd]))
        return result

    def recent_behaviour(self):
        """(window seconds, creatures watched long enough, rows) for the living now, or None."""
        world = self.world
        if not world.web or not world.organisms:
            return None
        covered, living = recent.living(world, world.web)
        watched = [c for _, c, seconds in living if seconds >= recent.OBSERVED]
        totals = [recent.counts(world.web.records[o.uid]) for o, _, _ in living]
        tests = (('Ate plants or fungi', lambda c: c.plants > 0), ('Scavenged', lambda c: c.scavenged > 0),
                 ('Ate own kill', lambda c: c.hunted > 0), ('Attacked', lambda c: c.strikes > 0),
                 ('Killed', lambda c: c.kills > 0))
        rows = [(name, sum(map(test, watched)), len(watched), sum(map(test, totals)), len(totals))
                for name, test in tests]
        return covered, len(watched), rows

    def recent_classes(self):
        """Diet classes of the living from the last recent.WINDOW seconds of feeding."""
        world = self.world
        found = [0]*len(STRATEGIES)
        if world.web and world.organisms:
            for _, c, _ in recent.living(world, world.web)[1]:
                found[Hunter(nonmeat=c.plants, carrion=c.scavenged, hunted=c.hunted, feeds=c.meals).strategy()] += 1
        return found

    def selection_rows(self):
        """(label, unit, parent difference, verdict, killed difference, verdict). Since tracking began."""
        record = self.world.survey.selection
        rows = []
        for name, (label, unit, scale) in TRAIT_LABELS.items():
            if name not in record.sums['killed'] and name not in record.sums['parent']:
                continue
            cells = [label, unit]
            for kind in selection.KINDS:
                _, mean, verdict = record.compare(kind, name)
                cells += [None if mean is None else mean*scale, verdict]
            rows.append(tuple(cells))
        return rows

    def cohorts(self):
        """(world row, cohort rows) from the living, as report_metrics collects them."""
        row, _, cohorts = report_metrics.collect(self.world, self.world.survey.members)
        return row, cohorts

    def offspring_of_living(self):
        records = self.world.lineage.records
        return sorted(len(records[o.uid].children) for o in self.world.organisms)
