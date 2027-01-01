"""Session 5C checks: shelter wrapping, automatic report analysis, version identifier.

    python session5c_tests.py [SCREENSHOT_DIR]

Opens windows briefly, one of them through the real event loop. Saves, reports and the sound
preference go to a temporary directory; nothing in the project is written.
"""
import copy
import csv
import json
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path
from time import perf_counter, sleep

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

import arcade
import numpy as np
from pyglet.window import key

import configuration
import presets
from graphics import experiment, report_analysis
from graphics.report_analysis import ReportAnalysis
from graphics.settings import FIELDS
from main import create_world
from simulation import checkpoint, species
from simulation.rest import Shelter
from version import VERSION

SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None
FAILED = []


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail else ''), flush=True)
    if not ok:
        FAILED.append(name)


def config(**evolution):
    cfg = copy.deepcopy(configuration.load())
    cfg['evolution']['csv_auto'] = 0
    cfg['evolution'].update(evolution)
    return cfg


def shelter_checks():
    w = create_world(config())
    s, width, height = w.shelter, w.width, w.height
    rows, cols = s.strength.shape
    check('shelter grid matches the terrain lookup size', (rows, cols) == w.terrain.elevation.shape)

    def expect(x, y):
        return int(np.floor(y*s.sy)) % rows, int(np.floor(x*s.sx)) % cols

    def got(x, y):
        return tuple(int(v) for v in s.cell(x, y))
    inside_x, inside_y = width/2+.7, height/2+.7
    west, east, south, north = -.5, width+.5, -.5, height+.5
    cases = {'west': (west, inside_y), 'east': (east, inside_y), 'south': (inside_x, south),
             'north': (inside_x, north), 'south-west': (west, south), 'south-east': (east, south),
             'north-west': (west, north), 'north-east': (east, north)}
    for name, (x, y) in cases.items():
        wrapped = got(x % width, y % height)
        check(f'shelter wraps past the {name} edge', got(x, y) == wrapped == expect(x, y),
              f'{got(x, y)} against {wrapped}')
    check('samples just past the west and south edges read the far side', got(-.5, -.5) == (rows-1, cols-1))
    check('exact edges read the first cell', got(width, height) == got(0, 0) == (0, 0))
    check('a whole world away reads the same cell', got(inside_x-width, inside_y-2*height) == got(inside_x, inside_y))
    rng = np.random.default_rng(5)
    x, y = rng.uniform(-width, 2*width, 5000), rng.uniform(-height, 2*height, 5000)
    r, c = s.cell(x, y)
    check('arrays agree with scalars', all((int(r[i]), int(c[i])) == got(x[i], y[i]) for i in range(0, 5000, 97)))
    check('arrays match the terrain lookup of the same positions',
          np.array_equal(w.terrain.elevation[r, c], w.terrain.sample_elevation(x, y)))
    px, py = rng.uniform(0, width, 5000), rng.uniform(0, height, 5000)
    old = (np.asarray(py*s.sy, dtype=np.intp) % rows, np.asarray(px*s.sx, dtype=np.intp) % cols)
    check('positions inside the world read the same cells as before',
          all(np.array_equal(a, b) for a, b in zip(s.cell(px, py), old)))


def analyser_checks(folder):
    species.ROOT = folder
    folder.mkdir(parents=True)
    cfg = config(csv_interval=2)
    w = create_world(cfg)
    w.survey = species.Survey(w, cfg)
    w.survey.toggle(w)
    source = w.survey.path
    first = source.stat().st_size
    for _ in range(300):
        w.step()
    script = str(report_analysis.SCRIPT)

    def run(*args):
        return subprocess.run([sys.executable, '-B', script, *map(str, args)], capture_output=True, text=True, timeout=60)
    dest = folder/'limited.md'
    done = run('--auto', source, dest, first)
    check('a byte limit reads only the snapshot that existed', done.returncode == 0 and '1 snapshots' in dest.read_text('utf-8'))
    done = run(source)
    standalone = source.with_name(source.stem+'-summary.md')
    check('standalone analyser still writes NAME-summary.md', done.returncode == 0 and standalone.exists(), done.stdout.strip()[-60:])
    text = standalone.read_text('utf-8')
    check('summary header carries the version', text.startswith(f'# Evolution {VERSION} | '))
    check('summary keeps the diet and habitat tables', '## By observed diet' in text and '## By observed habitat' in text)
    run(source)
    check('standalone keeps earlier summaries', source.with_name(source.stem+'-summary-1.md').exists())
    bad = folder/'bad.csv'
    bad.write_text('not,a,report\n1,2,3\n', 'utf-8')
    done = run('--auto', bad, folder/'bad.md', bad.stat().st_size)
    check('a bad CSV fails with a message and no summary',
          done.returncode == 1 and 'ValueError' in done.stderr and not (folder/'bad.md').exists()
          and bad.read_text('utf-8') == 'not,a,report\n1,2,3\n' and not list(folder.glob('*.tmp')), done.stderr.strip()[-70:])

    jobs = ReportAnalysis()

    def wait():
        results, end = [], perf_counter()+60
        while jobs.busy and perf_counter() < end:
            results += jobs.poll()
            sleep(.02)
        return results
    own = source.with_suffix('.md')
    own.write_text('mine', 'utf-8')
    jobs.request(source)
    results = wait()
    check('a file the app did not write is not replaced',
          own.read_text('utf-8') == 'mine' and results[0].summary.name == source.stem+'-2.md' and not results[0].error)
    own.unlink()
    jobs = ReportAnalysis()
    before = source.read_bytes()
    jobs.request(source)
    jobs.request(source)
    check('an identical request while running is not queued twice', not jobs.queue)
    results = wait()
    check('summary NAME.md beside NAME.csv', len(results) == 1 and not results[0].error and own.exists())
    check('the CSV is untouched', source.read_bytes() == before)
    jobs.request(source, quiet=True)
    check('a quiet request with nothing new does nothing', not jobs.busy)
    for _ in range(300):
        w.step()
    jobs.request(source)
    results = wait()
    rows = sum(r['record'] == 'world' for r in csv.DictReader(source.open(encoding='utf-8')))
    check('a later report updates the same summary',
          rows > 1 and results[0].summary == own and f'{rows} snapshots' in own.read_text('utf-8'),
          f'{rows} rows, {own.read_text("utf-8").splitlines()[1]}')
    good = own.read_text('utf-8')
    for label, attr, value in (('missing analyser', 'SCRIPT', folder/'gone.py'), ('timeout', 'TIMEOUT', 0)):
        original = getattr(report_analysis, attr)
        setattr(report_analysis, attr, value)
        jobs.request(source)
        results = wait()
        setattr(report_analysis, attr, original)
        check(f'{label}: reported, CSV and earlier summary kept',
              len(results) == 1 and bool(results[0].error) and own.read_text('utf-8') == good, results[0].error[-70:])
    executable, sys.executable = sys.executable, str(folder/'no-python.exe')
    jobs.request(source)
    results = jobs.poll()
    sys.executable = executable
    check('a process that cannot start is reported', len(results) == 1 and bool(results[0].error) and not jobs.busy)
    jobs.request(folder/'absent.csv')
    check('a missing CSV is reported', bool(jobs.poll()[0].error))


def window_checks(folder):
    species.ROOT = presets.ROOT = reports = folder/'reports'
    checkpoint.DIRECTORY = folder/'saves'
    experiment.PREFERENCE = folder/'muted.flag'
    experiment.chime = lambda: None
    folder.mkdir(parents=True)
    cfg = config(csv_interval=2)
    win = experiment.ExperimentWindow(create_world, cfg)
    win._action('Cancel')

    def frames(n=1):
        for _ in range(n):
            win.on_update(1/60)

    def settle():
        end = perf_counter()+60
        while win.analysis.busy and perf_counter() < end:
            frames()
            sleep(.02)
        frames()

    def press(symbol):
        win.on_key_press(symbol, 0)
        win.on_key_release(symbol, 0)

    def shot(name):
        win.on_draw()
        if SHOTS:
            SHOTS.mkdir(parents=True, exist_ok=True)
            arcade.get_image(0, 0, win.width, win.height).save(SHOTS/f'{name}.png')

    def summaries():
        return sorted(p.name for p in reports.glob('*.md'))
    check('window title carries the version', win.caption.startswith(f'Evolution {VERSION} - '), win.caption)

    press(key.F3)
    check('F3 pauses and announces the summary job', win.paused and win.analysis.busy)
    settle()
    one = win.world.survey.last_csv
    check('F3 without recording: CSV, PNG, preset and NAME.md',
          one.with_suffix('.md').exists() and one.with_suffix('.toml').exists() and list(reports.glob(one.stem+'*.png')))
    check('confirmation names both files', 'CSV and summary saved' in win.notice and one.stem in win.notice
          and 'Space resumes' in win.notice, win.notice)
    shot('f3-confirmation')

    win.world.survey.toggle(win.world)
    live = win.world.survey.path
    frames()
    check('recording alone starts no analysis', not win.analysis.busy and not live.with_suffix('.md').exists())
    win.paused = False
    for _ in range(3):
        frames(150)
        check('periodic rows start no analysis', not win.analysis.busy)
        press(key.F3)
        settle()
        win.paused = False
    text = live.with_suffix('.md').read_text('utf-8')
    rows = sum(r['record'] == 'world' for r in csv.DictReader(live.open(encoding='utf-8')))
    check('repeated F3 keeps one summary that covers the whole recording',
          f'{rows} snapshots' in text and summaries() == sorted([one.stem+'.md', live.stem+'.md']), f'{rows} rows')
    check('CSV rows carry the version',
          {r['simulation_version'] for r in csv.DictReader(live.open(encoding='utf-8')) if r['record'] == 'world'} == {VERSION})
    frames(150)
    win.world.survey.toggle(win.world)  # The Species tab's Stop CSV button.
    frames()
    check('stopping a recording summarises it', win.analysis.busy)
    settle()
    rows = sum(r['record'] == 'world' for r in csv.DictReader(live.open(encoding='utf-8')))
    check('stop: summary covers the final rows', f'{rows} snapshots' in live.with_suffix('.md').read_text('utf-8'))

    win.world.survey.toggle(win.world)
    loaded_over = win.world.survey.path
    frames(30)
    win._reset_world_state(create_world(cfg))  # Restart or load while recording.
    frames()
    settle()
    check('restarting or loading over a recording summarises it', loaded_over.with_suffix('.md').exists())

    original = report_analysis.SCRIPT
    report_analysis.SCRIPT = folder/'gone.py'
    press(key.F3)
    settle()
    report_analysis.SCRIPT = original
    failed = win.world.survey.last_csv
    check('failure is shown, CSV kept, no summary',
          win.notice.startswith('Summary failed, CSV kept') and failed.exists() and not failed.with_suffix('.md').exists(), win.notice)
    shot('failure')

    # Extinction with recording off.
    win._reset_world_state(create_world(cfg))
    win.paused = False
    for o in win.world.organisms:
        o.energy = 0
    frames(2)
    check('extinction ends the run', win.ended)
    settle()
    end = win.world.survey.last_csv
    check('extinction writes CSV and summary', end.with_suffix('.md').exists()
          and 'extinct' in end.with_suffix('.md').read_text('utf-8'))
    check('extinction screen confirms both files', win.report_status.startswith('CSV and summary saved'), win.report_status)
    shot('extinct')

    # Extinction with a recording running, analyser failing, then F3 retries.
    win._reset_world_state(create_world(cfg))
    win.paused = False
    win.world.survey.toggle(win.world)
    recorded = win.world.survey.path
    for o in win.world.organisms:
        o.energy = 0
    report_analysis.SCRIPT = folder/'gone.py'
    frames(2)
    settle()
    report_analysis.SCRIPT = original
    check('extinction failure is shown', win.report_status.startswith('Summary failed'), win.report_status)
    press(key.F3)
    settle()
    check('F3 on the extinction screen retries', recorded.with_suffix('.md').exists()
          and win.report_status.startswith('CSV and summary saved'), win.report_status)

    # Automatic recording on a world that never runs, as behind the start-up Settings screen.
    win.run_config = config(csv_auto=1)
    win._reset_world_state(create_world(cfg))
    unrun = win.world.survey.path
    frames()
    win._reset_world_state(create_world(cfg))
    unrun_too = win.world.survey.path
    frames()
    settle()
    check('a replaced world that never ran is not summarised',
          unrun.exists() and not unrun.with_suffix('.md').exists() and not win.analysis.done.get(unrun))

    win.run_config = cfg

    # Closing while recording.
    win._reset_world_state(create_world(cfg))
    win.paused = False
    win.world.survey.toggle(win.world)
    closing = win.world.survey.path
    frames(30)
    win.close()
    check('closing while recording leaves a summary', closing.with_suffix('.md').exists())
    check('no partial files left', not list(reports.glob('*.tmp')))
    idle = experiment.ExperimentWindow(create_world, config(csv_auto=1))
    idle.on_update(1/60)
    waiting = idle.world.survey.path
    idle.close()
    check('closing before anything ran writes no summary', waiting.exists() and not waiting.with_suffix('.md').exists())
    return unrun_too


def real_window(folder):
    """The app's own window and event loop, F3 delivered as a window event."""
    folder.mkdir(parents=True)
    species.ROOT = presets.ROOT = reports = folder/'reports'
    cfg = config()
    win = experiment.ExperimentWindow(create_world, cfg)
    state = dict(step=0, began=perf_counter(), ticks=0, ticks_done=0)

    def drive(dt):
        step = state['step']
        if step == 0:
            win.dispatch_event('on_key_press', key.ENTER, 0)
            if win.editor:
                win._action('Cancel')
            state['step'] = 1
        elif step == 1 and win.elapsed_ticks > 60:
            win.dispatch_event('on_key_press', key.F3, 0)
            state.update(step=2, asked=perf_counter())
        elif step == 2 and not win.analysis.busy:
            state['seconds'] = perf_counter()-state['asked']
            state['notice'] = win.notice
            win.dispatch_event('on_key_press', key.SPACE, 0)
            state.update(step=3, ticks=win.elapsed_ticks)
        elif step == 3 and win.elapsed_ticks > state['ticks']+30:
            if SHOTS:
                SHOTS.mkdir(parents=True, exist_ok=True)
                arcade.get_image(0, 0, win.width, win.height).save(SHOTS/'real-window.png')
            state['step'] = 4
            win.close()
            arcade.exit()
        if perf_counter()-state['began'] > 60:
            win.close()
            arcade.exit()
    arcade.schedule(drive, .05)
    win.run()
    arcade.unschedule(drive)
    made = {p.suffix for p in reports.glob('*')}
    check('real window: F3 produced CSV, PNG, preset and summary', {'.csv', '.png', '.toml', '.md'} <= made, str(sorted(made)))
    check('real window: confirmation, then the simulation resumed',
          state.get('step') == 4 and 'CSV and summary saved' in state.get('notice', ''),
          f"{state.get('seconds', -1):.2f} s to confirm")


def save_and_preset(folder):
    checkpoint.DIRECTORY = folder/'saves'
    species.ROOT = presets.ROOT = folder/'reports'
    cfg = config()
    w = create_world(cfg)
    w.survey = species.Survey(w, cfg)
    for _ in range(120):
        w.step()
    path = checkpoint.save(w, cfg, 1.)
    with zipfile.ZipFile(path) as f:
        data = json.loads(f.read('state.json'))
    check('save carries the app version beside its format number', data['app_version'] == VERSION and data['version'] == 38)
    other, _, _ = checkpoint.load(path, create_world)
    other.survey = species.Survey(other, cfg, vars(other).pop('survey_state', None))
    for _ in range(120):
        w.step()
        other.step()

    def state(world):
        s = checkpoint.snapshot(world, cfg, 1.)
        s.pop('config')
        s.pop('survey')
        return json.dumps(s)
    check('current save reloads and continues identically', state(w) == state(other))
    preset = presets.save(cfg)
    check('preset header carries the version', preset.read_text('utf-8').startswith(f'# Evolution {VERSION} |'))
    check('current preset round trip', len(presets.load(preset, cfg, FIELDS)) == len(FIELDS))
    project = tomllib.loads((ROOT/'pyproject.toml').read_text('utf-8'))['project']['version']
    check('package version matches', project == VERSION.replace('-dev', '.0.dev0'), project)


def main():
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        shelter_checks()
        analyser_checks(folder/'analyser')
        save_and_preset(folder/'save')
        window_checks(folder/'window')
        real_window(folder/'real')
    print(f'{len(FAILED)} failed' if FAILED else 'All session 5C checks passed')
    return bool(FAILED)


if __name__ == '__main__':
    sys.exit(main())
