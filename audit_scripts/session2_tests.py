"""Controlled tests for redesign session 2: sleep, fatigue, waking and shelter.

Every check runs full simulation ticks. Brains are zeroed and their output bias
is set, so each creature does exactly what the test asks. Writes nothing.
"""
import copy
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1])); sys.dont_write_bytecode = True
import configuration
from main import create_world
from simulation import rest as R
from simulation.respiration import oxygen_delta

BASE = configuration.load()
SHIPPED = dict(BASE['brain'])
# Mechanics are tested with the stronger experimental values, whatever ships.
STRONG = dict(sleep_entry=.60, sleep_wake=.45, fatigue_seconds=100., exhaustion_speed_pct=30.,
              exhaustion_turn_pct=30., exhaustion_basal_pct=40., exhaustion_oxygen_pct=40.)
BASE['brain'].update(STRONG)
FAILED = []
OWNER = {}  # Brain -> world, to drop its weight cache after an edit.


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail else ''))
    if not ok:
        FAILED.append(name)


def drive(o, sleep=0., thrust=0., turn=0., attack=0.):
    """sleep and thrust on 0-1, turn and attack on -1..1. Outputs: turn, thrust, attack, mate, sleep."""
    o.brain.hidden = np.zeros_like(o.brain.hidden)
    o.brain.output = np.zeros_like(o.brain.output)
    raw = np.array([turn, 2*thrust-1, attack, -1., 2*sleep-1])
    o.brain.output[-1] = np.arctanh(np.clip(raw, -1+1e-16, 1-1e-16))
    OWNER[id(o.brain)]._brain_cache = None


def make(n=1, hz=30, brain=None, water=False):
    cfg = copy.deepcopy(BASE)
    cfg['organisms']['initial_population'] = n
    cfg['world']['ticks_per_second'] = hz
    cfg['food'].update(initial_count=0, regeneration_per_second=0.)
    cfg['evolution'].update(csv_auto=0, minimum_mating_age_s=100000)
    cfg['brain'].update(brain or {})
    w = create_world(cfg)
    w.shelter.strength[:] = 0.
    w.terrain.elevation[:] = -.5 if water else .2
    for i, o in enumerate(w.organisms):
        o.x, o.y, o.heading = 100.+150.*i, 300., 0.
        o.aquatic = .5
        OWNER[id(o.brain)] = w
        drive(o)
    return w


def run(w, seconds, before=None):
    for _ in range(round(seconds*w.ticks_per_second)):
        if before:
            before()
        w.step()


def ticks_until(w, condition, limit=3000, before=None):
    for n in range(1, limit+1):
        if before:
            before()
        w.step()
        if condition():
            return n
    return None


def sleeper(w, o, seconds=1.):
    drive(o, sleep=.9)
    run(w, seconds)
    assert o.sleeping


def reasons(w):
    return {name: n for name, n in zip(R.REASONS, w.rest.reasons) if n}


def hysteresis(hz):
    w = make(hz=hz)
    o = w.organisms[0]
    drive(o, sleep=.59)
    run(w, 2)
    check(f'{hz} Hz: rested, output 0.59 does not start sleep', not o.sleeping)
    drive(o, sleep=.61)
    w.step()
    check(f'{hz} Hz: output 0.61 starts sleep', o.sleeping)
    drive(o, sleep=.1)
    asleep = 1
    while True:
        w.step()
        if not o.sleeping:
            break
        asleep += 1
    check(f'{hz} Hz: minimum bout is 5 s with a low output', asleep == 5*hz, f'{asleep/hz:.3f} s')
    sleeper(w, o, 6)
    drive(o, sleep=.46)
    run(w, 3)
    check(f'{hz} Hz: output 0.46 keeps sleeping (hysteresis)', o.sleeping)
    drive(o, sleep=.44)
    w.step()
    check(f'{hz} Hz: output 0.44 wakes after the minimum', not o.sleeping)
    # Exact threshold flapping cannot toggle faster than the minimum bout.
    changes, last = 0, o.sleeping
    for tick in range(20*hz):
        drive(o, sleep=.9 if tick % 2 == 0 else .1)
        w.step()
        changes += o.sleeping != last
        last = o.sleeping
    check(f'{hz} Hz: alternating output does not oscillate tick by tick', changes <= 2*20/5+2, f'{changes} changes in 20 s')


def fatigue_entry():
    for load, expected in ((0., False), (1., True), (2., True)):
        w = make()
        o = w.organisms[0]
        o.fatigue = load
        drive(o, sleep=.53)
        w.step()
        check(f'output 0.53 at fatigue {load}: {"sleeps" if expected else "stays awake"}', o.sleeping == expected)
    for load, value in ((0., 0.), (.5, .25), (1., .5), (2., 1.)):
        w = make()
        w.organisms[0].fatigue = load
        got = w._sense(w.organisms[0])[0, w.rest_input]
        check(f'fatigue input at {load} is {value}', abs(got-value) < 1e-12, f'{got:.4f}')


def damage(hz):
    w = make(hz=hz)
    o = w.organisms[0]
    sleeper(w, o, 1)
    w.rest.hurt(w, o)
    check(f'{hz} Hz: damage wakes inside the minimum bout', not o.sleeping and reasons(w) == {'damage': 1})
    n = ticks_until(w, lambda: o.sleeping)
    check(f'{hz} Hz: damage blocks sleep for 2 s', n == 2*hz+1, f'{(n-1)/hz:.3f} s awake')


def predation():
    w = make(2)
    victim, hunter = w.organisms
    sleeper(w, victim, 1)
    h = w.web.records[hunter.uid]
    h.attack = .15                               # Wound, not kill.
    drive(hunter, attack=1.)

    def hold():
        hunter.x, hunter.y, hunter.heading = victim.x-9., victim.y, 0.
        victim.contacts = (hunter.uid,)+(0,)*7        # Already touching: only damage can wake.
    before = w.web.records[victim.uid].health
    n = ticks_until(w, lambda: not victim.sleeping, 90, hold)
    check('a real strike wakes the sleeper', n is not None and w.web.records[victim.uid].health < before
          and reasons(w) == {'damage': 1}, str(reasons(w)))
    check('waking does not add movement by itself', victim.vx == 0 and victim.vy == 0)
    w = make(2)
    victim, hunter = w.organisms
    drive(hunter, attack=1.)
    w.web.records[hunter.uid].attack = 1.
    hunter.x = victim.x-9.
    run(w, 1/30)
    base = make(1).organisms[0]
    expected = .6/100 + .25/30/100
    check('one strike adds 0.6 s of normal activity as fatigue', abs(hunter.fatigue-expected) < 1e-9,
          f'{hunter.fatigue:.6f} vs {expected:.6f}')


def oxygen():
    w = make()
    o = w.organisms[0]
    level = [.9]

    def hold():
        o.oxygen = level[0]
    sleeper(w, o, 1)
    level[0] = .26
    run(w, .5, hold)
    check('oxygen 26% does not wake', o.sleeping)
    level[0] = .24
    run(w, 1/30, hold)
    check('oxygen 24% wakes inside the minimum bout', not o.sleeping and reasons(w) == {'oxygen': 1} and o.oxygen_lock)
    level[0] = .34
    run(w, 5, hold)
    check('34% after cooldown: still locked', not o.sleeping and o.oxygen_lock)
    level[0] = .36
    run(w, 1/30, hold)
    check('36% releases the lock and sleep resumes', o.sleeping and not o.oxygen_lock)
    w = make()
    o = w.organisms[0]
    o.oxygen = .2
    drive(o, sleep=.9)
    run(w, 1/30)
    check('cannot fall asleep below 25%', not o.sleeping and o.oxygen_lock)


def vibration():
    for distance, felt, wakes in ((12., .35, True), (20., .25, False)):
        w = make(2, water=True)
        o, mover = w.organisms

        def hold(on):
            def apply():
                mover.x, mover.y = (o.x+distance, o.y) if on else (o.x+400., o.y)
                mover.vx, mover.vy = (w.speed if on else 0.), 0.
            return apply
        drive(o, sleep=.9)
        run(w, 1, hold(False))
        run(w, 1/30, hold(True))
        check(f'water, speed 60 at {distance:.0f}: sleeper feels {felt}', abs(o.vibration[0]-felt) < 1e-9,
              f'{o.vibration[0]:.3f}')
        check(f'...and {"wakes" if wakes else "sleeps on"}', o.sleeping != wakes, str(reasons(w)))
    # An awake creature is judged by what it would feel asleep.
    for distance, enters in ((12., False), (20., True)):
        w = make(2, water=True)
        o, mover = w.organisms

        def apply():
            mover.x, mover.y = o.x+distance, o.y
            mover.vx, mover.vy = w.speed, 0.
        drive(o, sleep=.9)
        run(w, 1/30, apply)
        check(f'awake at {distance:.0f}: full reading {o.vibration[0]:.2f}, {"may" if enters else "may not"} fall asleep',
              o.sleeping == enters)


def contact():
    w = make(2)
    o, other = w.organisms
    near = [False]

    def hold():
        other.x, other.y = (o.x+5., o.y) if near[0] else (o.x+400., o.y)
        other.vx = other.vy = 0.
        o.x, o.y = 100., 300.
    sleeper(w, o, 1)
    near[0] = True
    run(w, 1/30, hold)
    check('a new contact wakes inside the minimum bout', not o.sleeping and reasons(w) == {'contact': 1}, str(reasons(w)))
    run(w, 10, hold)
    check('the same contact does not wake again', o.sleeping and reasons(w) == {'contact': 1}
          and o.contacts[0] == other.uid, str(reasons(w)))
    near[0] = False
    run(w, 1, hold)
    check('separation clears the contact', o.contacts == R.NO_CONTACTS and o.sleeping)
    near[0] = True
    run(w, 1/30, hold)
    check('touching again is a new event', not o.sleeping and reasons(w) == {'contact': 2}, str(reasons(w)))
    w = make(3)
    o, a, b = w.organisms

    def crowd():
        o.x, o.y = 100., 300.
        a.x, a.y = 105., 300.
        b.x, b.y = (95. if near[0] else 600.), 300.
    near[0] = False
    drive(o, sleep=.9)
    run(w, 3, crowd)
    near[0] = True
    run(w, 1/30, crowd)
    check('a second creature arriving wakes a sleeper already in contact', not o.sleeping)


def accumulation(hz):
    for label, thrust, turn, rate in (('standing still', 0., 0., .25), ('normal effort', .5, 0., 1.),
                                      ('full thrust', 1., 0., 2.), ('half thrust, full turn', .5, 1., 1.5),
                                      ('quarter thrust', .25, 0., .625)):
        w = make(hz=hz)
        o = w.organisms[0]
        drive(o, thrust=thrust, turn=turn)
        run(w, 20)
        expected = 20*rate/100
        check(f'{hz} Hz: {label} accumulates at {rate}x', abs(o.fatigue-expected) < 1e-6, f'{o.fatigue:.5f} vs {expected}')
    w = make(hz=hz)
    o = w.organisms[0]
    o.fatigue = 1.
    gene = o.body.genes.metabolism ** .5
    drive(o, sleep=.9)
    run(w, 10)
    expected = 1-10*gene/35
    check(f'{hz} Hz: 10 s of sleep recovers 10/35 x metabolism^0.5', abs(o.fatigue-expected) < 1e-6,
          f'{o.fatigue:.5f} vs {expected:.5f}')


def limits_and_death():
    w = make()
    o = w.organisms[0]
    o.fatigue = 1.999
    drive(o, thrust=1.)
    run(w, 5)
    check('fatigue is capped at 2', o.fatigue == 2.)
    check('exhaustion never forces sleep or kills', not o.sleeping and o in w.organisms)
    w = make(2)
    o = w.organisms[0]
    sleeper(w, o, 1)
    o.energy = 1e-6
    run(w, 1/30)
    check('death while asleep closes the bout', o not in w.organisms and reasons(w) == {'death': 1})


def exhaustion():
    result = {}
    for load in (0., .5, 1., 1.5, 2.):
        w = make()
        o = w.organisms[0]
        o.fatigue, o.energy, o.oxygen = load, 100., .6
        drive(o, thrust=1., turn=.5)
        w.step()
        result[load] = (math.hypot(o.vx, o.vy), o.heading if o.heading < math.pi else o.heading-math.tau,
                        100.-o.energy, .6-o.oxygen)
    speed, turn, energy, air = result[0.]
    for load, x in ((.5, 0.), (1., .25), (1.5, 1.), (2., 1.)):
        s, t, e, a = result[load]
        check(f'fatigue {load}: speed x{1-.3*x:.3f}, turning x{1-.3*x:.3f}',
              abs(s/speed-(1-.3*x)) < 1e-9 and abs(t/turn-(1-.3*x)) < 1e-9, f'{s/speed:.4f} {t/turn:.4f}')
    check('exhaustion raises energy cost and oxygen demand', result[1.5][2] > result[1.][2] > energy
          and result[1.5][3] > result[1.][3] > air, ' '.join(f'{result[k][2]:.6f}' for k in (0., 1., 1.5)))
    # Oxygen demand is set apart from energy cost.
    measured = {}
    for oxy in (40., 0., 80.):
        w = make(brain=dict(exhaustion_oxygen_pct=oxy))
        o = w.organisms[0]
        o.fatigue, o.energy, o.oxygen = 1.5, 100., .6
        drive(o, thrust=1., turn=.5)
        w.step()
        measured[oxy] = (100.-o.energy, .6-o.oxygen)
    check('oxygen setting leaves energy cost unchanged', measured[0.][0] == measured[40.][0] == measured[80.][0])
    check('oxygen setting changes oxygen demand', measured[0.][1] < measured[40.][1] < measured[80.][1],
          ' '.join(f'{measured[k][1]:.8f}' for k in (0., 40., 80.)))
    check('default oxygen demand equals following the energy multiplier', measured[40.][1] == result[1.5][3])


def shelter():
    energy, load = {}, {}
    for cover in (0., .5, 1.):
        w = make()
        o = w.organisms[0]
        w.shelter.strength[:] = cover
        o.fatigue = 1.
        sleeper(w, o, 1)
        o.energy, before = 100., o.fatigue
        w.step()
        energy[cover], load[cover] = 100.-o.energy, before-o.fatigue
    check('recovery is 1.25x at half cover, 1.5x at full', abs(load[.5]/load[0.]-1.25) < 1e-9
          and abs(load[1.]/load[0.]-1.5) < 1e-9, f'{load[.5]/load[0.]:.4f} {load[1.]/load[0.]:.4f}')
    full, half = energy[0.]-energy[1.], energy[0.]-energy[.5]
    check('sleeping cost falls in proportion to cover', full > 0 and abs(half/full-.5) < 1e-9,
          ' '.join(f'{energy[k]:.6f}' for k in (0., .5, 1.)))
    # Maintenance multiplier itself, read from the rule.
    awake = {}
    for cover in (0., 1.):
        w = make()
        o = w.organisms[0]
        w.shelter.strength[:] = cover
        o.energy = 100.
        w.step()
        awake[cover] = (100.-o.energy, o.fatigue)
    check('awake creatures get no shelter bonus', awake[0.] == awake[1.])
    for pct, expected in ((0., .75), (50., .875), (100., 1.)):
        w = make(2, brain=dict(sleep_concealment_pct=pct))
        a, b = w.organisms
        hidden = np.zeros(2)
        for state in (0, 1):
            b.sleeping = bool(state)
            seen = []
            for slot in range(20000):
                w.history.tick = slot*30
                seen.append(w.shelter.detected(w, np.array([0]), np.array([1]), np.array([1.]), np.array([50.]))[0])
            hidden[state] = 1-np.mean(seen)
        check(f'extra concealment {pct:.0f}%: awake hidden 0.75, asleep {expected}',
              abs(hidden[0]-.75) < .01 and abs(hidden[1]-expected) < .01, f'{hidden[0]:.3f} {hidden[1]:.3f}')


def rules():
    for bad in (dict(sleep_wake=.58), dict(resume_oxygen_pct=10.), dict(exhaustion_full=.4),
                dict(fatigue_seconds=0.), dict(normal_effort=1.)):
        try:
            R.sleep_rules(bad)
            check(f'rejects {bad}', False)
        except ValueError:
            check(f'rejects {bad}', True)
    check('defaults accepted and loaded from config.toml',
          all(SHIPPED[k] == v for k, v in R.DEFAULTS.items()))
    w = make()
    check('116 brain inputs', w.inputs == 116)


def shipped_defaults():
    expected = dict(sleep_entry=.65, sleep_wake=.55, fatigue_seconds=300., exhaustion_speed_pct=15.,
                    exhaustion_turn_pct=15., exhaustion_basal_pct=15., exhaustion_oxygen_pct=15.,
                    exhaustion_move_pct=0.)
    check('shipped defaults are the milder values', all(SHIPPED[k] == v for k, v in expected.items()))
    result = {}
    for load in (0., 1.5):
        w = make(brain=SHIPPED)
        o = w.organisms[0]
        o.fatigue, o.energy, o.oxygen = load, 100., .6
        drive(o, thrust=1., turn=.5)
        w.step()
        result[load] = (math.hypot(o.vx, o.vy), o.heading if o.heading < math.pi else o.heading-math.tau,
                        o.fatigue-load)
    check('default full exhaustion: speed and turning x0.85',
          all(abs(result[1.5][k]/result[0.][k]-.85) < 1e-9 for k in (0, 1)))
    check('default full-thrust fatigue: 2x of 1/300 per second', abs(result[0.][2]-2/300/30) < 1e-12)
    w = make(brain=SHIPPED)
    o = w.organisms[0]
    for value, asleep in ((.64, False), (.66, True)):
        drive(o, sleep=value)
        w.step()
        check(f'default entry: output {value} {"sleeps" if asleep else "stays awake"}', o.sleeping == asleep)
    for value, asleep in ((.56, True), (.54, False)):
        drive(o, sleep=value)
        run(w, 6 if asleep else 1/30)
        check(f'default waking: output {value} {"keeps sleeping" if asleep else "wakes"}', o.sleeping == asleep)


def settings_page():
    from graphics.settings import FIELDS
    keys = {k for s, k, *_ in FIELDS if s == 'brain'}
    missing = set(R.RULES)-keys
    check('every rule is in the settings UI', not missing, str(missing))
    check('UI upper bounds match the rules',
          all(limit == R.RULES[k][2] for s, k, _, _, limit in FIELDS if s == 'brain' and k in R.RULES))


if __name__ == '__main__':
    rules()
    for hz in (10, 30, 60, 120):
        hysteresis(hz)
        damage(hz)
        accumulation(hz)
    fatigue_entry()
    predation()
    oxygen()
    vibration()
    contact()
    limits_and_death()
    exhaustion()
    shelter()
    settings_page()
    shipped_defaults()
    print('\nFAILED:', FAILED if FAILED else 'none')
    sys.exit(bool(FAILED))
