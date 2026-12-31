"""Audit A4: does any saved brain steer towards a neighbour? Static probe, no simulation steps.

    .venv\\Scripts\\python.exe audit_scripts\\interact_brains.py
Each brain gets its own saved inputs with creature inputs zeroed, then one synthetic stationary,
same-size neighbour at +-30 and +-60 degrees, half a sight range away.
"""
import math

import numpy as np

from interact import SAVES, TRIGGER, creature_inputs, setup


def probe(save):
    w = setup(save, 1)
    pop = w.organisms
    signals = w._sense()
    signals[:, creature_inputs(w)] = 0.
    zero = w._decisions(signals, advance=False).copy()
    ns, v, m = w.neighbour_start, w.vision_start, w.memory_input
    view = np.array([o.body.view_cos for o in pop])
    toward, urge = [], []
    for degrees in (-60, -30, 30, 60):
        f, left = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
        seen = signals.copy()
        seen[:, ns:ns + 3] = 1., .5 * f, .5 * left
        sector = w.perception.bins(np.full(len(pop), f), np.full(len(pop), left), view)
        visible = f >= view
        seen[np.arange(len(pop)), v + 7 * sector + 4] = 1. - .99 * .5
        seen[:, m + 12:m + 15] = 1., .5 * f, .5 * left
        seen[~visible] = signals[~visible]
        out = w._decisions(seen, advance=False)
        value = (out[:, 0] - zero[:, 0]) * np.sign(left)
        value[~visible] = np.nan
        toward.append(value)
        urge.append(out[:, 2] > TRIGGER)
    toward = np.nanmean(np.array(toward), axis=0)
    records = [w.web.records[o.uid] for o in pop]
    groups = {
        'everyone': np.ones(len(pop), bool),
        'has killed': np.array([h.kills > 0 for h in records]),
        '5+ kills': np.array([h.kills >= 5 for h in records]),
        'Predator strategy': np.array([h.strategy() == 3 for h in records]),
        'attack >= 50%': np.array([h.attack >= .5 for h in records]),
    }
    print(f'\nsave {save}: {len(pop)} brains; + means the neighbour pulls the turn towards itself')
    print(f'  {"group":20} {"n":>4} {"mean":>7} {"median":>7} {"share >+0.1":>12} {"share <-0.1":>12} {"urge on":>8}')
    for name, mask in groups.items():
        t = toward[mask]
        t = t[~np.isnan(t)]
        if t.size:
            print(f'  {name:20} {t.size:4} {t.mean():+7.3f} {np.median(t):+7.3f} {np.mean(t > .1):12.0%} '
                  f'{np.mean(t < -.1):12.0%} {np.mean(np.array(urge)[:, mask]):8.0%}')


if __name__ == '__main__':
    for name in SAVES:
        probe(name)
