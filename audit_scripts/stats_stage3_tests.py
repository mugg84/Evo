"""Statistics stage 3: recent behaviour, trends, selection, save/reload, unchanged simulation.

    git archive f25af4d | tar -x -C BASE_DIR
    python stats_stage3_tests.py [BASE_DIR]

Writes only to temporary directories. stats_stage2_tests.py checks that the views draw.
"""
import copy
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True

import configuration
import presets
from main import create_world
from simulation import checkpoint, recent, species
from simulation.selection import Selection, MIN_EVENTS
from stats_stage1_tests import FAILED, check, unchanged

BREED = {'evolution': {'minimum_mating_age_s': 5., 'cooldown_seconds': 3., 'csv_auto': 0},
         'genetics': {'jaw_damage': 5.}}


def new_world(changes={}):
    config = copy.deepcopy(configuration.load())
    for values in (BREED, changes):
        for section, items in values.items():
            config[section].update(items)
    world = create_world(config)
    world.survey = species.Survey(world, config)
    return world, config


def window():
    world, _ = new_world()
    hz, web = world.ticks_per_second, world.web
    o = world.organisms[0]
    h = web.records[o.uid]

    def advance(seconds):
        for _ in range(seconds//5):
            world.history.tick += 5*hz
            web.sample_diets(world)
    advance(10)
    h.nonmeat, h.feeds = 30., 3
    advance(100)
    h.hunted, h.feeds, h.strikes, h.kills = 70., 4, 2, 1
    changes, seconds = recent.since(world, web, o)
    check('everything inside the window is recent', (changes.plants, changes.hunted, changes.meals,
          changes.kills, seconds) == (30., 70., 4, 1, 110.), f'{changes} {seconds}')
    advance(30)
    changes, seconds = recent.since(world, web, o)
    check('events older than 120 s leave the window', (changes.plants, changes.hunted, changes.meals,
          seconds) == (0., 70., 1, 120.), f'{changes} {seconds}')
    advance(600)
    check('the window stays bounded', len(web.marks) == recent.MARKS and recent.since(world, web, o)[0] == recent.NONE,
          str(len(web.marks)))
    o.born_tick = world.history.tick - 20*hz
    changes, seconds = recent.since(world, web, o)
    check('a newborn is observed only since birth', changes.meals == 4 and seconds == 20., f'{changes} {seconds}')
    check('lifetime diet records are untouched', (h.nonmeat, h.hunted, h.feeds) == (30., 70., 4))


def verdicts():
    world, _ = new_world()
    record = Selection(world)
    mean, sd = record.reference['killed']['size']

    def result(values):
        record.sums['killed']['size'] = [len(values), sum(values), sum(v*v for v in values), sd*len(values)]
        return record.compare('killed', 'size')
    check('too few events give no difference', result([sd]*(MIN_EVENTS-1))[1:] == (None, 'Too few'))
    check('a consistent difference is reported', result([sd]*MIN_EVENTS)[2] == 'Higher'
          and result([-sd]*MIN_EVENTS)[2] == 'Lower')
    check('noise is not called selection', result([sd, -sd]*MIN_EVENTS)[2] == 'No clear difference'
          and result([.01*sd]*MIN_EVENTS)[2] == 'No clear difference')
    world.history.tick += world.mating.maturity_ticks
    young, grown = world.organisms[:150], world.organisms[150:]
    for o in young:
        o.born_tick = world.history.tick
    record.refresh(world)
    mean_grown = sum(o.body.genes.size for o in grown)/len(grown)
    check('parents are compared with adults only, killed with everyone',
          abs(record.reference['parent']['size'][0] - mean_grown) < 1e-12
          and abs(record.reference['killed']['size'][0] - mean) < 1e-12)
    record.sums['killed']['size'] = [0, 0., 0., 0.]
    o = world.organisms[0]
    record.event(world, 'killed', o)
    check('an event is measured against the reference',
          abs(record.sums['killed']['size'][1] - (o.body.genes.size - mean)) < 1e-12)


def run_and_reload():
    world, config = new_world()
    hz = world.ticks_per_second
    first = world.history.trends[0]
    check('the first trend point is complete', None not in first and first[-2:] == (0., 0), str(first))
    for _ in range(150*hz):
        world.step()
    history = world.history
    check('trends share the history sample times',
          [r[0] for r in history.trends] == [r[0] for r in history.rows]
          and history.trends[-1][-1] >= 1, str(history.trends[-1]))
    record = world.survey.selection
    check('births and kills are compared', record.events['parent'] == 2*history.births
          and record.events['killed'] == world.survey.diag.total['killed'] > 0,
          f"{record.events}, births {history.births}")
    twin, loaded, _ = checkpoint.load(checkpoint.save(world, config, 1.), create_world)
    twin.survey = species.Survey(twin, loaded, vars(twin).pop('survey_state', None))

    def observed(w):
        return (w.history.trends, list(w.web.marks), w.survey.selection.snapshot())

    def text(w):
        return json.dumps(observed(w), sort_keys=True)
    check('save and reload keep the new data', text(world) == text(twin))
    for _ in range(20*hz):
        world.step()
        twin.step()
    check('the reloaded world continues identically', text(world) == text(twin)
          and [(o.x, o.y, o.energy) for o in world.organisms] == [(o.x, o.y, o.energy) for o in twin.organisms])


def switched_off():
    world, _ = new_world({'brain': {'predation': 0}, 'genetics': {'enabled': 0}, 'diet': {'enabled': 0}})
    for _ in range(10*world.ticks_per_second):
        world.step()
    world.enable_predation(1)
    world.survey = species.Survey(world, world.survey.config)  # As the window does.
    for _ in range(10*world.ticks_per_second):
        world.step()
    covered, living = recent.living(world, world.web)
    check('predation switched on later starts its own window', 0 < covered <= 10 and living, str(covered))


def main():
    folder = Path(tempfile.mkdtemp())
    species.ROOT = presets.ROOT = folder/'reports'
    checkpoint.DIRECTORY = folder/'saves'
    window()
    verdicts()
    run_and_reload()
    switched_off()
    if len(sys.argv) > 1:
        unchanged(sys.argv[1])
    print(f'{len(FAILED)} failed')
    sys.exit(bool(FAILED))


if __name__ == '__main__':
    main()
