"""Audit A5: reproduce the simulation's oxygen update from recorded actions (one tick, saved creatures)."""
import numpy as np
from common import load, saves
import simulation.world as wm
from simulation.respiration import oxygen_delta, CAPACITY

for name in ('17-54-19', '17-10-45', '14-36-24'):
    w, _ = load(next(p for p in saves() if name in p))
    pop = list(w.organisms)
    seen, inner = {}, w._decisions
    def dec(s, advance=False):
        a = inner(s, advance=advance)
        if advance: seen['a'] = a
        return a
    w._decisions = dec
    orig = wm.oxygen_delta
    def cap(e, rate, dt):
        seen['e'], seen['rate'] = e.copy(), rate.copy(); return orig(e, rate, dt)
    wm.oxygen_delta = cap
    old = {o.uid: (o.oxygen, o.x, o.y) for o in pop}
    w.step(); wm.oxygen_delta = orig
    new = {o.uid: o for o in w.organisms}
    err = []
    for i, o in enumerate(pop):
        if o.uid in new and i < len(seen['e']):
            exp = np.clip(old[o.uid][0] + (2*seen['e'][i] - (.52 + .74*seen['rate'][i]/(1+seen['rate'][i]))) / (w.ticks_per_second*CAPACITY), 0, 1)
            err.append(abs(exp - new[o.uid].oxygen))
    thrust = np.array([0 if o.sleeping else (seen['a'][i, 1]+1)/2 for i, o in enumerate(pop)])
    asleep = np.array([o.sleeping for o in pop])
    r = seen['rate']
    print(f'{name}: max |predicted - simulated oxygen| {max(err):.2e} (n={len(err)}); awake thrust median {np.median(thrust[~asleep]):.2f}, '
          f'share >0.9: {np.mean(thrust[~asleep] > .9):.0%}; asleep {asleep.mean():.0%}; rate awake {np.median(r[~asleep]):.2f}'
          + (f', asleep {np.median(r[asleep]):.2f}' if asleep.any() else ''))
