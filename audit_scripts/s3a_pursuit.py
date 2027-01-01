"""Can the current sensory architecture support pursuit, and what would it pay?

    python s3a_pursuit.py chase
        Controlled mechanical test: one scripted hunter that reads only brain
        inputs 13-18, one scripted prey and optionally distractors.
    python s3a_pursuit.py hunt OUT_DIR SEC POP.evo [...]
        In evolved populations, 10% of creatures ("marked") are controlled by a
        script while everyone else keeps its brain. Arms:
          brain    marked creatures unchanged (reference)
          urge     own movement, attack always on
          chase    steer at the sensed neighbour and attack (inputs only)
          sticky   as chase, but the neighbour stays selected while visible
        Estimated costs of a hypothetical hunter, not evolved behaviour.

The script overrides the raw network outputs of chosen creatures in this process.
"""
import json
import math
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from s3a_common import *
from simulation import neighbours
from simulation.mating import Mating
from simulation.organism import Organism
from simulation.predation import Hunter


def chase_output(signals, rows, start, actions):
    """Turn towards and drive at the neighbour in inputs 13-18; attack always."""
    for i in rows:
        visible, f, left = signals[i, start], signals[i, start+1], signals[i, start+2]
        actions[i, 2] = 1.
        if visible:
            error = math.atan2(left, f)
            actions[i, 0] = max(-1., min(1., 3*error))
            actions[i, 1] = 1.


class Sticky:
    """Audit-only persistence: keep the previous neighbour while it stays visible.

    Replaces the winner of neighbours.observe by re-pointing frame.targets and
    inputs 13-18 / 109-110 for the marked observers only.
    """
    def __init__(self, w, marked):
        self.w, self.marked, self.last = w, marked, {}
        real = neighbours.observe

        def observe(world, signals, x, y, reach, c, s, selected, frame):
            real(world, signals, x, y, reach, c, s, selected, frame)
            if world is w and frame is not None:
                self.apply(signals, x, y, reach, c, s, frame)
        neighbours.observe = observe

    def apply(self, signals, x, y, reach, c, s, frame):
        w = self.w
        pop = w.organisms
        index = {o.uid: i for i, o in enumerate(pop)}
        targets = {a: (b, d) for a, b, d in (frame.targets if getattr(frame, 'targets', None) is not None else [])}
        traits = frame.traits
        for i, o in enumerate(pop):
            if o.uid not in self.marked:
                continue
            j = index.get(self.last.get(o.uid))
            if j is not None and j != i and (i not in targets or targets[i][0] != j):
                b = pop[j]
                dx, dy = wrapped(w, o.x, o.y, b.x, b.y)
                d = math.hypot(dx, dy)
                f = dx*c[i]+dy*s[i]
                motion = min(1., math.hypot(b.vx, b.vy)/w.speed)
                limit = reach[i]*min(1., math.sqrt(traits.size[j])*(1-w.perception.motion*(1-motion)))
                if 0 < d <= limit and f >= d*traits.view[i]:
                    left = dy*c[i]-dx*s[i]
                    size = traits.size
                    start = w.neighbour_start
                    speed = max(w.speed, 1.)
                    dvx, dvy = b.vx-o.vx, b.vy-o.vy
                    signals[i, start:start+6] = (
                        1., f/reach[i], left/reach[i], (size[j]-size[i])/(size[j]+size[i]),
                        math.tanh((dvx*c[i]+dvy*s[i])/speed), math.tanh((dvy*c[i]-dvx*s[i])/speed))
                    targets[i] = (j, d)
            if i in targets:
                self.last[o.uid] = pop[targets[i][0]].uid
            else:
                self.last.pop(o.uid, None)
        frame.targets = [(a, b, d) for a, (b, d) in sorted(targets.items())]


def instrument(w, marked, arm):
    stats = Counter()
    decide = w._decisions

    def _decisions(signals, *, advance=False):
        actions = decide(signals, advance=advance)
        if advance and arm != 'brain':
            actions = np.array(actions)
            rows = [i for i, o in enumerate(w.organisms) if o.uid in marked]
            if arm == 'urge':
                actions[rows, 2] = 1.
            else:
                chase_output(signals, rows, w.neighbour_start, actions)
        return actions
    w._decisions = _decisions
    if arm == 'sticky':
        Sticky(w, marked)

    web = w.web
    resolve = web.resolve

    def _resolve(world, frame, urge, energy, oxygen, dt):
        pop = world.organisms
        recs = [web.records[o.uid] for o in pop]
        before = [(h.strikes, h.kills, h.gained, h.scavenged, h.health) for h in recs]
        resolve(world, frame, urge, energy, oxygen, dt)
        for i, o in enumerate(pop):
            key = 'marked' if o.uid in marked else 'other'
            h = recs[i]
            strikes, kills, gained, scav, health = before[i]
            stats[key+'_seconds'] += dt
            stats[key+'_awake_s'] += dt*(not o.sleeping)
            stats[key+'_strikes'] += h.strikes-strikes
            stats[key+'_kills'] += h.kills-kills
            stats[key+'_strike_energy'] += (h.strikes-strikes)*world.mouth.strike_cost(h.attack)
            stats[key+'_meat'] += h.gained-gained
            stats[key+'_meat_own'] += (h.gained-gained)-(h.scavenged-scav)
            if h.health < health-1e-9:
                stats[key+'_damage_taken'] += health-h.health
            if h.health <= 0 or energy[i] <= 0 or oxygen[i] <= 0:
                stats[key+'_deaths'] += 1
                stats[key+'_killed'] += h.health <= 0
        motion = world.rest
    web.resolve = _resolve

    feed = w._feed

    def _feed(positions=None):
        before = [o.energy for o in w.organisms]
        feed(positions)
        for o, b in zip(w.organisms, before):
            stats[('marked' if o.uid in marked else 'other')+'_plant'] += o.energy-b
    w._feed = _feed

    spend = w.mating.steer

    def _steer(world, turn, thrust, energy, dt):
        spend(world, turn, thrust, energy, dt)
        for i, o in enumerate(world.organisms):
            key = 'marked' if o.uid in marked else 'other'
            stats[key+'_thrust'] += thrust[i]*dt
            stats[key+'_move_energy'] += thrust[i]*o.body.movement*dt
            stats[key+'_basal_energy'] += o.body.basal*dt
    w.mating.steer = _steer
    birth = w.mating.birth

    def _birth(world, a, b):
        for p in (a, b):
            stats[('marked' if p.uid in marked else 'other')+'_births'] += 1
        return birth(world, a, b)
    w.mating.birth = _birth
    return stats


def hunt_job(job):
    out, seconds, path, arm, meat = job
    w, _ = load(path)
    # Hypothetical hunters: a fixed tenth of the population by identity.
    chosen = sorted(o.uid for o in w.organisms)[::10]
    marked = set(chosen)
    if meat is not None:
        for uid in marked:
            w.web.records[uid].meat = meat
            w.web.records[uid].attack = .5
        w._physiology = None
    stats = instrument(w, marked, arm)
    for _ in range(seconds*w.ticks_per_second):
        w.step()
        if not w.organisms:
            break
    name = f'hunt-{Path(path).stem}-{arm}-{"own" if meat is None else int(meat*100)}'
    (Path(out)/(name+'.json')).write_text(json.dumps(dict(arm=arm, meat=meat, marked=len(marked), stats=dict(stats))))
    return name, round(stats['marked_kills']), round(stats['marked_strikes'])


def scripted_world():
    """An empty arena with uniform terrain features off, for mechanical chases."""
    w, cfg = fresh(42)
    w.food, w.food_rate, w.max_food = [], 0, 0
    w.shelter = None
    return w


def chase(prey_speed, distractors, sticky, gap=40., seconds=30, seed=0):
    rng = np.random.default_rng(seed)
    w, _ = fresh(42)
    w.food, w.food_rate, w.max_food = [], 0, 0
    keep = w.organisms[:2+distractors]
    w.organisms = keep
    base = keep[0].body.genes._replace(size=1., muscle=1., senses=1., vision=1., agility=1., aspect=1.,
                                       tail=.5, fins=.5, metabolism=1.)
    for o in keep:
        o.body = w.genetics.express(base, w)
        o.energy, o.night_trait, o.swim, o.aquatic = o.body.capacity, 1., .5, .5
    # Every system stays on, so the input layout is unchanged.
    w.memory.align(keep)
    for o in keep:
        o.oxygen = 1.
    w.daylight.update = lambda tick: None
    w.daylight.light = w.daylight.visibility = 1.
    # Inputs for the removed systems simply stay zero.
    w._brain_cache = None
    hunter, prey = keep[0], keep[1]
    hunter.x, hunter.y, hunter.heading = 700., 500., 0.
    prey.x, prey.y, prey.heading = 700.+gap, 500., float(rng.uniform(-.5, .5))
    for o in keep[2:]:
        o.x = 700.+float(rng.uniform(0, 150))
        o.y = 500.+float(rng.uniform(-80, 80))
        o.heading = float(rng.uniform(0, math.tau))
    for o in keep:
        w.web.records[o.uid] = Hunter(attack=.5, armour=.18, meat=.3)
    turns = rng.uniform(-.25, .25, (seconds*w.ticks_per_second//30+1, len(keep)))

    def _decisions(signals, *, advance=False):
        actions = np.zeros((len(w.organisms), w.organisms[0].brain.output.shape[1]))
        actions[:, -1] = -1.  # Never sleep.
        second = w.history.tick//w.ticks_per_second
        for i, o in enumerate(w.organisms):
            if o.uid == hunter.uid:
                chase_output(signals, [i], w.neighbour_start, actions)
            else:
                column = 1 if o.uid == prey.uid else 0
                actions[i, 0] = turns[second, i]
                actions[i, 1] = 2*(prey_speed if o.uid == prey.uid else .5)-1
                actions[i, 2] = -1.
            actions[i, 3] = -1.
        return actions
    w._decisions = _decisions
    real_observe = neighbours.observe
    if sticky:
        Sticky(w, {hunter.uid})
    targets = []
    resolve = w.web.resolve

    def _resolve(world, frame, urge, energy, oxygen, dt):
        frame.targets = list(frame.targets) if getattr(frame, 'targets', None) is not None else []
        for a, b, d in frame.targets:
            if world.organisms[a].uid == hunter.uid:
                targets.append(world.organisms[b].uid)
        resolve(world, frame, urge, energy, oxygen, dt)
    w.web.resolve = _resolve
    first_strike = kill_at = None
    try:
        for tick in range(seconds*w.ticks_per_second):
            w.step()
            h = w.web.records[hunter.uid]
            if first_strike is None and h.strikes:
                first_strike = tick/w.ticks_per_second
            if prey not in w.organisms:
                kill_at = tick/w.ticks_per_second
                break
    finally:
        neighbours.observe = real_observe
    h = w.web.records[hunter.uid]
    changes = sum(a != b for a, b in zip(targets, targets[1:]))
    return dict(killed=kill_at is not None, kill_s=kill_at, first_strike_s=first_strike, strikes=h.strikes,
                on_prey=float(np.mean([t == prey.uid for t in targets])) if targets else 0.,
                seen=len(targets)/(tick+1), changes=changes)


if __name__ == '__main__':
    if sys.argv[1] == 'chase':
        print('prey_speed distractors sticky | kill% kill_s strikes target_on_prey seen switches (20 trials)')
        for speed in (.5, .8, 1.):
            for distractors in (0, 3, 10):
                for sticky in (False, True):
                    if sticky and not distractors:
                        continue
                    r = [chase(speed, distractors, sticky, seed=k) for k in range(20)]
                    kills = [x['kill_s'] for x in r if x['killed']]
                    print(f'{speed:4} {distractors:3} {int(sticky)} | {100*len(kills)/20:3.0f} '
                          f'{np.median(kills) if kills else float("nan"):5.1f} '
                          f'{np.mean([x["strikes"] for x in r]):5.1f} {np.mean([x["on_prey"] for x in r]):.2f} '
                          f'{np.mean([x["seen"] for x in r]):.2f} {np.mean([x["changes"] for x in r]):6.1f}')
    else:
        out, seconds = Path(sys.argv[2]).resolve(), int(sys.argv[3])
        out.mkdir(parents=True, exist_ok=True)
        jobs = [(str(out), seconds, str(Path(p).resolve()), arm, meat)
                for p in sys.argv[4:] for arm in ('brain', 'urge', 'chase', 'sticky') for meat in (None, 1.)]
        with ProcessPoolExecutor(min(len(jobs), 20)) as pool:
            for row in pool.map(hunt_job, jobs):
                print(*row, flush=True)
