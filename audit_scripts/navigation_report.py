"""Aggregate navigation_audit.py results across seeds. Reads JSON only.

    navigation_report.py OUT PREFIX [GROUP ...]

PREFIX selects files, for example cohort_founders-mixed; add :night or :own for those runs. Rows are arms; files are
pooled over seeds (and over worlds if the prefix covers several).
"""
import json
import re
import sys
from pathlib import Path

import numpy as np

ARMS = ('brain', 'founder_brains', 'random', 'ideal', 'no_oxygen_inputs', 'no_oxygen_or_uptake',
        'no_instinct', 'no_sleep', 'early_wake', 'asleep', 'asleep_wake50')


def select(group, e):
    if group == 'all':
        return True
    share = min(e['aquatic'], 1-e['aquatic'])
    kind = 'specialist' if share <= .2 else 'moderate' if share < .4 else 'generalist'
    words = {kind, 'water' if e['wet'] else 'land', 'night' if e['night'] else 'day',
             'asleep' if e['asleep'] else 'awake'}
    return all(word in words for word in group.split('+'))


def main():
    out, prefix, groups = Path(sys.argv[1]), sys.argv[2], sys.argv[3:] or ['all']
    night, own = prefix.endswith(':night'), prefix.endswith(':own')
    prefix = prefix.split(':')[0]
    runs = {}
    pattern = re.compile(r'_(' + '|'.join(ARMS) + r')_(\d+)(_own)?(_night)?$')
    for path in sorted(out.glob(prefix+'*.json')):
        match = pattern.search(path.stem)
        if match and bool(match.group(4)) == night and bool(match.group(3)) == own:
            runs.setdefault(match.group(1), []).append(json.loads(path.read_text()))
    for group in groups:
        print(f'\n{prefix}{" night" if night else ""}{" own uptake" if own else ""} | {group}')
        print(f"{'arm':20}{'n':>6}{'esc%':>6}{'O2%':>6}{'unfin%':>7}{'O2 range':>10}{'avoid':>6}{'unav':>5}"
              f"{'slept':>6}{'lost':>5}{'start':>6}{'net':>6}{'towd':>6}{'away':>6}")
        for arm in ARMS:
            if arm not in runs:
                continue
            per = [[e for e in run['episodes'] if select(group, e)] for run in runs[arm]]
            rows = [e for part in per for e in part]
            if not rows:
                continue
            n = len(rows)
            dead = [e for e in rows if e['outcome'] == 'suffocated']
            share = lambda name: 100*sum(e['outcome'] == name for e in rows)/n
            seeds = [100*sum(e['outcome'] == 'suffocated' for e in part)/len(part) for part in per if part]
            med = lambda values: float(np.median(values)) if values else float('nan')
            print(f"{arm:20}{n:6}{share('escaped'):6.0f}{share('suffocated'):6.0f}{share('unfinished'):7.0f}"
                  f"{f'{min(seeds):.0f}-{max(seeds):.0f}':>10}"
                  f"{sum(e['avoidable'] for e in dead):6}{sum(not e['avoidable'] for e in dead):5}"
                  f"{sum(e['asleep_ticks'] > 0 for e in dead):6}"
                  f"{sum(e['avoidable'] and e['asleep_ticks'] > 0 and e['woke_avoidable'] is not True for e in dead):5}"
                  f"{med([e['distance'] for e in rows]):6.0f}"
                  f"{med([e['distance']-e.get('end_distance', e['distance']) for e in rows]):6.0f}"
                  f"{med([e['towards'] for e in rows]):6.0f}{med([e['away'] for e in rows]):6.0f}")
        totals = {arm: [r['totals'] for r in runs[arm]] for arm in ARMS if arm in runs}
        if group == 'all':
            print('run totals:', {arm: {k: sum(t.get(k, 0) for t in v) for k in v[0]}
                                  for arm, v in totals.items()})


if __name__ == '__main__':
    main()
