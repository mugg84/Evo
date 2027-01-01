"""Population viability of this tree against the code before session 2.

    python session2_viability.py compare BASELINE_DIR OUT_DIR [seconds]
    python session2_viability.py report OUT_DIR

Each run is its own process with that tree's own defaults. Fresh worlds only.
"""
import json
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve()
CURRENT = HERE.parents[1]
SEEDS = (42, 7, 1, 2, 3)
BLOCK = 500  # Seconds per reporting block.


def run(root, seed, seconds):
    sys.path.insert(0, str(root))
    sys.dont_write_bytecode = True
    import numpy as np
    import configuration
    from main import create_world
    cfg = configuration.load()
    cfg['evolution']['csv_auto'] = 0
    cfg['world']['random_seed'] = seed
    w = create_world(cfg)
    hz = w.ticks_per_second
    block = Counter()
    blocks, curve, fatigue, bouts, began = [], [], [], [], {}
    death = w.history.death

    def record(o):
        hunter = w.web.records[o.uid]
        cause = 'killed' if hunter.killer else 'suffocated' if o.oxygen <= 0 else 'starved'
        block[cause] += 1
        age = (w.history.tick-o.born_tick)/hz
        block['age_sum'] += age
        block['died_immature'] += age < cfg['evolution']['minimum_mating_age_s']
        start = began.pop(o.uid, None)
        if start is not None:
            bouts.append((len(blocks), (w.history.tick-start)/hz))
        death(o)
    w.history.death = record
    births = 0
    for tick in range(1, seconds*hz+1):
        w.step()
        phase = 'day' if w.daylight.light >= .5 else 'night'
        for o in w.organisms:
            block[phase+'_ticks'] += 1
            if o.sleeping:
                block[phase+'_asleep'] += 1
                began.setdefault(o.uid, w.history.tick)
            elif o.uid in began:
                bouts.append((len(blocks), (w.history.tick-began.pop(o.uid))/hz))
        if tick % (5*hz) == 0:
            fatigue += [o.fatigue for o in w.organisms]
        if tick % (100*hz) == 0:
            curve.append(len(w.organisms))
        if tick % (BLOCK*hz) == 0 or tick == seconds*hz or not w.organisms:
            block['births'] = w.history.births-births
            births = w.history.births
            f = np.array(fatigue) if fatigue else np.zeros(1)
            blocks.append(dict(block, fatigue=[float(x) for x in np.percentile(f, [50, 75, 90])],
                               above1=float(np.mean(f > 1))))
            block.clear()
            fatigue.clear()
        if not w.organisms:
            break
    curve += [0]*(seconds//100-len(curve))
    lengths = np.array([s for _, s in bouts]) if bouts else np.zeros(1)
    print(json.dumps(dict(
        curve=curve, blocks=blocks, alive=len(w.organisms), births=w.history.births, deaths=w.history.deaths,
        bouts=len(bouts), bout_pct=[float(x) for x in np.percentile(lengths, [50, 90])],
        bout_mean=float(lengths.mean()), short=float(np.mean(lengths < .5)),
        reasons=getattr(w.rest, 'reasons', None),
        generation=max((w.lineage.records[o.uid].generation for o in w.organisms), default=0))))


def compare(base, out, seconds):
    out.mkdir(parents=True, exist_ok=True)

    def one(job):
        name, root, seed = job
        result = subprocess.run([sys.executable, '-B', str(HERE), 'run', str(root), str(seed), str(seconds)],
                                capture_output=True, text=True)
        (out/f'{name}-{seed}.json').write_text(result.stdout or result.stderr)
    jobs = [(name, root, seed) for name, root in (('previous', base), ('new', CURRENT)) for seed in SEEDS]
    with ThreadPoolExecutor(len(jobs)) as pool:
        list(pool.map(one, jobs))
    report(out)


def report(out):
    for name in ('previous', 'new'):
        print(f'\n===== {name}')
        total = Counter()
        for seed in SEEDS:
            r = json.loads((out/f'{name}-{seed}.json').read_text())
            print(f'seed {seed:2}: alive {r["alive"]:4}  births {r["births"]:5}  deaths {r["deaths"]:5}  '
                  f'oldest generation alive {r["generation"]}')
            print('   population per 100 s', r['curve'])
            print('   births per 500 s    ', [b.get('births', 0) for b in r['blocks']])
            for b in r['blocks']:
                total.update({k: v for k, v in b.items() if k not in ('fatigue', 'above1')})
            print('   fatigue p50/p90, share>1 per 500 s',
                  [(round(b['fatigue'][0], 2), round(b['fatigue'][2], 2), round(b['above1'], 2)) for b in r['blocks']])
            print(f'   bouts {r["bouts"]}, median {r["bout_pct"][0]:.2f} s, p90 {r["bout_pct"][1]:.1f} s, '
                  f'mean {r["bout_mean"]:.2f} s, under 0.5 s {r["short"]:.0%}, ended {r["reasons"]}')
        deaths = sum(total[k] for k in ('starved', 'suffocated', 'killed'))
        print(f'all seeds: births {total["births"]}, deaths {deaths}: '
              + ', '.join(f'{k} {total[k]/deaths:.1%}' for k in ('starved', 'suffocated', 'killed'))
              + f'; mean age at death {total["age_sum"]/deaths:.0f} s; died before maturity {total["died_immature"]/deaths:.1%}')
        for phase in ('day', 'night'):
            print(f'asleep by {phase}: {total[phase+"_asleep"]/max(1, total[phase+"_ticks"]):.1%}')


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'run':
        run(Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))
    elif mode == 'compare':
        compare(Path(sys.argv[2]).resolve(), Path(sys.argv[3]), int(sys.argv[4]) if len(sys.argv) > 4 else 3000)
    else:
        report(Path(sys.argv[2]))
