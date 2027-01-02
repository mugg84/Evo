"""Can creatures find their way out of a medium they cannot breathe in?

Diagnostics only: no mechanics change. Controllers replace turn and thrust, or hide
inputs from the brain, inside this process. Physiology always reads the real values.

    navigation_audit.py geometry                     terrain only, no simulation
    navigation_audit.py check                        short self-test of this script
    navigation_audit.py cohort OUT [--save FILE] [--seeds 1 2 3] [--seconds 200]
    navigation_audit.py natural OUT [--save FILE] [--seeds 1 2 3] [--seconds 300]

cohort: creatures start at 75% oxygen in the wrong medium, births off. Every arm starts
from the identical state. natural: an unmodified world, with each episode of falling
oxygen followed to its end.
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
sys.dont_write_bytecode = True

import numpy as np

from respiration_audit import Tap, config, create_world, demand  # Importing it also lowers process priority.
from simulation import checkpoint, redesign
from simulation.landscape import Landscape, water_distance

ONSET = .75          # Oxygen at which an episode starts.
SAFE_SECONDS = 1.    # Continuous time in a breathable medium that counts as escaped.
REACH = 400          # Largest distance measured, in terrain cells.
EXTRACTIONS = (0., .2, .35, .45)
ARMS = ('brain', 'random', 'ideal', 'no_oxygen_inputs', 'no_oxygen_or_uptake', 'no_instinct',
        'no_sleep', 'asleep', 'asleep_wake50')  # Saved worlds add founder_brains.
NATURAL_ARMS = ('brain', 'no_oxygen_inputs', 'no_instinct', 'no_sleep', 'early_wake')
NIGHT_TICKS = 9750   # Moves the 09:00 start to 22:00.


def distance_fields(terrain):
    """Distance in world units from every cell to the nearest water and nearest land."""
    water = terrain.elevation < 0
    unit = terrain.width/water.shape[1]
    return {True: water_distance(water, REACH)*unit, False: water_distance(~water, REACH)*unit}


def lookup(field, terrain, x, y):
    rows, cols = field.shape
    return field[(np.floor(np.asarray(y)*terrain.y_scale).astype(int)) % rows,
                 (np.floor(np.asarray(x)*terrain.x_scale).astype(int)) % cols]


def bearing(field, terrain, o, radius=12.):
    """Direction that most reduces the distance to the target medium."""
    angles = np.linspace(0, math.tau, 32, endpoint=False)
    for step in (radius, 4*radius, 16*radius):
        values = lookup(field, terrain, o.x+step*np.cos(angles), o.y+step*np.sin(angles))
        if values.min() < values.max():
            break
    return float(angles[values.argmin()])


def capability(w, o):
    """Full-thrust speed, turn rate and movement cost here, as World._advance computes them."""
    g = w.genetics
    body = o.body
    wet = bool(w.terrain.in_water(o.x, o.y))
    speed = body.speed if body else w.speed
    turn = body.turn if body else w.max_turn
    movement = body.movement if body else w.movement_rate
    if w.mobility:
        cell = w.mobility.cell(o)
        speed *= w.mobility.drag[cell]*(1+.8*(o.swim-.5)*w.mobility.preference[cell])
        movement *= w.mobility.cost[cell]
    if g and g.appendages:
        speed *= (1+g.tail_boost*body.genes.tail)*(1-g.fin_drag*body.genes.fins)
        movement *= 1+g.tail_cost*body.genes.tail
        if w.mobility and wet:
            movement *= 1-g.fin_saving*body.genes.fins
            turn *= 1+g.fin_turn*body.genes.fins
    if g and w.mobility and g.trade['water_shape_extra'] and wet:
        shape = body.genes.aspect**g.trade['water_shape_extra']
        speed, turn = speed*shape, turn/shape
    return float(speed), float(turn), float(movement)


class Tracker:
    """Follow every episode of falling oxygen to escape, recovery or death."""

    def __init__(self, w, fields, ids=None):
        self.w, self.fields, self.ids = w, fields, ids
        self.open, self.closed = {}, []
        self.records, self.targets = {}, {}
        self.thrust = {}
        self.rate, self.extraction = {}, {}

    def start(self, o):
        w = self.w
        wet = bool(w.terrain.in_water(o.x, o.y))
        here = o.aquatic if wet else 1-o.aquatic
        rate = self.rate.get(o.uid, 1.16)  # Founder median before the first tick.
        speed, turn, movement = capability(w, o)
        full = rate + (1-self.thrust.get(o.uid, .5))*movement
        drain = demand(full)-2*here
        if drain <= 0:
            return
        target = not wet
        there = o.aquatic if target else 1-o.aquatic
        field = self.fields[target]
        distance = float(lookup(field, w.terrain, o.x, o.y))
        exists = 2*there >= demand(full)
        error = abs(math.remainder(bearing(field, w.terrain, o)-o.heading, math.tau)) if exists else 0.
        need = error/max(turn, 1e-9)+distance/max(speed, 1e-9) if exists and speed > 0 else math.inf
        have = o.oxygen*12/drain
        self.records[o.uid] = w.lineage.records[o.uid]
        extra = dict(night=bool(w.daylight and w.daylight.light < .5), asleep_ticks=0, was=o.sleeping,
                     woke_oxygen=None, woke_avoidable=None)
        self.targets[o.uid] = target
        self.open[o.uid] = dict(
            uid=o.uid, tick=w.history.tick, target=target, wet=wet, extraction=round(here, 3),
            aquatic=round(o.aquatic, 3), swim=round(o.swim, 3), oxygen=o.oxygen, asleep=o.sleeping,
            distance=distance, need_s=None if math.isinf(need) else need, have_s=have,
            avoidable=bool(need <= have), safe_ticks=0, towards=0., away=0., path=0.,
            closest=distance, previous=distance, x=o.x, y=o.y, lowest=o.oxygen, **extra)

    def wake(self, o, e):
        """Could the escape still have been made when the creature woke?"""
        e['woke_oxygen'] = o.oxygen
        speed, turn, movement = capability(self.w, o)
        drain = demand(self.rate.get(o.uid, .7)+movement)-2*(o.aquatic if e['wet'] else 1-o.aquatic)
        field = self.fields[e['target']]
        distance = float(lookup(field, self.w.terrain, o.x, o.y))
        error = abs(math.remainder(bearing(field, self.w.terrain, o)-o.heading, math.tau))
        need = error/max(turn, 1e-9)+distance/max(speed, 1e-9)
        e['woke_avoidable'] = bool(drain <= 0 or need <= o.oxygen*12/drain)

    def end(self, uid, outcome):
        e = self.open.pop(uid)
        for key in ('safe_ticks', 'previous', 'x', 'y', 'was'):
            del e[key]
        e['outcome'] = outcome
        e['seconds'] = (self.w.history.tick-e['tick'])/self.w.ticks_per_second
        self.closed.append(e)

    def after_step(self):
        w = self.w
        alive = {o.uid: o for o in w.organisms}
        for uid in [u for u in self.open if u not in alive]:
            self.open[uid]['end_oxygen'] = 0. if self.records[uid].hypoxia else None
            self.end(uid, 'suffocated' if self.records[uid].hypoxia else 'other_death')
        for uid, o in alive.items():
            e = self.open.get(uid)
            if e is None:
                if (self.ids is None and o.oxygen < ONSET and o.oxygen_trend < 0):
                    self.start(o)
                continue
            d = float(lookup(self.fields[e['target']], w.terrain, o.x, o.y))
            change = e['previous']-d
            e['towards'] += max(0., change)
            e['away'] += max(0., -change)
            e['closest'] = min(e['closest'], d)
            e['previous'] = d
            dx = math.remainder(o.x-e['x'], w.width)
            dy = math.remainder(o.y-e['y'], w.height)
            e['path'] += math.hypot(dx, dy)
            e['x'], e['y'] = o.x, o.y
            e['lowest'] = min(e['lowest'], o.oxygen)
            e['end_oxygen'], e['end_distance'] = o.oxygen, d
            wet = bool(w.terrain.in_water(o.x, o.y))
            e['asleep_ticks'] += o.sleeping
            if e['was'] and not o.sleeping and e['woke_oxygen'] is None:
                self.wake(o, e)
            e['was'] = o.sleeping
            safe = 2*(o.aquatic if wet else 1-o.aquatic) >= demand(self.rate.get(uid, 1.16))
            e['safe_ticks'] = e['safe_ticks']+1 if wet == e['target'] and safe else 0
            if e['safe_ticks'] >= SAFE_SECONDS*w.ticks_per_second:
                self.end(uid, 'escaped')
            elif self.ids is None and o.oxygen >= ONSET and o.oxygen_trend >= 0 and wet == e['wet']:
                self.end(uid, 'recovered_in_place')

    def finish(self):
        for uid in list(self.open):
            self.end(uid, 'unfinished')


def control(w, arm, tracker, seed):
    """Install one arm. Returns nothing; changes only this world object."""
    rng = np.random.default_rng([seed, 9001])
    held = {}
    real_steer = w.mating.steer

    def steer(world, turn, thrust, energy, dt):
        real_steer(world, turn, thrust, energy, dt)
        for i, o in enumerate(world.organisms):
            if tracker.ids is not None and o.uid in tracker.ids and arm in ('random', 'ideal'):
                if arm == 'random':
                    if (world.history.tick-1) % world.ticks_per_second == 0 or o.uid not in held:
                        held[o.uid] = rng.uniform(-1, 1), rng.uniform(0, 1)
                    turn[i], thrust[i] = held[o.uid]
                else:
                    target = tracker.targets.get(o.uid, bool(world.terrain.in_water(o.x, o.y)))
                    field = tracker.fields[target]
                    if float(lookup(field, world.terrain, o.x, o.y)) == 0:
                        turn[i], thrust[i] = 0., 0.
                    else:
                        error = math.remainder(bearing(field, world.terrain, o)-o.heading, math.tau)
                        turn[i] = max(-1., min(1., 3*error))
                        thrust[i] = max(0., math.cos(error))
            tracker.thrust[o.uid] = float(thrust[i])
    w.mating.steer = steer

    if arm.startswith('no_oxygen'):
        real = w._decisions

        def decisions(signals, *, advance=False):
            seen = signals.copy()
            seen[:, w.oxygen_input] = 1.
            seen[:, w.extra_start+redesign.TREND] = 0.
            if arm == 'no_oxygen_or_uptake':
                seen[:, w.extra_start+redesign.AQUATIC] = .5
            return real(seen, advance=advance)
        w._decisions = decisions
    if arm == 'no_instinct':
        w.mating.instinct_pct = 0.
    if arm in ('early_wake', 'asleep_wake50'):  # A live setting, not a mechanics change.
        w.sleep_rules = dict(w.sleep_rules, wake_oxygen_pct=50., resume_oxygen_pct=60.)
    if arm == 'founder_brains':
        fresh = create_world(config('mixed', seed)).organisms
        for i, o in enumerate(w.organisms):
            o.brain = fresh[i % len(fresh)].brain


def step(w, tracker, tap):
    ids = [o.uid for o in w.organisms]
    w.step()
    # The oxygen update saw the creatures alive at the start of the tick, in that order.
    if hasattr(tap, 'rate') and len(tap.rate) == len(ids):
        tracker.rate.update(zip(ids, tap.rate.tolist()))
        tracker.extraction.update(zip(ids, tap.extraction.tolist()))
    tracker.after_step()


def never_sleep(o):
    o.sleeping, o.wake_until = False, 10**12


def set_night(w):
    w.daylight.start -= NIGHT_TICKS
    w.daylight.update(w.history.tick)


def build(seed, save, population, terrain='mixed'):
    if save:
        w, _, _ = checkpoint.load(save, create_world)
        vars(w).pop('survey_state', None)
        return w
    return create_world(config(terrain, seed, organisms=dict(initial_population=population),
                               evolution=dict(minimum_mating_age_s=0., cooldown_seconds=10.)))


def place(w, seed, own_uptake):
    """Put every creature in the medium it breathes worse, identically for every arm."""
    rng = np.random.default_rng([seed, 9000])
    water = w.terrain.elevation < 0
    cells = {True: np.argwhere(water), False: np.argwhere(~water)}
    unit = w.terrain.width/water.shape[1]
    for i, o in enumerate(w.organisms):
        if own_uptake:
            wet = o.aquatic < .5
        else:
            wet = bool(i % 2)
            e = EXTRACTIONS[i//2 % len(EXTRACTIONS)]
            o.aquatic = w.lineage.records[o.uid].aquatic = e if wet else 1-e
        row, col = cells[wet][rng.integers(len(cells[wet]))]
        o.x, o.y = (col+rng.random())*unit, (row+rng.random())*unit
        o.oxygen, o.oxygen_trend, o.oxygen_lock, o.sleeping = ONSET, 0., False, False
    w._physiology = None


def cohort(seed, arm, seconds, save=None, own_uptake=False, population=200, night=False, terrain='mixed'):
    w = build(seed, save, population, terrain)
    if night:
        set_night(w)
    w.mating.pairs = lambda world: []  # No births; mate steering still works.
    place(w, seed, own_uptake)
    tracker = Tracker(w, distance_fields(w.terrain), ids={o.uid for o in w.organisms})
    for o in w.organisms:
        if arm.startswith('asleep'):
            o.sleeping, o.sleep_tick, o.wake_until = True, w.history.tick, 0
        elif arm in ('random', 'ideal', 'no_sleep'):
            never_sleep(o)  # These controllers never sleep.
        tracker.start(o)
    records = [w.lineage.records[o.uid] for o in w.organisms]
    control(w, arm, tracker, seed)
    limit = int(seconds*w.ticks_per_second)
    with Tap() as tap:
        for _ in range(limit):
            if not tracker.open or not w.organisms:
                break
            step(w, tracker, tap)
    tracker.finish()
    # Includes any who escaped once and suffocated after going back.
    return tracker.closed, dict(population=len(records), suffocated=sum(r.hypoxia for r in records))


def natural(seed, arm, seconds, save=None):
    w = build(seed, save, 300) if save else create_world(config('mixed', seed))
    tracker = Tracker(w, distance_fields(w.terrain))
    control(w, arm, tracker, seed)
    births = w.history.births
    oxygen = w.survey.diag.total if w.survey else None
    everyone = {}
    with Tap() as tap:
        for tick in range(int(seconds*w.ticks_per_second)):
            if tick % 30 == 0:
                for o in w.organisms:
                    everyone.setdefault(o.uid, w.lineage.records[o.uid])
                    if arm == 'no_sleep':
                        never_sleep(o)
            step(w, tracker, tap)
    tracker.finish()
    return tracker.closed, dict(population=len(everyone), births=w.history.births-births,
                                deaths=sum(u not in w.lineage.living for u in everyone),
                                suffocated=sum(getattr(r, 'hypoxia', False) for r in everyone.values()),
                                alive=len(w.organisms))


def summarise(episodes):
    out = {}
    for e in episodes:
        share = min(e['aquatic'], 1-e['aquatic'])
        kind = 'specialist' if share <= .2 else 'moderate' if share < .4 else 'generalist'
        for key in ('all', f"{'water' if e['wet'] else 'land'} uptake {e['extraction']:.2f}", kind,
                    f"{'aquatic' if e['aquatic'] > .5 else 'terrestrial'} {kind}",
                    'night' if e['night'] else 'day',
                    'asleep at start' if e['asleep'] else 'awake at start'):
            out.setdefault(key, []).append(e)
    table = {}
    for key, group in sorted(out.items()):
        dead = [e for e in group if e['outcome'] == 'suffocated']
        escaped = [e for e in group if e['outcome'] == 'escaped']
        median = lambda values: round(float(np.median(values)), 1) if values else None
        table[key] = dict(
            episodes=len(group), escaped=len(escaped), suffocated=len(dead),
            other=len(group)-len(escaped)-len(dead),
            suffocated_avoidable=sum(e['avoidable'] for e in dead),
            suffocated_unavoidable=sum(not e['avoidable'] for e in dead),
            start_distance=median([e['distance'] for e in group]),
            towards=median([e['towards'] for e in group]), away=median([e['away'] for e in group]),
            net_approach=median([e['distance']-e.get('end_distance', e['distance']) for e in group]),
            end_oxygen=median([100*e['end_oxygen'] for e in group if e.get('end_oxygen') is not None]),
            escape_estimate_s=median([e['need_s'] for e in group if e['need_s'] is not None]),
            escape_taken_s=median([e['seconds'] for e in escaped]),
            suffocated_after_sleeping=sum(e['asleep_ticks'] > 0 for e in dead),
            lost_while_asleep=sum(e['avoidable'] and e['asleep_ticks'] > 0 and e['woke_avoidable'] is not True
                                  for e in dead),
            wake_oxygen=median([100*e['woke_oxygen'] for e in group if e['woke_oxygen'] is not None]))
    return table


def geometry():
    """How far the other medium is, and what the existing senses can tell about it."""
    angles = np.linspace(0, math.tau, 16, endpoint=False)
    for feature in (250, 1200):
        for seed in (1, 2, 3):
            cfg = config('mixed', seed)
            terrain = Landscape(1400, 1000, dict(cfg['terrain'], feature_size=feature))
            fields = distance_fields(terrain)
            rng = np.random.default_rng(seed)
            x, y = rng.uniform(0, 1400, 20000), rng.uniform(0, 1000, 20000)
            wet = lookup(terrain.elevation, terrain, x, y) < 0
            for medium in (True, False):
                px, py = x[wet == medium], y[wet == medium]
                d = lookup(fields[not medium], terrain, px, py)
                seen = np.mean([(lookup(terrain.elevation, terrain, px+55*math.cos(a),
                                        py+55*math.sin(a)) < 0) != medium for a in angles])
                # Direction of the elevation slope against the true direction to safety.
                z = lambda dx, dy: lookup(terrain.elevation, terrain, px+dx, py+dy)
                h = 27.5
                sign = 1 if medium else -1  # Water creatures climb; land creatures descend.
                slope = np.arctan2(sign*(z(0, h)-z(0, -h)), sign*(z(h, 0)-z(-h, 0)))
                values = np.stack([lookup(fields[not medium], terrain, px+h*math.cos(a),
                                          py+h*math.sin(a)) for a in angles])
                error = np.abs(np.remainder(slope-angles[values.argmin(0)]+math.pi, math.tau)-math.pi)
                useful = values.min(0) < values.max(0)
                q = np.percentile(d, (50, 90, 99))
                print(f"feature {feature} seed {seed} in {'water' if medium else 'land '}: "
                      f"distance q50/90/99 {q[0]:.0f}/{q[1]:.0f}/{q[2]:.0f}  within 55: {np.mean(d <= 55):.0%}  "
                      f"within 110: {np.mean(d <= 110):.0%}  depth probe sees it: {seen:.0%}  "
                      f"slope within 45deg: {np.mean(error[useful] <= math.pi/4):.0%}  "
                      f"within 90deg: {np.mean(error[useful] <= math.pi/2):.0%}")


def check():
    """Small and quick: the predicted speed, and that every arm runs and classifies."""
    w = build(1, None, 16)
    w.mating.pairs = lambda world: []
    place(w, 1, False)
    o = w.organisms[0]
    tracker = Tracker(w, distance_fields(w.terrain), ids={o.uid})
    real = w.mating.steer

    def full(world, turn, thrust, energy, dt):
        real(world, turn, thrust, energy, dt)
        turn[0], thrust[0] = 0., 1.
    w.mating.steer = full
    w.interactions = False  # No body contact pushing it off its path.
    predicted = capability(w, o)[0]
    x, y = o.x, o.y
    w.step()
    moved = math.hypot(math.remainder(o.x-x, w.width), math.remainder(o.y-y, w.height))*w.ticks_per_second
    print('speed predicted', round(predicted, 3), 'measured', round(moved, 3),
          'PASS' if abs(predicted-moved) < .02*predicted else 'FAIL')
    for arm in ('brain', 'no_oxygen_inputs', 'no_oxygen_or_uptake'):
        w = build(1, None, 16)
        control(w, arm, Tracker(w, None), 1)
        signals = w._sense()
        changed = signals.copy()
        changed[:, w.oxygen_input], changed[:, w.extra_start+redesign.TREND] = .1, -1.
        uptake = signals.copy()
        uptake[:, w.extra_start+redesign.AQUATIC] = 0.
        seen = [not np.array_equal(w._decisions(signals), w._decisions(s)) for s in (changed, uptake)]
        want = [arm == 'brain', arm != 'no_oxygen_or_uptake']
        print(f'{arm:20} brain reacts to oxygen/uptake: {seen}', 'PASS' if seen == want else 'FAIL')
    for arm in ARMS:
        began = time.perf_counter()
        episodes, _ = cohort(1, arm, 2., population=16)
        print(f'{arm:20} episodes {len(episodes):2}  outcomes '
              f"{ {k: sum(e['outcome'] == k for e in episodes) for k in sorted({e['outcome'] for e in episodes})} }"
              f'  {time.perf_counter()-began:.1f} s')
    print('natural', len(natural(1, 'brain', 2.)[0]), 'episodes in 2 s (none expected)')
    w = build(1, None, 4)
    set_night(w)
    print('night start', w.daylight.label, 'PASS' if w.daylight.light < .1 else 'FAIL')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('geometry', 'check', 'cohort', 'natural'))
    parser.add_argument('out', nargs='?')
    parser.add_argument('--save')
    parser.add_argument('--seeds', type=int, nargs='+', default=(1, 2, 3))
    parser.add_argument('--seconds', type=float)
    parser.add_argument('--night', action='store_true', help='start the cohort at 22:00')
    parser.add_argument('--terrain', default='mixed', help='founder terrain: mixed or regions')
    parser.add_argument('--arms', nargs='+')
    parser.add_argument('--own-uptake', action='store_true', help='keep the saved creatures\' uptake')
    args = parser.parse_args()
    if args.mode in ('geometry', 'check'):
        return globals()[args.mode]()
    if not args.out:
        parser.error('an output folder is required')
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    source = Path(args.save).stem if args.save else f'founders-{args.terrain}'
    arms = args.arms or (NATURAL_ARMS if args.mode == 'natural' else
                         ARMS+('founder_brains',) if args.save else ARMS)
    if args.save and args.mode == 'natural':
        args.seeds = args.seeds[:1]  # A saved world replays identically.
    for seed in args.seeds:
        for arm in arms:
            tail = ("_own" if args.own_uptake else "")+("_night" if args.night else "")
            path = out/f'{args.mode}_{source}_{arm}_{seed}{tail}.json'
            if path.exists():
                continue
            began = time.perf_counter()
            if args.mode == 'cohort':
                episodes, totals = cohort(seed, arm, args.seconds or 200, args.save, args.own_uptake,
                                          night=args.night, terrain=args.terrain)
            else:
                episodes, totals = natural(seed, arm, args.seconds or 600, args.save)
            result = dict(summary=summarise(episodes), totals=totals, episodes=episodes)
            path.with_suffix('.tmp').write_text(json.dumps(result))
            path.with_suffix('.tmp').replace(path)  # An interrupted run leaves no half file.
            row = result['summary'].get('all', {})
            print(path.name, f'{time.perf_counter()-began:.0f}s', totals,
                  {k: row.get(k) for k in ('episodes', 'escaped', 'suffocated')}, flush=True)


if __name__ == '__main__':
    main()
