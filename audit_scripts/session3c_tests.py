"""Controlled tests for the session 3C strike range and healing rate settings.

    python session3c_tests.py [copy of commit e023165, to compare default behaviour]

Writes only to temporary directories.
"""
import copy
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np

# "--hash ROOT" runs the same short world against another copy of the code.
HASH = len(sys.argv) > 2 and sys.argv[1] == '--hash'
sys.path.insert(0, sys.argv[2] if HASH else str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True
import configuration
from main import create_world
from simulation import checkpoint, interventions
from simulation.species import Survey

BASE = configuration.load()
BASE['evolution']['csv_auto'] = 0
FAILED = []
RATES = (10, 30, 60, 120)


def digest(ticks=1200):
    """All creatures adult so that strikes, wounds and healing all happen."""
    cfg = copy.deepcopy(BASE)
    cfg['evolution']['minimum_mating_age_s'] = 0.
    w = create_world(cfg)
    for _ in range(ticks):
        w.step()
    state = [(o.uid, o.x, o.y, o.energy, w.web.records[o.uid].health) for o in w.organisms]
    return f'{hashlib.sha256(repr(state).encode()).hexdigest()} {w.web.strikes} {w.web.kills} {w.history.births}'


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail else ''))
    if not ok:
        FAILED.append(name)


def pair(hz=30, cfg=None, **genetics):
    cfg = copy.deepcopy(cfg or BASE)
    cfg['organisms']['initial_population'] = 2
    cfg['world']['ticks_per_second'] = hz
    cfg['genetics'].update(genetics)
    w = create_world(cfg)
    w.history.tick = 250*hz
    return w


def resolve(w, distance=None, urge=0.):
    """One food-web update for a single possible strike by creature 0 on creature 1."""
    frame = SimpleNamespace(targets=[] if distance is None else [(0, 1, distance)], traits=None, bites=())
    energy = np.array([o.body.capacity/2 for o in w.organisms])
    before = energy.copy()
    w.web.resolve(w, frame, np.array([urge, 0.]), energy, np.ones(2), 1./w.ticks_per_second)
    return before - energy


def main():
    factory = configuration.load(configuration.FACTORY)
    for name, data in (('shipped', BASE), ('factory', factory)):
        g = data['genetics']
        check(f'{name} defaults', (g['jaw_damage'], g['strike_range'], g['heal_rate']) == (2., 1., .006),
              f"jaw {g['jaw_damage']}, range {g['strike_range']}, heal {g['heal_rate']}")

    # Reach: multiplier x (4 x (size a + size b) + 2), inclusive.
    for scale in (0., .5, 1., 2., 10.):
        results = []
        for offset in (-1e-6, 1e-6):
            w = pair(strike_range=scale)
            a, b = (o.body.genes.size for o in w.organisms)
            reach = scale*(4*(a+b)+2)
            resolve(w, max(0., reach+offset), urge=1.)
            results.append(w.web.strikes)
        check(f'strike range x{scale}', results == [1, 0],
              f'reach {reach:.2f}, strikes inside/outside {results}')

    # Healing per simulated second, independent of tick rate, costing 20 energy per health.
    for rate in (0., .006, .05, 1.):
        gains, costs = [], []
        for hz in RATES:
            cfg = copy.deepcopy(BASE)
            cfg['genetics'].update(metabolism_enabled=0)
            w = pair(hz, cfg, heal_rate=rate)
            hurt, well = (w.web.records[o.uid] for o in w.organisms)
            hurt.health = .2
            extra = 0.
            for _ in range(hz//2):
                spent = resolve(w)
                extra += spent[0] - spent[1]
                hurt.tissue = well.tissue = 100.  # No growth, so only healing differs.
            gains.append(hurt.health - .2)
            costs.append(extra)
        want = min(.8, rate*.5)
        check(f'healing {rate}/s', all(abs(g-want) < 1e-9 for g in gains)
              and all(abs(c-20*want) < 1e-6 for c in costs),
              f'0.5 s gains {[round(g, 5) for g in gains]}, energy {[round(c, 4) for c in costs]}')

    for key, value in (('strike_range', -1), ('strike_range', 11), ('heal_rate', -1), ('heal_rate', 2)):
        try:
            pair(**{key: value})
            ok = False
        except ValueError:
            ok = True
        check(f'rejects {key} {value}', ok)

    # Live edit, then save and reload.
    cfg = copy.deepcopy(BASE)
    cfg['evolution']['minimum_mating_age_s'] = 0.
    w = create_world(cfg)
    w.survey = Survey(w, cfg)
    for _ in range(30):
        w.step()
    allowed = interventions.fields(w)
    check('both live-editable', {('genetics', 'strike_range'), ('genetics', 'heal_rate')} <= allowed)
    draft = copy.deepcopy(cfg)
    draft['genetics'].update(strike_range=2., heal_rate=.02)
    interventions.apply(w, draft)
    check('live edit applied', (w.strike_range, w.heal_rate) == (2., .02))
    for _ in range(60):
        w.step()
    with tempfile.TemporaryDirectory() as folder:
        checkpoint.DIRECTORY = Path(folder)
        path = checkpoint.save(w, draft, 1., title='three-c')
        loaded, cfg2, _ = checkpoint.load(path, create_world)
        check('reload keeps settings', (loaded.strike_range, loaded.heal_rate) == (2., .02)
              and cfg2['genetics']['strike_range'] == 2.)
        for _ in range(90):
            w.step()
            loaded.step()
        state = lambda x: [(o.uid, o.x, o.y, o.energy, x.web.records[o.uid].health) for o in x.organisms]
        check('reload continues identically', state(w) == state(loaded))
        # A save written before this change has neither key.
        old = copy.deepcopy(BASE)
        del old['genetics']['strike_range'], old['genetics']['heal_rate']
        before = create_world(copy.deepcopy(old))
        before.survey = Survey(before, old)
        path = checkpoint.save(before, old, 1., title='three-b')
        loaded, cfg3, _ = checkpoint.load(path, create_world)
        check('Session 3B save loads with defaults', (loaded.strike_range, loaded.heal_rate) == (1., .006)
              and cfg3['genetics']['heal_rate'] == .006)

    from graphics import presets
    from graphics.settings import Settings, FIELDS
    keys = [(s, k) for s, k, *_ in FIELDS]
    ui = Settings(copy.deepcopy(BASE), 1600, 900)
    at = {k: keys.index(('genetics', k)) for k in ('jaw_damage', 'strike_range', 'heal_rate')}
    ui.values[at['jaw_damage']], ui.values[at['strike_range']], ui.values[at['heal_rate']] = '3.5', '1.5', '0.01'
    read = ui.read()['genetics']
    check('settings page reads fields', (read['strike_range'], read['heal_rate']) == (1.5, .01))
    ui.defaults_action('Restore factory settings')
    check('factory reset restores', [ui.values[at[k]] for k in at] == ['2.0', '1.0', '0.006'],
          str([ui.values[at[k]] for k in at]))
    with tempfile.TemporaryDirectory() as folder:
        path = presets.save(draft, Path(folder)/'preset.toml')
        values = presets.load(path, BASE, FIELDS)
        check('preset export/import', (values[at['strike_range']], values[at['heal_rate']]) == ('2.0', '0.02'))
        original = configuration.CONFIG
        configuration.CONFIG = Path(folder)/'config.toml'
        configuration.CONFIG.write_bytes(original.read_bytes())
        try:
            configuration.save_defaults({('genetics', 'strike_range'): 1.5, ('genetics', 'heal_rate'): .01})
            g = configuration.load(configuration.CONFIG)['genetics']
            check('saved defaults persist', (g['strike_range'], g['heal_rate']) == (1.5, .01))
        finally:
            configuration.CONFIG = original

    if len(sys.argv) > 1:
        run = lambda root: subprocess.run([sys.executable, __file__, '--hash', root], capture_output=True,
                                          text=True, check=True).stdout.strip()
        old, new = run(sys.argv[1]), run(str(Path(__file__).resolve().parents[1]))
        check('defaults identical to e023165 (1200 ticks)', old == new, f'strikes kills births {new.split()[1:]}')

    print(f'\n{len(FAILED)} failed')
    return bool(FAILED)


if __name__ == '__main__':
    if HASH:
        print(digest())
    else:
        sys.exit(main())
