"""Mating steering: prototype of the Session 3B proposal against current behaviour.

    python s3a_mating.py analytic
    python s3a_mating.py run OUT_DIR SEC POP.evo [...]
    python s3a_mating.py report OUT_DIR
    python s3a_mating.py bench POP.evo

The prototype replaces Mating.steer on one world instance in this process only.
It is a measurement aid, not the proposed production code.
"""
import json
import math
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from s3a_common import *
from simulation import mating as M

# name: overrides of PROPOSED, or None for the code as it is (with instinct pct).
PROPOSED = dict(instinct=50., lifetime=2., overrides=True, unwilling_steered=False)
ARMS = {
    'current_90': dict(current=90.), 'current_50': dict(current=50.), 'current_0': dict(current=0.),
    'new_0': dict(instinct=0.), 'new_25': dict(instinct=25.), 'new_50': {}, 'new_75': dict(instinct=75.),
    'new_100': dict(instinct=100.),
    'new_90_no_override': dict(instinct=90., overrides=False),
    'gentle_50': dict(ramp='gentle'), 'gentle_100': dict(ramp='gentle', instinct=100.),
    'life_1s': dict(lifetime=1.), 'life_3s': dict(lifetime=3.), 'life_6s': dict(lifetime=6.),
    'life_12s': dict(lifetime=12.), 'steer_unwilling': dict(unwilling_steered=True),
}
STREAMS = (1, 2)


def clip01(x):
    return min(1., max(0., x))


# Ramps: energy share and oxygen give 0..1 upwards, fatigue and injury 1..0.
FIRST = dict(e=(.25, .55), o=(.25, .60), f=(1., 1.8), h=.25)
GENTLE = dict(e=(.25, .45), o=(.25, .50), f=(1.5, 2.0), h=.5)


def factors(o, hurt, ramp):
    (e0, e1), (o0, o1), (f0, f1) = ramp['e'], ramp['o'], ramp['f']
    return (clip01((o.energy/o.body.capacity-e0)/(e1-e0)), clip01((o.oxygen-o0)/(o1-o0)),
            1.-clip01((o.fatigue-f0)/(f1-f0)), 1.-clip01(hurt/ramp['h']))


def install(w, cfg, stats, hurt):
    mating = w.mating
    rules = {**PROPOSED, **cfg}
    if rules.get('ramp') == 'gentle':
        rules['ramp'] = GENTLE
    hz = w.ticks_per_second

    def steer(world, turn, thrust, energy, dt):
        tick = world.history.tick
        adult = tick-mating.maturity_ticks
        pop = world.organisms
        members = [(i, o) for i, o in enumerate(pop)
                   if not o.sleeping and o.born_tick <= adult and o.ready_tick <= tick
                   and o.energy > 0 and o.oxygen > 0 and o.energy >= o.body.threshold]
        emitters = [o for _, o in members if mating.willing(o)]
        if (tick-1) % mating.period == 0:
            mating.puffs = [p for p in mating.puffs if tick-p[0] < rules['lifetime']*hz]
            mating.puffs.extend((tick, o.uid, o.x, o.y) for o in emitters)
            mating.table = None
            mating.sense_mates(world)
        stats['emission'] += len(emitters)*mating.scent_rate*mating.scent_cost*dt
        weight = rules['instinct']/100.
        for i, o in members:
            willing = mating.willing(o)
            if willing:
                energy[i] -= mating.scent_rate*mating.scent_cost*dt
            if not willing and not rules['unwilling_steered']:
                continue
            strength, ux, uy = o.mate_scent
            if strength <= 0 or not weight:
                continue
            scale = 1.
            if rules['overrides']:
                parts = factors(o, hurt.get(o.uid, 0.), rules.get('ramp', FIRST))
                for name, value in zip(('energy', 'oxygen', 'fatigue', 'injury'), parts):
                    stats['factor_'+name] += value
                scale = math.prod(parts)
            k = weight*scale
            stats['steered_ticks'] += 1
            stats['effective_weight'] += k
            error = math.remainder(math.atan2(uy, ux)-o.heading, math.tau)
            turn[i] = (1-k)*turn[i]+k*max(-1., min(1., 3*error))
            thrust[i] = (1-k)*thrust[i]+k*max(0., math.cos(error))
    mating.steer = steer


def one(job):
    out, seconds, path, arm, stream = job
    w, _ = load(path)
    w.rng = np.random.default_rng([stream, 9001])
    w.supply.rng = np.random.default_rng([stream, 9002])
    w.web.rng = np.random.default_rng([stream, 9003])
    w.evolution_rng = np.random.default_rng([stream, 9004])
    hz = w.ticks_per_second
    mating = w.mating
    stats, hurt = Counter(), {}
    cfg = ARMS[arm]
    if 'current' in cfg:
        mating.instinct_pct = cfg['current']
    else:
        install(w, cfg, stats, hurt)
    resolve = w.web.resolve
    since = {}

    def _resolve(world, frame, urge, energy, oxygen, dt):
        pop = world.organisms
        health = [world.web.records[o.uid].health for o in pop]
        recs = [world.web.records[o.uid] for o in pop]
        resolve(world, frame, urge, energy, oxygen, dt)
        decay = .5**(dt/5.)
        for i, o in enumerate(pop):
            loss = max(0., health[i]-recs[i].health)
            hurt[o.uid] = hurt.get(o.uid, 0.)*decay+loss
            ready = (o.born_tick <= world.history.tick-mating.maturity_ticks
                     and o.ready_tick <= world.history.tick and o.energy >= o.body.threshold)
            stats['all_ticks'] += 1
            if ready:
                stats['eligible_ticks'] += 1
                stats['eligible_damage'] += loss
                since.setdefault(o.uid, world.history.tick)
            if recs[i].health <= 0:
                stats['killed'] += 1
                stats['killed_eligible'] += ready
            elif energy[i] <= 0 or oxygen[i] <= 0:
                stats['starved_or_suffocated'] += 1
    w.web.resolve = _resolve
    birth = mating.birth
    waits = []

    def _birth(world, a, b):
        for p in (a, b):
            if p.uid in since:
                waits.append((world.history.tick-since.pop(p.uid))/hz)
        return birth(world, a, b)
    mating.birth = _birth
    alive_sum = 0
    births0 = w.history.births
    for _ in range(seconds*hz):
        w.step()
        alive_sum += len(w.organisms)
        if not w.organisms:
            break
    minutes = stats['eligible_ticks']/hz/60
    result = dict(pop=Path(path).stem, arm=arm, stream=stream, alive=len(w.organisms),
                  mean_alive=alive_sum/(seconds*hz), births=w.history.births-births0,
                  births_per_eligible_min=(w.history.births-births0)/minutes if minutes else None,
                  eligible_share=stats['eligible_ticks']/max(1, stats['all_ticks']),
                  wait_median=float(np.median(waits)) if waits else None,
                  killed=stats['killed'], killed_eligible=stats['killed_eligible'],
                  starved=stats['starved_or_suffocated'],
                  damage_per_eligible_min=stats['eligible_damage']/minutes if minutes else None,
                  effective_weight=(stats['effective_weight']/stats['steered_ticks']
                                    if stats['steered_ticks'] else None),
                  factors={k[7:]: v/stats['steered_ticks'] for k, v in stats.items()
                           if k.startswith('factor_') and stats['steered_ticks']})
    name = f'{result["pop"]}-{arm}-{stream}'
    (Path(out)/(name+'.json')).write_text(json.dumps(result))
    return name


def report(out):
    rows = [json.loads(p.read_text()) for p in sorted(Path(out).glob('*.json'))]
    by = defaultdict(dict)
    for r in rows:
        by[r['arm']][r['pop'], r['stream']] = r
    base = by['current_90']
    keys = ('births', 'mean_alive', 'births_per_eligible_min', 'eligible_share', 'wait_median',
            'killed', 'killed_eligible', 'starved', 'damage_per_eligible_min', 'effective_weight')
    print('mean over populations and streams; births/alive also as paired ratio to current_90')
    print(f'{"arm":20}' + ''.join(f'{k[:11]:>13}' for k in keys) + '   births x   alive x')
    for arm in ARMS:
        if arm not in by:
            continue
        runs = by[arm]
        cells = []
        for k in keys:
            v = [r[k] for r in runs.values() if r[k] is not None]
            cells.append(f'{np.mean(v):13.3f}' if v else f'{"-":>13}')
        common = [k for k in runs if k in base]
        ratio = sum(runs[k]['births'] for k in common)/max(1, sum(base[k]['births'] for k in common))
        alive = sum(runs[k]['mean_alive'] for k in common)/max(1e-9, sum(base[k]['mean_alive'] for k in common))
        print(f'{arm:20}' + ''.join(cells) + f'{ratio:11.2f}{alive:10.2f}')
    print('\nmean override factors per steered tick')
    for arm in ARMS:
        parts = [r['factors'] for r in by.get(arm, {}).values() if r.get('factors')]
        if parts:
            print(f'  {arm:20}', {k: round(float(np.mean([p[k] for p in parts])), 3) for k in parts[0]})
    print('\npaired differences, arm A - arm B (mean over runs, 95% CI over 5 populations)')
    for a, b in (('current_90', 'current_50'), ('current_90', 'current_0'), ('new_90_no_override', 'current_90'),
                 ('new_50', 'current_90'), ('new_50', 'new_0'), ('new_100', 'new_0'), ('gentle_50', 'new_50'),
                 ('life_1s', 'new_50'), ('life_12s', 'new_50'), ('steer_unwilling', 'new_50')):
        if a not in by or b not in by:
            continue
        text = [f'  {a} - {b}:']
        for k in ('births', 'mean_alive', 'damage_per_eligible_min'):
            pops = defaultdict(list)
            for key in set(by[a]) & set(by[b]):
                pops[key[0]].append(by[a][key][k]-by[b][key][k])
            d = np.array([np.mean(v) for v in pops.values()])
            text.append(f'{k} {d.mean():+.3f} ±{2.776*d.std(ddof=1)/math.sqrt(len(d)):.3f}')
        print('  '.join(text))


def analytic():
    w, _ = fresh(42)
    m = w.mating
    initial = max(1., m.mate_distance)**2
    peak = m.scent_rate*m.period/w.ticks_per_second*m.scent_sensitivity
    print(f'peak strength {peak:.1f}; detection floor .001; range cap {m.scent_range}; half-life {m.scent_half_life} s')
    print('pulse age s | detectable radius (uncapped) | creature travel at 28 u/s | at 60 u/s')
    for age in (0, .25, .5, 1, 2, 3, 4, 6, 8, 12):
        var = initial+2*m.scent_diffusion*age
        s = peak*initial/var*2**(-age/m.scent_half_life)
        radius = math.sqrt(2*var*math.log(s/.001)) if s > .001 else 0.
        print(f'{age:11} | {radius:10.0f} | {28*age:8.0f} | {60*age:8.0f}')


def bench(path):
    w, _ = load(path)
    base = list(w.organisms)
    rng = np.random.default_rng(1)
    import copy
    print('n_creatures puffs | python genetic_gap all pairs ms | cached vector matrix ms | '
          'sample() ms | sense_mates() ms')
    for n in (150, 300, 1000):
        pop = [copy.copy(base[i % len(base)]) for i in range(n)]
        for uid, o in enumerate(pop, 10**6):
            o.uid = uid
            o.x, o.y = float(rng.uniform(0, w.width)), float(rng.uniform(0, w.height))
            o.sleeping, o.energy, o.oxygen, o.born_tick, o.ready_tick, o.willingness = (
                False, o.body.capacity, 1., -10**9, 0, 1.)
            w.web.records[uid] = w.web.records[base[(uid-10**6) % len(base)].uid]
        w.organisms = pop
        vectors = [M.inherited_traits(w, o) for o in pop]
        k = len(vectors[0])
        sample = pop[:60]
        t = time.perf_counter()
        for a in sample:
            for b in pop:
                M.genetic_gap(w, a, b)
        python = (time.perf_counter()-t)/(len(sample)*n)*n*n*1000
        table = np.array(vectors, np.float32)
        limit = (w.mating.max_genetic_gap_pct/100)**2*k
        reps = 5
        t = time.perf_counter()
        for _ in range(reps):
            square = (table*table).sum(1)
            compatible = square[:, None]+square[None, :]-2*table @ table.T <= limit
        matrix = (time.perf_counter()-t)/reps*1000
        for seconds in (2, 12):
            tick = w.history.tick
            period = w.mating.period
            puffs = [(tick-a, o.uid, o.x+float(rng.normal(0, 20)), o.y+float(rng.normal(0, 20)))
                     for a in range(seconds*w.ticks_per_second-period, -1, -period) for o in pop]
            timings = []
            for name in ('sample', 'sense_mates'):
                spent = 0.
                for _ in range(3):
                    w.mating.puffs = list(puffs)
                    w.mating.table = None
                    t = time.perf_counter()
                    if name == 'sample':
                        # Without adding this tick's pulses twice.
                        rate, w.mating.scent_rate = w.mating.scent_rate, 0.
                        w.mating.scent_rate = rate
                        w.mating.sample(w, pop)
                    else:
                        w.mating.sense_mates(w)
                    spent += time.perf_counter()-t
                timings.append(spent/3*1000)
            print(f'{n:6} {len(puffs):6} | {python:10.1f} | {matrix:8.2f} | {timings[0]:8.2f} | {timings[1]:8.2f}')
        print(f'        traits per vector {k}; incompatible share in this sample {1-compatible.mean():.4f}')


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'analytic':
        analytic()
    elif mode == 'report':
        report(sys.argv[2])
    elif mode == 'bench':
        bench(sys.argv[2])
    else:
        out, seconds = Path(sys.argv[2]).resolve(), int(sys.argv[3])
        out.mkdir(parents=True, exist_ok=True)
        jobs = [(str(out), seconds, str(Path(p).resolve()), arm, s)
                for p in sys.argv[4:] for arm in ARMS for s in STREAMS]
        with ProcessPoolExecutor(20) as pool:
            for n, _ in enumerate(pool.map(one, jobs), 1):
                if n % 20 == 0:
                    print(n, 'of', len(jobs), flush=True)
        report(out)
