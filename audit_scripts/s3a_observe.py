"""Instrumented run of evolved populations: target switching, pursuit candidates,
predation energy ledger, carcass fate, mating trails and creature state.

    python s3a_observe.py OUT_DIR SEC POP.evo [POP.evo ...]
    python s3a_observe.py --check POP.evo      (instrumented == uninstrumented)

Nothing in the simulation is changed: methods of one world instance are wrapped
and no random numbers are drawn by the instrumentation.
"""
import json
import math
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from s3a_common import *
from simulation import mating as M
from simulation.genetics import Genes

CLOSE = 30.  # "Close encounter": target within about three strike ranges.


class RecordingRng:
    def __init__(self, rng):
        self.rng, self.rolls = rng, []

    def random(self, *a):
        v = self.rng.random(*a)
        self.rolls.append(v)
        return v

    def __getattr__(self, name):
        return getattr(self.rng, name)


class Observer:
    def __init__(self, w):
        self.w = w
        self.hz = w.ticks_per_second
        self.n = Counter()          # Plain totals.
        self.samples = defaultdict(list)
        self.track = {}             # observer uid -> current target episode
        self.last_victim = {}       # attacker uid -> (tick, victim)
        self.victim_damage = Counter()
        self.dead_by_kill = set()
        self.carcasses = {}         # id(remains) -> info
        self.life = defaultdict(Counter)
        self.urge_now = {}
        web = w.web
        web.rng = RecordingRng(web.rng)
        resolve, feed, sample, decide = web.resolve, w._feed, w.mating.sample, w._decisions

        def _resolve(world, frame, urge, energy, oxygen, dt):
            self.resolve(resolve, world, frame, urge, energy, oxygen, dt)
        web.resolve = _resolve

        def _feed(positions=None):
            before = [o.energy for o in w.organisms]
            feed(positions)
            self.n['plant_gain'] += sum(o.energy-b for o, b in zip(w.organisms, before))
        w._feed = _feed

        def _sample(world, ready):
            sample(world, ready)
            self.trails(ready)
        w.mating.sample = _sample

    # ---- visibility of one particular neighbour, as neighbours.observe decides it
    def visibility(self, i, j, traits, cover):
        w = self.w
        a, b = w.organisms[i], w.organisms[j]
        dx, dy = wrapped(w, a.x, a.y, b.x, b.y)
        d = math.hypot(dx, dy)
        reach = traits.radius[i]*w.visibility(traits.night[i])
        if d > reach or reach <= 0:
            return d, 'range'
        if dx*math.cos(a.heading)+dy*math.sin(a.heading) < d*traits.view[i]-1e-10:
            return d, 'view'
        motion = min(1., math.hypot(b.vx, b.vy)/max(w.speed, 1.))
        if w.perception.vision and d > reach*min(1., math.sqrt(traits.size[j])*(1-w.perception.motion*(1-motion))):
            return d, 'faint'
        if w.shelter and cover[j] > 0:
            if not w.shelter.detected(w, np.array([i]), np.array([j]), np.array([cover[j]]), np.array([d]))[0]:
                return d, 'cover'
        return d, 'visible'

    def switching(self, frame, targets, urge):
        w = self.w
        pop, tick = w.organisms, w.history.tick
        index = {o.uid: i for i, o in enumerate(pop)}
        traits = frame.traits
        cover = w.shelter.strength[frame.cell] if w.shelter else None
        now = {pop[a].uid: (a, b, d) for a, b, d in targets}
        for i, o in enumerate(pop):
            if o.sleeping:
                self.track.pop(o.uid, None)
                continue
            self.n['awake_ticks'] += 1
            on = urge[i] > .12
            self.n['urge_ticks'] += int(on)
            cur = now.get(o.uid)
            prev = self.track.get(o.uid)
            uid = pop[cur[1]].uid if cur else None
            closeness = cur is not None and cur[2] <= CLOSE
            if closeness:
                self.n['close_ticks'] += 1
                self.n['close_urge_ticks'] += int(on)
            if prev and prev['uid'] != uid:
                was_close = prev['d'] <= CLOSE
                j = index.get(prev['uid'])
                if j is None:
                    why, dist = 'died', None
                else:
                    dist, why = self.visibility(i, j, traits, cover)
                    if why == 'visible':
                        why = 'closer_other'
                        if cur is None or cur[2] > dist+1e-6:
                            self.n['consistency_violations'] += 1
                if was_close:
                    kind = 'urge' if prev['urge_ticks']*2 > prev['ticks'] else 'calm'
                    self.n['switch_'+why] += 1
                    self.n['switched_to_' + ('none' if uid is None else 'other')] += 1
                    if uid is not None:
                        self.n['other_switch_'+why] += 1
                    self.n[f'switch_{kind}'] += 1
                    if prev['closing']*2 > prev['ticks']:
                        self.n['switch_while_approaching'] += 1
                        self.n['approach_switch_'+why] += 1
                    elif prev['receding']*2 > prev['ticks']:
                        self.n['switch_while_receding'] += 1
                self.finish(prev)
                back = (prev.get('before') == uid and uid is not None and prev['ticks'] <= self.hz//2)
                if back and was_close:
                    self.n['flicker_ABA'] += 1
                before = prev['uid']
                prev = None
            else:
                before = None
            if uid is None:
                self.track.pop(o.uid, None)
                continue
            b = pop[cur[1]]
            dx, dy = wrapped(w, o.x, o.y, b.x, b.y)
            d = cur[2]
            toward = (o.vx*dx+o.vy*dy)/max(d, 1e-9)
            if prev is None:
                prev = dict(uid=uid, ticks=0, urge_ticks=0, closing=0, receding=0, first=d,
                            best=d, before=before, struck=False, contact=False)
                self.track[o.uid] = prev
            speed = math.hypot(o.vx, o.vy)
            prev['ticks'] += 1
            prev['urge_ticks'] += int(on)
            prev['closing'] += int(speed > 5 and toward > .7*speed)
            prev['receding'] += int(speed > 5 and toward < -.3*speed)
            prev['d'] = d
            prev['best'] = min(prev['best'], d)
            g, v = o.body.genes, b.body.genes
            prev['contact'] |= d <= 4*(g.size+v.size)+2
        for key in [k for k in self.track if k not in index]:
            del self.track[key]

    def finish(self, e):
        """An episode: continuous selection of one neighbour by one awake observer."""
        secs = e['ticks']/self.hz
        self.n['episodes'] += 1
        self.n['episodes_1s'] += secs >= 1
        self.n['episodes_3s'] += secs >= 3
        if e['best'] <= CLOSE:
            self.samples['close_episode_s'].append(secs)
        # Pursuit candidate: started out of reach, 1 s or more, mostly heading at it.
        if secs >= 1 and e['first'] > 20:
            kind = 'urge' if e['urge_ticks']*2 > e['ticks'] else 'calm'
            self.n[f'long_{kind}'] += 1
            self.n[f'long_{kind}_approach'] += e['closing'] > .6*e['ticks']
            self.n[f'long_{kind}_reached'] += e['contact']

    def resolve(self, real, world, frame, urge, energy, oxygen, dt):
        w = self.w
        pop, tick = w.organisms, w.history.tick
        web = w.web
        targets = list(frame.targets) if getattr(frame, 'targets', None) is not None else []
        frame.targets = targets
        self.switching(frame, targets, urge)
        stats = [web.records[o.uid] for o in pop]
        strikes = [h.strikes for h in stats]
        gained = [h.gained for h in stats]
        scav = [h.scavenged for h in stats]
        before = {id(r): r.energy for r in web.remains}
        n_old = len(web.remains)
        old = list(web.remains)
        energy_before = energy.copy()
        web.rng.rolls = []
        real(world, frame, urge, energy, oxygen, dt)
        rolls = iter(web.rng.rolls)
        hz = self.hz
        for a, b, d in targets:
            h = stats[a]
            if h.strikes == strikes[a]:
                continue
            attacker, victim = pop[a], pop[b]
            g, v = attacker.body.genes, victim.body.genes
            evasion = 0. if victim.sleeping else w.evasion*v.agility
            hit = next(rolls) <= g.agility/(g.agility+evasion)
            cost = w.mouth.strike_cost(h.attack)
            damage = 0.
            if hit:
                damage = (w.mouth.damage*h.attack*g.muscle*g.size
                          / (v.size*w.armour.divisor(stats[b].armour)))
                self.samples['prevented_share'].append(1-1/w.armour.divisor(stats[b].armour))
            self.n['strikes'] += 1
            self.n['hits'] += hit
            self.n['strike_energy'] += cost
            self.n['damage'] += damage
            self.n['strike_fatigue'] += w.sleep_rules['strike_fatigue_seconds']/w.sleep_rules['fatigue_seconds']
            prior = self.last_victim.get(attacker.uid)
            if prior and tick-prior[0] <= 3*hz:
                self.n['followup_strikes'] += 1
                self.n['followup_same_victim'] += prior[1] == victim.uid
            self.last_victim[attacker.uid] = (tick, victim.uid)
            self.victim_damage[victim.uid] += damage
            self.life[attacker.uid]['strikes'] += 1
            self.life[victim.uid]['struck'] += 1
            self.life[victim.uid]['damage_taken'] += damage
            e = self.track.get(attacker.uid)
            if e and e['uid'] == victim.uid:
                self.samples['tracked_before_strike_s'].append(e['ticks']/hz)
                self.n['strike_after_1s_approach'] += e['ticks'] >= hz and e['closing'] > .6*e['ticks']
        # Wounded victims that fought back within this tick or earlier.
        for a, b, d in targets:
            if stats[a].strikes != strikes[a]:
                prior = self.last_victim.get(pop[b].uid)
                if prior and prior[1] == pop[a].uid and tick-prior[0] <= 3*hz:
                    self.n['retaliations'] += 1
        # Carcasses: consumption of old ones, then creation of new ones.
        now = {id(r) for r in web.remains}
        eaten = 0.
        bites = getattr(frame, 'bites', ())
        for i, h in enumerate(stats):
            if h.gained == gained[i]:
                continue
            gain = h.gained-gained[i]
            own = h.scavenged == scav[i]
            self.n['meat_gain_own' if own else 'meat_gain_other'] += gain
            self.life[pop[i].uid]['meat'] += gain
            bite = gain/(h.meat*w.meat_energy*(1-w.meat_processing))
            eaten += bite
            self.n['meat_wasted'] += bite-gain
            for _, k, j in bites:
                if k == i and j < n_old:
                    info = self.carcasses.get(id(old[j]))
                    if info and not info['eaten']:
                        info['eaten'] = True
                        self.samples['first_bite_s'].append((tick-info['tick'])/hz)
                        if info['killer']:
                            self.n['kill_carcass_eaten_by_'+('killer' if info['killer'] == pop[i].uid else 'other')] += 1
                    break
        self.n['carcass_eaten_energy'] += eaten
        new = [r for r in web.remains if id(r) not in before]
        meaty = np.array([web.records[o.uid].meat if o.uid in web.records else 0. for o in pop])
        x = np.array([o.x for o in pop])
        y = np.array([o.y for o in pop])
        for r in new:
            self.n['carcass_created_energy'] += r.energy
            self.n['carcasses'] += 1
            self.n['kill_carcasses'] += bool(r.killer)
            self.carcasses[id(r)] = dict(tick=tick, killer=r.killer, eaten=False)
            self.samples['carcass_energy_kill' if r.killer else 'carcass_energy_other'].append(r.energy)
            dx, dy = wrapped(w, r.x, r.y, x, y)
            self.samples['creatures_within_30_of_carcass'].append(int((np.hypot(dx, dy) <= 30).sum())-1)
        for i, o in enumerate(pop):
            h = stats[i]
            if h.health <= 0 and h.killer:
                self.dead_by_kill.add(o.uid)
                self.samples['kill_victim_energy'].append(max(0., float(energy_before[i])))
            if h.health <= 0 or energy[i] <= 0 or oxygen[i] <= 0:
                self.n['deaths'] += 1
                self.n['kill_deaths'] += h.health <= 0
        self.n['upkeep_attack'] += dt*w.mouth.jaw_upkeep*sum(h.attack**2 for h in stats)
        self.n['upkeep_armour'] += dt*sum(w.armour.cost(h.armour) for h in stats)
        self.n['upkeep_meat'] += dt*w.mouth.meat_upkeep*sum(h.meat**2 for h in stats)
        self.n['basal_reference'] += dt*float(frame.traits.basal.sum())

    def trails(self, ready):
        """Which pulse each steered creature is following, and its owner's state now."""
        w = self.w
        pop, tick, hz = w.organisms, w.history.tick, self.hz
        mating = w.mating
        if tick % (2*hz) < mating.period:
            for o in pop:
                if not o.sleeping:
                    speed = math.hypot(o.vx, o.vy)
                    self.samples['speed'].append(speed)
                    self.samples['fatigue'].append(o.fatigue)
                    self.samples['energy_frac'].append(o.energy/o.body.capacity)
        if not ready or not mating.puffs:
            return
        by_uid = {o.uid: o for o in pop}
        x, y = np.array([(o.x, o.y) for o in ready]).T
        uid = np.array([o.uid for o in ready])
        times, owner, px, py = np.asarray(mating.puffs, float).T
        initial = max(1., mating.mate_distance)**2
        age = (tick-times)/hz
        var = initial+2*mating.scent_diffusion*age
        dx, dy = wrapped(w, x[:, None], y[:, None], px[None, :], py[None, :])
        dist = dx*dx+dy*dy
        s = (mating.scent_rate*mating.period/hz*mating.scent_sensitivity*initial/var
             * np.exp(-dist/(2*var))*np.exp2(-age/mating.scent_half_life))
        s[(owner[None, :] == uid[:, None]) | (dist > mating.scent_range**2) | (s < .001)] = 0.
        pick = s.argmax(1)
        for i, o in enumerate(ready):
            self.n['member_samples'] += 1
            willing = mating.willing(o)
            self.n['member_willing'] += willing
            self.samples['m_energy_frac'].append(o.energy/o.body.capacity)
            self.samples['m_oxygen'].append(o.oxygen)
            self.samples['m_fatigue'].append(o.fatigue)
            h = w.web.records[o.uid]
            self.samples['m_health'].append(h.health)
            self.samples['m_pain'].append(o.pain)
            k = pick[i]
            if s[i, k] <= 0:
                continue
            self.n['followed'] += 1
            source = int(owner[k])
            other = by_uid.get(source)
            self.samples['trail_age_s'].append(float(age[k]))
            self.samples['trail_distance'].append(float(math.sqrt(dist[i, k])))
            if other is None:
                state = 'dead'
            elif other.sleeping:
                state = 'asleep'
            elif other.ready_tick > tick:
                state = 'cooldown'
            elif other.energy < other.body.threshold:
                state = 'underfed'
            elif not mating.willing(other):
                state = 'unwilling'
            else:
                state = 'valid'
                ox, oy = wrapped(w, px[k], py[k], other.x, other.y)
                err = math.hypot(ox, oy)
                self.samples['owner_moved'].append(err)
                tx, ty = wrapped(w, o.x, o.y, other.x, other.y)
                off = abs(math.remainder(math.atan2(dy[i, k], dx[i, k])-math.atan2(ty, tx), math.tau))
                self.samples['bearing_error_deg'].append(math.degrees(off))
            self.n['trail_'+state] += 1
            if other is not None and tick % hz < mating.period:
                gap = M.genetic_gap(w, o, other)
                self.n['gap_checked'] += 1
                self.n['gap_incompatible'] += gap > mating.max_genetic_gap_pct
                self.samples['gap'].append(gap)

    def report(self, seconds):
        w = self.w
        for e in list(self.track.values()):
            self.finish(e)
        killed_damage = sum(v for k, v in self.victim_damage.items() if k in self.dead_by_kill)
        self.n['damage_on_eventual_kills'] = killed_damage
        groups = {}
        for name, chosen in (('attackers', lambda c: c['strikes'] >= 3), ('non_attackers', lambda c: c['strikes'] == 0)):
            alive = {o.uid for o in w.organisms}
            rows = [self.life[u] for u in set(self.life) | alive if chosen(self.life.get(u, Counter()))]
            if rows:
                groups[name] = dict(n=len(rows), struck=float(np.mean([r['struck'] for r in rows])),
                                    damage_taken=float(np.mean([r['damage_taken'] for r in rows])),
                                    strikes=float(np.mean([r['strikes'] for r in rows])),
                                    meat=float(np.mean([r['meat'] for r in rows])))
        summary = {k: pct(v) for k, v in self.samples.items()}
        means = {k: float(np.mean(v)) for k, v in self.samples.items() if v}
        shares = {}
        for key, values, edges in (
                ('m_fatigue', self.samples['m_fatigue'], (.5, 1., 1.5, 1.99)),
                ('fatigue', self.samples['fatigue'], (.5, 1., 1.5, 1.99)),
                ('m_energy_frac', self.samples['m_energy_frac'], (.5, .6, .7)),
                ('m_health', self.samples['m_health'], (.5, .8, .999)),
                ('m_oxygen', self.samples['m_oxygen'], (.25, .5, .8))):
            a = np.array(values)
            if len(a):
                shares[key] = {str(e): float(np.mean(a > e)) for e in edges}
        recs = [w.web.records[o.uid] for o in w.organisms]
        return dict(seconds=seconds, alive=len(recs), births=w.history.births-self.births0,
                    traits={k: float(np.mean([getattr(h, k) for h in recs])) for k in ('attack', 'armour', 'meat')} if recs else None,
                    totals=dict(self.n), pct=summary, mean=means, shares=shares, groups=groups,
                    carcass_left=sum(r.energy for r in w.web.remains))


def run(job):
    out, seconds, path = job
    w, cfg = load(path)
    ob = Observer(w)
    ob.births0 = w.history.births
    for _ in range(seconds*w.ticks_per_second):
        w.step()
        if not w.organisms:
            break
    result = ob.report(seconds)
    name = Path(path).stem
    (Path(out)/f'obs-{name}.json').write_text(json.dumps(result))
    return name, result['alive'], result['totals'].get('strikes', 0)


if __name__ == '__main__':
    if sys.argv[1] == '--check':
        a, _ = load(sys.argv[2])
        b, _ = load(sys.argv[2])
        ob = Observer(b)
        for _ in range(900):
            a.step()
            b.step()
        print('identical' if digest(a) == digest(b) else 'DIFFERENT', dict(ob.n).get('strikes'))
    else:
        out, seconds = Path(sys.argv[1]).resolve(), int(sys.argv[2])
        out.mkdir(parents=True, exist_ok=True)
        jobs = [(str(out), seconds, str(Path(p).resolve())) for p in sys.argv[3:]]
        with ProcessPoolExecutor(min(len(jobs), 10)) as pool:
            for row in pool.map(run, jobs):
                print(*row, flush=True)
