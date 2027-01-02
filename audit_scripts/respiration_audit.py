"""Diagnostics for the respiration audit (2027-01). Reads and drives the simulation; changes no code.

    python respiration_audit.py budget | settings | sleep | clones OUT | evolve OUT | summary OUT

Single threaded, below normal priority. Results are JSON files in OUT.
"""
import copy
import json
import math
import os
import sys
from pathlib import Path

os.environ.setdefault('OMP_NUM_THREADS', '1')
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
if sys.platform == 'win32':
    import ctypes
    ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), 0x4000)
    # One logical processor: the last one.
    ctypes.windll.kernel32.SetProcessAffinityMask(ctypes.c_void_p(-1), ctypes.c_size_t(1 << (os.cpu_count()-1)))

import numpy as np

import configuration
import simulation.world as world_module
from simulation import checkpoint
from main import create_world
from simulation.genetics import Genes
from simulation.respiration import CAPACITY

FACTORY = configuration.load(configuration.FACTORY)
TERRAINS = {'land': dict(water_pct=0), 'mixed': dict(water_pct=45), 'water': dict(water_pct=100),
            'regions': dict(water_pct=45, feature_size=1200)}


def config(terrain='mixed', seed=42, **sections):
    cfg = copy.deepcopy(FACTORY)
    cfg['evolution']['csv_auto'] = 0
    cfg['world']['random_seed'] = cfg['terrain']['seed'] = seed
    cfg['terrain'].update(TERRAINS[terrain])
    for name, values in sections.items():
        cfg[name].update(values)
    return cfg


def demand(rate):
    return .52 + .74*rate/(1.+rate)


class Tap:
    """Record the extraction and energy rate the simulation itself passes to the oxygen update."""
    def __enter__(self):
        self.real = world_module.oxygen_delta
        def tap(extraction, rate, dt):
            self.extraction, self.rate = extraction.copy(), rate.copy()
            return self.real(extraction, rate, dt)
        world_module.oxygen_delta = tap
        return self

    def __exit__(self, *args):
        world_module.oxygen_delta = self.real


def budget():
    w = create_world(config())
    rows = []
    with Tap() as tap:
        for tick in range(900):
            before = {o.uid: o.oxygen for o in w.organisms}
            ids = [o.uid for o in w.organisms]
            w.step()
            after = {o.uid: o.oxygen for o in w.organisms}
            # The tapped values reproduce the stored oxygen exactly.
            for uid, e, r in zip(ids, tap.extraction, tap.rate):
                if uid in after:
                    want = min(1., max(0., before[uid]+(2*e-demand(r))/30/CAPACITY))
                    assert abs(want-after[uid]) < 1e-9, (tick, uid, want, after[uid])
            if tick % 30 == 0:
                sleeping = {o.uid: o.sleeping for o in w.organisms}
                rows += [(r, sleeping[u]) for u, r in zip(ids, tap.rate) if u in sleeping]
    rate = np.array([r for r, _ in rows])
    asleep = np.array([s for _, s in rows])
    out = {}
    for name, mask in (('awake', ~asleep), ('asleep', asleep)):
        r = rate[mask]
        q = np.quantile(r, (.1, .5, .9)) if len(r) else []
        out[name] = dict(n=int(mask.sum()), rate_q10_50_90=[round(float(x), 2) for x in q],
                         break_even_e=[round(float(demand(x)/2), 3) for x in q])
    print('formula reproduced on every creature-tick of 900 ticks')
    print(json.dumps(out))
    print('demand limits', demand(0), demand(1e9))
    print('seconds from full to empty (rows: energy rate; columns: extraction 0, .25, .4, .45, .5)')
    for r in (.3, .8, 1.5, 2.5, 6.):
        print(f'  r={r:<4} D={demand(r):.3f}', [round(CAPACITY/(demand(r)-2*e), 1) if demand(r) > 2*e else None
                                              for e in (0, .25, .4, .45, .5)])
    print('seconds from empty to full (e .5, .55, .6, .75, 1) at r=1.5',
          [round(CAPACITY/(2*e-demand(1.5)), 1) if 2*e > demand(1.5) else None for e in (.5, .55, .6, .75, 1)])
    # Body genes: energy rate at full thrust on flat ground, from the same expression the world uses.
    g = w.genetics
    print('gene effect at full thrust (rate, demand, break-even e)')
    for name, genes in (('size .6', Genes(size=.6)), ('size 1', Genes()), ('size 1.6', Genes(size=1.6)),
                        ('muscle .6', Genes(muscle=.6)), ('muscle 1.6', Genes(muscle=1.6)),
                        ('metabolism .6', Genes(metabolism=.6)), ('metabolism 1.6', Genes(metabolism=1.6))):
        b = g.express(genes, w)
        r = b.basal + b.movement + .35
        print(f'  {name:<15} r={r:.2f}  D={demand(r):.3f}  e*={demand(r)/2:.3f}')


def settings():
    import settings_stage4_tests as s4
    ticks = s4.TICKS
    keys = [('brain', 'wake_oxygen_pct'), ('brain', 'resume_oxygen_pct'),
            ('evolution', 'instinct_oxygen_low_pct'), ('evolution', 'instinct_oxygen_full_pct')]
    w = s4.world(copy.deepcopy(s4.BUSY))
    lowest, ready = 1., 0
    for _ in range(ticks):
        w.step()
        lowest = min([lowest]+[o.oxygen for o in w.organisms])
    print(f'stage 4 scenario: {ticks} ticks ({ticks/30:.0f} s), lowest oxygen of any creature {lowest:.3f}')
    values = {keys[0]: 33., keys[1]: 70., keys[2]: 45., keys[3]: 90.}

    def prepared(cfg):
        world = s4.world(cfg)
        for i, o in enumerate(world.organisms):
            o.oxygen = .2 + .4*(i % 20)/19  # The only difference from the stage 4 scenario.
        return world

    for key in keys:
        cfg = s4.changed(s4.BUSY, key, values[key])
        base = s4.state(s4.run(prepared(copy.deepcopy(s4.BUSY)), ticks))
        live = prepared(copy.deepcopy(s4.BUSY))
        s4.apply(live, copy.deepcopy(cfg))
        a = s4.state(s4.run(live, ticks))
        b = s4.state(s4.run(prepared(copy.deepcopy(cfg)), ticks))
        print(f'{".".join(key):<36} changes the run: {bool(s4.differing(b, base))}   '
              f'live equals created: {not s4.differing(a, b)}')


def still_brain(w, sleep, thrust):
    """Make a brain ignore its senses: constant sleep urge and thrust."""
    for o in w.organisms:
        o.brain.hidden[:] = 0.
        o.brain.output[:] = 0.
        bias = o.brain.output[-1]
        bias[:] = -9.
        bias[0] = 0.
        bias[1] = 9. if thrust else -9.
        bias[-1] = 9. if sleep else -9.
        if o.brain.feedback is not None:
            o.brain.feedback[:] = 0.
    w._brain_cache = None


def one(e, sleep, thrust, wake=25., ground='land', seconds=240):
    """A single creature that never changes its mind, in one medium."""
    cfg = config(ground, organisms=dict(initial_population=1), food=dict(initial_count=0, regeneration_per_second=0),
                 brain=dict(wake_oxygen_pct=wake, resume_oxygen_pct=max(wake, 35.), recurrence=0))
    w = create_world(cfg)
    o = w.organisms[0]
    o.aquatic = e if ground == 'water' else 1-e
    still_brain(w, sleep, thrust)
    woke = None
    slept = False
    low = 1.
    for tick in range(1, seconds*30+1):
        was = o.sleeping
        w.step()
        slept |= o.sleeping
        if was and not o.sleeping and w.organisms and woke is None:
            woke = tick/30
        low = min(low, o.oxygen)
        if not w.organisms:
            return dict(died_s=round(tick/30, 1), of='oxygen' if o.oxygen <= 0 else 'energy', woke_s=woke, slept=slept)
    return dict(died_s=None, woke_s=woke, slept=slept, lowest=round(low, 2), oxygen=round(o.oxygen, 2))


def sleep():
    for e in (.3, .4, .45, .5):
        for name, args in (('awake still', dict(sleep=False, thrust=False)),
                           ('awake moving', dict(sleep=False, thrust=True)),
                           ('asleep, wake at 25%', dict(sleep=True, thrust=False)),
                           ('asleep, never woken', dict(sleep=True, thrust=False, wake=0.))):
            print(f'land e={e:<4} {name:<20}', one(e, **args))


def follow(w, seconds, sample_every=None):
    """Run and count what respiration does, without changing anything."""
    c = dict(creature_s=0, wet_s=0, low_s=0, low_wet_s=0, draining_s=0, oxygen_deaths=0, deaths=0,
             oxygen_deaths_water=0, oxygen_deaths_asleep=0, crossings_low=0, low_ticks=0, crossings_high=0,
             high_ticks=0, asleep_s=0, asleep_draining_s=0)
    meals0 = {}
    series = []
    wet_before = {}
    mobility = w.mobility
    with Tap() as tap:
        for tick in range(seconds*30):
            if not w.organisms:
                break
            pop = w.organisms
            before = [(o, o.sleeping, o.oxygen) for o in pop]
            kept = [w.lineage.records[o.uid] for o in pop]
            w.step()
            draining = 2*tap.extraction < demand(tap.rate)
            for (o, was_asleep, air), record, bad in zip(before, kept, draining.tolist()):
                wet = bool(mobility.water[mobility.cell(o)])
                c['creature_s'] += 1
                c['wet_s'] += wet
                c['draining_s'] += bad
                if o.oxygen < .25:
                    c['low_s'] += 1
                    c['low_wet_s'] += wet
                if o.sleeping:
                    c['asleep_s'] += 1
                    c['asleep_draining_s'] += bad
                crossed = o.uid in wet_before and wet != wet_before[o.uid]
                wet_before[o.uid] = wet
                if air < .25:
                    c['low_ticks'] += 1
                    c['crossings_low'] += crossed
                elif air > .75:
                    c['high_ticks'] += 1
                    c['crossings_high'] += crossed
                if o.uid not in w.lineage.living:
                    c['deaths'] += 1
                    if record.hypoxia:
                        c['oxygen_deaths'] += 1
                        c['oxygen_deaths_water'] += wet
                        c['oxygen_deaths_asleep'] += was_asleep or o.sleeping
            if sample_every and (tick+1) % (sample_every*30) == 0 and w.organisms:
                series.append(dict(t=(tick+1)//30, alive=len(w.organisms),
                                   aquatic=round(float(np.mean([o.aquatic for o in w.organisms])), 3),
                                   aquatic_sd=round(float(np.std([o.aquatic for o in w.organisms])), 3),
                                   swim=round(float(np.mean([o.swim for o in w.organisms])), 3),
                                   births=w.history.births))
    for key in ('creature_s', 'wet_s', 'low_s', 'low_wet_s', 'draining_s', 'asleep_s', 'asleep_draining_s'):
        c[key] = round(c[key]/30, 1)
    return c, series


GROUPS = ((0, 0), (0, 1), (1, 0), (1, 1), (.25, .25), (.5, .5), (.75, .75), (.5, 0), (.5, 1))


def clones(out):
    """Fresh brains and equal bodies' genes, fixed (aquatic, swim) groups, no births."""
    for terrain in TERRAINS:
        for seed in (1, 2, 3):
            path = out/f'clones_{terrain}_{seed}.json'
            if path.exists():
                continue
            w = create_world(config(terrain, seed, evolution=dict(minimum_mating_age_s=1e5),
                                    organisms=dict(initial_population=450), food=dict(max_count=450,
                                    initial_count=750, regeneration_per_second=38.)))
            group, kept = {}, {}
            for i, o in enumerate(w.organisms):
                aq, sw = GROUPS[i % len(GROUPS)]
                group[o.uid] = i % len(GROUPS)
                o.aquatic, o.swim = float(aq), float(sw)
                record = kept[o.uid] = w.lineage.records[o.uid]
                record.aquatic, record.swim = o.aquatic, o.swim
            life = np.zeros(len(group)+1)
            for tick in range(200*30):
                for o in w.organisms:
                    life[o.uid] += 1
                if not w.organisms:
                    break
                w.step()
            rows = []
            for g, (aq, sw) in enumerate(GROUPS):
                ids = [u for u, k in group.items() if k == g]
                records = [kept[u] for u in ids]
                rows.append(dict(aquatic=aq, swim=sw, n=len(ids), alive=sum(u in w.lineage.living for u in ids),
                                 mean_life_s=round(float(np.mean([life[u] for u in ids]))/30, 1),
                                 meals_per_min=round(sum(sum(r.meals[:3]) for r in records)
                                                     / (sum(life[u] for u in ids)/1800), 2),
                                 oxygen_deaths=sum(r.hypoxia for r in records),
                                 wet_share=round(sum(r.wet for r in records)/sum(life[u] for u in ids), 2)))
            path.write_text(json.dumps(rows))
            print(path.name, flush=True)


def probe(w):
    """How the living brains respond when only the oxygen inputs are changed."""
    pop = w.organisms
    signals = w._sense()
    out = {}
    trend = w.extra_start + world_module.redesign.TREND
    for name, changes in (('level 1.0 to 0.15', ((w.oxygen_input, 1., .15),)),
                          ('trend 0 to -1', ((trend, 0., -1.),))):
        a, b = signals.copy(), signals.copy()
        for column, before, after in changes:
            a[:, column], b[:, column] = before, after
        x, y = w._decisions(a).copy(), w._decisions(b).copy()
        d = y-x
        out[name] = dict(turn_abs=round(float(np.abs(d[:, 0]).mean()), 3), thrust=round(float(d[:, 1].mean()), 3),
                         thrust_down=round(float((d[:, 1] < -.1).mean()), 2),
                         thrust_up=round(float((d[:, 1] > .1).mean()), 2),
                         sleep=round(float(d[:, -1].mean()), 3))
    return out


def keep(w, cfg, out, name):
    checkpoint.DIRECTORY = out/'saves'  # Ignored by Git.
    return checkpoint.save(w, cfg, 1., title=name)


def evolve(out):
    """Short-generation evolution from founders: does selection move the respiration trait?"""
    fast = dict(minimum_mating_age_s=20., cooldown_seconds=10.)
    arms = [(t, s, 50.) for t in TERRAINS for s in (1, 2, 3)] + [('mixed', s, 0.) for s in (1, 2, 3)]
    for terrain, seed, instinct in arms:
        path = out/f'evolve_{terrain}_{seed}_{instinct:g}.json'
        if path.exists():
            continue
        cfg = config(terrain, seed, evolution=dict(fast, instinct_pct=instinct), genetics=dict(mutation_pct=30.))
        w = create_world(cfg)
        fresh = probe(w)
        counts, series = follow(w, 600, sample_every=100)
        result = dict(counts=counts, series=series, fresh=fresh, evolved=probe(w) if w.organisms else None,
                      reasons=w.rest.reasons, births=w.history.births)
        if w.organisms:
            keep(w, cfg, out, path.stem)  # Evolved brains, for later behaviour tests.
        path.write_text(json.dumps(result))
        print(path.name, series[-1] if series else None, flush=True)


def summary(out):
    for terrain in TERRAINS:
        runs = [json.loads(p.read_text()) for p in sorted(out.glob(f'clones_{terrain}_*.json'))]
        if runs:
            print(f'\nclones, {terrain} ({len(runs)} seeds): aquatic swim | alive% life_s meals/min O2-death% wet')
            for k, (aq, sw) in enumerate(GROUPS):
                r = [run[k] for run in runs]
                print(f'  {aq:<4} {sw:<4} | {100*sum(x["alive"] for x in r)/sum(x["n"] for x in r):5.0f}'
                      f' {np.mean([x["mean_life_s"] for x in r]):6.0f} {np.mean([x["meals_per_min"] for x in r]):7.1f}'
                      f' {100*sum(x["oxygen_deaths"] for x in r)/sum(x["n"] for x in r):6.0f}'
                      f' {np.mean([x["wet_share"] for x in r]):6.2f}')
    names = sorted({p.name.rsplit('_', 2)[0].split('_')[1] + ' ' + p.stem.rsplit('_', 1)[1]
                    for p in out.glob('evolve_*.json')})
    for name in names:
        terrain, instinct = name.split()
        runs = [json.loads(p.read_text()) for p in sorted(out.glob(f'evolve_{terrain}_*_{instinct}.json'))]
        print(f'\nevolve {terrain}, instinct {instinct} ({len(runs)} seeds)')
        for run in runs:
            s, c = run['series'][-1], run['counts']
            low = 100*c['crossings_low']/max(c['low_ticks'], 1)*30*60/100
            high = 100*c['crossings_high']/max(c['high_ticks'], 1)*30*60/100
            print(f'  alive {s["alive"]:4} births {run["births"]:5} aquatic {s["aquatic"]:.3f}±{s["aquatic_sd"]:.3f}'
                  f' swim {s["swim"]:.3f} | O2 deaths {c["oxygen_deaths"]}/{c["deaths"]}'
                  f' (water {c["oxygen_deaths_water"]}, asleep {c["oxygen_deaths_asleep"]})'
                  f' | per creature-time: wet {c["wet_s"]/c["creature_s"]:.0%} draining {c["draining_s"]/c["creature_s"]:.0%}'
                  f' low {c["low_s"]/c["creature_s"]:.1%} | medium changes/min low {low:.1f} high {high:.1f}'
                  f' | asleep draining {c["asleep_draining_s"]/max(c["asleep_s"], 1):.0%} | wakes by O2 {run["reasons"][2]}'
                  f' of {sum(run["reasons"])}')
            print('    aquatic by 100 s', [x['aquatic'] for x in run['series']])
        for stage in ('fresh', 'evolved'):
            for probe_name in ('level 1.0 to 0.15', 'trend 0 to -1'):
                rows = [r[stage][probe_name] for r in runs if r[stage]]
                print(f'  {stage:<8}{probe_name:<18}', {k: round(float(np.mean([x[k] for x in rows])), 3)
                                                     for k in rows[0]})


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode in ('clones', 'evolve', 'summary'):
        folder = Path(sys.argv[2])
        folder.mkdir(parents=True, exist_ok=True)
        dict(clones=clones, evolve=evolve, summary=summary)[mode](folder)
    else:
        dict(budget=budget, settings=settings, sleep=sleep)[mode]()
