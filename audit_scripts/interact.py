"""Audit A4: creature-to-creature interactions. Headless and read-only; overrides live in this process only.

Run from the repository root with the project environment:
    .venv\\Scripts\\python.exe audit_scripts\\interact.py --check   5 s: instrumentation must not change the run
    .venv\\Scripts\\python.exe audit_scripts\\interact.py           30 runs: 2 saves x 3 arms x 5 seeds, 240 s
    .venv\\Scripts\\python.exe audit_scripts\\interact.py --report  print tables from the saved results

Arms
    base       nothing changed
    blind      a random half of the creatures gets all creature inputs to the brain zeroed
    noinstinct mate-scent steering weight set to 0 (scent cost and mating unchanged)

In 'base' the same half-split is recorded but not applied, so it is an A/A noise control.
"""
import json
import math
import os
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from common import saves
from simulation import checkpoint
from simulation.mating import genetic_gap, eligible
from profile_evolution import create_world
import numpy as np

SEEDS = (1, 2, 3, 4, 5)
SAVES = ('17-54-19', '13-32-45')
ARMS = ('base', 'blind', 'noinstinct')
SECONDS = 240
OUTPUT = Path(tempfile.gettempdir()) / 'audit_a4.json'
TRIGGER = .12


def setup(save, seed):
    path = next(p for p in saves() if save in p)
    w = checkpoint.load(Path(path), create_world)[0]
    w.survey = None                                   # never write reports
    w.rng = np.random.default_rng([seed, 9001])
    w.supply.rng = np.random.default_rng([seed, 9002])
    w.web.rng = np.random.default_rng([seed, 9003])
    w.evolution_rng = np.random.default_rng([seed, 9004])
    sun, update = w.daylight, w.daylight.update

    def daylight(tick):
        update(tick)
        sun.light, sun.visibility = 1., 1.
    sun.update = daylight
    daylight(w.history.tick)
    return w


def creature_inputs(w):
    """Brain inputs that carry information about other creatures (pain excluded)."""
    ns, v, k, m = w.neighbour_start, w.vision_start, w.sense_start, w.memory_input
    return (list(range(ns, ns + 6)) + [v + 7 * i + j for i in range(7) for j in (4, 5, 6)]
            + list(range(k + 1, k + 5)) + list(range(m + 12, m + 15)))


def wrapped(d, size):
    return d - size * np.rint(d / size)


def scent_sources(w, members):
    """Owner of the strongest scent puff for each member (same formula as Mating.sample)."""
    mating = w.mating
    if not members or not mating.puffs:
        return {}
    tick, hz = w.history.tick, w.ticks_per_second
    times, owner, px, py = np.asarray(mating.puffs, float).T
    x, y = np.array([(o.x, o.y) for o in members]).T
    uid = np.array([o.uid for o in members])
    initial = max(1., mating.mate_distance) ** 2
    age = (tick - times) / hz
    var = initial + 2 * mating.scent_diffusion * age
    peak = (mating.scent_rate * mating.period / hz * mating.scent_sensitivity * initial / var
            * np.exp2(-age / mating.scent_half_life))
    result = {}
    for start in range(0, len(members), 32):
        part = slice(start, start + 32)
        dist = wrapped(px - x[part, None], w.width) ** 2 + wrapped(py - y[part, None], w.height) ** 2
        strength = peak * np.exp(-dist / (2 * var))
        strength[(owner == uid[part, None]) | (dist > mating.scent_range ** 2) | (strength < .001)] = 0.
        best = strength.argmax(1)
        for n, j in enumerate(best):
            if strength[n, j] > 0:
                result[int(uid[start + n])] = int(owner[j])
    return result


def run(job):
    save, arm, seed, seconds = job[:4]
    instrumented = len(job) < 5 or job[4]
    w = setup(save, seed)
    hz = w.ticks_per_second
    ticks = int(seconds * hz)
    if arm == 'noinstinct':
        w.mating.instinct_pct = 0.
    total = Counter()
    group_cache = {}

    def group(uid):
        if uid not in group_cache:
            group_cache[uid] = int(np.random.default_rng([seed, 9500, uid]).integers(2))
        return group_cache[uid]

    start_n, start_births = len(w.organisms), w.history.births
    if not instrumented:
        for _ in range(ticks):
            w.step()
        return state_digest(w)

    hidden_inputs = creature_inputs(w)
    now = {}
    inner_sense, inner_decide = w._sense, w._decisions
    inner_steer, inner_resolve, inner_pairs = w.mating.steer, w.web.resolve, w.mating.pairs

    def sense(selected=None, frame=None):
        signals = inner_sense(selected, frame)
        if frame is not None:
            pop = list(w.organisms)
            uid = np.array([o.uid for o in pop])
            now.update(pop=pop, uid=uid, frame=frame, signals=signals,
                       g=np.array([group(int(u)) for u in uid]),
                       x=np.array([o.x for o in pop]), y=np.array([o.y for o in pop]),
                       heading=np.array([o.heading for o in pop]))
        return signals

    def decide(signals, *, advance=False):
        if not advance:
            return inner_decide(signals, advance=False)
        zeroed = signals.copy()
        zeroed[:, hidden_inputs] = 0.
        other = inner_decide(zeroed, advance=False)     # both passes start from the same recurrent state
        full = inner_decide(signals, advance=False)
        used = signals
        if arm == 'blind':
            used = signals.copy()
            rows = np.flatnonzero(now['g'] == 1)
            used[np.ix_(rows, hidden_inputs)] = 0.
        now.update(full=full, zeroed=other)
        return inner_decide(used, advance=True)
    w._sense, w._decisions = sense, decide

    # ---- mating: what the scent instinct does to the neural command ----
    source = {}                                          # uid -> owner of the plume it is following

    def steer(world, turn, thrust, energy, dt):
        pop, tick = now['pop'], world.history.tick
        before = turn.copy()
        adult = tick - world.mating.maturity_ticks
        members = [(i, o) for i, o in enumerate(pop)
                   if not o.sleeping and o.born_tick <= adult and o.ready_tick <= tick and o.energy > 0
                   and o.oxygen > 0 and o.energy >= o.body.threshold]
        inner_steer(world, turn, thrust, energy, dt)
        is_member = np.zeros(len(pop), bool)
        is_member[[i for i, _ in members]] = True
        steered = np.array([is_member[i] and world.mating.bearing.get(o.uid) is not None
                            for i, o in enumerate(pop)])
        now.update(member=is_member, steered=steered, neural_turn=before, final_turn=turn.copy())
        if (tick - 1) % world.mating.period:
            return
        found = scent_sources(world, [o for _, o in members])
        source.update(found)
        alive = {o.uid: o for o in pop}
        for i, o in members:
            total['eligible_samples'] += 1
            willing = world.mating.willing(o)
            total['eligible_willing'] += willing
            if o.uid not in found:
                continue
            total['followed_samples'] += 1
            total['followed_self_unwilling'] += not willing
            target = alive.get(found[o.uid])
            if target is None:
                total['followed_target_dead'] += 1
                continue
            total['followed_target_unwilling'] += not world.mating.willing(target)
            total['followed_target_ineligible'] += not eligible(world, target)
            total['followed_target_incompatible'] += genetic_gap(world, o, target) > world.mating.max_genetic_gap_pct
            total['followed_both_ready_compatible'] += (willing and world.mating.willing(target)
                and eligible(world, target) and genetic_gap(world, o, target) <= world.mating.max_genetic_gap_pct)
    w.mating.steer = steer

    def pairs(world):
        blocked = world.mating.blocked
        for a, b in inner_pairs(world):
            total['births_events'] += 1
            total['birth_partner_followed_other'] += (source.get(a.uid) == b.uid) + (source.get(b.uid) == a.uid)
            for o in (a, b):
                total[f'g{group(o.uid)}_births_as_parent'] += 1
            yield a, b
        total['blocked_checks'] += world.mating.blocked - blocked
    w.mating.pairs = pairs

    # ---- encounters, detection and predation ----
    touching, last_seen, pending = set(), {}, []

    def resolve(world, frame, urge, energy, oxygen, dt):
        pop, uid, g, tick = now['pop'], now['uid'], now['g'], world.history.tick
        n = len(pop)
        frame.targets = targets = list(getattr(frame, 'targets', ()))
        traits = world._physiology
        size, x, y, heading = traits.size, now['x'], now['y'], now['heading']
        dx = wrapped(x[None, :] - x[:, None], world.width)
        dy = wrapped(y[None, :] - y[:, None], world.height)
        dist = np.hypot(dx, dy)
        limit = 4. * (size[:, None] + size[None, :]) + 2.
        near = dist <= limit
        np.fill_diagonal(near, False)
        awake = ~np.array([o.sleeping for o in pop])
        records = [world.web.records[int(u)] for u in uid]
        member = now['member']

        for side in (0, 1):
            total[f'g{side}_ticks'] += int((g == side).sum())
            total[f'g{side}_awake_ticks'] += int((awake & (g == side)).sum())
        total['eligible_ticks'] += int(member.sum())
        total['steered_ticks'] += int(now['steered'].sum())

        neural, final = now['neural_turn'], now['final_turn']
        steered = now['steered']
        total['steer_abs_change'] += float(np.abs(final - neural)[steered].sum())
        total['steer_reversed'] += int(np.count_nonzero(steered & (np.abs(neural) > .1) & (neural * final < 0)))
        total['steer_neural_over_01'] += int(np.count_nonzero(steered & (np.abs(neural) > .1)))

        # contact onsets: did the creature have this neighbour in sight during the previous second?
        ids = uid.tolist()
        current = set()
        for i, j in zip(*np.nonzero(near)):
            key = (ids[i], ids[j])
            current.add(key)
            if key not in touching:
                side = g[i]
                total[f'g{side}_contacts'] += 1
                seen = last_seen.get(key)
                total[f'g{side}_contacts_seen_before'] += seen is not None and 0 < tick - seen[1] <= hz
                total[f'g{side}_contacts_steered'] += bool(steered[i])
        touching.clear()
        touching.update(current)

        # visual target (nearest visible neighbour): onset events and steering probes
        full, zeroed = now['full'], now['zeroed']
        rows = np.array([a for a, _, _ in targets], int)
        cols = np.array([b for _, b, _ in targets], int)
        if rows.size:
            d = dist[rows, cols]
            left = dy[rows, cols] * np.cos(heading[rows]) - dx[rows, cols] * np.sin(heading[rows])
            rel = (size[cols] - size[rows]) / (size[cols] + size[rows])
            attack = np.array([records[j].attack for j in cols])
            apart = d > limit[rows, cols]
            toward = (full[rows, 0] - zeroed[rows, 0]) * np.sign(left)
            raw = full[rows, 0] * np.sign(left)
            classes = {'all': np.ones(rows.size, bool), 'smaller': rel < -.05, 'similar': np.abs(rel) <= .05,
                       'larger': rel > .05, 'weak_jaws': attack < .25, 'strong_jaws': attack >= .5}
            use = apart & awake[rows]
            for name, mask in classes.items():
                k = use & mask
                total[f'probe_{name}_n'] += int(k.sum())
                total[f'probe_{name}_toward'] += float(toward[k].sum())
                total[f'probe_{name}_toward_sq'] += float((toward[k] ** 2).sum())
                total[f'probe_{name}_raw_toward'] += float(raw[k].sum())
                total[f'probe_{name}_dthrust'] += float((full[rows, 1] - zeroed[rows, 1])[k].sum())

            # attack urge with and without creature information
            ready = np.array([records[i].ready <= tick for i in rows])
            for name, mask in (('contact', ~apart), ('apart', apart)):
                k = mask & awake[rows]
                total[f'urge_{name}_n'] += int(k.sum())
                total[f'urge_{name}_on'] += int(np.count_nonzero(full[rows, 2][k] > TRIGGER))
                total[f'urge_{name}_on_blind'] += int(np.count_nonzero(zeroed[rows, 2][k] > TRIGGER))
            for i, j, is_apart, r in zip(rows.tolist(), cols.tolist(), apart.tolist(), rel.tolist()):
                key = (ids[i], ids[j])
                seen = last_seen.get(key)
                if is_apart and awake[i] and (seen is None or tick - seen[1] > 2 * hz):
                    pending.append(dict(key=key, t=tick, d=float(dist[i, j]), g=int(g[i]), rel=r,
                                        jaws=records[j].attack, urge=bool(urge[i] > TRIGGER),
                                        steered=bool(steered[i]), reached=False))
                last_seen[key] = (ids[i], tick)

            opportunity = rows[(~apart) & ready & awake[rows]]
            for i in opportunity:
                total[f'g{g[i]}_opportunities'] += 1

        # follow-up of sightings, 2 s later
        where = {u: i for i, u in enumerate(ids)}
        keep = []
        for event in pending:
            a, b = (where.get(u) for u in event['key'])
            if event['key'] in current:
                event['reached'] = True
            if a is None or b is None or tick - event['t'] >= 2 * hz:
                if a is not None and b is not None:
                    s = event['g']
                    size_class = 'larger' if event['rel'] > .05 else 'smaller' if event['rel'] < -.05 else 'similar'
                    for name in ('all', size_class, 'urge' if event['urge'] else 'no_urge',
                                 'strong_jaws' if event['jaws'] >= .5 else 'weak_jaws' if event['jaws'] < .25 else 'mid_jaws'):
                        for tag in (name,) if not event['steered'] else (name, name + '+steered'):
                            total[f'g{s}_sight_{tag}_n'] += 1
                            total[f'g{s}_sight_{tag}_reached'] += event['reached']
                            total[f'g{s}_sight_{tag}_dd'] += float(dist[a, b] - event['d'])
                else:
                    total['sight_lost_to_death'] += 1
            else:
                keep.append(event)
        pending[:] = keep

        strikes = np.array([h.strikes for h in records])
        health = np.array([h.health for h in records])
        kills = np.array([h.kills for h in records])
        inner_resolve(world, frame, urge, energy, oxygen, dt)
        after = np.array([h.health for h in records])
        target_of = dict(zip(rows.tolist(), cols.tolist()))
        for i in np.flatnonzero(np.array([h.strikes for h in records]) > strikes):
            j = target_of[int(i)]
            total[f'g{g[i]}_strikes'] += 1
            total[f'g{g[j]}_struck'] += 1
            total['strikes_on_larger'] += size[j] > size[i] * 1.1
            total['strikes_on_smaller'] += size[i] > size[j] * 1.1
            total['strikes_seen_before'] += (ids[i], ids[j]) in last_seen
            total['struck_while_steered'] += bool(steered[j])
        for i in np.flatnonzero(np.array([h.kills for h in records]) > kills):
            total[f'g{g[i]}_kills'] += int(records[i].kills - kills[i])
        for j in np.flatnonzero(after <= 0):
            total[f'g{g[j]}_killed'] += 1
            total['killed_while_steered'] += bool(steered[j])
        total['hits'] += int(np.count_nonzero(after < health - 1e-9))
        for j in np.flatnonzero((after > 0) & ((energy <= 0) | (np.asarray(oxygen) <= 0))):
            total[f'g{g[j]}_starved_or_drowned'] += 1
    w.web.resolve = resolve

    meals0 = {o.uid: sum(w.lineage.records[o.uid].meals) for o in w.organisms}
    feed = w._feed

    def feeding(positions=None):
        before = {o.uid: sum(w.lineage.records[o.uid].meals) for o in w.organisms}
        feed(positions)
        for o in w.organisms:
            eaten = sum(w.lineage.records[o.uid].meals) - before[o.uid]
            if eaten:
                total[f'g{group(o.uid)}_plant_meals'] += eaten
    w._feed = feeding

    population = []
    for tick in range(ticks):
        w.step()
        if tick % (10 * hz) == 0:
            population.append(len(w.organisms))
    total['births'] = w.history.births - start_births
    return dict(save=save, arm=arm, seed=seed, seconds=seconds, n_start=start_n, n_end=len(w.organisms),
                population=population, digest=state_digest(w),
                total={k: float(v) for k, v in total.items()})


def state_digest(w):
    return [len(w.organisms), w.history.births, w.web.strikes, w.web.kills, len(w.food),
            round(float(sum(o.x + o.y + o.energy for o in w.organisms)), 6)]


# ---- reporting ----
def mean_ci(values):
    a = np.asarray(values, float)
    half = 2.776 * a.std(ddof=1) / math.sqrt(len(a)) if len(a) == 5 else float('nan')
    return f'{a.mean():.3f} ±{half:.3f}'


def report(results):
    for save in SAVES:
        print(f'\n######## save {save}')
        for arm in ARMS:
            runs = sorted((r for r in results if r['save'] == save and r['arm'] == arm), key=lambda r: r['seed'])
            if not runs:
                continue
            t = [Counter(r['total']) for r in runs]
            minutes = lambda c, s: c[f'g{s}_awake_ticks'] / (30 * 60)
            both = lambda c, key: c['g0_' + key] + c['g1_' + key]
            row = lambda label, f: print(f'  {label:44} {mean_ci([f(c) for c in t])}')
            ratio = lambda a, b: a / b if b else float('nan')
            print(f'\n== {arm}: n start {runs[0]["n_start"]}, end {[r["n_end"] for r in runs]}')
            row('births', lambda c: c['births'])
            row('strikes /awake min', lambda c: ratio(both(c, 'strikes'), minutes(c, 0) + minutes(c, 1)))
            row('hit share of strikes', lambda c: ratio(c['hits'], both(c, 'strikes')))
            row('predation deaths (total)', lambda c: both(c, 'killed'))
            row('starved/drowned (total)', lambda c: both(c, 'starved_or_drowned'))
            row('strikes on >10% larger (share)', lambda c: ratio(c['strikes_on_larger'], both(c, 'strikes')))
            row('strikes on >10% smaller (share)', lambda c: ratio(c['strikes_on_smaller'], both(c, 'strikes')))
            row('contact onsets /awake min', lambda c: ratio(both(c, 'contacts'), minutes(c, 0) + minutes(c, 1)))
            row('contacts seen in previous 1 s (share)', lambda c: ratio(both(c, 'contacts_seen_before'), both(c, 'contacts')))
            print('  -- half split: group 1 minus group 0 (group 1 is creature-blind only in arm blind)')
            for key, label in (('contacts', 'contact onsets /awake min'), ('contacts_seen_before', 'seen-first contacts /awake min'),
                               ('strikes', 'strikes made /awake min'), ('kills', 'kills made /awake min'),
                               ('struck', 'times struck /awake min'), ('killed', 'predation deaths /awake min'),
                               ('plant_meals', 'plant meals /awake min'), ('births_as_parent', 'births as parent /awake min')):
                per = lambda c, s: ratio(c[f'g{s}_{key}'], minutes(c, s))
                print(f'  {label:36} g0 {np.mean([per(c, 0) for c in t]):8.3f}  g1 {np.mean([per(c, 1) for c in t]):8.3f}'
                      f'  diff {mean_ci([per(c, 1) - per(c, 0) for c in t])}')
            per = lambda c, s: ratio(c[f'g{s}_strikes'], c[f'g{s}_opportunities'])
            print(f'  {"strikes per contact-ready tick":36} g0 {np.mean([per(c, 0) for c in t]):8.3f}  g1 '
                  f'{np.mean([per(c, 1) for c in t]):8.3f}  diff {mean_ci([per(c, 1) - per(c, 0) for c in t])}')
            print('  -- 2 s after first sighting: share in contact, and distance change (px)')
            for name in ('all', 'smaller', 'similar', 'larger', 'weak_jaws', 'mid_jaws', 'strong_jaws', 'urge', 'no_urge',
                         'all+steered'):
                reach = lambda c, s: ratio(c[f'g{s}_sight_{name}_reached'], c[f'g{s}_sight_{name}_n'])
                move = lambda c, s: ratio(c[f'g{s}_sight_{name}_dd'], c[f'g{s}_sight_{name}_n'])
                if not all(c[f'g{s}_sight_{name}_n'] for c in t for s in (0, 1)):
                    continue
                print(f'  {name:12} n/run {np.mean([c[f"g0_sight_{name}_n"] + c[f"g1_sight_{name}_n"] for c in t]):7.0f}  '
                      f'reach g0 {np.mean([reach(c, 0) for c in t]):.3f} g1 {np.mean([reach(c, 1) for c in t]):.3f} '
                      f'diff {mean_ci([reach(c, 1) - reach(c, 0) for c in t])}  '
                      f'Δd g0 {np.mean([move(c, 0) for c in t]):+6.1f} g1 {np.mean([move(c, 1) for c in t]):+6.1f} '
                      f'diff {mean_ci([move(c, 1) - move(c, 0) for c in t])}')
            print('  -- same-state probe: turn caused by creature inputs, + = toward the sighted neighbour')
            for name in ('all', 'smaller', 'similar', 'larger', 'weak_jaws', 'strong_jaws'):
                if not all(c[f'probe_{name}_n'] for c in t):
                    continue
                avg = lambda key: [c[f'probe_{name}_{key}'] / c[f'probe_{name}_n'] for c in t]
                rms = np.mean([math.sqrt(c[f'probe_{name}_toward_sq'] / c[f'probe_{name}_n']) for c in t])
                print(f'  {name:12} n/run {np.mean([c[f"probe_{name}_n"] for c in t]):8.0f}  toward {mean_ci(avg("toward"))}  '
                      f'rms {rms:.3f}  total turn toward {mean_ci(avg("raw_toward"))}  Δthrust {mean_ci(avg("dthrust"))}')
            for name in ('contact', 'apart'):
                row(f'attack urge on, neighbour {name}', lambda c: ratio(c[f'urge_{name}_on'], c[f'urge_{name}_n']))
                row(f'  same without creature inputs', lambda c: ratio(c[f'urge_{name}_on_blind'], c[f'urge_{name}_n']))
            print('  -- mating')
            row('eligible adults (share of creature ticks)', lambda c: ratio(c['eligible_ticks'], c['g0_ticks'] + c['g1_ticks']))
            row('eligible that are willing (share)', lambda c: ratio(c['eligible_willing'], c['eligible_samples']))
            row('eligible following a plume (share)', lambda c: ratio(c['followed_samples'], c['eligible_samples']))
            for key in ('self_unwilling', 'target_dead', 'target_unwilling', 'target_ineligible',
                        'target_incompatible', 'both_ready_compatible'):
                row(f'followed plume: {key} (share)', lambda c, key=key: ratio(c['followed_' + key], c['followed_samples']))
            row('mean |turn change| while steered', lambda c: ratio(c['steer_abs_change'], c['steered_ticks']))
            row('neural turn >0.1 reversed (share)', lambda c: ratio(c['steer_reversed'], c['steer_neural_over_01']))
            row('births /eligible creature-min', lambda c: ratio(c['births'], c['eligible_ticks'] / 1800))
            row('parents whose plume was the partner (share)', lambda c: ratio(c['birth_partner_followed_other'], 2 * c['births_events']))
            row('incompatible blocks /birth', lambda c: ratio(c['blocked_checks'], c['births_events']))
            row('strikes received while steered (share)', lambda c: ratio(c['struck_while_steered'], both(c, 'struck')))
            row('killed while steered (share)', lambda c: ratio(c['killed_while_steered'], both(c, 'killed')))


def main():
    if '--check' in sys.argv:
        for save in SAVES:
            plain = run((save, 'base', 1, 5, False))
            watched = run((save, 'base', 1, 5, True))
            print(save, 'uninstrumented', plain, '\n', save, 'instrumented  ', watched['digest'])
            assert plain == watched['digest'], 'instrumentation changed the simulation'
            print(dict((k, watched['total'][k]) for k in sorted(watched['total']) if k.startswith('g0_')))
        return
    if '--report' in sys.argv:
        return report(json.loads(OUTPUT.read_text()))
    jobs = [(s, a, seed, SECONDS) for s in SAVES for a in ARMS for seed in SEEDS]
    started = time.time()
    with ProcessPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
        results = list(pool.map(run, jobs))
    OUTPUT.write_text(json.dumps(results))
    print(f'{len(jobs)} runs, wall {time.time() - started:.0f} s -> {OUTPUT}')
    report(results)


if __name__ == '__main__':
    main()
