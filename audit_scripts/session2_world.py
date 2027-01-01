"""Fresh-world report for redesign session 2.

    python session2_world.py SCRATCH_DIR SEED SECONDS [old save made by the previous code]

Set SESSION2_BRAIN to a JSON object to override brain settings.
"""
import json
import os
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1])); sys.dont_write_bytecode = True
import configuration
from main import create_world
from simulation import checkpoint, rest as R


def state(w):
    return ([(o.uid, o.x, o.y, o.heading, o.energy, o.oxygen, o.fatigue, o.sleeping, o.sleep_tick, o.wake_until,
              o.oxygen_lock, o.contacts, o.brain.hidden.tobytes(), o.brain.output.tobytes()) for o in w.organisms],
            w.rest.reasons, w.rest.bouts, w.rest.bout_seconds, w.rest.hours)


def main(scratch, seed, seconds, old=None):
    cfg = configuration.load()
    cfg['evolution']['csv_auto'] = 0
    cfg['world']['random_seed'] = seed
    cfg['brain'].update(json.loads(os.environ.get('SESSION2_BRAIN', '{}')))  # Optional overrides.
    w = create_world(cfg)
    hz = w.ticks_per_second
    limit = w.sleep_rules['fatigue_limit']
    lengths = {name: [] for name in R.REASONS}
    end = w.rest.end

    def record(world, o, reason, tick):
        lengths[R.REASONS[reason]].append((tick-o.sleep_tick)/hz)
        end(world, o, reason, tick)
    w.rest.end = record
    fatigue, effort_rate = [], []
    light = Counter()
    cover = Counter()
    for tick in range(seconds*hz):
        w.step()
        pop = w.organisms
        asleep = np.array([o.sleeping for o in pop], bool)
        level = w.shelter.strength[w.shelter.cell(np.array([o.x for o in pop]), np.array([o.y for o in pop]))]
        phase = 'day' if w.daylight.light >= .5 else 'night'
        light[phase, True] += int(asleep.sum())
        light[phase, False] += int((~asleep).sum())
        for flag in (True, False):
            rows = asleep == flag
            cover[flag, 'n'] += int(rows.sum())
            cover[flag, 'in'] += int((level[rows] > .25).sum())
            cover[flag, 'sum'] += float(level[rows].sum())
        if tick % hz == 0:
            fatigue += [o.fatigue for o in pop]
    w.rest.end = end
    everything = [x for v in lengths.values() for x in v]
    print(f'seed {seed}, {seconds} s: population {len(w.organisms)}, births {w.history.births}, deaths {w.history.deaths}')
    print(f'bouts {len(everything)}; percentiles 10/50/90/99 (s): '
          + ' '.join(f'{x:.2f}' for x in np.percentile(everything, [10, 50, 90, 99])) + f'; mean {np.mean(everything):.2f}')
    labels = '<1 1-5 5-10 10-20 20-35 35-60 60+'.split()
    print('histogram (s): ' + ', '.join(f'{a} {n/len(everything):.1%}' for a, n in zip(labels, w.rest.bouts)))
    for name, values in lengths.items():
        if values:
            print(f'  ended by {name:9} {len(values):6} ({len(values)/len(everything):.1%}), median {np.median(values):.2f} s')
    f = np.array(fatigue)
    print('fatigue percentiles 10/25/50/75/90/99: ' + ' '.join(f'{x:.2f}' for x in np.percentile(f, [10, 25, 50, 75, 90, 99]))
          + f'; above 0.5 {np.mean(f > .5):.1%}, above 1 {np.mean(f > 1):.1%}, at limit {np.mean(f >= limit):.1%}')
    for phase in ('day', 'night'):
        total = light[phase, True]+light[phase, False]
        if total:
            print(f'asleep by {phase}: {light[phase, True]/total:.1%}')
    print(f'map in cover (>0.25): {np.mean(w.shelter.strength > .25):.1%}, mean cover {w.shelter.strength.mean():.3f}')
    for flag, name in ((True, 'asleep'), (False, 'awake')):
        n = cover[flag, 'n']
        if n:
            print(f'  {name}: in cover {cover[flag, "in"]/n:.1%}, mean cover {cover[flag, "sum"]/n:.3f}')

    failed = []

    def check(label, ok):
        print(('PASS ' if ok else 'FAIL ') + label)
        if not ok:
            failed.append(label)
    checkpoint.DIRECTORY = scratch
    for path in scratch.glob('session2*.evo'):
        path.unlink()
    check('reproduction occurred', w.history.births > 0)
    sleeping = sum(o.sleeping for o in w.organisms)
    path = checkpoint.save(w, cfg, 1.0, title='session2')
    loaded = checkpoint.load(path, create_world)[0]
    check(f'save/reload identical ({sleeping} asleep, {sum(o.oxygen_lock for o in w.organisms)} locked, '
          f'{sum(o.contacts != R.NO_CONTACTS for o in w.organisms)} in contact)', state(loaded) == state(w))
    for _ in range(30*hz):
        w.step()
        loaded.step()
    check('reloaded world continues identically for 30 s', state(loaded) == state(w))
    if old:
        try:
            checkpoint.load(Path(old), create_world)
            check('previous save format rejected', False)
        except ValueError as exc:
            check(f'previous save format rejected: {exc}', True)
    sys.exit(bool(failed))


if __name__ == '__main__':
    main(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else None)
