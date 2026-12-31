"""Audit A6: sleep, shelter and day/night behaviour. Headless and read-only, natural light cycle.

    .venv\\Scripts\\python.exe audit_scripts\\sleep_run.py check   2 runs of 5 s: instrumentation changes nothing
    .venv\\Scripts\\python.exe audit_scripts\\sleep_run.py run     30 runs of 600 s (one full day), 5 seeds per arm
    .venv\\Scripts\\python.exe audit_scripts\\sleep_run.py report  tables from the stored results
Arms with the same seed start from the same state. Within a run, creatures are split at random into groups.
"""
import json
import sys
import tempfile
from collections import defaultdict, deque
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from common import saves
from simulation import checkpoint
from profile_evolution import create_world

SEEDS = (1, 2, 3, 4, 5)
# arm: (save, groups)
ARMS = {'base17': ('17-54-19', ('A', 'B (A/A)')),
        'base13': ('13-32-45', ('A', 'B (A/A)')),
        'baseLT': ('long test', ('A', 'B (A/A)')),
        'nosleepLT': ('long test', ('own brain', 'sleep disabled')),
        'blindLT': ('long test', ('own brain', 'fatigue input hidden')),
        'scheduleLT': ('long test', ('never sleeps', 'midday 90 s', 'midnight 90 s'))}
WINDOW = 108          # half width of a forced sleep window, in clock minutes (90 s of a 600 s day)
RESULTS = Path(tempfile.gettempdir()) / 'audit_a6_results.json'


def setup(arm, seed):
    key = ARMS[arm][0]
    path = next(p for p in saves() if key in Path(p).name)
    w = checkpoint.load(Path(path), create_world)[0]
    w.rng = np.random.default_rng([seed, 9001])
    w.supply.rng = np.random.default_rng([seed, 9002])
    w.web.rng = np.random.default_rng([seed, 9003])
    w.evolution_rng = np.random.default_rng([seed, 9004])
    return w


def fingerprint(w):
    return [len(w.organisms), float(sum(o.x + o.y for o in w.organisms)),
            float(sum(o.energy for o in w.organisms)), float(sum(o.fatigue for o in w.organisms)), len(w.food)]


def run(job):
    arm, seed, seconds, instrument = job
    w = setup(arm, seed)
    hz, dt = w.ticks_per_second, 1. / w.ticks_per_second
    ticks = int(seconds * hz)
    if not instrument:
        for _ in range(ticks):
            w.step()
        return fingerprint(w)

    n_groups = len(ARMS[arm][1])
    split = np.random.default_rng([seed, 9300]).integers(0, n_groups, 200000)
    stats = [defaultdict(float) for _ in range(n_groups)]
    probe = defaultdict(float)
    bouts = defaultdict(list)
    state = {}
    captured = {}

    inner = w._decisions

    def forced(minutes, group):
        if group == 0:
            return False
        centre = 720 if group == 1 else 0
        return abs((minutes - centre + 720) % 1440 - 720) < WINDOW

    def decisions(signals, *, advance=False):
        if not advance:
            return inner(signals, advance=advance)
        if arm.startswith('base') and w.history.tick % hz == 0:
            variants = {}
            for name, column, value in (('light1', w.light_input, 1.), ('light0', w.light_input, 0.),
                                        ('fat0', w.rest_input, 0.), ('fat1', w.rest_input, 1.)):
                s = signals.copy()
                s[:, column] = value
                variants[name] = inner(s, advance=False)[:, -1].copy()
            real = inner(signals, advance=False)[:, -1].copy()
            threshold = .20 - .16 * signals[:, w.rest_input]
            phase = 'day' if w.daylight.light >= .5 else 'night'
            probe[phase + ' n'] += len(real)
            probe[phase + ' asleep'] += np.sum(real > threshold)
            probe[phase + ' light input 1'] += np.sum(variants['light1'] > threshold)
            probe[phase + ' light input 0'] += np.sum(variants['light0'] > threshold)
            probe[phase + ' fatigue input 0'] += np.sum(variants['fat0'] > threshold)
            probe[phase + ' fatigue input 1'] += np.sum(variants['fat1'] > threshold)
            probe[phase + ' no fatigue threshold'] += np.sum(real > .20)
        if arm == 'blindLT':
            blind = np.array([split[o.uid] == 1 for o in w.organisms])
            signals = signals.copy()                # physiology and threshold read the original
            signals[blind, w.rest_input] = 0.
        actions = np.array(inner(signals, advance=True))
        if arm == 'nosleepLT':
            actions[np.array([split[o.uid] == 1 for o in w.organisms]), -1] = -1.
        if arm == 'scheduleLT':
            minutes = w.daylight.minutes
            actions[:, -1] = [1. if forced(minutes, split[o.uid]) else -1. for o in w.organisms]
        return actions
    w._decisions = decisions

    decide = w.rest.decide

    def deciding(world, actions, signals, step):
        result = decide(world, actions, signals, step)
        pop = world.organisms
        cell = world.shelter.cell(np.array([o.x for o in pop]), np.array([o.y for o in pop]))
        captured['cover'] = world.shelter.strength[cell] > .25
        captured['asleep'] = np.array([o.sleeping for o in pop])
        captured['threat'] = signals[:, world.neighbour_start] > 0
        captured['pressure'] = signals[:, world.rest_input].copy()
        return result
    w.rest.decide = deciding

    advance = w._advance

    def advancing(step):
        pop = list(w.organisms)
        energy = np.array([o.energy for o in pop])
        air = np.array([o.oxygen for o in pop])
        health = np.array([w.web.records[o.uid].health for o in pop])
        hunters = [w.web.records[o.uid] for o in pop]
        phase = 'day' if w.daylight.light >= .5 else 'night'
        result = advance(step)
        alive = {o.uid for o in w.organisms}
        asleep, cover = captured['asleep'], captured['cover']
        for i, o in enumerate(pop):
            g = split[o.uid]
            s = stats[g]
            t = state.get(o.uid)
            if t is None:
                t = state[o.uid] = dict(asleep=False, length=0, cover=deque(maxlen=3 * hz), was_cover=bool(cover[i]))
            sl, cv = bool(asleep[i]), bool(cover[i])
            mode = 'asleep' if sl else 'awake'
            place = 'cover' if cv else 'open'
            s['ticks'] += 1
            s[phase + ' ticks'] += 1
            s[mode + ' ticks'] += 1
            s[phase + ' asleep'] += sl
            s[f'{mode} {place}'] += 1
            s['fatigue'] += o.fatigue
            s['fatigue>1'] += o.fatigue > 1
            band = int(min(3, captured['pressure'][i] * 4))
            s[f'band{band} ticks'] += 1
            s[f'band{band} asleep'] += sl
            if captured['threat'][i]:
                s['threat ticks'] += 1
                s['threat asleep'] += sl
            else:
                s['alone ticks'] += 1
                s['alone asleep'] += sl
            dead = o.uid not in alive
            if not dead:
                s[mode + ' energy spent'] += energy[i] - o.energy
                s[mode + ' oxygen change'] += o.oxygen - air[i]
                s[mode + ' alive'] += 1
            hit = hunters[i].health < health[i] - 1e-9
            if hit:
                s[f'hit {mode} {place}'] += 1
            if dead:
                cause = ('predation' if hunters[i].health <= 0 else 'hypoxia' if o.oxygen <= 0
                         else 'starved' if o.energy <= 0 else 'other')
                s['deaths'] += 1
                s['death ' + cause] += 1
                if cause == 'predation':
                    s[f'kill {mode} {place}'] += 1
            # Bouts, and cover occupancy around sleep onset.
            if sl and not t['asleep']:
                s['onsets'] += 1
                s['onset in cover'] += cv
                if len(t['cover']) == 3 * hz:
                    before = t['cover'][0]
                    s['onset with history'] += 1
                    s['cover 3s before onset'] += before
                    s['moved open->cover before onset'] += (not before) and cv
                    s['moved cover->open before onset'] += before and not cv
                t['length'] = 0
            if sl:
                t['length'] += 1
            if t['asleep'] and not sl:
                bouts[int(g)].append(t['length'] * dt)
                s['woken by hit'] += hit
            if not sl:
                tired = 'tired' if o.fatigue >= .5 else 'fresh'
                s[tired + ' awake ticks'] += 1
                s[tired + ' cover entries'] += cv and not t['was_cover']
                s[tired + ' cover ticks'] += cv
                t['cover'].append(cv)
            else:
                t['cover'].append(cv)
            t['asleep'], t['was_cover'] = sl, cv
        return result
    w._advance = advancing

    feed = w._feed

    def feeding(positions=None):
        pop = list(w.organisms)
        meals = [sum(w.lineage.records[o.uid].meals) for o in pop]
        energy = [o.energy for o in pop]
        feed(positions)
        for o, m, e in zip(pop, meals, energy):
            if sum(w.lineage.records[o.uid].meals) > m:
                s = stats[split[o.uid]]
                s['meals'] += sum(w.lineage.records[o.uid].meals) - m
                s['absorbed'] += o.energy - e
    w._feed = feeding

    birth = w.mating.birth

    def birthing(world, a, b):
        stats[split[a.uid]]['offspring'] += .5
        stats[split[b.uid]]['offspring'] += .5
        return birth(world, a, b)
    w.mating.birth = birthing

    start = [len([o for o in w.organisms if split[o.uid] == g]) for g in range(n_groups)]
    founders = {o.uid for o in w.organisms}
    for _ in range(ticks):
        w.step()
    for o in w.organisms:
        s = stats[split[o.uid]]
        s['final n'] += 1
        s['final energy'] += o.energy
        s['founders alive'] += o.uid in founders
    for g in range(n_groups):
        stats[g]['start n'] = start[g]
    return dict(arm=arm, seed=seed, stats=[{k: float(v) for k, v in s.items()} for s in stats],
                probe={k: float(v) for k, v in probe.items()},
                bouts={g: bouts[g] for g in range(n_groups)}, final_n=len(w.organisms), fingerprint=fingerprint(w))


def interval(values):
    v = np.asarray(values, float)
    return f'{v.mean():9.3f} ±{2.776 * v.std(ddof=1) / np.sqrt(len(v)):.3f}'


def measures(s):
    g = lambda k: s.get(k, 0.)
    minutes = lambda k: g(k) / 30 / 60
    ratio = lambda a, b: g(a) / g(b) if g(b) else 0.
    per = lambda a, b: g(a) / minutes(b) if g(b) else 0.
    return {'creature-minutes': minutes('ticks'),
            'asleep share': ratio('asleep ticks', 'ticks'),
            'asleep share, day': ratio('day asleep', 'day ticks'),
            'asleep share, night': ratio('night asleep', 'night ticks'),
            'mean fatigue': ratio('fatigue', 'ticks'),
            'time with fatigue >1': ratio('fatigue>1', 'ticks'),
            'sleep onsets /min': per('onsets', 'ticks'),
            'meals /min': per('meals', 'ticks'),
            'meals /awake-min': per('meals', 'awake ticks'),
            'absorbed energy /awake-s': g('absorbed') / (g('awake ticks') / 30) if g('awake ticks') else 0.,
            'spent energy /s awake': 30 * ratio('awake energy spent', 'awake alive'),
            'spent energy /s asleep': 30 * ratio('asleep energy spent', 'asleep alive'),
            'oxygen change /s awake': 30 * ratio('awake oxygen change', 'awake alive'),
            'oxygen change /s asleep': 30 * ratio('asleep oxygen change', 'asleep alive'),
            'offspring /min': per('offspring', 'ticks'),
            'deaths /min': per('deaths', 'ticks'),
            'starved /min': per('death starved', 'ticks'),
            'hypoxia /min': per('death hypoxia', 'ticks'),
            'predation /min': per('death predation', 'ticks'),
            'final n / start n': ratio('final n', 'start n'),
            'founders alive / start n': ratio('founders alive', 'start n'),
            'mean final energy': ratio('final energy', 'final n')}


def report(results):
    for arm, (save, labels) in ARMS.items():
        runs = sorted((r for r in results if r['arm'] == arm), key=lambda r: r['seed'])
        if not runs:
            continue
        print(f'\n######## {arm} ({save}): mean ±95% over seeds; final n {[r["final_n"] for r in runs]}')
        table = [[measures(r['stats'][g]) for r in runs] for g in range(len(labels))]
        print(f'{"measure":28}' + ''.join(f'{x:>22}' for x in labels) + '   difference from first group')
        for key in table[0][0]:
            row = f'{key:28}' + ''.join(f'{interval([t[key] for t in table[g]]):>22}' for g in range(len(labels)))
            for g in range(1, len(labels)):
                row += f' | {interval([a[key] - b[key] for a, b in zip(table[g], table[0])])}'
            print(row)
        total = lambda k: sum(s.get(k, 0.) for r in runs for s in r['stats'])
        if arm.startswith('base'):
            p = {k: sum(r['probe'].get(k, 0.) for r in runs) for k in runs[0]['probe']}
            print('  in-situ probes, share asleep (same states):')
            for phase in ('day', 'night'):
                print(f'    {phase:6}' + ', '.join(f'{k[len(phase)+1:]} {p[k]/p[phase+" n"]:.2%}'
                                                  for k in p if k.startswith(phase) and not k.endswith(' n')))
            d = [b for r in runs for v in r['bouts'].values() for b in v]
            if d:
                print(f'  bouts n={len(d)}: seconds q25/50/75/90 ' + ' '.join(f'{x:.2f}' for x in np.quantile(d, [.25, .5, .75, .9]))
                      + f'; under 0.5 s {np.mean(np.array(d) < .5):.0%}, over 10 s {np.mean(np.array(d) > 10):.1%}; woken by a hit {total("woken by hit")/len(d):.1%}')
            print('  asleep share by fatigue input band 0-.25/.25-.5/.5-.75/.75-1: ' + ' / '.join(
                f'{total(f"band{b} asleep")/max(total(f"band{b} ticks"),1):.2%} ({total(f"band{b} ticks")/1800:.0f} min)' for b in range(4)))
            print(f'  asleep share with a creature sensed {total("threat asleep")/max(total("threat ticks"),1):.2%}, '
                  f'none sensed {total("alone asleep")/max(total("alone ticks"),1):.2%}')
            print(f'  in cover: awake {total("awake cover")/max(total("awake ticks"),1):.1%}, asleep {total("asleep cover")/max(total("asleep ticks"),1):.1%}, '
                  f'at onset {total("onset in cover")/max(total("onsets"),1):.1%}; 3 s before onset {total("cover 3s before onset")/max(total("onset with history"),1):.1%}; '
                  f'moved in {total("moved open->cover before onset")/max(total("onset with history"),1):.1%} / out {total("moved cover->open before onset")/max(total("onset with history"),1):.1%}')
            for t in ('fresh', 'tired'):
                m = total(t + ' awake ticks') / 1800
                print(f'  awake, fatigue {"<0.5" if t == "fresh" else ">=0.5"}: cover entries /min {total(t+" cover entries")/max(m,1e-9):.2f}, '
                      f'time in cover {total(t+" cover ticks")/max(total(t+" awake ticks"),1):.1%} ({m:.0f} min)')
            print('  predation exposure (pooled): state place  creature-min  hits /1000 min  kills /1000 min')
            for mode in ('awake', 'asleep'):
                for place in ('open', 'cover'):
                    m = total(f'{mode} {place}') / 1800
                    print(f'    {mode:6} {place:5} {m:10.0f} {total(f"hit {mode} {place}")/max(m,1e-9)*1000:12.1f} '
                          f'{total(f"kill {mode} {place}")/max(m,1e-9)*1000:12.1f}   (hits {total(f"hit {mode} {place}"):.0f}, kills {total(f"kill {mode} {place}"):.0f})')


def main():
    mode = sys.argv[1]
    if mode == 'check':
        a, b = run(('baseLT', 1, 5, False)), run(('baseLT', 1, 5, True))['fingerprint']
        print('plain       ', a, '\ninstrumented', b, '\nidentical', a == b)
    elif mode == 'run':
        jobs = [(arm, seed, 600, True) for arm in ARMS for seed in SEEDS]
        with ProcessPoolExecutor(10) as pool:
            results = list(pool.map(run, jobs))
        RESULTS.write_text(json.dumps(results))
        report(json.loads(RESULTS.read_text()))
    else:
        report(json.loads(RESULTS.read_text()))


if __name__ == '__main__':
    main()
