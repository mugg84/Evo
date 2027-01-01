"""Session 4B integration checks: combined mechanics, save/reload, kernels, presets, live edits, crash log.

    python session4b_checks.py combined midrun native presets live crash

Writes only to a temporary directory. `presets` also tries to import the files in reports/ (read only).
"""
import copy
import hashlib
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
import configuration
import presets
from main import create_world
from simulation import checkpoint, interventions, accelerator
from simulation.species import Survey
from simulation.world import Physiology
from simulation.brain import Brain

BASE = configuration.load()
BASE['evolution']['csv_auto'] = 0
FAILED = []


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail else ''), flush=True)
    if not ok:
        FAILED.append(name)


OFF_UPGRADES = [('brain', 'predation'), ('brain', 'shelter'), ('brain', 'sleep'), ('brain', 'sensory_memory'),
                ('brain', 'recurrence'), ('brain', 'interactions'), ('terrain', 'temperature'),
                ('terrain', 'respiration'), ('terrain', 'movement'), ('terrain', 'day_night'), ('terrain', 'seasons')]


def scenario(name):
    c = copy.deepcopy(BASE)
    ev = c['evolution']
    # Compress the life cycle so births, combat and sleep all happen within the run.
    ev.update(minimum_mating_age_s=5., cooldown_seconds=3.)
    if name == 'factory':
        c = configuration.load(configuration.FACTORY)
        c['evolution'].update(minimum_mating_age_s=5., cooldown_seconds=3., csv_auto=0)
    elif name == 'large+moisture+limits':
        c['world'].update(width=2800, height=2000)
        c['terrain']['fungi_moisture_range'] = 30.
        c['food'].update(algae_max=120, fruit_max=60, fungi_max=60, max_count=400)
    elif name == 'hz10':
        c['world']['ticks_per_second'] = 10
    elif name == 'hz60':
        c['world']['ticks_per_second'] = 60
    elif name == 'short seasons':
        c['terrain'].update(day_seconds=10, season_days=1)
        c['brain'].update(fatigue_seconds=15.)
    elif name == 'no genetics':
        c['genetics']['enabled'] = 0
    elif name == 'no diet':
        c['diet']['enabled'] = 0
    elif name == 'no terrain':
        c['terrain']['enabled'] = 0
    elif name == 'all upgrades off':
        for s, k in OFF_UPGRADES:
            c[s][k] = 0
    elif name == 'no senses':
        c['brain'].update(sector_vision=0, vibration=0, smell=0, night_gene=0, pain_input=0, touch_input=0)
    return c


def new(cfg):
    w = create_world(cfg)
    w.survey = Survey(w, cfg, None)
    return w


def state(w):
    h = hashlib.sha256()
    for o in w.organisms:
        h.update(repr((o.uid, o.x, o.y, o.heading, o.energy, o.oxygen, o.fatigue, o.sleeping, o.willingness,
                       o.pain, o.hurt, tuple(o.mate_scent), o.oxygen_trend, o.ready_tick, o.contacts)).encode())
        h.update(o.brain.hidden.tobytes() + o.brain.output.tobytes())
        if o.brain.state is not None:
            h.update(o.brain.state.tobytes())
    h.update(repr([(f[0], f[1], f.kind) for f in w.food]).encode())
    if w.web:
        h.update(repr([(b.x, b.y, b.energy, b.killer) for b in w.web.remains]).encode())
        h.update(repr([(o.uid, w.web.records[o.uid].health, w.web.records[o.uid].tissue) for o in w.organisms]).encode())
    if w.memory:
        h.update(w.memory.data.tobytes())
    h.update(repr((w.history.births, w.history.deaths, w._food_credit)).encode())
    return h.hexdigest()


def invariants(w, initial):
    bad = []
    pop = w.organisms
    if len(pop) != initial + w.history.births - w.history.deaths:
        bad.append('population accounting')
    for o in pop:
        cap = o.body.capacity if o.body else w.max_energy
        if not (0 < o.energy <= cap + 1e-9):
            bad.append(f'energy {o.energy}/{cap}')
        if not (0 < o.oxygen <= 1):
            bad.append(f'oxygen {o.oxygen}')
        if not (0 <= o.x < w.width + 1e-9 and 0 <= o.y < w.height + 1e-9):
            bad.append(f'position {o.x},{o.y}')
        if not 0 <= o.fatigue <= w.sleep_rules['fatigue_limit']:
            bad.append(f'fatigue {o.fatigue}')
        if o.brain.hidden.shape != (w.inputs + 1, len(o.brain.ids)):
            bad.append('brain shape')
        if not w.structure.low <= len(o.brain.ids) <= w.structure.high:
            bad.append('brain width')
        if w.web:
            h = w.web.records[o.uid]
            if not (0 < h.health <= 1 + 1e-12 and h.tissue >= 0):
                bad.append(f'health {h.health} tissue {h.tissue}')
    if pop:
        signals = w._sense()
        if signals.shape[1] != w.inputs or not np.isfinite(signals).all() or np.abs(signals).max() > 1 + 1e-9:
            bad.append(f'inputs range {np.abs(signals).max()}')
        batched = w._decisions(signals, advance=False)
        single = np.array([o.brain.decide(signals[i]) for i, o in enumerate(pop)])
        if not np.allclose(batched, single, atol=1e-12):
            bad.append('batched decisions differ from single')
        cached = getattr(w, '_physiology', None)
        if cached is not None and cached.members == [o.uid for o in pop]:
            fresh = Physiology(w)
            for key, value in vars(fresh).items():
                if isinstance(value, np.ndarray) and not np.array_equal(value, getattr(cached, key)):
                    bad.append('physiology cache ' + key)
    if w.memory and w.memory.ids != [o.uid for o in pop]:
        bad.append('memory alignment')
    if w.web and any(not (b.energy > 0) for b in w.web.remains):
        bad.append('carcass energy')
    return bad


def roundtrip(label, w, cfg, folder, ticks=300):
    checkpoint.DIRECTORY = folder
    path = checkpoint.save(w, cfg, 1.0, title='rt')
    loaded, lcfg, _ = checkpoint.load(path, create_world)
    loaded.survey = Survey(loaded, lcfg, vars(loaded).pop('survey_state', None))
    same = state(loaded) == state(w)
    first = None
    for t in range(ticks):
        w.step()
        loaded.step()
        if first is None and state(loaded) != state(w):
            first = t + 1
    path.unlink()
    check(f'{label}: save/load identical and continues {ticks} ticks',
          same and first is None, f'loaded equal={same}, first divergence tick={first}')


def combined(folder):
    for name in ('shipped', 'factory', 'large+moisture+limits', 'hz10', 'hz60', 'short seasons',
                 'no genetics', 'no diet', 'no terrain', 'all upgrades off', 'no senses'):
        try:
            cfg = scenario(name)
            w = new(cfg)
            initial = len(w.organisms)
            seen = []
            ticks = 45 * w.ticks_per_second
            for t in range(ticks):
                w.step()
                if t % 60 == 0 or t == ticks - 1:
                    seen += invariants(w, initial)
                if not w.organisms:
                    break
            info = (f'alive {len(w.organisms)}, births {w.history.births}, deaths {w.history.deaths}, '
                    f'strikes {w.web.strikes if w.web else 0}, kills {w.web.kills if w.web else 0}, '
                    f'asleep {sum(o.sleeping for o in w.organisms)}')
            check(f'{name}: invariants over {ticks} ticks', not seen, info + ('; ' + '; '.join(sorted(set(seen))[:5]) if seen else ''))
            if w.organisms:
                roundtrip(name, w, cfg, folder)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            check(f'{name}: runs without error', False, repr(exc))


def midrun(folder):
    cfg = scenario('all upgrades off')
    cfg['brain']['interactions'] = 0
    w = new(cfg)
    seed = cfg['world']['random_seed']
    for _ in range(200):
        w.step()
    # Same calls and config updates as the hotkeys in graphics/renderer.py.
    steps = [('K memory', lambda: w.enable_memory(), ('brain', {'sensory_memory': 1})),
             ('N recurrence', lambda: w.enable_recurrence(), ('brain', {'recurrence': 1})),
             ('I interactions', lambda: w.enable_interactions(seed), ('brain', {'interactions': 1})),
             ('P predation', lambda: w.enable_predation(seed), ('brain', {'predation': 1, 'interactions': 1})),
             ('B shelter', lambda: w.enable_shelter(seed), ('brain', {'shelter': 1, 'interactions': 1})),
             ('Z sleep', lambda: w.enable_rest(cfg['terrain']), ('brain', {'sleep': 1})),
             ('S seasons', lambda: w.enable_seasons(cfg['terrain']), ('terrain', {'day_night': 1, 'seasons': 1})),
             ('T temperature', lambda: w.enable_temperature(seed), ('terrain', {'temperature': 1})),
             ('O respiration', lambda: w.enable_respiration(seed), ('terrain', {'respiration': 1})),
             ('M movement', lambda: w.enable_movement(seed), ('terrain', {'movement': 1}))]
    for label, enable, (section, values) in steps:
        try:
            enable()
            cfg[section].update(values)
            if label == 'Z sleep':
                cfg['terrain']['day_night'] = 1
            w.survey = Survey(w, cfg)
            for _ in range(150):
                w.step()
            roundtrip('mid-run ' + label, w, cfg, folder, 150)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            check(f'mid-run {label}', False, repr(exc))


def native(root=None):
    code = ('import sys,copy; sys.dont_write_bytecode=True; sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[2]);'
            'import session4b_checks as f; from simulation import accelerator;'
            'c=f.scenario(sys.argv[3]); w=f.new(c)\n'
            'for _ in range(900): w.step()\n'
            'print(accelerator.status, f.state(w), len(w.organisms), w.history.births)')
    for name in ('shipped', 'large+moisture+limits'):
        out = []
        for numpy_only in ('', '1'):
            env = {**os.environ, 'EVOLUTION_NUMPY': numpy_only}
            r = subprocess.run([sys.executable, '-B', '-X', 'faulthandler', '-c', code, str(ROOT), str(Path(__file__).parent), name],
                               capture_output=True, text=True, env=env, timeout=500)
            if r.returncode:
                print(r.returncode, r.stdout, r.stderr)
            out.append(r.stdout.split())
        ok = all(len(o) >= 4 for o in out) and out[0][-3:] == out[1][-3:]
        check(f'{name}: native kernels and NumPy fallback identical after 900 ticks', ok,
              ' | '.join(' '.join([*o[:-3], o[-3][:10], *o[-2:]]) for o in out))


def preset_checks(folder):
    from graphics.settings import FIELDS, Settings
    draft = copy.deepcopy(configuration.load())
    draft['world'].update(width=2000, height=1500)
    draft['genetics']['strike_range'] = 2.5
    draft['evolution']['instinct_pct'] = 80.
    draft['food']['algae_max'] = 77
    path = presets.save(draft, folder / 'p.toml')
    values = presets.load(path, configuration.load(), FIELDS)
    expect = [str(k(draft[s][n])) for s, n, _, k, _ in FIELDS]
    check('preset export then import gives the same values', values == expect)
    base = configuration.load()
    for file in presets.files():
        try:
            presets.load(file, base, FIELDS)
            print('     imports   ', file.name)
        except Exception as exc:
            print('     REJECTED  ', file.name, '->', type(exc).__name__, str(exc)[:80])


def live_edits():
    cfg = scenario('shipped')
    w = new(cfg)
    for _ in range(600):
        w.step()
    fields = sorted(interventions.fields(w))
    failed = []
    for s, k in fields:
        trial = copy.deepcopy(w.survey.config)
        old = trial[s][k]
        if k in ('scent_compatibility', 'wake_damage', 'wake_contact'):
            trial[s][k] = 0 if old else 1
        else:
            trial[s][k] = type(old)(old * .9) if old else type(old)(1)
        if k == 'sleep_entry':
            trial[s][k] = .7
        if trial[s][k] == old:
            trial[s][k] = old + 1
        try:
            interventions.apply(w, trial)
            for _ in range(3):
                w.step()
        except ValueError as exc:
            failed.append(f'{s}.{k}: {exc}')
    check(f'live apply, one field at a time ({len(fields)} fields)', not failed, '; '.join(failed)[:400])


def crash_log(folder):
    def run(body, name):
        log = folder / (name + '.log')
        code = (f'import sys; sys.path.insert(0, r"{ROOT}"); sys.dont_write_bytecode=True\n'
                f'import crashlog, pathlib; crashlog.install(pathlib.Path(r"{log}"))\n' + body)
        r = subprocess.run([sys.executable, '-B', '-c', code], capture_output=True, text=True, timeout=120)
        return r, log.read_text(encoding='utf-8') if log.exists() else ''
    r, t = run('raise RuntimeError("boom-main")', 'main')
    check('crash log: main thread', r.returncode == 1 and 'boom-main' in t and 'Unhandled exception' in t)
    r, t = run('import threading\ndef f(): raise RuntimeError("boom-thread")\nx=threading.Thread(target=f); x.start(); x.join()', 'thread')
    check('crash log: other thread', 'boom-thread' in t)
    r, t = run('import ctypes; ctypes.string_at(0)', 'native')
    check('crash log: native access violation', r.returncode != 0 and ('access violation' in t.lower() or 'fatal' in t.lower()), f'rc={r.returncode}')
    r, t = run('import ctypes\nCB=ctypes.CFUNCTYPE(None)\ndef f(): raise RuntimeError("boom-callback")\nCB(f)()', 'callback')
    check('crash log: ignored error in native callback', 'boom-callback' in t)
    big = folder / 'rot.log'
    big.write_text('x' * 1_000_001)
    r, t = run('pass', 'rot')
    check('crash log: rotation above 1 MB', (folder / 'rot.log.old').exists() and len(t) < 500)
    code = (f'import sys; sys.path.insert(0, r"{ROOT}"); import crashlog, pathlib\n'
            f'crashlog.install(pathlib.Path(r"{folder}")); print("running")')
    r = subprocess.run([sys.executable, '-B', '-c', code], capture_output=True, text=True, timeout=60)
    check('crash log: unwritable path does not stop the app', r.returncode == 0 and 'running' in r.stdout)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp)
        print('backend', accelerator.status)
        for part in sys.argv[1:]:
            {'combined': lambda: combined(folder), 'midrun': lambda: midrun(folder), 'native': native,
             'presets': lambda: preset_checks(folder), 'live': live_edits, 'crash': lambda: crash_log(folder)}[part]()
    print('\nFAILED:', FAILED or 'none')
