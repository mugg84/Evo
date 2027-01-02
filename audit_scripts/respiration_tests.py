"""Correctness checks for respiration against independently computed values. Short, headless.

    python respiration_tests.py
"""
import copy
import math
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True

import numpy as np

from respiration_audit import config, create_world, demand, still_brain
from simulation import checkpoint, redesign, species

FAILED = []
PLAIN = dict(day_night=0, seasons=0, temperature=0)  # Constant surroundings.


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail else ''))
    if not ok:
        FAILED.append(name)


def lone(e, thrust=False, hz=30, sleep=False, ground='land', **brain):
    """One creature with a fixed mind, no food and a constant environment."""
    cfg = config(ground, organisms=dict(initial_population=1), food=dict(initial_count=0, regeneration_per_second=0),
                 brain=dict(dict(sleep=int(sleep), recurrence=0), **brain))
    if not sleep:
        cfg['terrain'].update(PLAIN)
    cfg['world']['ticks_per_second'] = hz
    w = create_world(cfg)
    w.survey = species.Survey(w, cfg)
    o = w.organisms[0]
    o.aquatic = w.lineage.records[o.uid].aquatic = e if ground == 'water' else 1-e
    still_brain(w, sleep, thrust)
    return w, cfg, o


def resting_rate(w, o, e):
    """Energy per second of a motionless creature, from its body and senses."""
    rate = o.body.basal*(1+w.respiratory_swing*(1-2*e))
    rate += w.structure.cost*len(o.brain.ids) + w.perception.smell_cost*o.smell_trait**2
    rate += w.diet.cost(o.digestion)
    return rate + w.genetics.fin_upkeep*o.body.genes.fins


def until_death(w, limit):
    for tick in range(1, limit+1):
        w.step()
        if not w.organisms:
            return tick
    return None


def timing():
    for e in (0., .2, .35):
        ticks = []
        for hz in (10, 30, 120):
            w, _, o = lone(e, hz=hz)
            expected = 12./(demand(resting_rate(w, o, e))-2*e)
            corpses, life = len(w.web.remains), w.lineage.records[o.uid]
            died = until_death(w, 200*hz)
            ticks.append(died/hz)
            check(f'extraction {e}: dies after {expected:.1f} s at {hz} ticks/s',
                  died is not None and abs(died/hz-expected) <= 1.5/hz, f'{died/hz:.2f} s')
        check(f'extraction {e}: recorded as an oxygen death with a carcass',
              life.hypoxia and len(w.web.remains) == corpses+1
              and w.survey.diag.total['oxygen_empty'] == 1
              and w.survey.habitat.counts['oxygen_land'] == 1)
    w, _, o = lone(.5)
    o.oxygen = .2
    rate = resting_rate(w, o, .5)
    for _ in range(300):
        w.step()
    check('refilling follows supply minus demand and stops at full',
          abs(o.oxygen-min(1., .2+(1-demand(rate))*10/12)) < 1e-6, f'{o.oxygen:.6f}')
    w, _, o = lone(1., ground='water')
    o.oxygen = .99
    for _ in range(30):
        w.step()
    check('a water breather in water is clipped at 1', o.oxygen == 1. and o.oxygen_trend == 0.)


def sleeping():
    w, _, o = lone(.3, sleep=True)
    woke = None
    seen = []
    for tick in range(1, 3000):
        before, was = o.oxygen, o.sleeping
        w.step()
        seen.append(o.sleeping)
        if was and not o.sleeping:
            woke = before
            break
    check('a sleeper wakes when oxygen falls below 25%', woke is not None and .245 < woke < .25, str(woke))
    check('the wake is counted as an oxygen wake', w.rest.reasons[2] == 1, str(w.rest.reasons))
    check('and it is then locked out of sleep', o.oxygen_lock and not o.sleeping)
    for oxygen, locked in ((.34, True), (.351, False)):
        o.oxygen, o.oxygen_lock, o.wake_until = oxygen, True, 0
        o.aquatic = .5  # Land extraction .5, so the level barely moves during one tick.
        w._physiology = None
        w.step()
        check(f'at {oxygen:.0%} sleep is {"still blocked" if locked else "allowed again"}',
              o.sleeping is not locked and o.oxygen_lock is locked)


def instinct():
    w, _, o = lone(.5)
    o.energy = o.body.capacity
    for oxygen, want in ((.1, 0.), (.25, 0.), (.375, .5), (.5, 1.), (.9, 1.)):
        o.oxygen = oxygen
        got = w.mating.override_factors(w, o)[1]
        check(f'steering oxygen factor at {oxygen:.1%} is {want}', abs(got-want) < 1e-9, f'{got:.3f}')


def inputs():
    w = create_world(config())
    for _ in range(90):
        w.step()
    before = {o.uid: o.oxygen for o in w.organisms}
    w.step()
    signals = w._sense()
    level = signals[:, w.oxygen_input]
    block = signals[:, w.extra_start:w.extra_start+redesign.WIDTH]
    check('input 105 is the oxygen reserve', w.oxygen_input == 105
          and np.array_equal(level, [o.oxygen for o in w.organisms]))
    want = [np.clip(20*(o.oxygen-before[o.uid])*30, -1, 1) for o in w.organisms]
    check('input 113 is 20 x the last change per second',
          np.allclose(block[:, redesign.TREND], want, atol=1e-7))
    check('inputs 114 and 115 are the inherited uptake and swimming',
          np.array_equal(block[:, redesign.AQUATIC], [o.aquatic for o in w.organisms])
          and np.array_equal(block[:, redesign.SWIM], [o.swim for o in w.organisms]))
    trend = np.abs(block[:, redesign.TREND])
    check('the usual trend signal is weak', np.median(trend) < .2, f'median |trend| {np.median(trend):.3f}')


def births():
    w = create_world(config(genetics=dict(mutation_pct=0.)))
    a, b = w.organisms[:2]
    a.aquatic, b.aquatic, a.oxygen, b.oxygen = .2, .8, .3, .9
    children = [w.mating.birth(w, a, b) for _ in range(60)]
    check('a child takes one parent\'s uptake unchanged without mutation',
          {c.aquatic for c in children} == {.2, .8})
    check('a child starts at the parents\' mean oxygen', all(abs(c.oxygen-.6) < 1e-12 for c in children))
    a.swim, b.swim = .2, .8
    linked = {(c.aquatic, round(c.swim, 1)) for c in (w.mating.birth(w, a, b) for _ in range(80))}
    check('uptake and swimming are inherited independently of each other', len(linked) == 4, str(sorted(linked)))


def switching():
    off = config()
    off['terrain']['respiration'] = 0
    w = create_world(off)
    for _ in range(300):
        w.step()
    check('with respiration off oxygen stays full', all(o.oxygen == 1. for o in w.organisms))
    inputs_before = w.inputs
    w.enable_respiration(off['world']['random_seed'])
    o = w.organisms[0]
    check('enabling mid-run adds one silent input before the new block',
          w.inputs == inputs_before+1 and w.oxygen_input == 105 and not o.brain.hidden[105].any())
    check('living creatures get an uptake near one half, also in their records',
          all(.45 <= c.aquatic <= .55 and w.lineage.records[c.uid].aquatic == c.aquatic for c in w.organisms))
    for _ in range(300):
        w.step()
    check('oxygen then moves', any(c.oxygen < 1. for c in w.organisms))


def persistence():
    with tempfile.TemporaryDirectory() as temp:
        checkpoint.DIRECTORY = Path(temp)/'saves'
        species.ROOT = Path(temp)/'reports'
        w, cfg, o = lone(.3, sleep=True)
        while not o.oxygen_lock:
            w.step()
        path = checkpoint.save(w, cfg, 1.)
        twin, loaded, _ = checkpoint.load(path, create_world)
        twin.survey = species.Survey(twin, loaded, vars(twin).pop('survey_state', None))
        p = twin.organisms[0]
        same = (p.oxygen, p.oxygen_lock, p.oxygen_trend, p.aquatic) == (o.oxygen, o.oxygen_lock,
                                                                       o.oxygen_trend, o.aquatic)
        check('oxygen, its lock, trend and uptake survive save and load', same)
        a = b = None
        for tick in range(3000):
            if w.organisms:
                w.step()
                a = (tick, o.oxygen) if not w.organisms else a
            if twin.organisms:
                twin.step()
                b = (tick, p.oxygen) if not twin.organisms else b
        check('the reloaded creature suffocates on the same tick', a == b and a is not None, f'{a} {b}')


def environment_inputs():
    """Every terrain and oxygen input against an independent reading of the map, day and night."""
    w = create_world(config())
    z = w.terrain.elevation
    rows, cols = z.shape

    def at(x, y):
        return z[math.floor(y*rows/w.height) % rows, math.floor(x*cols/w.width) % cols]
    for label, shift in (('day', 0), ('night', 9750)):
        w.daylight.start -= shift
        for _ in range(150):
            w.step()
        signals = w._sense()
        worst = dict.fromkeys(('depth here', 'rise ahead', 'depth ahead', 'oxygen', 'memory depth'), 0.)
        probes = []
        for row, o in zip(signals, w.organisms):
            see = w.daylight.visibility
            reach = o.body.range*(see+(1-see)*o.night_trait)
            here = at(o.x, o.y)
            ahead = at(o.x+.5*reach*math.cos(o.heading), o.y+.5*reach*math.sin(o.heading))
            probes.append(.5*reach)
            for name, got, want in (('depth here', row[10], math.tanh(max(-here, 0))),
                                    ('rise ahead', row[11], math.tanh(ahead-here)),
                                    ('depth ahead', row[12], math.tanh(max(-ahead, 0))),
                                    ('oxygen', row[w.oxygen_input], o.oxygen)):
                worst[name] = max(worst[name], abs(got-want))
        before = w.memory.data[:, 15].copy()
        ids = list(w.memory.ids)
        w.memory.remember(w, signals, np.ones(len(ids), bool))
        want = before*w.memory.decay + (1-w.memory.decay)*signals[:, 10]
        worst['memory depth'] = float(np.abs(w.memory.data[:, 15]-want).max())
        w.memory.data[:, 15] = before
        for name, error in worst.items():
            check(f'{label}: input "{name}" matches the map', error < 1e-6, f'{error:.1e}')
        print(f'     {label}: look-ahead distance median {np.median(probes):.1f} units')
        one = w.organisms[0]
        solo = w._sense(selected=one)[0]
        columns = [10, 11, 12, w.oxygen_input, *range(w.extra_start+7, w.extra_start+10)]
        check(f'{label}: the inspector reads the same values', np.allclose(solo[columns], signals[0][columns]))


def upkeep_and_oxygen():
    """Which costs raise oxygen demand (a description of current behaviour, checked exactly)."""
    levels = []
    for armour in (0., 1.):
        w, _, o = lone(.3)
        w.web.records[o.uid].armour = armour
        w._physiology = None
        for _ in range(300):
            w.step()
        levels.append((o.oxygen, o.energy))
    check('armour upkeep costs energy but no oxygen',
          levels[0][0] == levels[1][0] and levels[1][1] < levels[0][1], str(levels))


if __name__ == '__main__':
    for test in (timing, sleeping, instinct, inputs, births, switching, persistence, upkeep_and_oxygen,
                 environment_inputs):
        test()
    print(f'{len(FAILED)} failed' if FAILED else 'ALL PASS')
    sys.exit(bool(FAILED))
