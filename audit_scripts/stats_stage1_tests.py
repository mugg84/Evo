"""Statistics stage 1: diet rules, meals, denominators, sidebar, and unchanged simulation.

    git archive 60bcca5 | tar -x -C BASE_DIR
    python stats_stage1_tests.py BASE_DIR [SCREENSHOT_DIR]

Writes only to temporary directories and SCREENSHOT_DIR.
"""
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve()
BREED = {'evolution': {'minimum_mating_age_s': 5., 'cooldown_seconds': 3.},
         'genetics': {'jaw_damage': 5.}}
# name: (ticks, settings, CSV recording). Combat settings give many carcasses.
SCENARIOS = {'breeding': (2400, BREED, True),
             'crowded': (900, {**BREED, 'organisms': {'initial_population': 500},
                               'food': {'initial_count': 700, 'max_count': 700}}, False)}
FAILED = []


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail else ''), flush=True)
    if not ok:
        FAILED.append(name)


def mechanics(root, name):
    """Digest of everything the simulation decides with. Observation counters are left out."""
    sys.path.insert(0, root)
    import configuration, presets
    from main import create_world
    from simulation import checkpoint, species
    from simulation.world import World
    folder = Path(tempfile.mkdtemp())
    species.ROOT = presets.ROOT = folder/'reports'
    checkpoint.DIRECTORY = folder/'saves'
    ticks, changes, record = SCENARIOS[name]
    config = copy.deepcopy(configuration.load())
    config['evolution']['csv_auto'] = int(record)
    for section, values in changes.items():
        config[section].update(values)
    senses = hashlib.sha256()
    decide = World._decisions

    def hashed(world, signals, **kwargs):
        senses.update(signals.tobytes())
        return decide(world, signals, **kwargs)
    World._decisions = hashed
    world = create_world(config)
    world.survey = species.Survey(world, config)
    for _ in range(ticks):
        world.step()
    data = checkpoint.snapshot(world, config, 1., binary=True)
    web = world.web
    brains = hashlib.sha256()
    for o in world.organisms:
        brains.update(o.brain.hidden.tobytes())
        brains.update(o.brain.output.tobytes())
    state = dict(
        organisms=data['organisms'], food=data['food'], rng=data['rng'], mating=data['mating'],
        rest=data['rest'], memory=data['memory'], recurrence=data['recurrence'],
        history=[data['history'][k] for k in ('tick', 'births', 'deaths', 'life_ticks', 'eaten')],
        remains=[(r.x, r.y, r.energy, r.killer) for r in web.remains],
        hunters=[(k, h.attack, h.armour, h.meat, h.health, h.tissue, h.ready, h.strikes, h.kills,
                  h.gained, h.scavenged, h.killer, h.nonmeat, h.carrion, h.hunted)
                 for k, h in sorted(web.records.items())],
        totals=(web.strikes, web.kills, web.own_energy, web.other_energy))
    parts = {k: hashlib.sha256(json.dumps(v, default=lambda x: x.item()).encode()).hexdigest()[:16]
             for k, v in state.items()}
    parts.update(senses=senses.hexdigest()[:16], brains=brains.hexdigest()[:16])
    print(json.dumps(dict(parts=parts, alive=len(world.organisms), kills=web.kills, meals=web.meals,
                          feeds=sum(h.feeds for h in web.records.values()))))


def unchanged(base):
    for name in SCENARIOS:
        results = []
        for root in (Path(base).resolve(), HERE.parents[1]):
            env = dict(os.environ, PYTHONHASHSEED='0', OPENBLAS_NUM_THREADS='1')
            done = subprocess.run([sys.executable, '-B', str(HERE), '--run', str(root), name],
                                  capture_output=True, text=True, env=env)
            if done.returncode:
                raise SystemExit(done.stderr)
            results.append(json.loads(done.stdout.splitlines()[-1]))
        old, new = results
        differ = [k for k in old['parts'] if old['parts'][k] != new['parts'][k]]
        check(f'simulation unchanged: {name}', not differ,
              str(differ) if differ else f"{new['alive']} alive, {new['kills']} kills, "
              f"meals {old['meals']} -> {new['meals']}, living feeds {old['feeds']} -> {new['feeds']}")


def rules():
    import configuration, presets
    from main import create_world
    from simulation import checkpoint, species
    from simulation.predation import Hunter, Remains, STRATEGIES
    from simulation.habitat_report import MIN_SECONDS
    folder = Path(tempfile.mkdtemp())
    species.ROOT = presets.ROOT = folder/'reports'
    checkpoint.DIRECTORY = folder/'saves'

    def diet(plant, carrion, hunted, feeds=9):
        return STRATEGIES[Hunter(nonmeat=plant, carrion=carrion, hunted=hunted, feeds=feeds).strategy()]
    cases = {(100, 0, 0): 'Herbivore', (91, 9, 0): 'Herbivore', (90, 10, 0): 'Omnivore',
             (50, 25, 25): 'Omnivore', (10, 90, 0): 'Omnivore', (9, 91, 0): 'Carnivore',
             (0, 50, 50): 'Carnivore', (0, 45, 55): 'Carnivore', (0, 0, 100): 'Carnivore'}
    wrong = {k: diet(*k) for k, v in cases.items() if diet(*k) != v}
    check('diet classes at the 10% and 90% meat bounds', not wrong, str(wrong))
    check('under 3 meals is unclassified', diet(5, 0, 0, 2) == 'Unclassified' and diet(5, 0, 0, 3) == 'Herbivore')

    config = copy.deepcopy(configuration.load())
    config['evolution']['csv_auto'] = 0
    w = create_world(config)
    w.survey = species.Survey(w, config)
    hz = w.ticks_per_second

    # One large carcass, three bites by a creature with little room each time.
    o = w.organisms[0]
    o.sleeping = False
    body = Remains(o.x, o.y, 1000., 0)
    w.web.remains = [body]
    w.recognition.seen[o.uid, id(body)] = (body, w.history.tick, 1)
    frame = SimpleNamespace(bites=[(0., 0, 0)], targets=())
    n = len(w.organisms)
    urge = __import__('numpy').zeros(n)
    for _ in range(3):
        energy = urge + 1e6
        energy[0] = o.body.capacity - 5
        w.web.resolve(w, frame, urge, energy, urge + 1, 1/hz)
    h = w.web.records[o.uid]
    check('three bites of one carcass are one meal',
          (h.feeds, w.web.meals, w.survey.diag.total['day_meat_meals']) == (1, 1, 1)
          and 14.9 < h.carrion < 15.2,  # Three bites of about 5 energy.
          f'feeds {h.feeds}, meals {w.web.meals}, energy {h.carrion}')

    # Founders count as completed lives when tracking began with the world.
    w.web.finish_life(w, o)
    check('founder lives are counted', sum(c[0] for c in w.web.completed) == 1)

    # Lifetime in water needs MIN_SECONDS of observation.
    w.history.tick = MIN_SECONDS*hz - 1
    early = w.survey.habitat.report(w)
    w.history.tick += 1
    ready = w.survey.habitat.report(w)
    alive = len(w.organisms)
    check('young creatures are left out of lifetime in water',
          early['newborn_unobserved'] == alive and early['time_wet_mean_pct'] is None
          and ready['newborn_unobserved'] == 0 and ready['time_wet_land'] + ready['time_wet_water']
          + ready['time_wet_mixed'] == alive)

    # Mean age at death: last 60 s against the whole run.
    w = create_world(config)
    history = w.history
    history.deaths, history.life_ticks = 100, 100*500*hz   # Old deaths, 500 s.
    for _ in range(13):
        history.tick += 5*hz
        history.sample(w)
    history.deaths += 4
    history.life_ticks += 4*20*hz
    history.tick += 5*hz
    history.sample(w)
    few = history.rows[-1][9]
    history.deaths += 1
    history.life_ticks += 20*hz
    history.tick += 5*hz
    history.sample(w)
    row = history.rows[-1]
    check('recent age at death needs 5 deaths and ignores older ones',
          few is None and row[9] == 20 and abs(row[10] - (100*500 + 100)/105) < 1e-9, f'{few} {row[9]} {row[10]}')
    check('meat digestion sits beside the other foods', len(row) == 11+9+3+1+3 and 0 <= row[23] <= 100)

    # Predation switched on part way: rows keep one shape.
    off = copy.deepcopy(config)
    off['brain']['predation'] = 0
    w = create_world(off)
    for _ in range(5*hz):
        w.step()
    w.enable_predation(1)
    for _ in range(5*hz):
        w.step()
    rows = w.history.rows
    check('rows keep one length when predation starts later',
          len({len(r) for r in rows}) == 1 and rows[0][23] is None and rows[-1][23] is not None)

    # Save, reload, reject the previous format.
    w = create_world(config)
    w.survey = species.Survey(w, config)
    for _ in range(40*hz):
        w.step()
    w.web.remains.append(Remains(1., 1., 5., 0, [3, 4]))
    twin, loaded, _ = checkpoint.load(checkpoint.save(w, config, 1.), create_world)
    check('save and reload keep diet records and eaters',
          twin.web.remains[-1].eaters == [3, 4] and twin.web.diet_rows == w.web.diet_rows
          and twin.web.completed == w.web.completed and twin.history.rows == w.history.rows)
    import zipfile
    old = folder/'saves'/'old.evo'
    with zipfile.ZipFile(old, 'w') as file:
        file.writestr('state.json', json.dumps(dict(version=38)))
    try:
        checkpoint.load(old, create_world)
        check('previous save format is refused', False)
    except ValueError as exc:
        check('previous save format is refused', 'earlier version' in str(exc))

    # CSV columns follow the new classes.
    w.survey.toggle(w)
    import csv
    rows = list(csv.DictReader(w.survey.path.open(encoding='utf-8')))
    world_row = next(r for r in rows if r['record'] == 'world')
    groups = [r for r in rows if r['record'] == 'group']
    check('CSV carries the new diet classes',
          {'herbivore', 'omnivore', 'carnivore', 'unclassified'} <= set(world_row)
          and 'scavenger' not in world_row and all(r['diet'] in STRATEGIES for r in groups))


def screens(shots):
    import arcade
    import configuration, presets
    from graphics import experiment
    from main import create_world
    from simulation import checkpoint, species
    folder = Path(tempfile.mkdtemp())
    species.ROOT = presets.ROOT = folder/'reports'
    checkpoint.DIRECTORY = folder/'saves'
    experiment.PREFERENCE = folder/'muted.flag'
    experiment.chime = lambda: None

    def shot(win, name):
        win.on_draw()
        if shots:
            shots.mkdir(parents=True, exist_ok=True)
            arcade.get_image(0, 0, win.width, win.height).save(shots/f'{name}.png')

    for tag, changes, size, seconds in (('full', {}, (1630, 1000), 75), ('small', {}, (1280, 672), 75),
                                        ('bare', {'brain': {'predation': 0}, 'diet': {'enabled': 0}}, (1280, 720), 5)):
        config = copy.deepcopy(configuration.load())
        config['evolution']['csv_auto'] = 0
        for section, values in {**BREED, **changes}.items():
            config[section].update(values)
        win = experiment.ExperimentWindow(create_world, config)
        try:
            win.set_size(*size)
            win.on_resize(*size)
            win.stats = type(win.stats)(win)
            win.editor = None
            win.paused = True
            for _ in range(seconds*win.world.ticks_per_second):
                win.world.step()
            shot(win, f'{tag}-map')
            texts = [win.labels[k].text for k in win._sidebar_active]
            names = ('Births / min', 'Deaths / min', 'Mean generation', 'Species', 'POPULATION',
                     'FOOD AVAILABLE', 'SIMULATION TIME', 'TARGET SPEED', 'COLOUR = HABITAT TRAITS')
            check(f'{tag}: sidebar shows the approved figures', all(n in texts for n in names),
                  str([n for n in names if n not in texts]))
            gone = [t for t in texts if any(x in t for x in ('Strikes', 'Carcasses', 'MEAN GENES', 'MEAN DIGESTION'))]
            check(f'{tag}: sidebar no longer shows removed figures', not gone, str(gone))
            boxes = []
            for k in win._sidebar_active:
                label = win.labels[k]
                if label.text:
                    width, height = label.content_width, label.content_height
                    x = label.x - {'left': 0, 'center': width/2, 'right': width}[label.anchor_x]
                    boxes.append((x, label.y-height/2, width, height, label.text))
            clashes = [(a[4], b[4]) for i, a in enumerate(boxes) for b in boxes[i+1:]
                       if a[0]+4 < b[0]+b[2] and b[0]+4 < a[0]+a[2] and a[1]+4 < b[1]+b[3] and b[1]+4 < a[1]+a[3]]
            check(f'{tag}: sidebar text does not overlap', not clashes, str(clashes[:3]))
            for page in range(11):
                win.stats.open, win.stats.page = True, page
                shot(win, f'{tag}-stats-{page}')
            check(f'{tag}: every statistics tab draws', True)
        finally:
            win.close()


def main():
    base = sys.argv[1]
    shots = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    sys.path.insert(0, str(HERE.parents[1]))
    rules()
    screens(shots)
    unchanged(base)
    print(f'{len(FAILED)} failed')
    sys.exit(bool(FAILED))


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    if sys.argv[1] == '--run':
        mechanics(sys.argv[2], sys.argv[3])
    else:
        main()
