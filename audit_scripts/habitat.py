"""Audit A5: respiration, swimming and habitat use on save 17-54-19. Headless and read-only.

    .venv\\Scripts\\python.exe audit_scripts\\habitat.py check        2 runs of 5 s: instrumentation changes nothing
    .venv\\Scripts\\python.exe audit_scripts\\habitat.py behaviour    15 runs: base / oxygen-blind half / terrain-blind half
    .venv\\Scripts\\python.exe audit_scripts\\habitat.py traits       15 runs: cloned triplets, one trait overridden
Arms with the same seed start from the same state. Lighting is clamped to full day.
"""
import copy
import json
import os
import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from common import saves
from simulation import checkpoint
from profile_evolution import create_world
import simulation.world as world_module
import numpy as np

SEEDS = (1, 2, 3, 4, 5)
BEHAVIOUR = ('base', 'oxy_blind', 'terrain_blind')
TRAITS = {'aq_extreme': ('aquatic', (0., .5, 1.)), 'aq_mild': ('aquatic', (.4, .5, .6)),
          'swim': ('swim', (0., .5, 1.))}
OXY_EDGES = (.25, .5, .75)
TERRAIN_INPUTS = (10, 11, 12)          # water depth here, slope ahead, water ahead (diet worlds)
DEBOUNCE_S = 1.
TEMP = Path(tempfile.gettempdir())


def setup(seed):
    path = next(p for p in saves() if '17-54-19' in p)
    w = checkpoint.load(Path(path), create_world)[0]
    w.rng = np.random.default_rng([seed, 9001])
    w.supply.rng = np.random.default_rng([seed, 9002])
    w.web.rng = np.random.default_rng([seed, 9003])
    w.evolution_rng = np.random.default_rng([seed, 9004])
    sun, update = w.daylight, w.daylight.update

    def daylight(tick):
        update(tick)
        sun.light, sun.visibility = 1., 1.
    sun.update = daylight
    daylight(w.history.tick)
    return w


def make_triplets(w, trait, levels, seed):
    """Replace the population by cloned triplets that differ only in `trait`. Returns {uid: group}."""
    rng = np.random.default_rng([seed, 9100])
    source = list(w.organisms)
    n = len(source) // 3
    chosen = rng.choice(len(source), n, replace=False)
    order = rng.permutation(len(source))[:3 * n]
    places = [(source[i].x, source[i].y) for i in order]
    memory = dict(zip(w.memory.ids, w.memory.data.copy()))
    clones, group, rows, k = [], {}, [], 0
    for i in chosen:
        o = source[i]
        for g, level in enumerate(levels):
            c = copy.deepcopy(o)
            life = copy.deepcopy(w.lineage.records[o.uid])
            setattr(c, trait, float(level))
            setattr(life, trait, float(level))
            c.oxygen = 1.
            c.x, c.y = places[k]
            k += 1
            c.uid = len(w.lineage.records)
            w.lineage.records.append(life)
            w.web.records[c.uid] = copy.deepcopy(w.web.records[o.uid])
            clones.append(c)
            group[c.uid] = g
            rows.append(memory[o.uid])
        a, b, d = clones[-3:]
        assert a.energy == b.energy == d.energy and np.array_equal(a.brain.hidden, d.brain.hidden)
        assert {getattr(x, trait) for x in (a, b, d)} == set(levels)
    w.lineage.living = {c.uid: c for c in clones}
    w.web.records = {c.uid: w.web.records[c.uid] for c in clones}
    w.organisms = clones
    w.memory.ids = [c.uid for c in clones]
    w.memory.data = np.array(rows)
    w._brain_cache = None
    w._physiology = None
    w.mating.pairs = lambda world: []
    w.mating.instinct_pct = w.mating.scent_rate = 0.
    return group


def run(job):
    arm, seed, seconds, instrument = job
    w = setup(seed)
    hz, dt = w.ticks_per_second, 1. / w.ticks_per_second
    ticks = int(seconds * hz)
    group = None
    if arm in TRAITS:
        group = make_triplets(w, *TRAITS[arm], seed)
    if not instrument:
        for _ in range(ticks):
            w.step()
        return fingerprint(w)

    split = np.random.default_rng([seed, 9300]).integers(0, 2, 200000)
    group_of = (lambda uid: group[uid]) if group is not None else (lambda uid: int(split[uid]))
    n_groups = 3 if group is not None else 2
    stats = [defaultdict(float) for _ in range(n_groups)]
    state = {}                      # uid -> per-creature trackers
    probe = defaultdict(list)

    inner = w._decisions

    def decisions(signals, *, advance=False):
        if advance and arm == 'base' and w.history.tick % hz == 0:
            awake = ~np.array([o.sleeping for o in w.organisms])
            variants = {}
            for name, column, value in (('oxygen_full', -1, 1.), ('oxygen_low', -1, .15),
                                        ('water_ahead_0', 12, 0.), ('water_ahead_1', 12, .8)):
                s = signals.copy()
                s[:, column] = value
                variants[name] = inner(s, advance=False).copy()
            for label, a, b in (('oxygen 1.0 -> 0.15', 'oxygen_full', 'oxygen_low'),
                                ('water ahead 0 -> 0.8', 'water_ahead_0', 'water_ahead_1')):
                d = variants[b] - variants[a]
                probe[label].append(np.stack((np.abs(d[:, 0]), d[:, 1] / 2, d[:, -1]), 1)[awake])
        if advance and arm in ('oxy_blind', 'terrain_blind'):
            blind = np.array([split[o.uid] == 1 for o in w.organisms])
            signals = signals.copy()        # physiology reads the original array
            if arm == 'oxy_blind':
                signals[blind, -1] = 1.
            else:
                signals[np.ix_(blind, TERRAIN_INPUTS)] = 0.
        actions = inner(signals, advance=advance)
        if advance:
            decisions.actions = actions
        return actions
    w._decisions = decisions

    captured = {}
    original = world_module.oxygen_delta

    def oxygen_delta(e, rate, step):
        captured['rate'] = rate.copy()
        return original(e, rate, step)
    world_module.oxygen_delta = oxygen_delta

    advance = w._advance

    def advancing(step):
        pop = list(w.organisms)
        before = np.array([o.energy for o in pop])
        x = np.array([o.x for o in pop])
        y = np.array([o.y for o in pop])
        wet = w.terrain.sample_elevation(x, y) < 0
        oxygen = np.array([o.oxygen for o in pop])
        result = advance(step)
        rate = captured['rate']
        actions = decisions.actions
        alive = {o.uid for o in w.organisms}
        for i, o in enumerate(pop):
            g = group_of(o.uid)
            s = stats[g]
            t = state.get(o.uid)
            if t is None:
                t = state[o.uid] = dict(medium=bool(wet[i]), run=0, low=None, ticks=0, wet=0, start_wet=bool(wet[i]), g=g)
                s['creatures'] += 1
                s[f'start_{"water" if wet[i] else "land"}'] += 1
            m = 'water' if wet[i] else 'land'
            asleep = o.sleeping
            thrust = 0. if asleep else (actions[i, 1] + 1) / 2
            t['ticks'] += 1
            t['wet'] += wet[i]
            s['ticks'] += 1
            s[m + '_ticks'] += 1
            s[m + '_rate'] += rate[i]
            s[m + '_oxygen'] += oxygen[i]
            s['spent'] += before[i] - o.energy
            s['distance'] += np.hypot(o.vx, o.vy) * step
            band = f'{m}|{int(np.searchsorted(OXY_EDGES, oxygen[i]))}'
            s[band + '|ticks'] += 1
            s[band + '|thrust'] += thrust
            s[band + '|asleep'] += asleep
            s[band + '|turn'] += abs(actions[i, 0]) * (not asleep)
            # debounced habitat transition: the new medium must last DEBOUNCE_S
            if bool(wet[i]) != t['medium']:
                t['run'] += 1
                if t['run'] >= DEBOUNCE_S * hz:
                    s[f'{band}|leave'] += 1
                    s['transitions'] += 1
                    t['medium'], t['run'] = bool(wet[i]), 0
            else:
                t['run'] = 0
            # low-oxygen episodes: begin below 0.3, end on recovery above 0.6 or death
            low = t['low']
            if low is None and o.oxygen < .3 and oxygen[i] >= .3:
                low = t['low'] = dict(medium=bool(wet[i]), tick=t['ticks'], switched=False)
                s['low_' + m] += 1
            if low is not None:
                low['switched'] |= bool(wet[i]) != low['medium']
                if o.oxygen > .6:
                    s['low_recovered'] += 1
                    s['low_recovered_after_switch'] += low['switched']
                    s['low_recovery_s'] += (t['ticks'] - low['tick']) * step
                    t['low'] = None
            if o.uid not in alive:
                cause = 'hypoxia' if o.oxygen <= 0 else 'starved' if o.energy <= 0 else 'other'
                s[f'death_{cause}_{m}'] += 1
                s['deaths'] += 1
                s[f'died_start_{"water" if t["start_wet"] else "land"}'] += 1
                if t['low'] is not None:
                    s['low_died'] += 1
                    t['low'] = None
        return result
    w._advance = advancing

    feed = w._feed

    def feeding(positions=None):
        pop = list(w.organisms)
        meals = [sum(w.lineage.records[o.uid].meals) for o in pop]
        energy = [o.energy for o in pop]
        feed(positions)
        for o, m, e in zip(pop, meals, energy):
            gained = sum(w.lineage.records[o.uid].meals) - m
            if gained:
                s = stats[group_of(o.uid)]
                s['meals'] += gained
                s['absorbed'] += o.energy - e
                s['meals_water' if w.terrain.in_water(o.x, o.y) else 'meals_land'] += gained
    w._feed = feeding

    births0 = w.history.births
    for _ in range(ticks):
        w.step()
    world_module.oxygen_delta = original

    creatures = [(t['g'], w.lineage.records[uid].aquatic, w.lineage.records[uid].swim, t['wet'] / t['ticks'], t['ticks'] * dt)
                 for uid, t in state.items() if hasattr(w.lineage.records[uid], 'aquatic')]
    return dict(arm=arm, seed=seed, stats=[dict(s) for s in stats], births=w.history.births - births0,
                final_n=len(w.organisms), fingerprint=fingerprint(w), creatures=creatures,
                probe={k: np.concatenate(v).tolist() if False else summarise(np.concatenate(v)) for k, v in probe.items()})


def summarise(d):
    return dict(turn_abs=float(d[:, 0].mean()), turn_over_01=float(np.mean(d[:, 0] > .1)),
                thrust=float(d[:, 1].mean()), thrust_down_01=float(np.mean(d[:, 1] < -.1)),
                thrust_up_01=float(np.mean(d[:, 1] > .1)), sleep_out=float(d[:, 2].mean()), samples=len(d))


def fingerprint(w):
    return [len(w.organisms), float(sum(o.x + o.y for o in w.organisms)),
            float(sum(o.energy for o in w.organisms)), float(sum(o.oxygen for o in w.organisms)), len(w.food)]


def interval(values):
    v = np.asarray(values, float)
    return f'{v.mean():8.3f} ±{2.776 * v.std(ddof=1) / np.sqrt(len(v)):.3f}'


def measures(s, seconds_per_tick):
    g = lambda k: s.get(k, 0.)
    mins = g('ticks') * seconds_per_tick / 60
    per = lambda k: g(k) / max(mins, 1e-9)
    out = {'creatures': g('creatures'), 'creature-minutes': mins,
           'alive min per creature': mins / max(g('creatures'), 1),
           'time in water': g('water_ticks') / max(g('ticks'), 1),
           'transitions /min': per('transitions'), 'meals /min': per('meals'),
           'meals per creature': g('meals') / max(g('creatures'), 1),
           'share of meals in water': g('meals_water') / max(g('meals'), 1),
           'absorbed energy /min': per('absorbed'), 'spent energy /min': per('spent'),
           'net energy /min': per('absorbed') - per('spent'),
           'distance /s': g('distance') / max(g('ticks') * seconds_per_tick, 1e-9),
           'deaths /min': per('deaths'),
           'hypoxia deaths land /land-min': g('death_hypoxia_land') / max(g('land_ticks') * seconds_per_tick / 60, 1e-9),
           'hypoxia deaths water /water-min': g('death_hypoxia_water') / max(g('water_ticks') * seconds_per_tick / 60, 1e-9),
           'starvation deaths /min': per('death_starved_land') + per('death_starved_water'),
           'mean O2 rate land': g('land_rate') / max(g('land_ticks'), 1),
           'mean O2 rate water': g('water_rate') / max(g('water_ticks'), 1),
           'low-O2 episodes /min': per('low_land') + per('low_water'),
           'share of low episodes on land': g('low_land') / max(g('low_land') + g('low_water'), 1),
           'low episodes: died': g('low_died') / max(g('low_land') + g('low_water'), 1),
           'low episodes: recovered': g('low_recovered') / max(g('low_land') + g('low_water'), 1),
           'recovered after medium switch': g('low_recovered_after_switch') / max(g('low_recovered'), 1),
           'seconds to recover': g('low_recovery_s') / max(g('low_recovered'), 1),
           'died, started on land': g('died_start_land') / max(g('start_land'), 1),
           'died, started in water': g('died_start_water') / max(g('start_water'), 1)}
    return out


def report(results, arms):
    dt = 1. / 30
    for arm in arms:
        runs = sorted((r for r in results if r['arm'] == arm), key=lambda r: r['seed'])
        n_groups = len(runs[0]['stats'])
        labels = ([f'{TRAITS[arm][0]}={v}' for v in TRAITS[arm][1]] if arm in TRAITS
                  else ['half A (sighted)', 'half B (blinded)' if arm != 'base' else 'half B (not blinded)'])
        print(f'\n######## {arm}: mean ±95% over seeds; final n {[r["final_n"] for r in runs]}, births {[r["births"] for r in runs]}')
        table = [[measures(r['stats'][g], dt) for r in runs] for g in range(n_groups)]
        print(f'{"measure":34}' + ''.join(f'{x:>20}' for x in labels) + '   differences from middle/first group')
        ref = 1 if arm in TRAITS else 0
        for key in table[0][0]:
            row = f'{key:34}' + ''.join(f'{interval([t[key] for t in table[g]]):>20}' for g in range(n_groups))
            for g in range(n_groups):
                if g != ref:
                    row += f' | {interval([a[key] - b[key] for a, b in zip(table[g], table[ref])])}'
            print(row)
        if arm not in TRAITS:
            print('  behaviour by medium and oxygen band (pooled seeds): thrust, asleep%, |turn|, leaves medium /min')
            for g in range(n_groups):
                for m in ('land', 'water'):
                    cells = []
                    for b in range(4):
                        key = f'{m}|{b}'
                        total = lambda k: sum(r['stats'][g].get(f'{key}|{k}', 0.) for r in runs)
                        t = max(total('ticks'), 1)
                        cells.append(f'{["<.25", ".25-.5", ".5-.75", ">.75"][b]}: {total("thrust")/t:.2f} {total("asleep")/t:4.0%} '
                                     f'{total("turn")/t:.2f} {total("leave")/(t*dt/60):4.1f} (s={t*dt:.0f})')
                    print(f'    {labels[g]:22} {m:5} ' + ' | '.join(cells))
        if arm == 'base':
            for name in runs[0]['probe']:
                print(f'  fixed-state probe, {name}: ' + ', '.join(
                    f'{k} {np.mean([r["probe"][name][k] for r in runs]):+.3f}' for k in runs[0]['probe'][name] if k != 'samples'))
            rows = [c for r in runs for c in r['creatures'] if c[4] >= 60]
            _, aq, sw, wet, _ = map(np.array, zip(*rows))
            print(f'  creatures observed >=60 s (n={len(rows)}): corr(aquatic, time wet) {np.corrcoef(aq, wet)[0,1]:+.3f}, '
                  f'corr(swim, time wet) {np.corrcoef(sw, wet)[0,1]:+.3f}, share >90% in one medium {np.mean((wet > .9) | (wet < .1)):.1%}')


def main():
    mode = sys.argv[1]
    if mode == 'check':
        a = run(('base', 1, 5, False))
        b = run(('base', 1, 5, True))
        assert a == b['fingerprint'], (a, b['fingerprint'])
        print('instrumented and plain runs end identically', a)
        return
    arms = BEHAVIOUR if mode == 'behaviour' else tuple(TRAITS)
    jobs = [(a, s, 240, True) for a in arms for s in SEEDS]
    with ProcessPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
        results = list(pool.map(run, jobs))
    (TEMP / f'audit_a5_{mode}.json').write_text(json.dumps(results))
    report(results, arms)


if __name__ == '__main__':
    main()
