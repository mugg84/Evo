"""Aggregate combat traits from the historical (pre-redesign) report CSVs.

Only world rows are used. Prints a few points per report, not raw rows.
"""
import csv

from s3a_common import ROOT

TRAITS = ('attack_mean_pct', 'armour_mean_pct', 'meat_digestion_mean_pct')
SUMS = ('kills', 'meat_meals', 'meat_gain', 'killed', 'starved', 'deaths')

for path in sorted((ROOT/'reports').glob('*.csv')):
    with open(path, newline='', encoding='utf-8-sig') as f:
        rows = [r for r in csv.DictReader(f)]
    kind = next(iter(rows[0])) if rows else None
    world = [r for r in rows if r[kind] == 'record' and r.get('record') == 'world'] if kind == 'record' else []
    if not world:
        world = [r for r in rows if 'world' in list(r.values())[:3]]
    if len(world) < 10:
        continue
    print(f'\n{path.name}: {len(world)} samples')
    for i in (0, len(world)//8, len(world)//4, len(world)//2, 3*len(world)//4, len(world)-1):
        r = world[i]
        print(f'  t={r.get("seconds", ""):>7} alive={r.get("alive", ""):>4} '
              + ' '.join(f'{k.split("_")[0]}={float(r[k]):5.1f}' for k in TRAITS if r.get(k)))
    ends = {k: world[-1][k] for k in SUMS+('strikes', 'births') if world[-1].get(k)}
    print('  last row', ends)
    print('  columns with "armour/attack/strike":',
          [c for c in world[0] if any(s in c for s in ('armour', 'attack', 'strike', 'damage'))])
