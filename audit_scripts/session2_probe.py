"""Read-only probe of a fresh world: vibration, contact, brain outputs. Nothing is saved."""
import sys, time
from collections import defaultdict
from pathlib import Path
ROOT = str(Path(__file__).resolve().parents[1])
sys.path.insert(0, ROOT); sys.dont_write_bytecode = True
import numpy as np
import configuration
from main import create_world
from simulation import rest

cfg = configuration.load()
cfg['evolution']['csv_auto'] = 0
cfg['world']['random_seed'] = int(sys.argv[1])
seconds = int(sys.argv[2])
w = create_world(cfg)
hz = w.ticks_per_second

grab = {}
original = rest.Rest.decide
spent = [0.]
def decide(self, world, actions, signals, dt):
    grab['a'] = actions.copy()
    t = time.perf_counter()
    out = original(self, world, actions, signals, dt)
    spent[0] += time.perf_counter() - t
    return out
rest.Rest.decide = decide

LEVELS = (.1, .2, .25, .3, .4, .5, .6)
WINDOWS = [(0, 60), (seconds - 300, seconds)]
stats = [defaultdict(float) for _ in WINDOWS]
hist = [dict(vib=[], thrust=[], turn=[], sleep=[], speed=[]) for _ in WINDOWS]
previous = {}
total = time.perf_counter()
for tick in range(seconds * hz):
    w.step()
    t = tick / hz
    for n, (lo, hi) in enumerate(WINDOWS):
        if not lo <= t < hi:
            continue
        s, h = stats[n], hist[n]
        for o in w.organisms:
            v, touch = o.vibration[0], o.touched
            old_v, old_touch = previous.get(o.uid, (0., False))
            s['ticks'] += 1
            s['touch_ticks'] += touch
            s['touch_onsets'] += touch and not old_touch
            for level in LEVELS:
                s['over', level] += v > level
                s['onset', level] += v > level and not old_v > level
                s['clear', level] += v > level and not touch
        if tick % 15 == 0 and 'a' in grab:
            a = grab['a']
            h['vib'] += [o.vibration[0] for o in w.organisms]
            h['thrust'] += a[1].tolist()
            h['turn'] += np.abs(a[0]).tolist()
            h['sleep'] += ((a[-1] + 1) / 2).tolist()
            h['speed'] += [float(np.hypot(o.vx, o.vy)) / w.speed for o in w.organisms]
    previous = {o.uid: (o.vibration[0], o.touched) for o in w.organisms}
total = time.perf_counter() - total

print(f'seed {sys.argv[1]}: population {len(w.organisms)}, births {w.history.births}, '
      f'{1000*total/(seconds*hz):.2f} ms/tick incl. probe, rest.decide {1000*spent[0]/(seconds*hz):.3f} ms/tick')
for (lo, hi), s, h in zip(WINDOWS, stats, hist):
    if not s['ticks']:
        continue
    sec = s['ticks'] / hz
    print(f'\n[{lo}-{hi} s] creature-seconds {sec:.0f}')
    print(f'  in contact {s["touch_ticks"]/s["ticks"]:.2%} of ticks, {60*s["touch_onsets"]/sec:.2f} new contacts/min')
    for level in LEVELS:
        share = s['over', level] / s['ticks']
        print(f'  vib>{level}: {share:.3%} of ticks, {60*s["onset",level]/sec:.2f} onsets/min, '
              f'{s["clear",level]/max(1,s["over",level]):.0%} without contact')
    for key in h:
        a = np.array(h[key])
        q = np.percentile(a, [10, 25, 50, 75, 90, 99])
        print(f'  {key}: mean {a.mean():.3f}  p10/25/50/75/90/99 ' + ' '.join(f'{x:.3f}' for x in q))
    a = np.array(h['sleep'])
    print('  sleep output (0-1) above: ' + ', '.join(f'{x}: {(a>x).mean():.1%}' for x in (.52, .6, .7, .8)),
          f'; below 0.2: {(a<.2).mean():.1%}')
