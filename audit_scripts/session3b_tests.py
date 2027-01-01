"""Controlled tests for the redesign session 3B mating rules. Writes only to a temp directory.

    python session3b_tests.py [old version-36 save, to check it is rejected]
"""
import copy
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True
import configuration
from main import create_world
from simulation import checkpoint, interventions, redesign as R
from simulation.mating import Mating, DEFAULTS, NO_SCENT, eligible, genetic_gap, trait_rows
from simulation.species import Survey
from simulation.world import Physiology

BASE = configuration.load()
BASE['evolution']['csv_auto'] = 0
FAILED = []
RATES = (10, 30, 60, 120)


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail else ''))
    if not ok:
        FAILED.append(name)


def still(o):
    """Zero weights: no turning or thrust, no attack, willingness 0.5, no sleep."""
    o.brain.hidden[:] = 0.
    o.brain.output[:] = 0.
    o.brain.feedback[:] = 0.


def ready(w, o):
    o.energy, o.willingness, o.oxygen, o.sleeping, o.born_tick, o.ready_tick = (
        o.body.capacity, 1., 1., False, 0, 0)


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
        o.x, o.y, o.heading = 500., 500., 0.
        ready(w, o)
    return w


def aligned(w):
    """Put the clock on a scent-sampling tick."""
    w.history.tick += (1-w.history.tick) % w.mating.period
    return w.history.tick


def run_steer(w, turn=.2, thrust=.4, dt=None):
    n = len(w.organisms)
    turns, thrusts, energy = np.full(n, turn), np.full(n, thrust), np.array([o.energy for o in w.organisms])
    w.mating.steer(w, turns, thrusts, energy, dt or 1/w.ticks_per_second)
    return turns, thrusts, energy


def pair(**evolution):
    """Receiver at the origin heading east, source 20 units to its left (+y)."""
    w = make(2, **evolution)
    a, b = w.organisms
    b.y = 520.
    aligned(w)
    return w, a, b


def expected_steer(a, turn=.2, thrust=.4, k=1.):
    _, ux, uy, _ = a.mate_scent
    error = math.remainder(math.atan2(uy, ux)-a.heading, math.tau)
    return ((1-k)*turn+k*max(-1., min(1., 3*error)), (1-k)*thrust+k*max(0., math.cos(error)))


def strengths():
    for pct in (0., 50., 100.):
        w, a, b = pair(instinct_pct=pct)
        turns, thrusts, _ = run_steer(w)
        want = expected_steer(a, k=pct/100)
        check(f'instinct {pct:g}%: turn and thrust follow the blend',
              math.isclose(turns[0], want[0], abs_tol=1e-12) and math.isclose(thrusts[0], want[1], abs_tol=1e-12),
              f'turn {turns[0]:+.4f} thrust {thrusts[0]:.4f}')
        if not pct:
            check('instinct 0%: outputs bit for bit untouched', turns.tolist() == [.2, .2] and thrusts.tolist() == [.4, .4])
        check(f'instinct {pct:g}%: neural scent unchanged', a.mate_scent[0] > 0 and a.mate_scent[3] == b.uid,
              f'strength {a.mate_scent[0]:.3f}')
    readings = []
    for pct in (0., 50., 100.):
        w, a, b = pair(instinct_pct=pct)
        run_steer(w)
        readings.append(w._sense(a)[0][w.extra_start:w.extra_start+3].tolist())
    check('brain scent inputs identical at 0, 50 and 100%', readings[0] == readings[1] == readings[2]
          and readings[0][R.SCENT] > 0 and readings[0][R.SCENT_LEFT] > 0, f'{np.round(readings[0], 3)}')
    for name, change in (('unwilling', lambda a: setattr(a, 'willingness', 0.)),
                         ('underfed', lambda a: setattr(a, 'energy', 5.)),
                         ('immature', lambda a: setattr(a, 'born_tick', 10**6)),
                         ('cooling', lambda a: setattr(a, 'ready_tick', 10**6))):
        w, a, b = pair(instinct_pct=100.)
        change(a)
        turns, thrusts, _ = run_steer(w)
        check(f'{name} receiver: perceives but is not steered',
              a.mate_scent[0] > 0 and turns[0] == .2 and thrusts[0] == .4)


def overrides():
    w, a, b = pair(instinct_pct=100.)
    cap = a.body.capacity
    cases = {'energy': (0, 'energy', [(.25*cap, 0.), (.35*cap, .5), (.45*cap, 1.), (.1*cap, 0.), (cap, 1.)]),
             'oxygen': (1, 'oxygen', [(.25, 0.), (.375, .5), (.5, 1.), (0., 0.), (1., 1.)]),
             'fatigue': (2, 'fatigue', [(0., 1.), (1.5, 1.), (1.75, .5), (2., 0.)]),
             'injury': (3, 'hurt', [(0., 1.), (.25, .5), (.5, 0.), (2., 0.)])}
    for name, (index, attribute, points) in cases.items():
        got = []
        for value, want in points:
            ready(w, a)
            a.fatigue = a.hurt = 0.
            setattr(a, attribute, value)
            factors = w.mating.override_factors(w, a)
            got.append(math.isclose(factors[index], want, abs_tol=1e-9)
                       and all(f == 1. for i, f in enumerate(factors) if i != index))
        check(f'{name} scale at its endpoints and midpoint, others 1', all(got), f'{got}')
    # Applied through steering. Energy below eligibility (40%) is never steered.
    for label, values, k in (('energy alone', dict(energy=.425*cap), .875), ('oxygen alone', dict(oxygen=.375), .5),
                             ('fatigue alone', dict(fatigue=1.75), .5), ('injury alone', dict(hurt=.25), .5),
                             ('all four together', dict(energy=.425*cap, oxygen=.375, fatigue=1.75, hurt=.25), .875/8),
                             ('one at zero', dict(fatigue=2.), 0.)):
        w, a, b = pair(instinct_pct=100.)
        for key, value in values.items():
            setattr(a, key, value)
        turns, thrusts, _ = run_steer(w)
        want = expected_steer(a, k=k)
        check(f'steering with {label}: weight {k:g}', a.mate_scent[0] > 0
              and math.isclose(turns[0], want[0], abs_tol=1e-12) and math.isclose(thrusts[0], want[1], abs_tol=1e-12))
        check(f'  neural scent survives {label}', a.mate_scent[3] == b.uid)
    w, a, b = pair(instinct_pct=50., instinct_fatigue_start=0., instinct_fatigue_stop=1.)
    a.fatigue = .25
    check('thresholds are configurable', math.isclose(w.mating.override_factors(w, a)[2], .75))
    w, a, b = pair(instinct_pct=50.)
    a.hurt = .25
    run_steer(w)
    weight, factors, reason = w.mating.instinct(w, a)
    check('inspector weight matches: 50% x injury 0.5', reason is None and math.isclose(weight, .25)
          and factors == (1., 1., 1., .5), f'{weight} {factors}')
    a.willingness = 0.
    check('inspector reason when off', w.mating.instinct(w, a)[::2] == (0., 'not willing'))
    for bad in (dict(instinct_energy_low_pct=50.), dict(instinct_oxygen_low_pct=50.), dict(instinct_fatigue_start=2.),
                dict(instinct_injury_stop=0.), dict(injury_half_life_s=0.), dict(scent_lifetime_s=0.),
                dict(scent_lifetime_s=61.), dict(scent_compatibility=2), dict(instinct_pct=101.)):
        try:
            Mating({**BASE['evolution'], **bad}, 30)
            check(f'invalid setting rejected: {bad}', False)
        except ValueError:
            check(f'invalid setting rejected: {bad}', True)


def injury():
    for hz in RATES:
        w = make(1, hz)
        o = w.organisms[0]
        still(o)
        o.hurt = .5
        for _ in range(5*hz):
            w.step()
        check(f'injury memory halves in 5 s at {hz} ticks/s', math.isclose(o.hurt, .25, rel_tol=1e-9), f'{o.hurt:.6f}')
        factor = w.mating.override_factors(w, o)[3]
        check(f'  injury scale recovers to 0.5 at {hz} ticks/s', math.isclose(factor, .5, rel_tol=1e-9))
        for _ in range(45*hz):
            w.step()
        check(f'  and is almost gone after 50 s at {hz} ticks/s', o.hurt < .001, f'{o.hurt:.5f}')
    w = make(2, 30, injury_half_life_s=1.)
    o = w.organisms[0]
    still(o)
    o.hurt = 1.
    for _ in range(30):
        w.step()
    check('injury half-life is configurable', math.isclose(o.hurt, .5, rel_tol=1e-9))
    # A real strike: the memory records exactly the health lost.
    w = make(2)
    a, b = w.organisms
    for o in w.organisms:
        still(o)
    a.brain.output[-1, 2] = 5.
    b.x = 505.
    w.evasion = 0.
    for _ in range(3):
        w.step()
    health = w.web.records[b.uid].health
    check('a strike adds its damage to the memory', health < 1. and math.isclose(b.hurt, 1-health, abs_tol=.01)
          and b.hurt > 0 and a.hurt == 0., f'lost {1-health:.4f} hurt {b.hurt:.4f}')


CONDITIONS = [('unwilling', lambda w, o: setattr(o, 'willingness', 0.)),
              ('undecided', lambda w, o: setattr(o, 'willingness', None)),
              ('low energy', lambda w, o: setattr(o, 'energy', 5.)),
              ('sleeping', lambda w, o: setattr(o, 'sleeping', True)),
              ('immature', lambda w, o: setattr(o, 'born_tick', 10**6)),
              ('cooling down', lambda w, o: setattr(o, 'ready_tick', 10**6)),
              ('no oxygen', lambda w, o: setattr(o, 'oxygen', 0.))]


def emission():
    for hz in RATES:
        w = make(1, hz)
        aligned(w)
        o = w.organisms[0]
        _, _, energy = run_steer(w)
        cost = (o.energy-energy[0])*hz
        check(f'eligible and willing: emits and pays 0.08/s at {hz} ticks/s',
              len(w.mating.puffs) == 1 and math.isclose(cost, .08, rel_tol=1e-9))
    for name, change in CONDITIONS:
        w = make(1)
        aligned(w)
        change(w, w.organisms[0])
        _, _, energy = run_steer(w)
        check(f'{name}: no pulse, no cost', not w.mating.puffs and energy[0] == w.organisms[0].energy)


def invalidation():
    for name, change in CONDITIONS+[('dead', lambda w, o: w.organisms.remove(o))]:
        w, a, b = pair(instinct_pct=100.)
        run_steer(w)
        before = a.mate_scent
        change(w, b)
        w.history.tick += 1             # No new search on this tick.
        turns, thrusts, _ = run_steer(w)
        check(f'source turns {name} between searches: no steering that tick',
              before[3] == b.uid and turns[0] == .2 and thrusts[0] == .4)
        aligned(w)
        run_steer(w)
        check(f'  next search rejects it ({name}); its old pulse is still present',
              a.mate_scent == NO_SCENT and any(p[1] == b.uid for p in w.mating.puffs))
    w, a, b = pair(instinct_pct=100.)
    run_steer(w)
    w.history.tick += 1
    b.willingness = 0.
    first = run_steer(w)[0][0]
    b.willingness = 1.
    second = run_steer(w)[0][0]
    check('steering resumes when the source qualifies again', first == .2 and second != .2)
    # Real death and real birth through step().
    w = make(2)
    a, b = w.organisms
    for o in w.organisms:
        still(o)
    b.y = 540.
    aligned(w)
    w.history.tick -= 1
    w.step()
    check('still creatures: brain willingness 0.5, both steered', a.mate_scent[3] == b.uid and b.mate_scent[3] == a.uid)
    b.energy = 1e-6
    w.step()
    turns, thrusts, _ = run_steer(w, 0., 0.)
    check('dead source: removed and not followed', b not in w.organisms and turns[0] == 0. and thrusts[0] == 0.)
    w = make(3, instinct_pct=100.)
    a, b, c = w.organisms
    for o in w.organisms:
        still(o)
    b.x = 502.
    c.y, c.energy = 560., 5.            # Receiver only.
    aligned(w)
    w.history.tick -= 1
    w.step()
    check('birth tick: one birth, parents\' pulses purged',
          w.history.births == 1 and not any(p[1] in (a.uid, b.uid) for p in w.mating.puffs))
    child = w.organisms[-1]
    check('newborn has no scent state, injury memory or eligibility',
          child.mate_scent == NO_SCENT and child.hurt == 0. and not eligible(w, child))
    turns, _, _ = run_steer(w, 0., 0.)
    check('parents are no longer steered or emitting', turns[0] == 0. and turns[1] == 0.
          and w.mating.emitting(w) == [])
    aligned(w)
    run_steer(w)
    check('receiver loses the parents\' trails at the next search', c.mate_scent == NO_SCENT)


def lifetime():
    for hz in RATES:
        for seconds in (2., 5.):
            w = make(1, hz, scent_lifetime_s=seconds)
            aligned(w)
            for _ in range(int(8*hz)):
                run_steer(w)
                w.history.tick += 1
            w.history.tick -= 1
            ages = [(w.history.tick-p[0])/hz for p in w.mating.puffs]
            period = w.mating.period/hz
            check(f'lifetime {seconds:g} s at {hz} ticks/s: oldest pulse just inside it',
                  seconds-2*period <= max(ages) < seconds+period, f'{len(ages)} pulses, oldest {max(ages):.3f} s')
    kept = []
    for age in (30, 59, 60, 90):
        w, a, b = pair()
        w.mating.puffs = [(w.history.tick-age, b.uid, b.x, b.y)]
        run_steer(w)
        kept.append(sum(p[0] == w.history.tick-age for p in w.mating.puffs))
    check('at 30 ticks/s pulses survive under 2 s and are dropped from 2 s', kept == [1, 1, 0, 0], f'{kept}')


def brute(w, limit_pct, filtered=True):
    """Exhaustive reference search over every pulse."""
    m, hz = w.mating, w.ticks_per_second
    sources = {o.uid: o for o in w.organisms if eligible(w, o) and m.willing(o)}
    peak = m.scent_rate*m.period/hz*m.scent_sensitivity
    initial = max(1., m.mate_distance)**2
    result, blocked = [], 0
    for o in w.organisms:
        best = (0., 0., 0., 0)
        for t, uid, px, py in m.puffs:
            if o.sleeping or uid == o.uid or uid not in sources:
                continue
            if filtered and genetic_gap(w, o, sources[uid]) > limit_pct:
                blocked += 1
                continue
            age = (w.history.tick-t)/hz
            var = initial+2*m.scent_diffusion*age
            dx = px-o.x-w.width*round((px-o.x)/w.width)
            dy = py-o.y-w.height*round((py-o.y)/w.height)
            d2 = dx*dx+dy*dy
            s = peak*initial/var*math.exp(-d2/(2*var))*2**(-age/m.scent_half_life)
            if d2 <= m.scent_range**2 and s > best[0]:
                best = (s, dx/max(math.sqrt(d2), 1e-12), dy/max(math.sqrt(d2), 1e-12), uid)
        if best[0] > R.SCENT_FLOOR:
            level = min(1., math.log(best[0]/R.SCENT_FLOOR)/math.log(peak/R.SCENT_FLOOR))
            result.append((level, *best[1:]))
        else:
            result.append(NO_SCENT)
    return result, blocked


def scattered(n=120, seed=5, spread=True, **evolution):
    rng = np.random.default_rng(seed)
    w = make(n, **evolution)
    hz = w.ticks_per_second
    for o in w.organisms:
        o.x, o.y = rng.uniform(0, w.width), rng.uniform(0, w.height)
        o.energy = o.body.capacity if rng.random() < .6 else 1.
        o.willingness = float(rng.random())
        o.sleeping = bool(rng.random() < .1)
        if spread:                       # Widen traits so some pairs are incompatible.
            o.swim, o.aquatic = float(rng.random()), float(rng.random())
    w.mating.puffs = sorted((w.history.tick-int(rng.integers(0, 2*hz)), o.uid, float(rng.uniform(0, w.width)),
                             float(rng.uniform(0, w.height))) for o in w.organisms for _ in range(6))
    return w


def compatibility():
    w = scattered(80)
    pop = w.organisms
    table = trait_rows(w, pop)
    gaps = np.array([[genetic_gap(w, a, b) for b in pop] for a in pop])
    for limit in (0., 5., float(np.median(gaps)), 25., 99.):
        w.mating.max_genetic_gap_pct = limit
        blocked = w.mating.incompatible(w, pop, pop)
        got = np.zeros((80, 80), bool) if blocked is None else blocked
        check(f'matrix equals genetic_gap at limit {limit:.2f}% ({int((gaps > limit).sum())} of 6400 blocked)',
              np.array_equal(got, gaps > limit))
    w.mating.max_genetic_gap_pct = 100.
    check('limit 100% blocks nothing', w.mating.incompatible(w, pop, pop) is None)
    w._physiology = Physiology(w)
    check('cached trait rows equal the direct ones', np.array_equal(w._physiology.trait_matrix, table),
          f'{table.shape}')
    for _ in range(3):
        w.step()
    check('cache follows the population', np.array_equal(w._physiology.trait_matrix,
                                                          trait_rows(w, [o for o in pop if o.uid in w._physiology.members])))
    limit = float(np.percentile(gaps, 30))
    for filtered in (1, 0):
        w = scattered(max_genetic_gap_pct=limit, scent_compatibility=filtered)
        want, blocked = brute(w, limit, bool(filtered))
        w.mating.sense_mates(w)
        worst = max(max(abs(x-y) for x, y in zip(e[:3], o.mate_scent[:3])) for e, o in zip(want, w.organisms))
        owners = sum(e[3] != o.mate_scent[3] for e, o in zip(want, w.organisms))
        found = sum(o.mate_scent[0] > 0 for o in w.organisms)
        check(f'search equals exhaustive search, filter {"on" if filtered else "off"}', worst < 1e-4 and not owners,
              f'{found} detections, {blocked} pulse pairs blocked, largest difference {worst:.1e}')
    # Neural perception and steering both respect the filter; reproduction rules do not depend on it.
    for filtered in (1, 0):
        w, a, b = pair(instinct_pct=100., max_genetic_gap_pct=1., scent_compatibility=filtered)
        a.swim, b.swim = 0., 1.
        turns, _, _ = run_steer(w)
        neural = w._sense(a)[0][w.extra_start]
        if filtered:
            check('filter on: incompatible scent not perceived or followed',
                  a.mate_scent == NO_SCENT and neural == 0. and turns[0] == .2)
        else:
            check('filter off: perceived and followed', neural > 0 and turns[0] != .2)
        b.y = 501.
        pairs = list(w.mating.pairs(w))
        check(f'filter {filtered}: incompatible neighbours still cannot reproduce', not pairs and w.mating.blocked == 1)
        a.swim = b.swim = .5
        w.mating.max_genetic_gap_pct = 100.
        check(f'filter {filtered}: compatible neighbours reproduce', len(list(w.mating.pairs(w))) == 1)


def tick_rates():
    weights, levels = [], []
    for hz in RATES:
        w = make(2, hz, instinct_pct=50.)
        a, b = w.organisms
        b.y = 520.
        a.fatigue, a.oxygen = 1.6, .4
        aligned(w)
        run_steer(w)
        weights.append(w.mating.instinct(w, a)[0])
        levels.append(a.mate_scent[0])
    check('applied weight identical at 10/30/60/120 ticks/s', max(weights)-min(weights) < 1e-12, f'{weights[0]:.4f}')
    check('fresh scent strength nearly independent of tick rate', max(levels)-min(levels) < .03,
          ' '.join(f'{v:.4f}' for v in levels))


def state(w):
    return ([(o.uid, o.x, o.y, o.heading, o.energy, o.oxygen, o.fatigue, o.sleeping, o.willingness, o.mate_scent,
              o.hurt, o.ready_tick, o.brain.hidden.tobytes()) for o in w.organisms],
            [tuple(p) for p in w.mating.puffs], w.mating.births, w.history.births, w.history.deaths, w.web.strikes)


def persistence(old):
    cfg = copy.deepcopy(BASE)
    cfg['evolution'].update(minimum_mating_age_s=1., instinct_pct=70., scent_compatibility=1, injury_half_life_s=4.)
    w = create_world(cfg)
    w.survey = Survey(w, cfg)
    for _ in range(300):
        w.step()
    w.organisms[0].hurt = .3
    scented = sum(o.mate_scent[0] > 0 for o in w.organisms)
    check('diagnostics count eligible, emitting and steered ticks',
          w.survey.diag.total['eligible_ticks'] >= w.survey.diag.total['emitter_ticks']
          >= w.survey.diag.total['steered_ticks'] > 0,
          ' '.join(f'{k} {w.survey.diag.total[k]:.0f}' for k in ('eligible_ticks', 'emitter_ticks', 'steered_ticks')))
    with tempfile.TemporaryDirectory() as folder:
        checkpoint.DIRECTORY = Path(folder)
        path = checkpoint.save(w, cfg, 1., title='three-b')
        loaded, cfg2, _ = checkpoint.load(path, create_world)
    check(f'save/reload identical ({scented} smelling, {len(w.mating.puffs)} pulses, {w.history.births} births)',
          state(loaded) == state(w) and scented > 0 and w.mating.puffs)
    check('settings survive the round trip', all(cfg2['evolution'][k] == cfg['evolution'][k] for k in DEFAULTS))
    for _ in range(900):
        w.step()
        loaded.step()
    check('reloaded world continues identically for 30 s', state(loaded) == state(w))
    if old:
        try:
            checkpoint.load(Path(old), create_world)
            check('version 36 save rejected', False)
        except ValueError as exc:
            check(f'version 36 save rejected: {exc}', True)
    # Live edits reach the running world.
    draft = copy.deepcopy(w.survey.config)
    changes = dict(instinct_pct=10., scent_lifetime_s=3., scent_compatibility=0, instinct_energy_low_pct=30.,
                   instinct_energy_full_pct=60., instinct_oxygen_low_pct=10., instinct_oxygen_full_pct=40.,
                   instinct_fatigue_start=1., instinct_fatigue_stop=1.8, instinct_injury_stop=.8,
                   injury_half_life_s=9.)
    draft['evolution'].update(changes)
    interventions.apply(w, draft)
    check('all new settings are live-editable', all(getattr(w.mating, k) == v for k, v in changes.items()))
    check('shipped defaults', all(BASE['evolution'][k] == DEFAULTS[k] for k in DEFAULTS if k.startswith(
        ('instinct', 'injury', 'scent_life', 'scent_compat'))) and BASE['evolution']['instinct_pct'] == 50.)
    factory = configuration.load(configuration.FACTORY)['evolution']
    check('factory defaults', factory['instinct_pct'] == 50. and factory['scent_lifetime_s'] == 2.)


if __name__ == '__main__':
    for test in (strengths, overrides, injury, emission, invalidation, lifetime, compatibility, tick_rates):
        print('--', test.__name__)
        test()
    print('-- persistence')
    persistence(sys.argv[1] if len(sys.argv) > 1 else None)
    print('\nFAILED:', FAILED if FAILED else 'none')
    sys.exit(bool(FAILED))
