"""Paired-clone competition for armour and jaw strength, plus the analytic table.

    python s3a_combat.py table
    python s3a_combat.py run OUT_DIR SEC POP.evo [...]
    python s3a_combat.py report OUT_DIR

Half of an evolved population is drawn and duplicated, so every pair has the same
brain, body, position class and energy. One twin gets the low trait value, the
other the high one. Births continue with normal inheritance.

Arms: trait values x predation pressure (natural urge / urge forced on for all),
and for armour a zero-upkeep control. Overrides live in this process only.
"""
import copy
import json
import math
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

from s3a_common import *

CONTRASTS = {'armour_.18_.90': ('armour', .18, .90), 'armour_.50_.90': ('armour', .50, .90),
             'jaw_.24_.80': ('attack', .24, .80)}
ARMS = [(c, forced, free) for c in CONTRASTS for forced in (False, True)
        for free in (False, True) if not free or c == 'armour_.18_.90']
STREAMS = (1, 2)
# Candidate Session 3C levers, each changed alone: (upkeep, protection strength).
LEVERS = {'as_now': (.15, 2.), 'upkeep_x3': (.45, 2.), 'upkeep_x6': (.90, 2.), 'strength_1': (.15, 1.)}


def table():
    w, _ = fresh(42)
    m, a = w.mouth, w.armour
    basal = float(np.mean([o.body.basal for o in w.organisms]))
    print(f'jaw_damage {m.damage} strike cost {m.strike_base}+{m.strike_extra}a, upkeep jaw {m.jaw_upkeep}a^2 '
          f'armour {a.upkeep}a^2 strength {a.strength}; founder mean basal {basal:.3f}/s')
    print('\narmour | upkeep/s | % of founder basal | over 300 s | damage taken x | prevented')
    for v in (0, .18, .35, .5, .7, .9, .97, 1.):
        print(f'{v:5.2f} | {a.cost(v):.4f} | {100*a.cost(v)/basal:5.1f}% | {300*a.cost(v):5.1f} | '
              f'{1/a.divisor(v):.3f} | {100*(1-1/a.divisor(v)):4.1f}%')
    print('\nHits to kill from full health (equal size, muscle 1)')
    print('jaw \\ armour ' + ' '.join(f'{v:5.2f}' for v in (0, .18, .5, .9, .97)))
    for j in (.05, .24, .5, .8, 1.):
        print(f'{j:11.2f} ' + ' '.join(
            f'{math.ceil(a.divisor(v)/(m.damage*j)-1e-9):5d}' for v in (0, .18, .5, .9, .97)))
    print('\njaw | upkeep/s | strike cost | damage per hit at armour .18 | damage per energy')
    for j in (.05, .24, .5, .8, 1.):
        d = m.damage*j/a.divisor(.18)
        print(f'{j:4.2f} | {m.jaw_upkeep*j*j:.4f} | {m.strike_cost(j):.2f} | {d:.3f} | {d/m.strike_cost(j):.3f}')


def make_pairs(w, trait, low, high, seed):
    rng = np.random.default_rng([seed, 9100])
    source = list(w.organisms)
    n = len(source)//2
    chosen = rng.choice(len(source), n, replace=False)
    places = [(source[i].x, source[i].y) for i in rng.permutation(len(source))[:2*n]]
    memory = dict(zip(w.memory.ids, w.memory.data.copy()))
    population, cohort, rows = [], {}, []
    for k, i in enumerate(chosen):
        original = source[i]
        for side, value in enumerate((low, high)):
            child = copy.deepcopy(original)
            hunter = copy.deepcopy(w.web.records[original.uid])
            w.lineage.add(child, bool(w.mobility))
            setattr(hunter, trait, value)
            w.web.records[child.uid] = hunter
            child.x, child.y = places[2*k+side]
            population.append(child)
            rows.append(memory[original.uid])
            cohort[child.uid] = side
    for o in source:
        w.lineage.living.pop(o.uid, None)
        w.web.records.pop(o.uid, None)
    # Shuffle so that neither twin gets systematic priority in ties.
    order = rng.permutation(len(population))
    w.organisms = [population[i] for i in order]
    w.memory.ids = [o.uid for o in w.organisms]
    w.memory.data = np.array([rows[i] for i in order])
    w._brain_cache = w._physiology = None
    return cohort


def one(job):
    out, seconds, path, contrast, forced, free, stream, *rest = job
    lever = rest[0] if rest else None
    w, _ = load(path)
    if lever:
        upkeep, strength = LEVERS[lever]
        w.armour = replace(w.armour, upkeep=upkeep, strength=strength)
    w.rng = np.random.default_rng([stream, 9001])
    w.supply.rng = np.random.default_rng([stream, 9002])
    w.web.rng = np.random.default_rng([stream, 9003])
    w.evolution_rng = np.random.default_rng([stream, 9004])
    trait, low, high = CONTRASTS[contrast]
    cohort = make_pairs(w, trait, low, high, stream)
    if free:
        w.armour = replace(w.armour, upkeep=0.)
    if forced:
        decide = w._decisions

        def _decisions(signals, *, advance=False):
            actions = decide(signals, advance=advance)
            if advance:
                actions = np.array(actions)
                actions[:, 2] = 1.
            return actions
        w._decisions = _decisions
    hz = w.ticks_per_second
    stat = [defaultdict(float), defaultdict(float)]
    for side in cohort.values():
        stat[side]['founders'] += 1
    resolve = w.web.resolve

    def _resolve(world, frame, urge, energy, oxygen, dt):
        pop = world.organisms
        recs = [world.web.records[o.uid] for o in pop]
        before = [(h.strikes, h.kills, h.gained, h.health) for h in recs]
        resolve(world, frame, urge, energy, oxygen, dt)
        for i, o in enumerate(pop):
            side = cohort.get(o.uid)
            if side is None:
                continue
            s, h = stat[side], recs[i]
            strikes, kills, gained, health = before[i]
            s['seconds'] += dt
            if h.strikes != strikes:
                s['strikes'] += 1
                s['strike_energy'] += world.mouth.strike_cost(h.attack)
            s['kills'] += h.kills-kills
            s['meat'] += h.gained-gained
            if h.health < health-1e-9:
                s['damage_taken'] += health-h.health
            if trait == 'armour':
                s['trait_upkeep'] += dt*world.armour.cost(h.armour)
            else:
                s['trait_upkeep'] += dt*world.mouth.jaw_upkeep*h.attack**2
            if h.health <= 0 or energy[i] <= 0 or oxygen[i] <= 0:
                s['deaths'] += 1
                s['killed'] += h.health <= 0
    w.web.resolve = _resolve
    birth = w.mating.birth

    def _birth(world, a, b):
        for p in (a, b):
            if p.uid in cohort:
                stat[cohort[p.uid]]['births'] += 1
        return birth(world, a, b)
    w.mating.birth = _birth
    for _ in range(seconds*hz):
        w.step()
        if not w.organisms:
            break
    middle = (low+high)/2
    values = [getattr(w.web.records[o.uid], trait) for o in w.organisms]
    for o in w.organisms:
        if o.uid in cohort:
            stat[cohort[o.uid]]['alive'] += 1
            stat[cohort[o.uid]]['energy'] += o.energy
    result = dict(pop=Path(path).stem, contrast=contrast, forced=forced, free=free, stream=stream,
                  low=dict(stat[0]), high=dict(stat[1]), end_alive=len(values),
                  end_high_share=float(np.mean([v > middle for v in values])) if values else None)
    result['lever'] = lever
    name = f'{result["pop"]}-{contrast}-{int(forced)}{int(free)}-{stream}-{lever or ""}'
    (Path(out)/(name+'.json')).write_text(json.dumps(result))
    return name


def report(out):
    groups = defaultdict(list)
    for path in sorted(Path(out).glob('*.json')):
        r = json.loads(path.read_text())
        groups[r['contrast'], r['forced'], r['free'], r.get('lever')].append(r)
    keys = ('alive', 'births', 'deaths', 'killed', 'damage_taken', 'kills', 'strikes', 'meat',
            'trait_upkeep', 'strike_energy')
    for (contrast, forced, free, lever), runs in groups.items():
        print(f'\n== {contrast}  pressure={"forced" if forced else "natural"}  '
              f'armour upkeep={"zero" if free else "normal"}  lever={lever}  runs={len(runs)}')
        print('   per founder            low     high   high-low (95% CI over runs)')
        for key in keys:
            lo = np.array([r['low'].get(key, 0)/r['low']['founders'] for r in runs])
            hi = np.array([r['high'].get(key, 0)/r['high']['founders'] for r in runs])
            d = hi-lo
            ci = 2.26*d.std(ddof=1)/math.sqrt(len(d)) if len(d) > 1 else float('nan')
            print(f'   {key:16} {lo.mean():8.3f} {hi.mean():8.3f} {d.mean():+8.3f} ±{ci:.3f}')
        share = [r['end_high_share'] for r in runs if r['end_high_share'] is not None]
        print(f'   living with the higher value at the end: {np.mean(share):.3f} (start 0.500), '
              f'min {min(share):.3f} max {max(share):.3f}; runs with share>0.5: '
              f'{sum(s > .5 for s in share)}/{len(share)}')


if __name__ == '__main__':
    if sys.argv[1] == 'levers':
        out, seconds = Path(sys.argv[2]).resolve(), int(sys.argv[3])
        out.mkdir(parents=True, exist_ok=True)
        jobs = [(str(out), seconds, str(Path(p).resolve()), c, False, False, s, lever)
                for p in sys.argv[4:] for c in ('armour_.18_.90', 'armour_.50_.90')
                for lever in LEVERS for s in STREAMS]
        with ProcessPoolExecutor(20) as pool:
            list(pool.map(one, jobs))
        report(out)
    elif sys.argv[1] == 'table':
        table()
    elif sys.argv[1] == 'report':
        report(sys.argv[2])
    else:
        out, seconds = Path(sys.argv[2]).resolve(), int(sys.argv[3])
        out.mkdir(parents=True, exist_ok=True)
        jobs = [(str(out), seconds, str(Path(p).resolve()), c, f, z, s)
                for p in sys.argv[4:] for c, f, z in ARMS for s in STREAMS]
        with ProcessPoolExecutor(20) as pool:
            for n, _ in enumerate(pool.map(one, jobs), 1):
                if n % 20 == 0:
                    print(n, 'of', len(jobs), flush=True)
        report(out)
