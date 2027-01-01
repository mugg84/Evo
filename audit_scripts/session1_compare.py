"""Regression and timing against a copy of the pre-change code.

    python session1_compare.py regress BASELINE_DIR
    python session1_compare.py bench   BASELINE_DIR

Each run is a separate process so the two code trees never share modules.
In `regress`, the new tree computes decisions from the old inputs only, so every
mechanic should reproduce the baseline bit for bit.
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
# name: (evolution overrides, warm-up ticks, timed ticks)
BENCH = {
    'fresh defaults (no adults yet)': ({}, 30, 1800),
    'all adult, scent active, no births': (dict(minimum_mating_age_s=1, max_genetic_gap_pct=0), 90, 1800),
    'natural run with births': ({}, 7200, 1800),
}
# Regression only: founders' attack output starts at zero, so force it on to exercise predation.
HUNTING = 'forced attack urge (predation, pain, carrion)'


def build(root, evolution, population=None):
    sys.path.insert(0, str(root))
    import configuration
    from main import create_world
    cfg = configuration.load()
    cfg['evolution']['csv_auto'] = 0
    cfg['evolution'].update(evolution)
    if population:
        cfg['organisms']['initial_population'] = population
    return create_world(cfg)


def strip_new_inputs():
    """Remove the new columns and weight rows before the baseline-shaped matrix product."""
    from simulation import structure
    original = structure.BrainGroups.decide

    class Old:
        def __init__(self, group):
            self.rows, self.states, self.feedback = group.rows, group.states, group.feedback
            self.last = group.last
            n = len(group.rows)
            self.first = np.concatenate((group.first[:n, :106], group.first[:n, -1:]), axis=1)

    def decide(self, signals, advance):
        groups = self.groups
        self.groups = {k: Old(g) for k, g in groups.items()}
        try:
            return original(self, signals[:, :106].copy(), advance)
        finally:
            self.groups = groups

    structure.BrainGroups.decide = decide


def digest(w):
    h = hashlib.sha256()
    for o in w.organisms:
        h.update(np.array([o.uid, o.x, o.y, o.heading, o.energy, o.oxygen, o.fatigue, o.sleeping,
                           o.willingness or 0., o.pain]).tobytes())
    h.update(np.array([(f[0], f[1]) for f in w.food]).tobytes())
    h.update(json.dumps([w.history.births, w.history.deaths, w.history.eaten, w.web.strikes, w.web.kills,
                         w.web.meals, sorted(w.mating.bearing.items()), w.mating.puffs, w.mating.blocked]).encode())
    return h.hexdigest()


def child(mode, root, case):
    evolution, warm, ticks = BENCH['all adult, scent active, no births' if case == HUNTING else case]
    w = build(Path(root), evolution)
    if case == HUNTING:
        for o in w.organisms:
            o.brain.output[-1, 2] = 2.
    if mode == 'regress':
        if Path(root) == CURRENT:
            strip_new_inputs()
        marks = []
        for t in range(1, warm+ticks+1):
            w.step()
            if t % 300 == 0:
                marks.append(digest(w))
        totals = dict(deaths=w.history.deaths, births=w.history.births, meals=sum(w.history.eaten.values()),
                      strikes=w.web.strikes, kills=w.web.kills, sleeping=sum(o.sleeping for o in w.organisms),
                      puffs=len(w.mating.puffs), bearings=len(w.mating.bearing), pop=len(w.organisms))
        print(json.dumps(dict(marks=marks, totals=totals)))
        return
    for _ in range(warm):
        w.step()
    spent = {}
    if Path(root) == CURRENT:
        from simulation.mating import Mating
        from simulation.world import World
        for cls, name in ((Mating, 'sense_mates'), (World, '_redesign_inputs'), (World, '_decisions')):
            def timed(*a, _f=getattr(cls, name), _n=name, **k):
                start = perf_counter()
                out = _f(*a, **k)
                spent[_n] = spent.get(_n, 0.)+perf_counter()-start
                return out
            if mode == 'profile':
                setattr(cls, name, timed)
    creatures = 0
    elapsed = 0.
    for _ in range(ticks):
        creatures += len(w.organisms)
        start = perf_counter()
        w.step()
        elapsed += perf_counter()-start
    print(json.dumps(dict(ms=1000*elapsed/ticks, population=creatures/ticks,
                          parts={k: 1000*v/ticks for k, v in spent.items()})))


def run(mode, root, case):
    out = subprocess.run([sys.executable, '-B', str(HERE), 'child', mode, str(root), case],
                         capture_output=True, text=True, check=True, cwd=str(root))
    return json.loads(out.stdout.splitlines()[-1])


def main():
    mode, baseline = sys.argv[1], Path(sys.argv[2]).resolve()
    if mode == 'regress':
        ok = True
        for case in [*list(BENCH)[:2], HUNTING]:
            old, new = run(mode, baseline, case), run(mode, CURRENT, case)
            same = old['marks'] == new['marks']
            ok &= same
            print(('PASS ' if same else 'FAIL ')+f'{case}: {len(old["marks"])} checkpoints '
                  f'{"identical" if same else "differ"}\n    baseline {old["totals"]}\n    new      {new["totals"]}')
        sys.exit(not ok)
    for case in BENCH:
        results = {baseline: [], CURRENT: []}
        for i in range(5):
            # Alternate order so slow drift on the machine affects both equally.
            for root in ((baseline, CURRENT) if i % 2 == 0 else (CURRENT, baseline)):
                results[root].append(run('bench', root, case))
        old = np.median([r['ms'] for r in results[baseline]])
        new = np.median([r['ms'] for r in results[CURRENT]])
        po, pn = results[baseline][0]['population'], results[CURRENT][0]['population']
        print(f'{case}: baseline {old:.3f} ms/tick (pop {po:.0f}), new {new:.3f} ms/tick (pop {pn:.0f}), '
              f'{100*(new/old-1):+.1f}%; per creature {1000*old/po:.2f} -> {1000*new/pn:.2f} us '
              f'({100*((new/pn)/(old/po)-1):+.1f}%)')
        print('    passes base', [round(r['ms'], 3) for r in results[baseline]],
              'new', [round(r['ms'], 3) for r in results[CURRENT]])
        print('    new parts ms/tick (separate instrumented pass)',
              {k: round(v, 3) for k, v in run('profile', CURRENT, case)['parts'].items()})


if __name__ == '__main__':
    if sys.argv[1] == 'child':
        child(*sys.argv[2:])
    else:
        main()
