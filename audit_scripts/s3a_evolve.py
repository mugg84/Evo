"""Grow representative populations and record trait and combat history.

    python s3a_evolve.py OUT_DIR [seconds] [variant]

variant: base | nodamage (jaw_damage 0, costs unchanged) | free (armour_upkeep 0)
Writes OUT_DIR/<variant>-<seed>.json every 250 s and a checkpoint at 3000 s and at
the end (base only).
"""
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

from s3a_common import *

BLOCK = 250


def run(job):
    out, seconds, variant, seed = job
    w, cfg = fresh(seed)
    if variant == 'nodamage':
        w.mouth = replace(w.mouth, damage=0.)
        cfg['genetics']['jaw_damage'] = 0.
    elif variant == 'free':
        w.armour = replace(w.armour, upkeep=0.)
        cfg['genetics']['armour_upkeep'] = 0.
    hz = w.ticks_per_second
    death = w.history.death
    causes = Counter()

    def record(o):
        h = w.web.records[o.uid]
        causes['killed' if h.killer else 'suffocated' if o.oxygen <= 0 else 'starved'] += 1
        death(o)
    w.history.death = record
    blocks, last = [], Counter()
    for tick in range(1, seconds*hz+1):
        w.step()
        if tick % (BLOCK*hz) == 0 or not w.organisms:
            web = w.web
            now = Counter(births=w.history.births, strikes=web.strikes, kills=web.kills, meals=web.meals,
                          own=web.own_energy, other=web.other_energy, plants=sum(w.history.eaten.values()), **causes)
            recs = [web.records[o.uid] for o in w.organisms]
            row = dict(t=tick//hz, alive=len(recs), **{k: round(v-last[k], 1) for k, v in now.items()})
            last = now
            for key in ('attack', 'armour', 'meat'):
                values = [getattr(h, key) for h in recs]
                row[key] = [float(np.mean(values)), float(np.std(values))] if values else None
            if recs:
                row['generation'] = float(np.mean([w.lineage.records[o.uid].generation for o in w.organisms]))
                row['tissue'] = float(np.mean([h.tissue for h in recs]))
                row['size'] = float(np.mean([o.body.genes.size for o in w.organisms]))
                row['agility'] = float(np.mean([o.body.genes.agility for o in w.organisms]))
                row['muscle'] = float(np.mean([o.body.genes.muscle for o in w.organisms]))
            blocks.append(row)
            (out/f'{variant}-{seed}.json').write_text(json.dumps(blocks))
        if variant == 'base' and tick in (3000*hz, seconds*hz) and w.organisms:
            path = out/f'pop-{seed}-{tick//hz}.evo'
            if not path.exists():
                save(w, cfg, path)
        if not w.organisms:
            break
    return variant, seed, len(w.organisms)


if __name__ == '__main__':
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    seconds = int(sys.argv[2]) if len(sys.argv) > 2 else 9000
    variants = sys.argv[3].split(',') if len(sys.argv) > 3 else ['base']
    jobs = [(out, seconds, v, s) for v in variants for s in SEEDS]
    with ProcessPoolExecutor(min(len(jobs), 16)) as pool:
        for result in pool.map(run, jobs):
            print(*result, flush=True)
