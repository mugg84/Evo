"""Print compact summaries of the audit's JSON results.

    python s3a_report.py evo DIR
    python s3a_report.py obs DIR
    python s3a_report.py hunt DIR
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np


def evo(folder):
    for path in sorted(folder.glob('*.json')):
        rows = json.loads(path.read_text())
        print(f'\n{path.stem}')
        print('     t alive  gen births starv suff kill strikes | attack armour  meat | meatE_own other')
        step = max(1, len(rows)//9)
        for i in sorted({*range(0, len(rows), step), len(rows)-1}):
            r = rows[i]
            trait = lambda k: f'{r[k][0]:.3f}' if r.get(k) else '   - '
            print(f'{r["t"]:6} {r["alive"]:5} {r.get("generation", 0):4.1f} {r.get("births", 0):6.0f} '
                  f'{r.get("starved", 0):5.0f} {r.get("suffocated", 0):4.0f} {r.get("killed", 0):4.0f} '
                  f'{r.get("strikes", 0):7.0f} | {trait("attack")}  {trait("armour")} {trait("meat")} | '
                  f'{r.get("own", 0):7.0f} {r.get("other", 0):7.0f}')
        total = Counter()
        for r in rows:
            total.update({k: r.get(k, 0) for k in ('births', 'starved', 'suffocated', 'killed',
                                                    'strikes', 'kills', 'own', 'other', 'plants')})
        print('  totals', {k: round(v) for k, v in total.items()})


def obs(folder):
    for path in sorted(folder.glob('obs-*.json')):
        r = json.loads(path.read_text())
        print(f'\n=== {path.stem}: alive {r["alive"]} births {r["births"]} traits {r["traits"]}')
        print('totals', {k: round(v, 2) for k, v in sorted(r['totals'].items())})
        print('pct10/50/90', r['pct'])
        print('mean', {k: round(v, 3) for k, v in r['mean'].items()})
        print('shares', {k: {e: round(x, 3) for e, x in v.items()} for k, v in r['shares'].items()})
        print('groups', {k: {a: round(b, 2) for a, b in v.items()} for k, v in r['groups'].items()})


def hunt(folder):
    data = defaultdict(list)
    for path in sorted(folder.glob('hunt-*.json')):
        r = json.loads(path.read_text())
        data[r['meat'], r['arm']].append(r['stats'])
    print('per creature-minute (mean over populations)')
    for (meat, arm), runs in sorted(data.items(), key=lambda kv: (str(kv[0][0]), kv[0][1])):
        print(f'\nmeat={"own" if meat is None else meat} arm={arm} runs={len(runs)}')
        for who in ('marked', 'other'):
            t = Counter()
            for s in runs:
                t.update(s)
            minutes = t[who+'_seconds']/60
            if not minutes:
                continue
            f = lambda k: t[who+'_'+k]/minutes
            gain = f('plant')+f('meat')
            spent = f('strike_energy')+f('move_energy')+f('basal_energy')
            print(f'  {who:6} strikes {f("strikes"):6.2f} kills {f("kills"):5.3f} deaths {f("deaths"):5.3f} '
                  f'killed {f("killed"):5.3f} damage taken {f("damage_taken"):5.3f} births {f("births"):5.3f} | '
                  f'energy in: plant {f("plant"):6.2f} meat {f("meat"):6.2f} (own kill {f("meat_own"):5.2f}) | '
                  f'out: strike {f("strike_energy"):5.2f} move {f("move_energy"):5.2f} basal {f("basal_energy"):5.2f} '
                  f'| gross-minus-listed {gain-spent:+6.2f}')


if __name__ == '__main__':
    {'evo': evo, 'obs': obs, 'hunt': hunt}[sys.argv[1]](Path(sys.argv[2]))
