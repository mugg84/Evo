"""Audit A5: static inventory of respiration/swimming in the saves. No simulation steps."""
import sys
from pathlib import Path
from common import saves
from simulation import checkpoint
from profile_evolution import create_world
import numpy as np

def corr(a, b):
    return float(np.corrcoef(a, b)[0, 1]) if np.std(a) > 0 and np.std(b) > 0 else float('nan')

for path in saves():
    name = Path(path).name.split('-103')[0][:22]
    try:
        w = checkpoint.load(Path(path), create_world)[0]
    except Exception as e:
        print(name, 'LOAD FAIL', e); continue
    if not (w.terrain and w.respiration and w.mobility):
        print(name, 'no terrain/resp/mobility'); continue
    pop = w.organisms
    aq = np.array([o.aquatic for o in pop]); sw = np.array([o.swim for o in pop]); ox = np.array([o.oxygen for o in pop])
    wet = np.array([w.terrain.in_water(o.x, o.y) for o in pop])
    life = [w.lineage.records[o.uid] for o in pop]
    age = np.array([w.history.tick - max(l.born, w.lineage.start) for l in life])
    frac = np.array([l.wet for l in life]) / np.maximum(age, 1)
    old = age > 60 * w.ticks_per_second
    q = lambda v: ' '.join(f'{x:.2f}' for x in np.quantile(v, [0, .1, .5, .9, 1]))
    print(f'\n== {name}  n={len(pop)} water_pct={w.terrain.key[1]} swing={w.respiratory_swing}')
    print(f'  aquatic q {q(aq)} | swim q {q(sw)}')
    print(f'  wet now {wet.mean():.2f}; lifetime wet fraction (age>60s, n={old.sum()}) q {q(frac[old]) if old.any() else "-"}; '
          f'only-water {np.mean(frac[old]>.95):.2f} only-land {np.mean(frac[old]<.05):.2f}')
    if old.sum() > 10:
        print(f'  corr(aquatic,wetfrac) {corr(aq[old], frac[old]):+.2f}  corr(swim,wetfrac) {corr(sw[old], frac[old]):+.2f}  corr(aquatic,swim) {corr(aq, sw):+.2f}')
    print(f'  oxygen q {q(ox)}')
    deaths = w.history.__dict__
    print('  report:', {k: v for k, v in (w.lineage.habitat.report(w) if hasattr(w.lineage, 'habitat') else {}).items()
                        if k in ('oxygen_land', 'oxygen_water', 'habitat_start_s', 'matched_traits', 'opposed_traits',
                                 'water_lives', 'land_lives', 'mixed_lives', 'cross_land_water')})

def history():
    from common import load
    print('\n######## recorded history')
    for path in saves():
        try:
            w, cfg = load(path)
        except Exception:
            continue
        name = Path(path).name[11:19] if Path(path).name[0] == '2' else Path(path).name
        rep = w.survey.habitat.report(w) if w.mobility else {}
        hz = w.ticks_per_second
        print(f'\n== {name}: tick {w.history.tick} ({w.history.tick/hz/60:.0f} min), births {w.history.births}, deaths {w.history.deaths}')
        print('  habitat report:', {k: rep.get(k) for k in ('habitat_start_s', 'oxygen_land', 'oxygen_water', 'matched_traits', 'opposed_traits',
              'land_lives', 'mixed_lives', 'water_lives', 'land_offspring', 'mixed_offspring', 'water_offspring')})
        lives = []
        for uid in range(1, len(w.lineage.records)):
            l = w.lineage.inspect(uid, w.web)[0]
            end = l.death if l.death is not None else w.history.tick
            span = end - max(l.born, w.lineage.start)
            if l.born >= w.lineage.start and l.aquatic is not None and l.swim is not None:
                lives.append((l.born, l.generation, l.aquatic, l.swim, span, l.wet, len(l.children), l.hypoxia, l.death is not None))
        if not lives:
            continue
        born, gen, aq, sw, span, wet, kids, hyp, dead = map(np.array, zip(*lives))
        print(f'  lives {len(lives)}, max generation {gen.max()}, dead {dead.sum()}, hypoxia flag {hyp.sum()} ({hyp.sum()/max(dead.sum(),1):.1%} of dead)')
        edges = np.quantile(born, np.linspace(0, 1, 6))
        for lo, hi in zip(edges[:-1], edges[1:]):
            m = (born >= lo) & (born <= hi)
            print(f'    born {lo/hz/60:5.0f}-{hi/hz/60:5.0f} min: aquatic {aq[m].mean():.3f} sd {aq[m].std():.3f} | swim {sw[m].mean():.3f} sd {sw[m].std():.3f} | wet frac {wet[m].sum()/max(span[m].sum(),1):.2f}')
        d = dead & (span > 0)
        frac = wet / np.maximum(span, 1)
        print('  completed lives by |aquatic-0.5|:  band  n  mean life s  offspring  hypoxia%')
        dev = np.abs(aq - .5)
        for lo, hi in ((0, .05), (.05, .1), (.1, .2), (.2, .51)):
            m = d & (dev >= lo) & (dev < hi)
            if m.sum():
                print(f'    {lo:.2f}-{hi:.2f} {m.sum():6d} {span[m].mean()/hz:8.0f} {kids[m].mean():6.2f} {hyp[m].mean():6.1%}')
        print('  completed lives by swim:  band  n  mean life s  offspring  wet frac')
        for lo, hi in ((0, .2), (.2, .4), (.4, .6), (.6, .8), (.8, 1.01)):
            m = d & (sw >= lo) & (sw < hi)
            if m.sum():
                print(f'    {lo:.1f}-{hi:.1f} {m.sum():6d} {span[m].mean()/hz:8.0f} {kids[m].mean():6.2f} {np.average(frac[m]):.2f}')

history()
