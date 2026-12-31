"""Audit A2: paired-clone sensory competition. Read-only; overrides live in this process only.

Run with the project environment from the repository root:
    .venv\\Scripts\\python.exe audit_scripts\\compete.py            full matrix, 240 s per run
    .venv\\Scripts\\python.exe audit_scripts\\compete.py --check    short integrity checks
Raw per-run results go to the system temp folder; the summary is printed.
"""
import copy
import json
import os
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from common import ROOT, create_world, saves
import numpy as np
import configuration
from simulation import checkpoint
import simulation.world as world_module

SEEDS = (1, 2, 3, 4, 5)
# 'fresh-lean' is supplementary: fresh genomes, but food cut to the evolved save's scarcity, because a
# fresh world starts above its food cap and is not limited by regeneration within 240 s.
WORLDS = ('fresh', 'fresh-lean', '17-54-19')
LEAN_FOOD = 40
FACTORS = ('night', 'smell', 'null')   # group B has: gene 100% / smell on / nothing different
PHASES = ('day', 'night')
OUTPUT = Path(tempfile.gettempdir()) / 'compete_results.json'

# Energy / oxygen left in a creature that would have died. Only large enough to
# survive one tick of body upkeep inside FoodWeb.resolve.
ENERGY_FLOOR, OXYGEN_FLOOR = .05, .01

METRICS = ('meals', 'meals_per_awake_min', 'meals_per_min', 'gross_nominal', 'gross_absorbed',
           'net_budget', 'net_absorbed', 'movement', 'expenditure', 'sense_upkeep', 'awake_pct',
           'energy_deficit', 'oxygen_deficit', 'energy_zero_s', 'oxygen_zero_s', 'at_cap_pct',
           'end_energy')


class Recorder:
    """Stands in for Survey: collects nothing on disk, never touches reports/."""

    class Diag:
        def __init__(self):
            self.total, self.phase, self.air_and_energy = Counter(), 'day', set()
            self.hook = None

        def begin(self, world):
            self.air_and_energy.clear()

        def memory_probe(self, differences):
            pass

        def costs(self, *args):
            self.hook(*args)

    def __init__(self):
        self.diag = self.Diag()

    def tick(self, world):
        pass


def base_world(name, seed):
    if name.startswith('fresh'):
        cfg = configuration.load()
        cfg['world']['random_seed'] = seed          # terrain keeps its own seed
        world = create_world(cfg)
        if name == 'fresh-lean':
            del world.food[LEAN_FOOD:]
        return world
    path = next(p for p in saves() if name in p)
    world = checkpoint.load(Path(path), create_world)[0]
    world.rng = np.random.default_rng([seed, 9001])
    world.supply.rng = np.random.default_rng([seed, 9002])
    world.web.rng = np.random.default_rng([seed, 9003])
    return world


def make_pairs(w, factor, seed, swap):
    """Replace the population by N cloned pairs. Returns group (0=A, 1=B) and pair ids."""
    rng = np.random.default_rng([seed, 9100])
    source = list(w.organisms)
    n = len(source) // 2
    chosen = rng.choice(len(source), n, replace=False)
    positions = [(source[i].x, source[i].y) for i in rng.permutation(len(source))[:2 * n]]
    memory = dict(zip(w.memory.ids, w.memory.data.copy())) if w.memory else {}
    hunters = w.web.records
    clones, group, pair, traces = [], [], [], []
    for k, index in enumerate(chosen):
        original = source[index]
        order = (0, 1) if rng.random() < .5 else (1, 0)     # list order is random within a pair
        for g in order:
            o = copy.copy(original)
            o.brain = copy.deepcopy(original.brain)
            o.x, o.y = positions[2 * k + (g ^ swap)]        # swap run exchanges the two starts
            if factor == 'night':
                o.night_trait = float(g)
            elif factor == 'smell' and g == 0:
                o.smell_trait = 0.
            w.lineage.add(o, bool(w.mobility))
            record = w.lineage.records[o.uid]
            record.thermal, record.aquatic = o.thermal, o.aquatic
            hunters[o.uid] = copy.copy(hunters[original.uid])
            traces.append(memory.get(original.uid))
            clones.append(o)
            group.append(g)
            pair.append(k)
    for o in source:
        hunters.pop(o.uid, None)
        w.lineage.living.pop(o.uid, None)
    w.organisms = clones
    if w.memory:
        w.memory.ids = [o.uid for o in clones]
        w.memory.data = np.array(traces)
    w.recognition.seen = {}
    w._physiology = w._brain_cache = None
    check_pairs(w, factor, np.array(group))
    return np.array(group), np.array(pair)


def check_pairs(w, factor, group):
    """Clones must match in everything except position, ID and the tested trait."""
    skip = {'x', 'y', 'uid', 'brain', {'night': 'night_trait', 'smell': 'smell_trait'}.get(factor)}
    for i in range(0, len(w.organisms), 2):
        a, b = sorted((i, i + 1), key=lambda k: group[k])
        first, second = w.organisms[a], w.organisms[b]
        for name in first.__slots__:
            assert name in skip or getattr(first, name) == getattr(second, name), name
        for name in ('hidden', 'output', 'feedback', 'state'):
            assert np.array_equal(getattr(first.brain, name), getattr(second.brain, name)), name
        assert w.web.records[first.uid] == w.web.records[second.uid]
        if w.memory:
            assert np.array_equal(w.memory.data[a], w.memory.data[b])


def run(job):
    world_name, seed, phase, factor, swap, seconds = job
    w = base_world(world_name, seed)
    group, pair = make_pairs(w, factor, seed, swap)
    pop = list(w.organisms)
    n = len(pop)
    hz, dt = w.ticks_per_second, 1. / w.ticks_per_second

    # Clamp the light. Seasons and temperature keep running, identically for both groups.
    sun, update = w.daylight, w.daylight.update
    night = phase == 'night'

    def clamped(tick):
        update(tick)
        sun.light, sun.visibility = (0., sun.floor) if night else (1., 1.)
    sun.update = clamped
    clamped(w.history.tick)

    # No births, and no mate seeking (it would otherwise steer every well-fed adult).
    w.mating.pairs = lambda world: []
    w.mating.instinct_pct = 0.
    w.mating.scent_rate = 0.

    acc = {k: np.zeros(n) for k in ('movement', 'expenditure', 'sense_upkeep', 'gross_absorbed',
                                    'energy_deficit', 'oxygen_deficit', 'energy_zero_s',
                                    'oxygen_zero_s', 'awake_ticks', 'cap_ticks')}
    energy_now = lambda: np.fromiter((o.energy for o in pop), float, n)
    capacity = np.array([o.body.capacity for o in pop])
    meals0 = np.array([w.lineage.records[o.uid].meals for o in pop])
    meat0 = np.array([w.web.records[o.uid].gained for o in pop])
    start_energy = energy_now()

    recorder = w.survey = Recorder()

    def costs(world, traits, thermal, maintenance, basal, motion, step):
        spend = (traits.digestion + basal) * step + motion * step
        acc['energy_deficit'] += np.maximum(spend - energy_now(), 0.)
        acc['expenditure'] += spend
        acc['movement'] += motion * step
        acc['sense_upkeep'] += step * (world.perception.smell_cost * traits.smell ** 2
                                       + world.perception.cost * traits.night ** 2)
    recorder.diag.hook = costs

    delta = [None]
    original_delta = world_module.oxygen_delta

    def oxygen_delta(*args):
        delta[0] = original_delta(*args)
        return delta[0]
    world_module.oxygen_delta = oxygen_delta

    resolve = w.web.resolve

    def no_death(world, frame, urge, energy, oxygen, step):
        unclamped = np.array([o.oxygen for o in pop]) + delta[0]
        acc['oxygen_deficit'] += np.maximum(-unclamped, 0.)
        starved, choked = energy <= 0, np.asarray(oxygen) <= 0
        acc['energy_zero_s'] += starved * step
        acc['oxygen_zero_s'] += choked * step
        upkeep = np.asarray(world._physiology.upkeep_rate)
        acc['energy_deficit'] += starved * upkeep * step
        np.maximum(energy, ENERGY_FLOOR, out=energy)
        oxygen[:] = [max(v, OXYGEN_FLOOR) for v in oxygen]
        before = energy.copy()
        gained = np.array([world.web.records[o.uid].gained for o in pop])
        resolve(world, frame, np.zeros_like(urge), energy, oxygen, step)     # no strikes
        eaten = np.array([world.web.records[o.uid].gained for o in pop]) - gained
        acc['expenditure'] += before + eaten - energy
        acc['gross_absorbed'] += eaten
        np.maximum(energy, ENERGY_FLOOR, out=energy)
    w.web.resolve = no_death

    feed = w._feed

    def feeding(positions=None):
        before = energy_now()
        feed(positions)
        acc['gross_absorbed'] += energy_now() - before
    w._feed = feeding

    eaten0, stock0, standing = sum(w.history.eaten.values()), len(w.food), 0
    for _ in range(int(seconds * hz)):
        w.step()
        standing += len(w.food)
        acc['awake_ticks'] += np.fromiter((not o.sleeping for o in pop), float, n)
        acc['cap_ticks'] += energy_now() >= .98 * capacity
    world_module.oxygen_delta = original_delta
    assert len(w.organisms) == n and all(a is b for a, b in zip(w.organisms, pop)), 'population changed'

    ticks = int(seconds * hz)
    plant = np.array([w.lineage.records[o.uid].meals for o in pop]) - meals0
    value = np.array([[w.supply.energy[k] for k in ('algae', 'fruit', 'fungi')]])
    nominal = (plant * value * np.array([o.digestion for o in pop])).sum(axis=1)
    meat = np.array([w.web.records[o.uid].gained for o in pop]) - meat0
    acc['meals'] = plant.sum(axis=1).astype(float)
    minutes_awake = acc['awake_ticks'] / (60 * hz)
    acc['meals_per_awake_min'] = np.divide(acc['meals'], minutes_awake,
                                           out=np.zeros(n), where=minutes_awake > 0)
    acc['meals_per_min'] = acc['meals'] / (seconds / 60)
    acc['gross_nominal'] = nominal + meat
    acc['net_budget'] = acc['gross_nominal'] - acc['expenditure']
    acc['net_absorbed'] = acc['gross_absorbed'] - acc['expenditure']
    acc['awake_pct'] = 100 * acc['awake_ticks'] / ticks
    acc['at_cap_pct'] = 100 * acc['cap_ticks'] / ticks
    acc['end_energy'] = energy_now()

    spawned = sum(w.history.eaten.values()) - eaten0 + len(w.food) - stock0
    groups = {}
    for g in (0, 1):
        m = group == g
        groups['AB'[g]] = {k: float(acc[k][m].mean()) for k in METRICS}
        groups['AB'[g]]['meals_per_awake_min'] = float(acc['meals'][m].sum() / minutes_awake[m].sum())
        groups['AB'[g]]['depleted_pct'] = float(100 * np.mean((acc['energy_zero_s'] + acc['oxygen_zero_s'])[m] > 0))
    order = np.lexsort((group, pair))
    diff = {k: acc[k][order][1::2] - acc[k][order][::2] for k in METRICS}    # B - A per pair
    paired = {k: dict(mean=float(v.mean()), sd=float(v.std(ddof=1)),
                      b_wins=float(np.mean(v > 0)), a_wins=float(np.mean(v < 0)))
              for k, v in diff.items()}
    return dict(world=world_name, seed=seed, phase=phase, factor=factor, swap=swap, pairs=n // 2,
                groups=groups, paired=paired,
                reserve_change=float((acc['end_energy'] - start_energy).mean()),
                food=dict(eaten=int(sum(w.history.eaten.values()) - eaten0), spawned=int(spawned),
                          standing=standing / ticks, cap=w.max_food, final=len(w.food)),
                smell_base=float(np.mean([o.smell_trait for o, g in zip(pop, group) if g])),
                night_base=float(np.mean([o.night_trait for o, g in zip(pop, group) if g])))


def summarise(results):
    """Average the two position swaps per seed, then describe variation across the five seeds."""
    show = ('meals_per_awake_min', 'meals_per_min', 'gross_nominal', 'gross_absorbed', 'net_budget',
            'net_absorbed', 'movement', 'expenditure', 'sense_upkeep', 'awake_pct', 'energy_deficit',
            'oxygen_deficit', 'energy_zero_s', 'oxygen_zero_s', 'at_cap_pct')
    for world in WORLDS:
        for factor in FACTORS:
            for phase in PHASES:
                runs = [r for r in results if (r['world'], r['factor'], r['phase']) == (world, factor, phase)]
                if not runs:
                    continue
                seeds = sorted({r['seed'] for r in runs})
                per_seed = lambda f: np.array([np.mean([f(r) for r in runs if r['seed'] == s]) for s in seeds])
                food = lambda k: per_seed(lambda r: r['food'][k]).mean()
                print(f"\n== {world} | {factor} | {phase} | pairs {runs[0]['pairs']} | "
                      f"eaten/spawned {food('eaten') / max(food('spawned'), 1):.2f} "
                      f"standing {food('standing'):.0f}/{runs[0]['food']['cap']} | "
                      f"B night {runs[0]['night_base']:.2f} smell {runs[0]['smell_base']:.2f}")
                for k in show + ('depleted_pct',):
                    a = per_seed(lambda r: r['groups']['A'][k])
                    b = per_seed(lambda r: r['groups']['B'][k])
                    d = b - a
                    half = 2.776 * d.std(ddof=1) / np.sqrt(len(d)) if len(d) > 1 else float('nan')
                    line = (f"  {k:20} A={a.mean():9.2f} B={b.mean():9.2f} B-A={d.mean():+9.2f} "
                            f"±{half:7.2f} seeds+/-={int((d > 0).sum())}/{int((d < 0).sum())} "
                            f"range[{d.min():+.2f},{d.max():+.2f}]")
                    if k != 'depleted_pct':
                        win = per_seed(lambda r: r['paired'][k]['b_wins']).mean()
                        lose = per_seed(lambda r: r['paired'][k]['a_wins']).mean()
                        sd = per_seed(lambda r: r['paired'][k]['sd']).mean()
                        line += f" | pairs B>A {win:.0%} A>B {lose:.0%} sd {sd:.2f}"
                    print(line)
                share = per_seed(lambda r: r['groups']['B']['meals'] /
                                 max(r['groups']['A']['meals'] + r['groups']['B']['meals'], 1e-9))
                print(f"  B share of plant meals {share.mean():.3f} per seed "
                      + ' '.join(f'{v:.3f}' for v in share))


if __name__ == '__main__':
    started = time.time()
    check = '--check' in sys.argv
    seconds = 10 if check else 240
    jobs = [(world, seed, phase, factor, swap, seconds)
            for world in WORLDS for seed in (SEEDS[:1] if check else SEEDS)
            for phase in PHASES for factor in FACTORS for swap in (0, 1)]
    with ProcessPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
        results = list(pool.map(run, jobs))
    OUTPUT.write_text(json.dumps(results))
    summarise(results)
    print(f'\n{len(jobs)} runs of {seconds} s, wall {time.time() - started:.0f} s, raw: {OUTPUT}')
