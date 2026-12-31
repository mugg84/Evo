"""Audit A6: static inventory of sleep, fatigue and shelter in the saves. No simulation steps."""
from pathlib import Path
from common import saves
from simulation import checkpoint
from profile_evolution import create_world
import numpy as np

def main():
    for path in saves():
        name = Path(path).name.split('-')[3][:8] if Path(path).name.startswith('2026') else Path(path).name
        name = Path(path).name[12:20] if Path(path).name.startswith('2026') else Path(path).name
        try:
            w, cfg, _ = checkpoint.load(Path(path), create_world)
        except Exception as e:
            print(f'{name}: LOAD FAIL {type(e).__name__}: {e}'); continue
        if not w.rest:
            print(f'{name}: no sleep system'); continue
        hz, pop = w.ticks_per_second, w.organisms
        r = w.sleep_rules
        kills = w.web.kills if w.web else 0
        print(f'\n== {name}: n={len(pop)} {w.history.tick/hz/60:.0f} min, day {w.daylight.period/hz:.0f}s, sleep_pct {r["sleep_pct"]}, '
              f'basal {r["sleep_basal_pct"]}, debt_cost {r["debt_cost_pct"]}, pressure_cost {r["pressure_cost_pct"]}, debt_slow {r["debt_slow_pct"]}, '
              f'sleep_damage {r["sleeping_damage_pct"]}, predation {bool(w.web)} kills {kills}, night_enabled {w.night_enabled}, shelter {bool(w.shelter)}')
        rows = np.array(w.rest.rows, float)
        day, night = rows[rows[:, 3] >= 50], rows[rows[:, 3] < 50]
        frac = lambda a: a[:, 1].sum() / max(a[:, 2].sum(), 1)
        h = np.array(w.rest.hours, float)
        clock = lambda hrs: h[hrs, 1].sum() / max(h[hrs, 0].sum(), 1)
        print(f'  asleep (5s samples, all history): day {frac(day):.2%} night {frac(night):.2%}; in cover among sleepers {h[:,2].sum()/max(h[:,1].sum(),1):.1%}')
        for lo, hi in zip(np.linspace(0, len(rows), 6).astype(int)[:-1], np.linspace(0, len(rows), 6).astype(int)[1:]):
            part = rows[lo:hi]
            d, n = part[part[:, 3] >= 50], part[part[:, 3] < 50]
            print(f'    t {part[0,0]/60:5.0f}-{part[-1,0]/60:5.0f} min: day {frac(d):6.2%} night {frac(n):6.2%} n_mean {part[:,2].mean():.0f}')
        print('  asleep by clock hour:', ' '.join(f'{i}:{clock([i]):.1%}' for i in range(0, 24, 2)))
        fat = np.array([o.fatigue for o in pop])
        age = np.array([(w.history.tick - max(w.lineage.records[o.uid].born, w.lineage.start)) / hz for o in pop])
        q = lambda v: ' '.join(f'{x:.2f}' for x in np.quantile(v, [.1, .5, .9, 1]))
        print(f'  living fatigue q10/50/90/max {q(fat)}; >1: {np.mean(fat>1):.1%}; age s q {q(age)}')
        recs = [w.lineage.inspect(u, w.web)[0] for u in range(1, len(w.lineage.records))]
        lives = [(l.death - l.born) / hz for l in recs if l.death is not None and l.born >= w.lineage.start]
        v = np.array(lives)
        wake = (1 - r['sleep_pct'] / 100) * w.daylight.period / hz
        print(f'  completed lives n={len(v)} median {np.median(v):.0f}s mean {v.mean():.0f}s; outlive 1 waking allowance ({wake:.0f}s) {np.mean(v>wake):.1%}, 2x {np.mean(v>2*wake):.1%}')
        share = np.array([(o.day_rest + o.night_rest) / max(o.days + o.nights, 1) for o in pop])
        old = age > 60
        print(f'  living creatures age>60s n={old.sum()}: lifetime sleep share q {q(share[old])}; never slept {np.mean(share[old]==0):.1%}; >30% {np.mean(share[old]>.3):.1%}')
        cell = w.shelter.cell(np.array([o.x for o in pop]), np.array([o.y for o in pop]))
        cover = w.shelter.strength[cell]
        sl = np.array([o.sleeping for o in pop])
        print(f'  map share with cover>0.25 {np.mean(w.shelter.strength>.25):.1%}, >0 {np.mean(w.shelter.strength>0):.1%}; '
              f'now in cover>0.25: awake {np.mean(cover[~sl]>.25):.1%}, asleep {np.mean(cover[sl]>.25) if sl.any() else float("nan"):.1%} (n asleep {sl.sum()})')

main()
