"""Audit A3: evolved steering and sensory memory on save 17-54-19. Headless and read-only.

Run from the repository root with the project environment:
    .venv\\Scripts\\python.exe audit_scripts\\steering.py --check     integrity checks
    .venv\\Scripts\\python.exe audit_scripts\\steering.py steering    45 runs: 3 arms x 3 stocks x 5 seeds
    .venv\\Scripts\\python.exe audit_scripts\\steering.py memory      10 runs: memory off / corrected (stock 150);
                                                                  the existing-memory arm reuses 'steering'
Raw per-run results go to the system temp folder; summaries are printed.
"""
import json
import math
import os
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from common import saves
from compete import Recorder
from simulation import checkpoint
from profile_evolution import create_world
import simulation.world as world_module
import numpy as np

SEEDS = (1, 2, 3, 4, 5)
STOCKS = (50, 150, 450)
STEERING_ARMS = ('neural', 'straight', 'random')
MEMORY_ARMS = ('mem_off', 'mem_fixed')
RANDOM_TURN, RANDOM_HOLD_S = .8, 1.      # mean |turn| 0.4, as the saved population's snapshot
FLOOR = .05                              # lent for the duration of resolve(), then taken back
TINY = 1e-300                            # "alive" without adding usable energy
SLOTS = (0, 3, 6, 9, 12)                 # (strength, forward, left): algae, fruit, fungi, carrion, neighbour
TEMP = Path(tempfile.gettempdir())


def recompute_trace(forward, left, anchor, x, y, heading, reach, width, height):
    """Express a remembered point, seen from pose `anchor`, in the current observer frame."""
    ax, ay, ah = anchor
    dx, dy = ax - x, ay - y
    dx -= width * np.rint(dx / width)
    dy -= height * np.rint(dy / height)
    px = dx + reach * (forward * np.cos(ah) - left * np.sin(ah))
    py = dy + reach * (forward * np.sin(ah) + left * np.cos(ah))
    c, s = np.cos(heading), np.sin(heading)
    return (px * c + py * s) / reach, (py * c - px * s) / reach


def setup(seed, stock):
    path = next(p for p in saves() if '17-54-19' in p)
    w = checkpoint.load(Path(path), create_world)[0]
    w.rng = np.random.default_rng([seed, 9001])
    w.supply.rng = np.random.default_rng([seed, 9002])
    w.web.rng = np.random.default_rng([seed, 9003])

    sun, update = w.daylight, w.daylight.update

    def daylight(tick):
        update(tick)
        sun.light, sun.visibility = 1., 1.
    sun.update = daylight
    daylight(w.history.tick)

    w.mating.pairs = lambda world: []
    w.mating.instinct_pct = w.mating.scent_rate = 0.

    del w.food[stock:]
    w.max_food, w.food_rate = stock, 1e7          # refilled to `stock` at the end of every tick
    w._spawn_food(stock - len(w.food))
    return w


def run(job):
    arm, stock, seed, seconds = job
    w = setup(seed, stock)
    pop = list(w.organisms)
    n, hz = len(pop), w.ticks_per_second
    dt, ticks = 1. / hz, int(seconds * hz)
    w.survey = Recorder()
    column = lambda name: np.fromiter((getattr(o, name) for o in pop), float, n)

    acc = {k: np.zeros(n) for k in ('movement', 'expenditure', 'absorbed', 'unpaid', 'zero_s',
                                    'oxygen_zero_s', 'events', 'awake_ticks', 'cap_ticks',
                                    'distance', 'turn_abs', 'turn_cost')}
    reach = np.array([o.body.range for o in pop])     # full daylight: reach is constant
    capacity = np.array([o.body.capacity for o in pop])
    meals0 = np.array([w.lineage.records[o.uid].meals for o in pop])
    meat0 = np.array([w.web.records[o.uid].gained for o in pop])

    # ---- decisions: steering arms, and fixed-state ablations in the neural arm ----
    inner, last_turn = w._decisions, np.zeros(n)
    table = np.random.default_rng([seed, 9200]).uniform(
        -RANDOM_TURN, RANDOM_TURN, (int(seconds / RANDOM_HOLD_S) + 2, n))
    phase = np.random.default_rng([seed, 9201]).integers(0, int(RANDOM_HOLD_S * hz), n)
    start_tick = w.history.tick
    v, k, m = w.vision_start, w.sense_start, w.memory_input
    food_vision = [v + 7 * i + j for i in range(7) for j in range(4)]
    direct = [0, 1, 2, 4, 5, 6, 7, 8, 9, w.light_input - 3, w.light_input - 2, w.light_input - 1]
    smell = list(range(k + 5, k + 11))
    blocks = {'memory (all 18)': list(range(m, m + 18)), 'memory traces (15)': list(range(m, m + 15)),
              'food sight': food_vision + direct, 'smell': smell,
              'all live food senses': food_vision + direct + smell}
    probe = {name: [] for name in blocks}
    base_turn = []

    def decisions(signals, *, advance=False):
        if advance and arm == 'neural' and w.history.tick % hz == 0:
            awake = np.array([not o.sleeping for o in pop])
            base = inner(signals, advance=False)[awake, :2]
            base_turn.append(np.abs(base[:, 0]))
            for name, indices in blocks.items():
                masked = signals.copy()
                masked[:, indices] = 0.
                probe[name].append(np.abs(inner(masked, advance=False)[awake, :2] - base))
        actions = inner(signals, advance=advance)
        if advance:
            if arm == 'straight':
                actions[:, 0] = 0.
            elif arm == 'random':
                slot = (w.history.tick - start_tick + phase) // int(RANDOM_HOLD_S * hz)
                actions[:, 0] = table[slot, np.arange(n)]
            last_turn[:] = actions[:, 0]
        return actions
    w._decisions = decisions

    # ---- sensory memory: record where each trace was made; optionally correct or remove ----
    anchor = np.zeros((n, len(SLOTS), 3))
    anchor[:] = np.stack((column('x'), column('y'), column('heading')), 1)[:, None, :]
    write, remember = w.memory.write_inputs, w.memory.remember

    def current(data, j, rows):
        base = SLOTS[j]
        strength = data[rows, base]
        forward, left = data[rows, base + 1] / strength, data[rows, base + 2] / strength
        f, l = recompute_trace(forward, left, anchor[rows, j].T, column('x')[rows], column('y')[rows],
                               column('heading')[rows], reach[rows], w.width, w.height)
        return strength, forward, left, f, l

    def write_inputs(world, signals, selected):
        write(world, signals, selected)
        first = world.memory_input
        if arm == 'mem_off':
            signals[:, first:first + 18] = 0.
        elif arm == 'mem_fixed':
            for j, base in enumerate(SLOTS):
                rows = np.flatnonzero(world.memory.data[:, base] > 0)
                strength, _, _, f, l = current(world.memory.data, j, rows)
                signals[rows, first + base + 1] = f * strength
                signals[rows, first + base + 2] = l * strength

    def remembering(world, signals, awake=None):
        remember(world, signals, awake)        # runs before movement, so poses are those of the sighting
        pose = np.stack((column('x'), column('y'), column('heading')), 1)
        for j, base in enumerate(SLOTS):
            fresh = world.memory.data[:, base] == 1.
            anchor[fresh, j] = pose[fresh]
    w.memory.write_inputs, w.memory.remember = write_inputs, remembering

    stale = {'bearing_error_deg': [], 'heading_change_deg': [], 'age_s': [], 'strength': []}

    def sample_staleness():
        for j, base in enumerate(SLOTS):
            data = w.memory.data
            rows = np.flatnonzero((data[:, base] > .05) & (data[:, base] < 1.))
            if not rows.size:
                continue
            strength, f0, l0, f, l = current(data, j, rows)
            wrap = lambda a: np.abs((a + math.pi) % math.tau - math.pi)
            stale['bearing_error_deg'].extend(np.degrees(wrap(np.arctan2(l0, f0) - np.arctan2(l, f))))
            stale['heading_change_deg'].extend(np.degrees(wrap(column('heading')[rows] - anchor[rows, j, 2])))
            stale['age_s'].extend(-w.memory.HALF_LIFE * np.log2(strength))
            stale['strength'].extend(strength)

    # ---- accounting and no-death handling ----
    def costs(world, traits, thermal, maintenance, basal, motion, step):
        spend = (traits.digestion + basal + motion) * step
        acc['unpaid'] += np.maximum(spend - column('energy'), 0.)
        acc['expenditure'] += spend
        acc['movement'] += motion * step
        acc['turn_cost'] += np.abs(last_turn) * traits.turning * step
    w.survey.diag.hook = costs

    delta = [None]
    original_delta = world_module.oxygen_delta

    def oxygen_delta(*args):
        delta[0] = original_delta(*args)
        return delta[0]
    world_module.oxygen_delta = oxygen_delta

    resolve = w.web.resolve

    def no_death(world, frame, urge, energy, oxygen, step):
        acc['oxygen_zero_s'] += (np.asarray(oxygen) <= 0) * step
        oxygen[:] = [max(value, 1e-9) for value in oxygen]
        low = energy < FLOOR
        lent = np.where(low, FLOOR, 0.)
        upkeep = np.asarray(world._physiology.upkeep_rate) * step
        acc['unpaid'] += np.where(low, np.maximum(upkeep - energy, 0.), 0.)
        energy += lent
        before, original = energy.copy(), energy - lent
        gained = np.array([world.web.records[o.uid].gained for o in pop])
        resolve(world, frame, np.zeros_like(urge), energy, oxygen, step)     # no strikes
        eaten = np.array([world.web.records[o.uid].gained for o in pop]) - gained
        acc['expenditure'] += before + eaten - energy
        acc['absorbed'] += eaten
        energy -= lent
        assert np.all(energy[low] <= original[low] + eaten[low] + 1e-9), 'energy was created'
        np.maximum(energy, TINY, out=energy)
    w.web.resolve = no_death

    feed = w._feed

    def feeding(positions=None):
        before = column('energy')
        feed(positions)
        acc['absorbed'] += column('energy') - before
    w._feed = feeding

    empty = column('energy') <= 1e-10
    for tick in range(ticks):
        w.step()
        now_empty = column('energy') <= 1e-10
        acc['events'] += now_empty & ~empty
        empty = now_empty
        acc['zero_s'] += empty * dt
        awake = ~np.fromiter((o.sleeping for o in pop), bool, n)
        acc['awake_ticks'] += awake
        acc['cap_ticks'] += column('energy') >= .98 * capacity
        acc['distance'] += np.hypot(column('vx'), column('vy')) * dt
        acc['turn_abs'] += np.abs(last_turn) * awake
        if arm == 'neural' and tick % hz == hz - 1:
            sample_staleness()
        assert len(w.food) == stock, 'food stock drifted'
    world_module.oxygen_delta = original_delta
    assert len(w.organisms) == n and all(a is b for a, b in zip(w.organisms, pop)), 'population changed'

    plant = np.array([w.lineage.records[o.uid].meals for o in pop]) - meals0
    value = np.array([w.supply.energy[key] for key in ('algae', 'fruit', 'fungi')])
    nominal = (plant * value * np.array([o.digestion for o in pop])).sum(1)
    nominal += np.array([w.web.records[o.uid].gained for o in pop]) - meat0
    meals = plant.sum(1)
    awake_min = acc['awake_ticks'].sum() / (60 * hz)
    result = dict(arm=arm, stock=stock, seed=seed, n=n,
                  meals_per_awake_min=float(meals.sum() / awake_min),
                  gross=float(nominal.mean()), gross_absorbed=float(acc['absorbed'].mean()),
                  net=float((nominal - acc['expenditure']).mean()),
                  net_absorbed=float((acc['absorbed'] - acc['expenditure']).mean()),
                  distance=float(acc['distance'].mean()),
                  meals_per_1000_distance=float(1000 * meals.sum() / acc['distance'].sum()),
                  movement=float(acc['movement'].mean()), turn_cost=float(acc['turn_cost'].mean()),
                  expenditure=float(acc['expenditure'].mean()),
                  mean_abs_turn=float(acc['turn_abs'].sum() / acc['awake_ticks'].sum()),
                  speed=float(acc['distance'].sum() / (acc['awake_ticks'].sum() * dt)),
                  awake_pct=float(100 * acc['awake_ticks'].mean() / ticks),
                  depletion_events=float(acc['events'].mean()),
                  ever_depleted_pct=float(100 * np.mean(acc['zero_s'] > 0)),
                  zero_s=float(acc['zero_s'].mean()), unpaid=float(acc['unpaid'].mean()),
                  oxygen_zero_s=float(acc['oxygen_zero_s'].mean()),
                  at_cap_pct=float(100 * acc['cap_ticks'].mean() / ticks))
    if arm == 'neural':
        diffs = {}
        for name, samples in probe.items():
            d = np.concatenate(samples)
            diffs[name] = dict(turn_mean=float(d[:, 0].mean()), thrust_mean=float(d[:, 1].mean()),
                               turn_over_01=float(np.mean(d[:, 0] > .1)), turn_over_05=float(np.mean(d[:, 0] > .5)),
                               samples=len(d))
        result['probe'] = diffs
        result['probe_base_turn'] = float(np.concatenate(base_turn).mean())
        err, age = np.array(stale['bearing_error_deg']), np.array(stale['age_s'])
        head, weight = np.array(stale['heading_change_deg']), np.array(stale['strength'])
        bands = {}
        for low, high in ((0, .5), (.5, 1), (1, 2), (2, 4), (4, 9)):
            pick = (age > low) & (age <= high)
            if pick.any():
                bands[f'{low}-{high}s'] = dict(
                    share=float(pick.mean()), bearing_median=float(np.median(err[pick])),
                    bearing_over_45=float(np.mean(err[pick] > 45)), bearing_over_90=float(np.mean(err[pick] > 90)),
                    heading_median=float(np.median(head[pick])))
        result['stale'] = dict(bands=bands, weighted_bearing_error=float((err * weight).sum() / weight.sum()),
                               weighted_over_45=float(weight[err > 45].sum() / weight.sum()), samples=len(err))
    return result


def static_weights():
    """Input weights of the saved brains, by block. No simulation."""
    w = setup(1, 150)
    v, k, m, ns = w.vision_start, w.sense_start, w.memory_input, w.neighbour_start
    blocks = {'energy': [3], 'direct food': [0, 1, 2, 4, 5, 6, 7, 8, 9],
              'food sight sectors': [v + 7 * i + j for i in range(7) for j in range(4)],
              'creature sight': [v + 7 * i + j for i in range(7) for j in (4, 5, 6)],
              'neighbour direct': list(range(ns, ns + 6)), 'smell': list(range(k + 5, k + 11)),
              'memory traces': list(range(m, m + 15)), 'memory averages': list(range(m + 15, m + 18))}
    signals = w._sense()
    print(f'saved tick {w.history.tick}, {len(w.organisms)} brains, memory half-life {w.memory.HALF_LIFE} s')
    print('input block          inputs  rms weight  exactly zero  rms input now')
    for name, index in blocks.items():
        weights = np.concatenate([o.brain.hidden[index].ravel() for o in w.organisms])
        print(f'{name:20} {len(index):6} {np.sqrt(np.mean(weights ** 2)):11.3f} '
              f'{np.mean(weights == 0):13.3f} {np.sqrt(np.mean(signals[:, index] ** 2)):14.3f}')


def check():
    # A stationary target must be recovered exactly after the observer moves and turns.
    anchor, target = (100., 200., .7), np.array([160., 230.])
    local = lambda x, y, h: ((target - (x, y)) @ (math.cos(h), math.sin(h)) / 110,
                             (target - (x, y)) @ (-math.sin(h), math.cos(h)) / 110)
    f, l = local(*anchor)
    got = recompute_trace(f, l, anchor, 130., 190., 2.9, 110., 1400, 1000)
    assert np.allclose(got, local(130., 190., 2.9)), 'frame correction is wrong'
    for arm in STEERING_ARMS + MEMORY_ARMS:
        r = run((arm, 150, 1, 5))
        print(f"{arm:10} meals/awake-min {r['meals_per_awake_min']:.2f} turn {r['mean_abs_turn']:.3f} "
              f"speed {r['speed']:.1f} net {r['net']:.1f}")
    assert run(('neural', 150, 1, 5))['gross'] == run(('neural', 150, 1, 5))['gross'], 'not deterministic'
    print('checks passed')


KEYS = ('meals_per_awake_min', 'gross', 'gross_absorbed', 'net', 'net_absorbed', 'distance',
        'movement', 'turn_cost', 'expenditure', 'meals_per_1000_distance', 'mean_abs_turn', 'speed',
        'awake_pct', 'ever_depleted_pct', 'depletion_events', 'zero_s', 'unpaid', 'oxygen_zero_s', 'at_cap_pct')


def table(results, stock, arms):
    pick = lambda arm, key: np.array([r[key] for r in sorted(results, key=lambda r: r['seed'])
                                      if r['arm'] == arm and r['stock'] == stock])
    print(f'\n== stock {stock}: mean ± sd over seeds; differences are arm − neural with 95% t interval')
    for key in KEYS:
        line = f'{key:24} ' + '  '.join(f'{a} {pick(a, key).mean():8.2f}±{pick(a, key).std(ddof=1):6.2f}'
                                        for a in arms)
        for a in arms[1:]:
            d = pick(a, key) - pick('neural', key)
            line += (f' | {a}-neural {d.mean():+8.2f}±{2.776 * d.std(ddof=1) / math.sqrt(len(d)):.2f}'
                     f' ({int((d > 0).sum())}+/{int((d < 0).sum())}-)')
        print(line)


def main():
    if '--check' in sys.argv:
        return check()
    mode = sys.argv[1]
    started = time.time()
    if mode == 'steering':
        static_weights()
        jobs = [(a, s, seed, 240) for a in STEERING_ARMS for s in STOCKS for seed in SEEDS]
    else:
        jobs = [(a, 150, seed, 240) for a in MEMORY_ARMS for seed in SEEDS]
    with ProcessPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
        results = list(pool.map(run, jobs))
    (TEMP / f'audit_a3_{mode}.json').write_text(json.dumps(results))
    if mode == 'steering':
        for stock in STOCKS:
            table(results, stock, STEERING_ARMS)
        for stock in STOCKS:
            runs = [r for r in results if r['arm'] == 'neural' and r['stock'] == stock]
            mean = lambda f: np.mean([f(r) for r in runs])
            print(f"\n== fixed-state ablations, stock {stock}: unablated mean |turn| {mean(lambda r: r['probe_base_turn']):.3f}")
            for name in runs[0]['probe']:
                p = lambda key: mean(lambda r: r['probe'][name][key])
                print(f"  {name:22} |Δturn| {p('turn_mean'):.3f}  |Δthrust| {p('thrust_mean'):.3f}  "
                      f"Δturn>0.1 {p('turn_over_01'):.0%}  Δturn>0.5 {p('turn_over_05'):.0%}  n/run {p('samples'):.0f}")
            print(f"  stale traces: strength-weighted bearing error {mean(lambda r: r['stale']['weighted_bearing_error']):.1f}°, "
                  f"weighted share >45° {mean(lambda r: r['stale']['weighted_over_45']):.0%}")
            for band in runs[0]['stale']['bands']:
                b = lambda key: mean(lambda r: r['stale']['bands'][band][key])
                print(f"    age {band:7} share {b('share'):.0%}  median bearing error {b('bearing_median'):.0f}°  "
                      f">45° {b('bearing_over_45'):.0%}  >90° {b('bearing_over_90'):.0%}  median heading change {b('heading_median'):.0f}°")
    else:
        earlier = json.loads((TEMP / 'audit_a3_steering.json').read_text())
        results += [r for r in earlier if r['arm'] == 'neural' and r['stock'] == 150]
        table(results, 150, ('neural',) + MEMORY_ARMS)
    print(f'\n{len(jobs)} runs, wall {time.time() - started:.0f} s')


if __name__ == '__main__':
    main()
