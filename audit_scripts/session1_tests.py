"""Controlled tests for the redesign session 1 brain inputs. Writes nothing to the project."""
import copy
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import configuration
from main import create_world
from simulation import redesign as R
from simulation.world import TickData, Physiology

BASE = configuration.load()
FAILED = []


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail else ''))
    if not ok:
        FAILED.append(name)


def make(n=2, hz=30, **evolution):
    cfg = copy.deepcopy(BASE)
    cfg['organisms']['initial_population'] = n
    cfg['world']['ticks_per_second'] = hz
    cfg['evolution'].update(evolution)
    w = create_world(cfg)
    w.history.tick = 250*hz          # Past maturity for every founder.
    w.daylight.update(w.history.tick)
    w.shelter.strength[:] = 0.
    w.food = []
    for o in w.organisms:
        o.x, o.y, o.heading, o.night_trait = 500., 500., 0., 1.
    return w


def read(w, o):
    """Inspector path: one organism."""
    return w._sense(o)[0][w.extra_start:w.extra_start+R.WIDTH]


def tick_read(w):
    """Simulation path: everyone, with shared measurements."""
    w._physiology = Physiology(w)
    frame = TickData()
    frame.sightings = []
    return w._sense(frame=frame)[:, w.extra_start:w.extra_start+R.WIDTH]


def layout():
    w = make()
    brain = w.organisms[0].brain
    check('116 inputs, oxygen still at 105', (w.inputs, w.extra_start, w.oxygen_input, w.vision_start) == (116, 106, 105, 56),
          f'{w.inputs} {w.extra_start} {w.oxygen_input} {w.vision_start}')
    check('hidden matrix 117 rows, 5 outputs', brain.hidden.shape[0] == 117 and brain.output.shape[1] == 5,
          f'{brain.hidden.shape} {brain.output.shape}')
    block = np.concatenate([o.brain.hidden[106:116].ravel() for o in make(100).organisms])
    check('new weights follow N(0, 0.18)', abs(block.mean()) < .01 and abs(block.std()-.18) < .01,
          f'mean {block.mean():+.4f} std {block.std():.4f}')


def cover():
    w = make(1)
    o = w.organisms[0]
    rows, cols = w.shelter.strength.shape
    ys = (np.arange(rows)+.5)/w.shelter.sy
    for heading in (0., math.pi):
        for side, keep in (('+y', ys > 505), ('-y', ys < 495)):
            o.heading = heading
            w.shelter.strength[:] = 0.
            w.shelter.strength[keep] = 1.
            on_left = (side == '+y') == (heading == 0.)
            expected = [1., 0.] if on_left else [0., 1.]
            got = [read(w, o)[R.COVER_LEFT], read(w, o)[R.COVER_RIGHT]]
            tick = tick_read(w)[0, [R.COVER_LEFT, R.COVER_RIGHT]]
            check(f'cover at {side}, heading {heading:.2f}', got == expected and tick.tolist() == expected,
                  f'L/R {got}')


def controlled(hz, aquatic, oxygen, wet=True):
    """One motionless-decision creature: zero weights give constant actions."""
    w = make(1, hz)
    o = w.organisms[0]
    o.brain.hidden[:] = 0.
    o.brain.output[:] = 0.
    o.brain.feedback[:] = 0.
    ys, xs = np.nonzero(w.terrain.elevation < -.1 if wet else w.terrain.elevation > .1)
    k = len(ys)//2
    o.x, o.y = (xs[k]+.5)/w.terrain.x_scale, (ys[k]+.5)/w.terrain.y_scale
    o.aquatic, o.oxygen = aquatic, oxygen
    return w, o


def oxygen():
    for name, aquatic, start, sign in (('rising', 1., .5, 1), ('falling', 0., .5, -1), ('stable when full', 1., 1., 0)):
        values, ok = [], True
        for hz in (10, 30, 60, 120):
            w, o = controlled(hz, aquatic, start)
            w.step()
            change = (o.oxygen-start)*hz
            ok &= math.isclose(o.oxygen_trend, max(-1, min(1, R.OXYGEN_GAIN*change)), abs_tol=1e-9)
            ok &= np.sign(o.oxygen_trend) == sign
            ok &= read(w, o)[R.TREND] == o.oxygen_trend == tick_read(w)[0, R.TREND]
            values.append(o.oxygen_trend)
        check(f'oxygen {name}: value is 20 x change/s and reaches the input', ok, f'{values[1]:+.4f}')
        check(f'oxygen {name}: same at 10/30/60/120 ticks/s', max(values)-min(values) < 1e-3,
              ' '.join(f'{v:+.5f}' for v in values))
    graded = []
    for aquatic in (.35, .45, .55, .65):
        values = []
        for hz in (10, 30, 120):
            w, o = controlled(hz, aquatic, .5)
            w.step()
            values.append(o.oxygen_trend)
        check(f'oxygen mid-range uptake {aquatic}: tick-rate independent', max(values)-min(values) < 1e-3,
              f'{values[1]:+.4f}')
        graded.append(values[1])
    check('ordinary changes stay distinct and inside the cap',
          all(a < b for a, b in zip(graded, graded[1:])) and max(map(abs, graded)) < 1.,
          ' '.join(f'{v:+.3f}' for v in graded))
    w = make(1)
    check('newborn/founder trend is 0', w.organisms[0].oxygen_trend == 0. and read(w, w.organisms[0])[R.TREND] == 0.)


def threat():
    w = make(2)
    a, b = w.organisms
    record = w.web.records[b.uid]
    record.attack, record.armour = .9, .8
    b.x = 520.
    seen = read(w, a)
    check('visible neighbour: jaw and armour', (seen[R.JAW], seen[R.ARMOUR]) == (.9, .8), f'{seen[R.JAW]} {seen[R.ARMOUR]}')
    check('same on the simulation path', tick_read(w)[0, [R.JAW, R.ARMOUR]].tolist() == [.9, .8])
    b.x = 480.                       # Behind a 180-degree view.
    hidden = read(w, a)
    check('neighbour behind: both 0', (hidden[R.JAW], hidden[R.ARMOUR]) == (0., 0.))
    b.x = 900.
    check('neighbour out of range: both 0', tick_read(w)[0, [R.JAW, R.ARMOUR]].tolist() == [0., 0.])
    w = make(3)
    a, b, c = w.organisms
    b.x, c.x = 560., 520.
    w.web.records[b.uid].attack = .2
    w.web.records[c.uid].attack = .7
    signals = w._sense(a)[0]
    check('uses the nearest visible neighbour already selected', signals[w.extra_start+R.JAW] == .7
          and math.isclose(signals[w.neighbour_start+1], 20./(a.body.range*w.visibility(1.))))


def scent_world(**evolution):
    w = make(2, **evolution)
    receiver, source = w.organisms
    receiver.energy, source.energy = 10., source.body.capacity     # Receiver is not eligible.
    source.willingness = 1.
    source.x, source.y = 500., 520.
    w.mating.puffs = [(w.history.tick, source.uid, source.x, source.y)]
    return w, receiver, source


def scent():
    def run(change=None):
        w, a, b = scent_world()
        if change:
            change(w, a, b)
        w.mating.sense_mates(w)
        return w, a, b, read(w, a)

    w, a, b, v = run()
    check('ineligible but awake receiver smells an eligible, willing source',
          v[R.SCENT] > 0 and v[R.SCENT_LEFT] > 0 and abs(v[R.SCENT_FORWARD]) < 1e-5,
          f'strength {v[R.SCENT]:.3f} fwd {v[R.SCENT_FORWARD]:+.3f} left {v[R.SCENT_LEFT]:+.3f}')
    check('simulation path matches', np.allclose(tick_read(w)[0, :3], v[:3], rtol=0, atol=1e-6))
    a.heading = math.pi/2
    turned = read(w, a)
    check('direction follows heading between scent samples',
          math.isclose(turned[R.SCENT_FORWARD], v[R.SCENT], rel_tol=1e-5) and abs(turned[R.SCENT_LEFT]) < 1e-5)
    young = w.history.tick
    cases = [('unwilling', lambda w, a, b: setattr(b, 'willingness', 0.)),
             ('undecided', lambda w, a, b: setattr(b, 'willingness', None)),
             ('low energy', lambda w, a, b: setattr(b, 'energy', 1.)),
             ('sleeping source', lambda w, a, b: setattr(b, 'sleeping', True)),
             ('cooling down', lambda w, a, b: setattr(b, 'ready_tick', young+100)),
             ('juvenile', lambda w, a, b: setattr(b, 'born_tick', young)),
             ('dead owner', lambda w, a, b: w.mating.puffs.__setitem__(0, (young, 999, 500., 520.))),
             ('sleeping receiver', lambda w, a, b: setattr(a, 'sleeping', True))]
    for name, change in cases:
        v = run(change)[3]
        check(f'no scent: {name}', not v[:3].any(), f'{v[:3]}')

    def own(w, a, b):
        a.energy, a.willingness = a.body.capacity, 1.
        w.mating.puffs = [(w.history.tick, a.uid, 500., 520.)]
    v = run(own)[3]
    check('own scent ignored', not v[:3].any())

    def stale(w, a, b):
        w.mating.puffs = [(w.history.tick-90, b.uid, 500., 520.)]
    check('older plume reads weaker', run(stale)[3][R.SCENT] < run()[3][R.SCENT])
    w, a, b = scent_world()
    b.x, b.y = 500., 500.
    w.mating.puffs = [(w.history.tick, b.uid, 500., 500.)]
    w.mating.sense_mates(w)
    check('fresh plume at distance 0 reads exactly 1', math.isclose(read(w, a)[R.SCENT], 1., abs_tol=1e-5))


def brute_force():
    """The early-stopping search must equal an exhaustive one."""
    rng = np.random.default_rng(5)
    w = make(120)
    m, hz = w.mating, w.ticks_per_second
    for o in w.organisms:
        o.x, o.y = rng.uniform(0, w.width), rng.uniform(0, w.height)
        o.energy = o.body.capacity if rng.random() < .6 else 1.
        o.willingness = float(rng.random())
        o.sleeping = bool(rng.random() < .1)
    ready = [o for o in w.organisms]
    m.puffs = sorted((w.history.tick-int(rng.integers(0, 12*hz)), o.uid, float(rng.uniform(0, w.width)),
                      float(rng.uniform(0, w.height))) for o in ready for _ in range(6))
    m.sense_mates(w)
    from simulation.mating import eligible
    good = {o.uid for o in w.organisms if eligible(w, o) and m.willing(o)}
    peak = m.scent_rate*m.period/hz*m.scent_sensitivity
    initial = max(1., m.mate_distance)**2
    worst, found = 0., 0
    for o in w.organisms:
        best = (0., 0., 0.)
        for t, uid, px, py in m.puffs:
            if o.sleeping or uid == o.uid or uid not in good:
                continue
            age = (w.history.tick-t)/hz
            var = initial+2*m.scent_diffusion*age
            dx = px-o.x-w.width*round((px-o.x)/w.width)
            dy = py-o.y-w.height*round((py-o.y)/w.height)
            d2 = dx*dx+dy*dy
            s = peak*initial/var*math.exp(-d2/(2*var))*2**(-age/m.scent_half_life)
            if d2 <= m.scent_range**2 and s > best[0]:
                best = (s, dx/max(math.sqrt(d2), 1e-12), dy/max(math.sqrt(d2), 1e-12))
        if best[0] > R.SCENT_FLOOR:
            found += 1
            expected = (min(1., math.log(best[0]/R.SCENT_FLOOR)/math.log(peak/R.SCENT_FLOOR)), *best[1:])
        else:
            expected = (0., 0., 0.)
        worst = max(worst, max(abs(x-y) for x, y in zip(expected, o.mate_scent)))
    check('scent search equals exhaustive search (120 creatures, 720 pulses)', worst < 1e-4,
          f'{found} detections, largest difference {worst:.1e}')


def own_traits():
    w = make(3)
    for o, (aquatic, swim) in zip(w.organisms, ((0., 1.), (.25, .75), (1., 0.))):
        o.aquatic, o.swim = aquatic, swim
    both = tick_read(w)[:, [R.AQUATIC, R.SWIM]].tolist()
    check('own aquatic and swim, simulation path', both == [[0., 1.], [.25, .75], [1., 0.]], f'{both}')
    check('own aquatic and swim, inspector path', read(w, w.organisms[1])[[R.AQUATIC, R.SWIM]].tolist() == [.25, .75])


if __name__ == '__main__':
    for test in (layout, cover, oxygen, threat, scent, brute_force, own_traits):
        print('--', test.__name__)
        test()
    print('\nFAILED:', FAILED if FAILED else 'none')
    sys.exit(bool(FAILED))
