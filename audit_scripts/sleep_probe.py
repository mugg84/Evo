"""Audit A6: same-state neural probes of the sleep output, and one-tick physiology. No behavioural runs.

    .venv\\Scripts\\python.exe audit_scripts\\sleep_probe.py brains    saved brains against freshly drawn founder brains
    .venv\\Scripts\\python.exe audit_scripts\\sleep_probe.py physio    one tick with everyone forced awake or asleep
"""
import sys
from pathlib import Path

import numpy as np

from common import saves
from simulation import checkpoint
from profile_evolution import create_world
import simulation.world as world_module

NAMES = ('13-32-45', '14-12-37', '14-36-24', '17-10-45', '17-54-19', 'long test')


def load(name):
    path = next(p for p in saves() if (name in p if name == 'long test' else name.replace('-', '-') in Path(p).name))
    w, cfg, _ = checkpoint.load(Path(path), create_world)
    return w, cfg


def outputs(w, signals):
    return w._decisions(signals, advance=False).copy()


def asleep(out, fatigue_input, allowed=True):
    return out[:, -1] > .20 - .16 * fatigue_input


def brain_table(w, label):
    rest, light, cover = w.rest_input, w.light_input, w.cover_input
    sun = w.daylight

    def sense(level):
        sun.light, sun.visibility = level, sun.floor + (1 - sun.floor) * level
        return w._sense()
    day, night = sense(1.), sense(0.)
    base = day.copy()
    base[:, rest] = .5

    def edit(source, **columns):
        s = source.copy()
        for column, value in columns.values():
            s[:, column] = value
        return s
    ns, v = w.neighbour_start, w.vision_start
    threat = base.copy()
    threat[:, ns:ns + 6] = 1., .25, 0., .3, -.5, 0.
    threat[:, v + 7 * 3 + 4] = .75
    nobody = base.copy()
    nobody[:, ns:ns + 6] = 0.
    nobody[:, [v + 7 * k + 4 for k in range(7)]] = 0.
    pairs = {
        'fatigue input 0 -> 1': (edit(base, a=(rest, 0.)), edit(base, a=(rest, 1.))),
        'light input 1 -> 0 only': (base, edit(base, a=(light, 0.))),
        'whole scene day -> night': (base, edit(night, a=(rest, .5))),
        'energy 0.9 -> 0.15': (edit(base, a=(3, .9)), edit(base, a=(3, .15))),
        'oxygen 1.0 -> 0.15': (edit(base, a=(-1, 1.)), edit(base, a=(-1, .15))),
        'cover here 0 -> 1': (edit(base, a=(cover, 0.)), edit(base, a=(cover, 1.))),
        'cover ahead 0 -> 1': (edit(base, a=(cover + 1, 0.)), edit(base, a=(cover + 1, 1.))),
        'pain 0 -> 1': (edit(base, a=(w.sense_start, 0.)), edit(base, a=(w.sense_start, 1.))),
        'touch 0 -> 1': (edit(base, a=(w.sense_start + 1, 0.)), edit(base, a=(w.sense_start + 1, 1.))),
        'no creature -> threat ahead': (nobody, threat),
    }
    print(f'\n== {label}: n={len(w.organisms)}')
    zero, half, one = (outputs(w, edit(base, a=(rest, f))) for f in (0., .5, 1.))
    print('  asleep share (day scene) at fatigue 0 / 0.5 / 1: '
          f'{asleep(zero, 0).mean():.1%} / {asleep(half, .5).mean():.1%} / {asleep(one, 1).mean():.1%}')
    print(f'  threshold alone (outputs held at fatigue 0): {asleep(zero, 0).mean():.1%} -> {asleep(zero, 1).mean():.1%};  '
          f'network alone (threshold held at 0.2): {asleep(zero, 0).mean():.1%} -> {asleep(one, 0).mean():.1%}')
    print(f'  {"change":30}{"sleep out":>10}{"wake->sleep":>12}{"sleep->wake":>12}{"thrust":>8}{"|turn|":>8}')
    for name, (a, b) in pairs.items():
        x, y = outputs(w, a), outputs(w, b)
        sa, sb = asleep(x, np.minimum(1, a[:, rest])), asleep(y, np.minimum(1, b[:, rest]))
        print(f'  {name:30}{(y[:, -1] - x[:, -1]).mean():+10.3f}{np.mean(~sa & sb):12.1%}{np.mean(sa & ~sb):12.1%}'
              f'{(y[:, 1] - x[:, 1]).mean() / 2:+8.3f}{np.abs(y[:, 0] - x[:, 0]).mean():8.3f}')


def brains():
    for name in NAMES:
        w, cfg = load(name)
        brain_table(w, name + ' saved brains')
        if name == '17-54-19':
            # Founder control: the same creatures and inputs with freshly drawn weights.
            from simulation.brain import Brain
            rng = np.random.default_rng(6)
            for o in w.organisms:
                fresh = o.brain
                fresh.hidden = rng.normal(0, .5, fresh.hidden.shape)
                n = len(fresh.ids)
                fresh.output = rng.normal(0, n ** -.5, fresh.output.shape)
                if fresh.feedback is not None:
                    fresh.feedback[:] = 0.
            w._brain_cache = None
            brain_table(w, name + ' CONTROL random weights (std 0.5, no recurrence)')


def one_tick(name, mode, fatigue):
    w, _ = load(name)
    for o in w.organisms:
        o.fatigue, o.wake_until, o.oxygen = fatigue, 0, .5
    inner = w._decisions

    def decisions(signals, *, advance=False):
        out = np.array(inner(signals, advance=advance))
        if advance:
            out[:, -1] = 1. if mode == 'asleep' else -1.
        return out
    w._decisions = decisions
    got = {}
    original = world_module.oxygen_delta

    def oxygen_delta(e, rate, dt):
        got['rate'], got['e'] = rate.copy(), e.copy()
        return original(e, rate, dt)
    world_module.oxygen_delta = oxygen_delta
    w._feed = lambda positions=None: None
    pop = list(w.organisms)
    energy = np.array([o.energy for o in pop])
    air = np.array([o.oxygen for o in pop])
    w.step()
    world_module.oxygen_delta = original
    n = len(pop)
    spent = (energy - np.array([o.energy for o in pop])) * w.ticks_per_second
    change = (np.array([o.oxygen for o in pop]) - air) * w.ticks_per_second
    alive = np.array([o.energy > 0 for o in pop])
    e = got['e'][:n]
    return dict(spent=np.median(spent[alive]), o2=got['rate'][:n].mean(), change=change[alive].mean(),
                losing=np.mean(got['rate'][:n] > 0) and np.mean(change[alive] < 0))


def physio():
    for name in ('13-32-45', '17-10-45', '17-54-19'):
        print(f'\n== {name}: per creature, one tick, oxygen set to 0.5')
        print(f'  {"state":8}{"fatigue":>8}{"energy/s (median)":>19}{"O2 rate r":>11}{"O2 change/s":>13}{"share losing O2":>17}')
        for mode in ('awake', 'asleep'):
            for fatigue in (0., .5, 1., 2.):
                r = one_tick(name, mode, fatigue)
                print(f'  {mode:8}{fatigue:8.1f}{r["spent"]:19.3f}{r["o2"]:11.2f}{r["change"]:13.4f}{r["losing"]:17.1%}')


if __name__ == '__main__':
    {'brains': brains, 'physio': physio}[sys.argv[1]]()
