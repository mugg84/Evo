"""Bit-for-bit comparison of the simulation in this tree with a baseline copy.

    git archive COMMIT | tar -x -C BASE_DIR
    python perf_regress.py BASE_DIR [SCENARIO ...]

Each scenario runs in its own process in both trees. Every tick's sensory inputs are
hashed, and the whole world state at intervals. Writes only to temporary directories.
"""
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve()
EVERY = 100

# name: (ticks, {section: {key: value}}, options)
BREED = {'evolution': {'minimum_mating_age_s': 5., 'cooldown_seconds': 3.},
         'genetics': {'jaw_damage': 5.}}
SCENARIOS = {
    'young': (600, {}, {}),
    'breeding': (1800, BREED, dict(record=True, inspect=True, reload=900)),
    'numpy': (600, BREED, dict(numpy=True)),
    'plain': (900, {**BREED, 'brain': {'sector_vision': 0, 'smell': 0, 'vibration': 0}, 'diet': {'enabled': 0}},
              dict(reload=450)),
    'forgetful': (900, {**BREED, 'brain': {'sensory_memory': 0, 'predation': 0, 'sleep': 0},
                        'organisms': {'initial_population': 60}}, {}),
    'crowded': (300, {**BREED, 'organisms': {'initial_population': 700},
                      'food': {'initial_count': 900, 'max_count': 900}}, {}),
}


def run(root, name):
    ticks, changes, options = SCENARIOS[name]
    sys.path.insert(0, root)
    sys.dont_write_bytecode = True
    import configuration
    import presets
    from main import create_world
    from simulation import checkpoint, species
    from simulation.world import World

    folder = Path(tempfile.mkdtemp())
    species.ROOT = presets.ROOT = folder/'reports'
    checkpoint.DIRECTORY = folder/'saves'
    config = copy.deepcopy(configuration.load())
    if 'csv_auto' in config['evolution']:  # Older trees being compared against.
        config['evolution']['csv_auto'] = 0
    for section, values in changes.items():
        config[section].update(values)

    senses = {}
    decide = World._decisions

    def hashed(world, signals, **kwargs):
        senses.setdefault(id(world), hashlib.sha256()).update(signals.tobytes())
        return decide(world, signals, **kwargs)
    World._decisions = hashed

    def plain(value):
        return value.item()

    def digest(value):
        return hashlib.sha256(json.dumps(value, default=plain).encode()).hexdigest()[:16]

    def state(world, everything=True):
        data = checkpoint.snapshot(world, config, 1., binary=True)
        del data['config']
        brains = hashlib.sha256()
        for o in world.organisms:
            brains.update(o.brain.hidden.tobytes())
            brains.update(o.brain.output.tobytes())
        parts = dict(senses=senses[id(world)].hexdigest()[:16], brains=brains.hexdigest()[:16])
        if not everything:
            data.pop('survey')
        else:
            # Observation added by statistics stage 3, absent from older baselines.
            # The reload comparison above still covers it.
            data.pop('version')
            data.pop('run', None)
            data.pop('experiment', None)
            # Added by settings stage 4.
            data.pop('season_ramp', None)
            data.pop('settings_history', None)
            data['history'].pop('trends', None)
            if data['predation']:
                data['predation']['diets'].pop('marks', None)
            if data['survey']:
                data['survey'].pop('selection', None)
                data['survey'].pop('timeline', None)  # Reporting redesign, with the two below.
        parts.update((key, digest(value)) for key, value in data.items())
        if everything:
            fields = [f for f in world.organisms[0].__dataclass_fields__ if f != 'brain'] if world.organisms else []
            parts['creatures'] = digest([[getattr(o, f) for f in fields] for o in world.organisms])
            # Includes items already eaten and the sense that found them.
            parts['seen'] = digest(sorted(
                (uid, getattr(item, 'kind', 'carrion'),
                 *((item[0], item[1]) if isinstance(item, list) else (item.x, item.y)), tick, mask)
                for (uid, _), (item, tick, mask) in world.recognition.seen.items()))
        return parts

    world = create_world(config)
    world.survey = species.Survey(world, config)
    twin = None
    points = []
    inspected = hashlib.sha256()
    for tick in range(1, ticks+1):
        world.step()
        if twin:
            twin.step()
        if options.get('inspect') and tick % 97 == 0:
            for o in world.organisms[::40]:
                inspected.update(world._sense(o).tobytes())
        if tick % EVERY == 0 or tick == ticks:
            points.append((tick, state(world)))
        if options.get('reload') == tick:
            path = checkpoint.save(world, config, 1.)
            twin, loaded, _ = checkpoint.load(path, create_world)
            loaded['evolution']['csv_auto'] = 0
            twin.survey = species.Survey(twin, loaded, vars(twin).pop('survey_state', None))
            senses[id(twin)] = senses[id(world)].copy()
    book = world.lineage
    final = dict(inspected=inspected.hexdigest()[:16],
                 families=digest([str(book.inspect(uid, world.web)) for uid in range(1, len(book.records))]))
    if getattr(world.survey, 'path', None):
        final['csv'] = hashlib.sha256(world.survey.path.read_bytes()).hexdigest()[:16]
    result = dict(points=points, final=final,
                  alive=len(world.organisms), births=world.history.births, deaths=world.history.deaths,
                  strikes=world.web.strikes if world.web else 0, meals=sum(world.history.eaten.values()),
                  meat=world.web.meals if world.web else 0)
    if twin:
        a, b = state(world, False), state(twin, False)
        result['reload_differs'] = [key for key in a if a[key] != b[key]]
    print(json.dumps(result))


def child(root, name):
    env = dict(os.environ, PYTHONHASHSEED='0', OPENBLAS_NUM_THREADS='1')
    env.pop('EVOLUTION_NUMPY', None)
    if SCENARIOS[name][2].get('numpy'):
        env['EVOLUTION_NUMPY'] = '1'
    done = subprocess.run([sys.executable, '-B', '-X', 'faulthandler', str(HERE), '--run', str(root), name],
                          capture_output=True, text=True, env=env)
    if done.returncode:
        raise SystemExit(f'{name} in {root} exited {done.returncode}\n{done.stdout}\n{done.stderr}')
    return json.loads(done.stdout.splitlines()[-1])


def compare(base, names):
    failed = False
    for name in names or SCENARIOS:
        old, new = child(Path(base).resolve(), name), child(HERE.parents[1], name)
        problems = []
        for (tick, a), (_, b) in zip(old['points'], new['points'], strict=True):
            keys = [key for key in a if a[key] != b.get(key)]
            if keys:
                problems.append(f'first difference at tick {tick}: {", ".join(keys)}')
                break
        problems += [f'final {key} differs' for key in old['final'] if old['final'][key] != new['final'].get(key)]
        if new.get('reload_differs'):
            problems.append(f'reloaded world diverged: {new["reload_differs"]}')
        failed |= bool(problems)
        counts = ', '.join(f'{key} {new[key]}' for key in ('alive', 'births', 'deaths', 'strikes', 'meals', 'meat'))
        print(f'{"FAIL" if problems else "PASS"} {name:10} {SCENARIOS[name][0]} ticks: {counts}')
        for problem in problems:
            print('     ', problem)
    sys.exit(int(failed))


if __name__ == '__main__':
    if sys.argv[1] == '--run':
        run(sys.argv[2], sys.argv[3])
    else:
        compare(sys.argv[1], sys.argv[2:])
