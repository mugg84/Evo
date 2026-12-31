"""Audit A5: oxygen and energy physiology of the saved creatures. Analytic; one tick per save to validate."""
from pathlib import Path
from collections import deque
from common import load, saves
import numpy as np
import simulation.world as world_module
from simulation.respiration import basal_factor, CAPACITY

def demand(rate):
    return .52 + .74 * rate / (1. + rate)

def rates(w, wet, e, thrust, turn=.4, asleep=False, cost=None, temp_dev=None, parts=False):
    """Oxygen demand rate and energy/s for every creature, mirroring World._advance."""
    t, g, pop = w._physiology, w.genetics, w.organisms
    n = len(pop)
    base = t.basal * basal_factor(np.broadcast_to(e, n), w.respiratory_swing)
    basal = base + (0 if asleep else turn) * t.turning
    dev = temp_dev
    excess = np.maximum(0., np.abs(dev) - t.tolerance)
    basal = basal + t.basal * (t.upkeep + np.minimum(1.5, (excess / 14.) ** 2))
    basal = basal * (w.sleep_rules['sleep_basal_pct'] / 100. if asleep else 1.)
    basal = basal + t.neural + w.perception.smell_cost * t.smell ** 2 + w.perception.cost * t.night ** 2
    basal = basal + g.fin_upkeep * t.fins
    thrust = 0. if asleep else thrust
    move = t.movement * cost * (1 + g.tail_cost * t.tails * thrust) * (1 - g.fin_saving * t.fins * wet)
    return basal + t.digestion + thrust * move, basal + t.digestion + thrust * move

def prepare(w):
    """Run one tick, capturing the simulation's own respiration rate to validate the formula."""
    seen = {}
    original = world_module.oxygen_delta
    def capture(extraction, rate, dt):
        seen['e'], seen['rate'] = extraction.copy(), rate.copy()
        return original(extraction, rate, dt)
    world_module.oxygen_delta = capture
    ids = [o.uid for o in w.organisms]
    before = {o.uid: (o.x, o.y) for o in w.organisms}
    w.step()
    world_module.oxygen_delta = original
    return ids, before, seen

def terrain_stats(w):
    """Grid distance (world units) from each cell to the other medium, and patch sizes."""
    water = w.terrain.elevation < 0
    rows, cols = water.shape
    cell = w.width / cols
    out = {}
    for name, mask in (('water', water), ('land', ~water)):
        dist = np.full(water.shape, -1)
        queue = deque()
        for r, c in zip(*np.nonzero(~mask)):
            dist[r, c] = 0; queue.append((r, c))
        while queue:
            r, c = queue.popleft()
            for a, b in (((r+1) % rows, c), ((r-1) % rows, c), (r, (c+1) % cols), (r, (c-1) % cols)):
                if dist[a, b] < 0:
                    dist[a, b] = dist[r, c] + 1; queue.append((a, b))
        d = dist[mask] * cell
        out[name] = (mask.mean(), np.median(d), np.quantile(d, .9), d.max())
    return out

def main():
    print('== Generic demand table: break-even extraction e* = demand/2 (supply is 2e)')
    print('rate  demand  e*    both-media window    s to empty from full at e=0 / 0.2 / 0.4')
    for r in (.4, .7, 1., 1.3, 1.85, 2.5, 4.):
        d = demand(r); es = d / 2
        window = f'{es:.3f}-{1-es:.3f}' if es <= .5 else 'none'
        print(f'{r:4.2f}  {d:.3f}  {es:.3f}  {window:14}  ' + ' / '.join(f'{CAPACITY/(d-2*e):6.1f}' if d > 2*e else '   inf' for e in (0, .2, .4)))
    print('\n== Full recovery seconds (0 -> 1) in a medium with extraction e at rate 1.0:',
          {e: round(CAPACITY / (2*e - demand(1.)), 1) for e in (.5, .6, .8, 1.)})

    for name in ('17-54-19', 'long test', '17-10-45', '14-36-24', '13-32-45'):
        w, cfg = load(next(p for p in saves() if name in p))
        ids, before, seen = prepare(w)
        pop = w.organisms
        born_ok = [o.uid for o in pop if o.uid in before]
        keep = np.array([ids.index(o.uid) for o in pop if o.uid in before])
        # rebuild traits for the current population
        w._physiology = world_module.Physiology(w)
        x = np.array([o.x for o in pop]); y = np.array([o.y for o in pop])
        cell = ((y*w.terrain.y_scale).astype(int) % w.terrain.elevation.shape[0],
                (x*w.terrain.x_scale).astype(int) % w.terrain.elevation.shape[1])
        aq = np.array([o.aquatic for o in pop])
        temp = w.climate.temperature
        water = w.terrain.elevation < 0
        print(f'\n######## {name}: n={len(pop)}; rate captured from one tick: median {np.median(seen["rate"]):.2f} '
              f'p10 {np.quantile(seen["rate"],.1):.2f} p90 {np.quantile(seen["rate"],.9):.2f} max {seen["rate"].max():.2f}')
        print('  terrain (share, median/p90/max distance to the other medium):',
              {k: tuple(round(float(v), 2) for v in s) for k, s in terrain_stats(w).items()})
        for medium, wet in (('land', False), ('water', True)):
            e = aq if wet else 1 - aq
            mask = water if wet else ~water
            dev = float(np.mean(temp[mask])) + (w.daylight.water_delta if wet else w.daylight.land_delta) - w._physiology.optimum
            cost = float(np.mean(w.mobility.cost[mask]))
            print(f'  -- {medium} (mean terrain movement factor {cost:.2f})')
            for label, thrust, asleep in (('asleep', 0, True), ('still', 0, False), ('half', .5, False), ('full', 1., False)):
                r, _ = rates(w, wet, e, thrust, asleep=asleep, cost=cost, temp_dev=dev)
                net = (2*e - demand(r)) / CAPACITY
                empt = np.where(net < 0, 1. / np.maximum(-net, 1e-12), np.inf)
                print(f'     {label:6} energy/s {r.mean():.2f}  deplete {np.mean(net<0):5.0%}  median s-to-empty of those '
                      f'{np.median(empt[net<0]) if (net<0).any() else float("nan"):6.0f}  p10 {np.quantile(empt[net<0],.1) if (net<0).any() else float("nan"):6.0f}')
        # value of respiratory specialisation, reference creature = each real body with e replaced
        print('  -- same bodies, forced extraction: energy/s at half thrust and share that deplete at half / full thrust')
        for a in (0., .25, .4, .5, .6, .75, 1.):
            row = []
            for wet in (False, True):
                e = np.full(len(pop), a if wet else 1-a)
                mask = water if wet else ~water
                dev = float(np.mean(temp[mask])) - w._physiology.optimum
                cost = float(np.mean(w.mobility.cost[mask]))
                out = []
                for th in (.5, 1.):
                    r, _ = rates(w, wet, e, th, cost=cost, temp_dev=dev)
                    out.append(np.mean(2*e < demand(r)))
                    if th == .5: en = r.mean()
                row.append(f'{"water" if wet else "land"}: {en:.3f} e/s, {out[0]:4.0%}/{out[1]:4.0%}')
            print(f'     aquatic {a:4.2f}  ' + ' | '.join(row))

main()
