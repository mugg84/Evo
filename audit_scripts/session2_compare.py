"""Regression and timing against a copy of the pre-session-2 code.

    python session2_compare.py regress BASELINE_DIR
    python session2_compare.py bench   BASELINE_DIR
    python session2_compare.py oldsave BASELINE_DIR TARGET_DIR

Each run is a separate process so the two code trees never share modules.
`regress` runs both with sleep off: every other mechanic must match bit for bit.
`bench` runs both with their own defaults (sleep on).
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
ADULT = dict(minimum_mating_age_s=1, max_genetic_gap_pct=0)
# name: (evolution, brain, force attack, warm-up ticks, timed ticks)
REGRESS = {
    'natural run with births, shelter on': ({}, {}, False, 0, 9000),
    'early maturity, many births': (dict(minimum_mating_age_s=20), {}, False, 0, 3000),
    'forced attack urge (predation, pain, carrion)': (ADULT, {}, True, 0, 1800),
}
BENCH = {
    'fresh defaults (no adults yet)': ({}, {}, False, 30, 1800),
    'all adult, scent active, no births': (ADULT, {}, False, 90, 1800),
    'natural run after 240 s': ({}, {}, False, 7200, 1800),
    'sleep off, natural': ({}, dict(sleep=0), False, 30, 1800),
}


def digest(w):
    h = hashlib.sha256()
    for o in w.organisms:
        h.update(np.array([o.uid, o.x, o.y, o.heading, o.energy, o.oxygen, o.willingness or 0., o.pain]).tobytes())
        h.update(o.brain.hidden.tobytes())
    h.update(np.array([(f[0], f[1]) for f in w.food]).tobytes())
    h.update(json.dumps([w.history.births, w.history.deaths, w.history.eaten, w.web.strikes, w.web.kills,
                         w.web.meals, sorted(w.mating.bearing.items()), w.mating.puffs, w.mating.blocked]).encode())
    return h.hexdigest()


def build(root, evolution, brain):
    sys.path.insert(0, str(root))
    sys.dont_write_bytecode = True
    import configuration
    from main import create_world
    cfg = configuration.load()
    cfg['evolution']['csv_auto'] = 0
    cfg['evolution'].update(evolution)
    cfg['brain'].update(brain)
    return create_world(cfg), cfg


def child(mode, root, case):
    evolution, brain, hunt, warm, ticks = (REGRESS if mode == 'regress' else BENCH)[case]
    if mode == 'regress':
        brain = {**brain, 'sleep': 0}
    w, _ = build(Path(root), evolution, brain)
    if hunt:
        for o in w.organisms:
            o.brain.output[-1, 2] = 2.
        w._brain_cache = None
    for _ in range(warm):
        w.step()
    trail = []
    start = perf_counter()
    count = 0
    for tick in range(ticks):
        count += len(w.organisms)
        w.step()
        if mode == 'regress' and tick % 300 == 299:
            trail.append(digest(w))
    spent = perf_counter()-start
    print(json.dumps(dict(trail=trail, ms=1000*spent/ticks, population=len(w.organisms), mean=count/ticks,
                          births=w.history.births, strikes=w.web.strikes, kills=w.web.kills, inputs=w.inputs)))


def call(mode, root, case):
    out = subprocess.run([sys.executable, '-B', str(HERE), 'child', mode, str(root), case],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout.splitlines()[-1])


def main():
    mode, base = sys.argv[1], Path(sys.argv[2]).resolve()
    if mode == 'oldsave':
        w, cfg = build(base, {}, {})
        from simulation import checkpoint
        for _ in range(60):
            w.step()
        checkpoint.DIRECTORY = Path(sys.argv[3])
        print(checkpoint.save(w, cfg, 1.0, title='previous-format'))
        return
    if mode == 'regress':
        ok = True
        for case in REGRESS:
            a, b = call(mode, base, case), call(mode, CURRENT, case)
            same = a['trail'] == b['trail']
            ok &= same
            print(f'{"PASS" if same else "FAIL"} {case}: {len(a["trail"])} checkpoints, inputs {b["inputs"]}, '
                  f'population {b["population"]}, births {b["births"]}, strikes {b["strikes"]}, kills {b["kills"]}')
        sys.exit(not ok)
    results = {case: ([], []) for case in BENCH}
    for repeat in range(5):
        for case in BENCH:
            order = (0, 1) if repeat % 2 == 0 else (1, 0)
            for side in order:
                results[case][side].append(call(mode, (base, CURRENT)[side], case))
    for case, (a, b) in results.items():
        x, y = (float(np.median([r['ms'] for r in side])) for side in (a, b))
        px, py = a[0]['mean'], b[0]['mean']
        print(f'{case:36} {x:.3f} -> {y:.3f} ms/tick ({y/x-1:+.1%}; per creature {(y/py)/(x/px)-1:+.1%}); '
              f'mean population {px:.0f} / {py:.0f}')


if __name__ == '__main__':
    if sys.argv[1] == 'child':
        child(*sys.argv[2:5])
    else:
        main()
