"""Population viability and mating behaviour: session 3B against d6efe03.

    git archive d6efe03 | tar -x -C BASELINE_DIR
    python session3b_viability.py compare BASELINE_DIR OUT_DIR [seconds]
    python session3b_viability.py report OUT_DIR
    python session3b_viability.py check BASELINE_DIR

Each run is its own process with that tree's own defaults. Fresh worlds only.
Extra arms change only the new tree (see ARMS); name them after the seconds:
    python session3b_viability.py compare BASELINE_DIR OUT_DIR 3000 new_0 new_100

Instrumentation wraps methods on one world and draws no random numbers
(`check` compares instrumented and plain runs).

Definitions, identical for both trees:
- following: a steering-eligible creature whose automatic steering has a trail
  (previous: every eligible creature with a bearing; new: eligible, willing,
  with a trail whose owner still qualifies);
- invalid: the followed trail's owner cannot currently mate (dead, asleep,
  cooling down, immature, underfed, no oxygen or unwilling);
- pursuit: following with gaps of at most 1 s; successful if the follower gives
  birth during it or within 1 s after.
"""
import hashlib
import json
import math
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
CURRENT = HERE.parents[1]
SEEDS = (42, 7, 1, 2, 3)
BLOCK = 500
ARMS = {
    'previous': {}, 'new': {},
    'new_0': dict(instinct_pct=0.), 'new_100': dict(instinct_pct=100.),
    'new_90': dict(instinct_pct=90.),
    # One-mechanism switches for isolating a deterioration.
    'no_overrides': dict(instinct_energy_low_pct=0., instinct_energy_full_pct=1e-6,
                         instinct_oxygen_low_pct=0., instinct_oxygen_full_pct=1e-6,
                         instinct_fatigue_start=9., instinct_fatigue_stop=10., instinct_injury_stop=1e9),
    'long_life': dict(scent_lifetime_s=12.), 'no_filter': dict(scent_compatibility=0),
}


def build(root, seed, extra):
    sys.path.insert(0, str(root))
    sys.dont_write_bytecode = True
    import configuration
    from main import create_world
    cfg = configuration.load()
    cfg['evolution']['csv_auto'] = 0
    cfg['evolution'].update(extra)
    cfg['world']['random_seed'] = seed
    return create_world(cfg)


def instrument(w):
    from simulation.mating import eligible
    mating = w.mating
    hz = w.ticks_per_second
    new = not hasattr(mating, 'sample')
    stats = Counter()
    owners = {}          # previous tree: follower -> owner of the followed pulse
    episodes = {}        # follower -> [last following tick, successful]
    closed = Counter()

    def adult(o):
        return w.history.tick-o.born_tick >= mating.maturity_ticks

    def close(uid):
        last, success = episodes.pop(uid)
        closed['episodes'] += 1
        closed['successful'] += success

    if not new:
        sample = mating.sample

        def _sample(world, ready):
            sample(world, ready)
            owners.clear()
            followers = [o for o in ready if o.uid in mating.bearing]
            if not followers or not mating.puffs:
                return
            times, owner, px, py = np.array(mating.puffs).T
            age = (world.history.tick-times)/hz
            initial = max(1., mating.mate_distance)**2
            var = initial+2*mating.scent_diffusion*age
            base = mating.scent_rate*mating.period/hz*mating.scent_sensitivity*initial/var*np.exp2(
                -age/mating.scent_half_life)
            x, y, uid = np.array([(o.x, o.y, o.uid) for o in followers]).T
            dx = (px-x[:, None]+world.width/2) % world.width-world.width/2
            dy = (py-y[:, None]+world.height/2) % world.height-world.height/2
            dist = dx*dx+dy*dy
            strength = base*np.exp(-dist/(2*var))
            strength[(owner == uid[:, None]) | (dist > mating.scent_range**2) | (strength < .001)] = 0.
            for o, k in zip(followers, strength.argmax(1)):
                owners[o.uid] = int(owner[k])
        mating.sample = _sample

    steer = mating.steer

    def _steer(world, turn, thrust, energy, dt):
        tick = world.history.tick
        pop = world.organisms
        ready = [o for o in pop if eligible(world, o)]   # Before the scent cost.
        steer(world, turn, thrust, energy, dt)
        valid = {o.uid for o in ready if mating.willing(o)}
        stats['creature_ticks'] += len(pop)
        stats['eligible_ticks'] += len(ready)
        stats['willing_ticks'] += len(valid)
        for o in ready:
            if new:
                strength, _, _, source = o.mate_scent
                if o.uid not in valid or not strength:
                    continue
                if source not in valid:
                    stats['skipped_stale'] += 1
                    continue
                factors = mating.override_factors(world, o)
                k = mating.instinct_pct/100*math.prod(factors)
                for name, value in zip(('energy', 'oxygen', 'fatigue', 'injury'), factors):
                    stats['factor_'+name] += value
                    stats['cut_'+name] += value < 1
                stats['overridden'] += min(factors) < 1
                stats['zeroed'] += k == 0
            else:
                if o.uid not in mating.bearing:
                    continue
                source, k = owners.get(o.uid), mating.instinct_pct/100
            stats['following'] += 1
            stats['weight'] += k
            stats['invalid'] += source not in valid
            stats['unwilling_follower'] += o.uid not in valid
            episode = episodes.get(o.uid)
            if episode and tick-episode[0] > hz:
                close(o.uid)
                episode = None
            if episode:
                episode[0] = tick
            else:
                episodes[o.uid] = [tick, False]
    mating.steer = _steer

    birth = mating.birth

    def _birth(world, a, b):
        for parent in (a, b):
            episode = episodes.get(parent.uid)
            if episode and world.history.tick-episode[0] <= hz:
                episode[1] = True
        return birth(world, a, b)
    mating.birth = _birth

    resolve = w.web.resolve

    def _resolve(world, frame, urge, energy, oxygen, dt):
        pop = world.organisms
        records = [world.web.records[o.uid] for o in pop]
        health = [h.health for h in records]
        ready = [eligible(world, o) for o in pop]
        resolve(world, frame, urge, energy, oxygen, dt)
        for h, before, can in zip(records, health, ready):
            loss = before-h.health
            if loss > 0:
                stats['damage'] += loss
                if can:
                    stats['eligible_damage'] += loss
            if can and h.health <= 0:
                stats['killed_eligible'] += 1
    w.web.resolve = _resolve

    death = w.history.death

    def _death(o):
        cause = ('killed' if w.web.records[o.uid].killer else 'suffocated' if o.oxygen <= 0 else 'starved')
        stats[cause] += 1
        stats['age_sum'] += (w.history.tick-o.born_tick)/hz
        if adult(o):
            stats['adult_deaths'] += 1
            children = len(w.lineage.records[o.uid].children)
            stats['adult_parents'] += children > 0
            stats['adult_children'] += children
        else:
            stats['died_immature'] += 1
        death(o)
    w.history.death = _death
    return stats, closed, episodes, close


def run(root, seed, seconds, arm, plain=False):
    w = build(root, seed, ARMS[arm] if arm != 'previous' else {})
    hz = w.ticks_per_second
    if not plain:
        stats, closed, episodes, close = instrument(w)
    curve, births, energy, fatigue = [], [], [], []
    born = 0
    extinct = None
    for tick in range(1, seconds*hz+1):
        w.step()
        if tick % (5*hz) == 0:
            energy += [o.energy/o.body.capacity for o in w.organisms]
            fatigue += [o.fatigue for o in w.organisms]
        if tick % (100*hz) == 0:
            curve.append(len(w.organisms))
        if tick % (BLOCK*hz) == 0:
            births.append(w.history.births-born)
            born = w.history.births
        if not w.organisms:
            extinct = tick/hz
            break
    h = hashlib.sha256()
    for o in w.organisms:
        h.update(np.array([o.uid, o.x, o.y, o.heading, o.energy, o.oxygen, o.fatigue]).tobytes())
    if plain:
        print(h.hexdigest())
        return
    for uid in list(episodes):
        close(uid)
    curve += [0]*(seconds//100-len(curve))
    births += [0]*(seconds//BLOCK-len(births))
    print(json.dumps(dict(
        digest=h.hexdigest(), curve=curve, births_per_block=births, alive=len(w.organisms), births=w.history.births,
        deaths=w.history.deaths, extinct=extinct, mean_alive=stats['creature_ticks']/(seconds*hz),
        energy=[float(v) for v in np.percentile(energy or [0], [10, 50, 90])],
        fatigue=[float(v) for v in np.percentile(fatigue or [0], [10, 50, 90])],
        tired=float(np.mean(np.array(fatigue or [0]) >= 1.5)), seconds=seconds, hz=hz,
        generation=max((w.lineage.records[o.uid].generation for o in w.organisms), default=0),
        stats=dict(stats), pursuit=dict(closed))))


def call(root, seed, seconds, arm, extra=()):
    return subprocess.run([sys.executable, '-B', str(HERE), 'run', str(root), str(seed), str(seconds), arm, *extra],
                          capture_output=True, text=True, cwd=str(root))


def compare(base, out, seconds, arms):
    out.mkdir(parents=True, exist_ok=True)

    def one(job):
        arm, seed = job
        result = call(base if arm == 'previous' else CURRENT, seed, seconds, arm)
        (out/f'{arm}-{seed}.json').write_text(result.stdout or result.stderr)
        print(arm, seed, 'done' if result.stdout else 'FAILED', flush=True)
    jobs = [(arm, seed) for arm in arms for seed in SEEDS]
    with ThreadPoolExecutor(12) as pool:
        list(pool.map(one, jobs))
    report(out)


def summarise(r):
    s = Counter(r['stats'])
    hz = r['hz']
    minutes = s['eligible_ticks']/hz/60
    deaths = s['killed']+s['starved']+s['suffocated']
    following = max(1, s['following'])
    result = dict(
        alive=r['alive'], mean_alive=r['mean_alive'], births=r['births'], births_per_elig_min=r['births']/max(1e-9, minutes),
        eligible_share=s['eligible_ticks']/max(1, s['creature_ticks']),
        willing_of_eligible=s['willing_ticks']/max(1, s['eligible_ticks']),
        follow_of_eligible=s['following']/max(1, s['eligible_ticks']),
        follow_of_all=s['following']/max(1, s['creature_ticks']),
        follow_s_per_min=60*s['following']/max(1, s['eligible_ticks']),
        invalid_share=s['invalid']/following,
        stale_skipped=s['skipped_stale']/max(1, s['skipped_stale']+s['following']),
        unwilling_follower=s['unwilling_follower']/following,
        pursuits=r['pursuit'].get('episodes', 0),
        unsuccessful=1-r['pursuit'].get('successful', 0)/max(1, r['pursuit'].get('episodes', 0)),
        weight=s['weight']/following,
        elig_damage_per_min=s['eligible_damage']/max(1e-9, minutes),
        killed_eligible=s['killed_eligible'],
        killed_share=s['killed']/max(1, deaths), starved_share=s['starved']/max(1, deaths),
        suffocated_share=s['suffocated']/max(1, deaths), age_at_death=s['age_sum']/max(1, deaths),
        immature_share=s['died_immature']/max(1, deaths),
        adult_breeding_share=s['adult_parents']/max(1, s['adult_deaths']),
        children_per_adult=s['adult_children']/max(1, s['adult_deaths']),
        energy_p50=r['energy'][1], fatigue_p50=r['fatigue'][1], fatigue_p90=r['fatigue'][2], tired_share=r['tired'])
    if 'factor_energy' in s:
        for name in ('energy', 'oxygen', 'fatigue', 'injury'):
            result['mean_'+name] = s['factor_'+name]/following
            result['cut_'+name] = s['cut_'+name]/following
        result['overridden'] = s['overridden']/following
        result['zeroed'] = s['zeroed']/following
    return result


def report(out):
    arms = [a for a in ARMS if list(out.glob(f'{a}-*.json'))]
    table = {}
    for arm in arms:
        print(f'\n===== {arm}')
        table[arm] = {}
        for seed in SEEDS:
            r = json.loads((out/f'{arm}-{seed}.json').read_text())
            table[arm][seed] = summarise(r)
            print(f'seed {seed:2}: alive {r["alive"]:4} births {r["births"]:5} deaths {r["deaths"]:5} '
                  f'extinct {r["extinct"]} oldest generation {r["generation"]}')
            print('   population per 100 s', r['curve'])
            print('   births per 500 s    ', r['births_per_block'])
    keys = list(dict.fromkeys(k for arm in arms for row in table[arm].values() for k in row))
    for seed in (*SEEDS, 'mean'):
        print(f'\n--- {"mean of seeds" if seed == "mean" else f"seed {seed}"}')
        print(f'{"":22}' + ''.join(f'{a:>14}' for a in arms))
        for k in keys:
            cells = []
            for arm in arms:
                rows = table[arm].values() if seed == 'mean' else [table[arm][seed]]
                values = [row[k] for row in rows if k in row]
                cells.append(f'{np.mean(values):14.3f}' if values else f'{"-":>14}')
            print(f'{k:22}' + ''.join(cells))
    if 'previous' in arms:
        for arm in arms[1:]:
            ratio = {s: table[arm][s]['alive']/max(1, table['previous'][s]['alive']) for s in SEEDS}
            mean = (sum(table[arm][s]['alive'] for s in SEEDS)/sum(table['previous'][s]['alive'] for s in SEEDS))
            print(f'\n{arm}: alive at end / previous, per seed ' + ' '.join(f'{s}:{v:.2f}' for s, v in ratio.items())
                  + f'; total {mean:.2f}')


def check(base):
    ok = True
    for name, root, arm in (('previous', base, 'previous'), ('new', CURRENT, 'new')):
        plain = call(root, 42, 300, arm, ['plain']).stdout.strip()
        r = json.loads(call(root, 42, 300, arm).stdout)
        same = plain == r['digest']
        ok &= same
        print(('PASS ' if same else 'FAIL ') + f'{name}: instrumented 300 s run ends in the same state as a plain one '
              f'(births {r["births"]}, deaths {r["deaths"]})')
    sys.exit(not ok)


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'run':
        run(Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5], 'plain' in sys.argv[6:])
    elif mode == 'compare':
        compare(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve(),
                int(sys.argv[4]) if len(sys.argv) > 4 else 3000, ['previous', 'new', *sys.argv[5:]])
    elif mode == 'check':
        check(Path(sys.argv[2]).resolve())
    else:
        report(Path(sys.argv[2]))
