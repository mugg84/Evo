"""Compact history for reports: one sample every 30 simulated seconds.

Observation only: no random draws, no decisions, no references to creatures. Memory is
bounded: when CAP samples are reached every second one is dropped and the interval
doubles, so a run of any length keeps its whole history at a coarser step. Counters are
cumulative, so dropping samples loses resolution but never counts.
"""
from simulation.diagnostics import CAUSES, COSTS, GAINS
from simulation.diet import KINDS
from simulation.habitat_report import BANDS, MIN_SECONDS, band, age
from simulation.predation import STRATEGIES
from simulation.report_metrics import TRAITS
from simulation.rest import REASONS

INTERVAL = 30   # Simulated seconds between samples at the start.
CAP = 360       # Three hours before the first thinning.
EVENT_CAP = 400
DIAGNOSTICS = (*CAUSES, *COSTS, *GAINS, 'unpaid_cost', 'offspring_transfer', 'reserve_at_death',
               'strike_hits', 'strikes_on_sleepers', 'diagnostic_births', 'diagnostic_deaths')


def measure(w, survey):
    """Everything worth keeping about this moment, as plain values."""
    h = w.history
    pop = w.organisms
    n = len(pop)
    s = dict(tick=h.tick, t=h.tick/h.hz, alive=n, births=h.births, deaths=h.deaths,
             life_ticks=h.life_ticks, matings=w.mating.births, food=len(w.food))
    present = dict.fromkeys(KINDS, 0)
    for item in w.food:
        present[item.kind] += 1
    for kind in KINDS:
        s['food_'+kind] = present[kind]
        s['eaten_'+kind] = h.eaten[kind]
    total = survey.diag.total
    for key in DIAGNOSTICS:
        s[key] = total.get(key, 0)
    species = sum(g['depth'] >= survey.required for g in survey.groups.values())
    s.update(species=species, candidates=len(survey.groups)-species,
             species_extinct=survey.extinctions, mixed_births=survey.cross)
    records = w.lineage.records
    generations = [records[o.uid].generation for o in pop]
    s['generation_mean'] = sum(generations)/n if n else None
    s['generation_max'] = max(generations, default=None)
    s['sleeping'] = sum(o.sleeping for o in pop)
    s['traits'] = traits = {}
    if n:
        for name, (active, value) in TRAITS.items():
            if active(w):
                values = [float(value(w, o)) for o in pop]
                mean = sum(values)/n
                traits[name] = [round(mean, 4), round((sum((v-mean)**2 for v in values)/n)**.5, 4)]
    web = w.web
    if web:
        hunters = [web.records[o.uid] for o in pop]
        diets = [0]*len(STRATEGIES)
        for hunter in hunters:
            diets[hunter.strategy()] += 1
        s.update(strikes=web.strikes, kills=web.kills, meat_meals=web.meals,
                 own_energy=web.own_energy, scavenged_energy=web.other_energy,
                 carcasses=len(web.remains), carcass_energy=sum(c.energy for c in web.remains),
                 diets=diets, completed=[list(pair) for pair in web.completed],
                 has_attacked=sum(r.strikes > 0 for r in hunters),
                 has_scavenged=sum(r.carrion > 0 for r in hunters),
                 has_hunted=sum(r.hunted > 0 for r in hunters))
    if w.terrain:
        wet = 0
        time_wet, swim, uptake = [0]*3, [0]*3, [0]*3
        for o in pop:
            wet += bool(w.terrain.in_water(o.x, o.y))
            life = records[o.uid]
            watched = age(w, life)
            if watched >= MIN_SECONDS*h.hz:
                time_wet[BANDS.index(band(life.wet/watched))] += 1
            if w.mobility:
                swim[BANDS.index(band(o.swim))] += 1
            if w.respiration:
                uptake[BANDS.index(band(o.aquatic))] += 1
        s.update(wet_now=wet, time_wet=time_wet, habitat=dict(survey.habitat.counts))
        if w.mobility:
            s['swim_bands'] = swim
        if w.respiration:
            s['uptake_bands'] = uptake
    if w.rest:
        s['sleep_ends'] = dict(zip(REASONS, w.rest.reasons))
    return s


class Timeline:
    def __init__(self, state=None):
        state = state or {}
        self.interval = state.get('interval', INTERVAL)
        self.samples = list(state.get('samples', ()))
        self.species = [tuple(e) for e in state.get('species', ())]  # (seconds, group, kind)
        self.dropped_species = state.get('dropped_species', 0)
        self.restarts = list(state.get('restarts', ()))  # Ticks where species tracking restarted.

    def snapshot(self):
        return dict(interval=self.interval, samples=self.samples, species=self.species,
                    dropped_species=self.dropped_species, restarts=self.restarts)

    def tick(self, w, survey):
        if not self.samples:
            self.add(w, survey)
            return
        last = self.samples[-1]
        # Extinction gets its own sample, whenever it happens.
        if (w.history.tick-last['tick'] >= self.interval*w.history.hz
                or (not w.organisms and last['alive'])):
            self.add(w, survey)

    def add(self, w, survey):
        self.samples.append(measure(w, survey))
        if len(self.samples) > CAP:
            self.samples = self.samples[:-1:2] + self.samples[-1:]
            self.interval *= 2

    def species_event(self, seconds, group, kind):
        self.species.append((seconds, group, kind))
        if len(self.species) > EVENT_CAP:
            del self.species[0]
            self.dropped_species += 1
