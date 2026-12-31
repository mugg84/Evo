"""Audit A6: does the day/night sleep difference recur over four full days? 3 runs of 2400 s on `long test`.

    .venv\\Scripts\\python.exe audit_scripts\\sleep_daynight.py
"""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from sleep_run import setup


def run(seed):
    w = setup('baseLT', seed)
    hz = w.ticks_per_second
    days = []
    for _ in range(4):
        count = dict(day=[0, 0], night=[0, 0])
        for _ in range(600 * hz):
            w.step()
            c = count['day' if w.daylight.light >= .5 else 'night']
            c[0] += sum(o.sleeping for o in w.organisms)
            c[1] += len(w.organisms)
        days.append((count['day'][0] / count['day'][1], count['night'][0] / count['night'][1], len(w.organisms)))
    return seed, days


if __name__ == '__main__':
    with ProcessPoolExecutor(3) as pool:
        for seed, days in pool.map(run, (1, 2, 3)):
            print(f'seed {seed}: ' + ' | '.join(f'day {i+1}: light {a:.1%} dark {b:.1%} ratio {a/b:.2f} n={n}'
                                                for i, (a, b, n) in enumerate(days)))
