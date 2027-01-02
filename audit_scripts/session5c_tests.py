"""Session 5C checks: shelter wrapping, version identifier in saves and presets.

    python session5c_tests.py

Saves and presets go to a temporary directory. The report automation checked here before was
removed with CSV output; reporting is covered by reporting_tests.py.
"""
import copy
import json
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

import numpy as np

import configuration
import presets
from graphics.settings import FIELDS
from main import create_world
from simulation import checkpoint, species
from simulation.rest import Shelter
from version import VERSION

FAILED = []


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail else ''), flush=True)
    if not ok:
        FAILED.append(name)


def config(**evolution):
    cfg = copy.deepcopy(configuration.load())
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


def save_and_preset(folder):
    checkpoint.DIRECTORY = folder/'saves'
    presets.ROOT = folder/'reports'
    cfg = config()
    w = create_world(cfg)
    w.survey = species.Survey(w, cfg)
    for _ in range(120):
        w.step()
    path = checkpoint.save(w, cfg, 1.)
    with zipfile.ZipFile(path) as f:
        data = json.loads(f.read('state.json'))
    check('save carries the app version beside its format number', data['app_version'] == VERSION and data['version'] == 42)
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
        save_and_preset(folder/'save')
    print(f'{len(FAILED)} failed' if FAILED else 'All session 5C checks passed')
    return bool(FAILED)


if __name__ == '__main__':
    sys.exit(main())
