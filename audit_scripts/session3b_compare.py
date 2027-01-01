"""Regression and timing against a copy of the code before session 3B (commit d6efe03).

    git archive d6efe03 | tar -x -C BASELINE_DIR
    python session3b_compare.py regress BASELINE_DIR
    python session3b_compare.py bench   BASELINE_DIR
    python session3b_compare.py parts   BASELINE_DIR
    python session3b_compare.py micro

Each run is a separate process so the two code trees never share modules, and
each tree uses its own shipped defaults.

`regress` removes what 3B changes on purpose (scent emission and automatic
steering: scent_rate 0, instinct 0); everything else must match bit for bit.
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from time import perf_counter

import numpy as np

HERE = Path(__file__).resolve()
CURRENT = HERE.parents[1]
OFF = dict(scent_rate=0, instinct_pct=0)
# name: (evolution, force attack, block births, warm-up ticks, timed ticks)
REGRESS = {
    'natural run with births': (OFF, False, False, 0, 9000),
    'early maturity, many births': (dict(OFF, minimum_mating_age_s=20), False, False, 0, 3000),
    'forced attack urge (predation, pain, carrion)': (dict(OFF, minimum_mating_age_s=1), True, False, 0, 1800),
}
BENCH = {
    'fresh defaults (no adults yet)': ({}, False, False, 30, 1800),
    'all adult, scent active, births blocked': (dict(minimum_mating_age_s=1), False, True, 90, 1800),
    'natural run after 240 s (births)': ({}, False, False, 7200, 1800),
}


def digest(w):
    h = hashlib.sha256()
    for o in w.organisms:
        h.update(np.array([o.uid, o.x, o.y, o.heading, o.energy, o.oxygen, o.fatigue, o.sleeping,
                           o.willingness or 0., o.pain]).tobytes())
        h.update(o.brain.hidden.tobytes())
    h.update(np.array([(f[0], f[1]) for f in w.food]).tobytes())
    h.update(json.dumps([w.history.births, w.history.deaths, w.history.eaten, w.web.strikes, w.web.kills,
                         w.web.meals, w.mating.blocked]).encode())
    return h.hexdigest()


def build(root, evolution):
    sys.path.insert(0, str(root))
    sys.dont_write_bytecode = True
    import configuration
    from main import create_world
    cfg = configuration.load()
    cfg['evolution']['csv_auto'] = 0
    cfg['evolution'].update(evolution)
    return create_world(cfg)


def child(mode, root, case, extra):
    evolution, hunt, block, warm, ticks = (REGRESS if mode == 'regress' else BENCH)[case]
    w = build(Path(root), {**evolution, **extra})
    if hunt:
        for o in w.organisms:
            o.brain.output[-1, 2] = 2.
        w._brain_cache = None
    if block:
        w.mating.pairs = lambda world: ()
    for _ in range(warm):
        w.step()
    parts, calls = {}, {}
    if mode == 'parts':
        from simulation.mating import Mating
        for name in ('steer', 'sample', 'sense_mates', 'incompatible', 'override_factors'):
            if not hasattr(Mating, name):
                continue

            def timed(*a, _f=getattr(Mating, name), _n=name):
                start = perf_counter()
                out = _f(*a)
                parts[_n] = parts.get(_n, 0.)+perf_counter()-start
                calls[_n] = calls.get(_n, 0)+1
                return out
            setattr(Mating, name, timed)
    trail = []
    creatures = emitters = scented = 0
    spent = 0.
    for tick in range(ticks):
        creatures += len(w.organisms)
        start = perf_counter()
        w.step()
        spent += perf_counter()-start
        if mode == 'regress' and tick % 300 == 299:
            trail.append(digest(w))
        elif mode != 'regress' and tick % 60 == 0:
            if hasattr(w.mating, 'emitting'):
                emitters += len(w.mating.emitting(w))
            else:
                from simulation.mating import eligible
                emitters += sum(eligible(w, o) for o in w.organisms)
            scented += sum(o.mate_scent[0] > 0 for o in w.organisms)
    samples = len(range(0, ticks, 60))
    print(json.dumps(dict(trail=trail, ms=1000*spent/ticks, mean=creatures/ticks, births=w.history.births,
                          strikes=w.web.strikes, kills=w.web.kills, emitters=emitters/samples,
                          scented=scented/samples, puffs=len(w.mating.puffs),
                          parts={k: 1000*v/ticks for k, v in parts.items()},
                          calls={k: v/ticks for k, v in calls.items()})))


def call(mode, root, case, extra=None):
    out = subprocess.run([sys.executable, '-B', '-X', 'faulthandler', str(HERE), 'child', mode, str(root), case, json.dumps(extra or {})],
                         capture_output=True, text=True, cwd=str(root))
    if out.returncode:
        raise RuntimeError(f"exit {out.returncode} (0x{out.returncode & 0xffffffff:08X}), {case}, {root}, "
                           f"{extra}\nstdout: {out.stdout[-2000:]}\nstderr: {out.stderr[-6000:]}")
    return json.loads(out.stdout.splitlines()[-1])


def regress(base):
    ok = True
    for case in REGRESS:
        a, b = call('regress', base, case), call('regress', CURRENT, case)
        same = a['trail'] == b['trail']
        ok &= same
        print(f'{"PASS" if same else "FAIL"} {case}: {len(a["trail"])} checkpoints, births {b["births"]}, '
              f'strikes {b["strikes"]}, kills {b["kills"]}')
    sys.exit(not ok)


def bench(base):
    # label: (tree, extra settings)
    sides = {'previous': (base, {}), 'new': (CURRENT, {}), 'new, instinct 0': (CURRENT, dict(instinct_pct=0))}
    for case in BENCH:
        results = {k: [] for k in sides}
        for repeat in range(5):
            order = list(sides) if repeat % 2 == 0 else list(sides)[::-1]
            for name in order:
                root, extra = sides[name]
                results[name].append(call('bench', root, case, extra))
        print(f'\n== {case}')
        reference = None
        for name, runs in results.items():
            ms = float(np.median([r['ms'] for r in runs]))
            r = runs[0]
            per = 1000*ms/r['mean']
            reference = reference or (ms, per)
            print(f'  {name:16} {ms:7.3f} ms/tick ({ms/reference[0]-1:+6.1%}); {per:6.2f} us/creature-tick '
                  f'({per/reference[1]-1:+6.1%}); mean population {r["mean"]:.0f}, emitters {r["emitters"]:.0f}, '
                  f'with scent {r["scented"]:.0f}, pulses {r["puffs"]}, births {r["births"]}; '
                  f'range {min(x["ms"] for x in runs):.3f}-{max(x["ms"] for x in runs):.3f}')


def parts(base):
    """Time inside the mating calls (wrappers add their own overhead; not for totals)."""
    for case in BENCH:
        print(f'\n== {case}')
        for name, root in (('previous', base), ('new', CURRENT)):
            r = call('parts', root, case)
            text = ', '.join(f'{k} {v:.4f} ({r["calls"][k]:.2f}/tick)' for k, v in r['parts'].items())
            print(f'  {name:9} ms/tick: {text}; population {r["mean"]:.0f}')


def micro():
    """The compatibility matrix and the four override factors on their own."""
    w = build(CURRENT, {})
    from simulation.mating import trait_rows
    from simulation.world import Physiology
    for limit in (25., 5.):
        w.mating.max_genetic_gap_pct = limit
        for n in (100, 300):
            w._physiology = Physiology(w)
            receivers, sources = w.organisms[:n], w.organisms[:n//2]
            reps = 300
            start = perf_counter()
            for _ in range(reps):
                blocked = w.mating.incompatible(w, receivers, sources)
            spent = (perf_counter()-start)/reps*1000
            share = 0. if blocked is None else blocked.mean()
            print(f'compatibility {n} x {n//2}, limit {limit:g}%: {spent:.3f} ms per search '
                  f'({spent/w.mating.period:.4f} ms/tick); {share:.1%} blocked')
    o = w.organisms[0]
    reps = 200000
    start = perf_counter()
    for _ in range(reps):
        w.mating.override_factors(w, o)
    print(f'override factors: {(perf_counter()-start)/reps*1e6:.2f} us per steered creature-tick')
    start = perf_counter()
    for _ in range(100):
        trait_rows(w, w.organisms)
    print(f'trait rows: {(perf_counter()-start)/100/len(w.organisms)*1e6:.2f} us per creature (built at birth)')


if __name__ == '__main__':
    if sys.argv[1] == 'child':
        child(sys.argv[2], sys.argv[3], sys.argv[4], json.loads(sys.argv[5]))
    elif sys.argv[1] == 'micro':
        micro()
    else:
        dict(regress=regress, bench=bench, parts=parts)[sys.argv[1]](Path(sys.argv[2]).resolve())
