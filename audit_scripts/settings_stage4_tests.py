"""Settings stage 4: newly live parameters, cycle lengths, classification and change history.

    python settings_stage4_tests.py [quick]

Headless. The main check: a setting applied live to a new world must give, tick for tick, the
same simulation as a world created with that value, so no cached or derived value is stale.
"quick" skips that sweep. Writes only to temporary directories.
"""
import copy
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True

# Redirects the user's files and provides the editor helpers.
import settings_stage1_tests as h
from settings_stage1_tests import BASE, FAILED, at, check, click, editor, select_type, world

from graphics.settings import FIELDS, INDEX, SWITCHES
from graphics.setting_layout import SCALED
from graphics.setting_rules import FUTURE
from simulation import checkpoint, species
from simulation.daylight import Daylight
from simulation.interventions import apply, fields
from simulation.mating import inherited_traits
from simulation.world import Physiology

checkpoint.DIRECTORY = Path(h.SCRATCH.name)/'saves'
species.ROOT = Path(h.SCRATCH.name)/'reports'

NEW = {tuple(k.split('.')) for k in (
    'organisms.max_speed organisms.max_turn_degrees_per_second '
    'brain.vibration_land brain.vibration_water brain.smell_land brain.smell_water brain.smell_cost '
    'brain.night_upkeep brain.small_food_pct brain.food_cover_pct brain.motion_pct brain.recognition_seconds '
    'brain.add_neuron_pct brain.remove_neuron_pct brain.neuron_cost brain.sensory_range '
    'brain.field_of_vision_degrees '
    'evolution.scent_diffusion evolution.scent_half_life evolution.scent_range evolution.scent_sensitivity '
    'evolution.mutation_probability_per_weight evolution.mutation_strength evolution.unique_neuron_pct '
    'evolution.csv_interval '
    'genetics.agility_power genetics.size_turn_power genetics.muscle_turn_power genetics.water_shape_extra '
    'genetics.size_basal_power genetics.muscle_effort_power genetics.shape_exponent '
    'genetics.metabolic_speed_exponent genetics.recovery_exponent genetics.tail_boost_pct '
    'genetics.tail_cost_pct genetics.fin_turn_pct genetics.fin_saving_pct genetics.fin_drag_pct '
    'genetics.fin_upkeep genetics.mutation_pct genetics.strength_pct diet.mutation_pct diet.strength_pct '
    'food.tissue_limit food.mass_scaling terrain.day_seconds terrain.season_days').split()}

# A busy small world, so that births, fights, scent and sleep all happen within the run.
BUSY = copy.deepcopy(BASE)
BUSY['world'].update(width=700, height=500)
BUSY['organisms']['initial_population'] = 110
BUSY['food'].update(initial_count=220, max_count=160, tissue_limit=.5)  # Low enough to be reached.
BUSY['evolution'].update(minimum_mating_age_s=2., cooldown_seconds=2., willingness_pct=20.,
                         reproduction_energy_threshold=100.)
BUSY['genetics'].update(jaw_damage=6.)
BUSY['brain'].update(fatigue_seconds=10., recovery_seconds=5.)
BUSY['terrain'].update(day_seconds=20, season_days=1)
TICKS = 450

# New values where half again or half as much would be invalid or inert.
VALUES = {
    ('brain', 'add_neuron_pct'): 60., ('brain', 'remove_neuron_pct'): 30.,
    ('brain', 'recognition_seconds'): 4., ('brain', 'field_of_vision_degrees'): 300.,
    ('brain', 'neuron_cost'): .05, ('brain', 'smell_cost'): 2., ('brain', 'night_upkeep'): 2.,
    ('evolution', 'scent_half_life'): 5., ('evolution', 'mutation_probability_per_weight'): .5,
    ('evolution', 'mutation_strength'): 1., ('evolution', 'csv_interval'): 7,
    ('genetics', 'water_shape_extra'): .8, ('genetics', 'muscle_turn_power'): 1.,
    ('genetics', 'agility_power'): .2, ('genetics', 'fin_upkeep'): 2.,
    ('genetics', 'mutation_pct'): 90., ('genetics', 'strength_pct'): 30.,
    ('diet', 'mutation_pct'): 90., ('diet', 'strength_pct'): 30.,
    ('food', 'tissue_limit'): .1, ('terrain', 'season_days'): 3,
    ('brain', 'sleep_entry'): .8, ('brain', 'sleep_wake'): .3, ('brain', 'sleep_fatigue_bias'): .04,
    ('brain', 'wake_oxygen_pct'): 30., ('evolution', 'instinct_fatigue_start'): 1.,
    ('evolution', 'scent_range'): 40.,
}
# Acts on the survey only, so the simulation itself must not change.
NO_SIMULATION_EFFECT = {('evolution', 'csv_interval')}


def changed(config, key, value):
    result = copy.deepcopy(config)
    result[key[0]][key[1]] = value
    return result


def new_value(key, config):
    if key in VALUES:
        return VALUES[key]
    old = config[key[0]][key[1]]
    i = INDEX[key]
    if i in SWITCHES:
        return 1-old
    upper = FIELDS[i][4]
    value = old*1.5 if old and old*1.5 <= upper else old*.5 if old else min(1., upper)
    return int(value) if FIELDS[i][3] is int else round(value, 6)


def state(w):
    """Everything that evolves, plus what bodies derive from genes."""
    data = checkpoint.snapshot(w, {}, 1., binary=True)
    for key in ('config', 'survey', 'settings_history'):
        del data[key]
    brains = hashlib.sha256()
    for o in w.organisms:
        brains.update(o.brain.hidden.tobytes())
        brains.update(o.brain.output.tobytes())
    data['brains'] = brains.hexdigest()
    data['bodies'] = [o.body for o in w.organisms]
    data['health'] = sorted((uid, r.health, r.tissue) for uid, r in w.web.records.items())
    data['next_neuron'] = w.structure.next_id
    return {k: hashlib.sha256(json.dumps(v, default=lambda x: x.item()).encode()).hexdigest()
            for k, v in data.items()}


def run(w, ticks):
    for _ in range(ticks):
        w.step()
    return w


def differing(a, b):
    return [k for k in a if a[k] != b[k]]


def classification():
    w = world(copy.deepcopy(BUSY))
    live = fields(w)
    new_live = NEW & live
    check(f'{len(NEW)} new parameters are live in a full world', len(NEW) == 48 and new_live == NEW,
          str(NEW-live))
    check('live count with every feature on', len(live) == 141, str(len(live)))
    check('future offspring settings are all live', FUTURE <= live, str(FUTURE-live))
    ui = editor(BUSY, live=w)
    status = {key: ui.status(INDEX[key]) for key in INDEX}
    check('live tooltips say Live', all(status[k].startswith('Live:') for k in live-FUTURE))
    check('offspring tooltips say Future offspring', all(status[k].startswith('Future offspring:') for k in FUTURE))
    check('locked tooltips say Locked', all(status[k].startswith('Locked') for k in set(INDEX)-live))
    check('deferred settings stay locked', not live & {tuple(k.split('.')) for k in (
        'world.width world.height world.random_seed world.ticks_per_second terrain.seed terrain.water_pct '
        'terrain.feature_size organisms.initial_population organisms.max_energy brain.hidden_neurons '
        'brain.min_neurons brain.max_neurons genetics.minimum genetics.maximum genetics.enabled '
        'evolution.max_genetic_gap_pct evolution.confirmation_generations brain.predation brain.sleep '
        'diet.enabled terrain.enabled').split()})

    plain = copy.deepcopy(BUSY)  # Features off: their settings must stay locked.
    plain['brain'].update(smell=0, vibration=0, sector_vision=0, sensory_memory=0, predation=0)
    plain['genetics'].update(appendages=0, shape_enabled=0, metabolism_enabled=0)
    plain['terrain'].update(seasons=0, movement=0)
    off = fields(world(plain))
    wrong = off & {tuple(k.split('.')) for k in (
        'brain.smell_land brain.vibration_land brain.small_food_pct brain.recognition_seconds '
        'genetics.fin_upkeep genetics.shape_exponent genetics.recovery_exponent genetics.water_shape_extra '
        'terrain.season_days food.tissue_limit food.mass_scaling').split()}
    check('settings of inactive features stay locked', not wrong, str(wrong))
    bare = copy.deepcopy(BUSY)
    for section in ('genetics', 'diet', 'terrain'):
        bare[section]['enabled'] = 0
    bare['brain'].update(sleep=0, shelter=0)
    w = world(bare)
    for key, value in ((('organisms', 'max_speed'), 90.), (('brain', 'sensory_range'), 150.)):
        bare = changed(bare, key, value)
        apply(w, bare)
    run(w, 30)
    check('a world without genes or terrain takes the new values', w.speed == 90 and w.sensory_range == 150)


def equivalence():
    """Live at tick 0 against created that way."""
    untouched = state(run(world(copy.deepcopy(BUSY)), TICKS))
    again = state(run(world(copy.deepcopy(BUSY)), TICKS))
    check('the baseline world repeats exactly', not differing(untouched, again))
    keys = sorted(fields(world(copy.deepcopy(BUSY))))
    stale, inert = [], []
    for key in keys:
        # The two food shares also choose the kinds of the starting food.
        if key in (('food', 'fruit_percent'), ('food', 'fungi_percent')):
            continue
        cfg = changed(BUSY, key, new_value(key, BUSY))
        live = world(copy.deepcopy(BUSY))
        try:
            apply(live, copy.deepcopy(cfg))
        except ValueError as exc:
            stale.append((key, str(exc)))
            continue
        born = world(copy.deepcopy(cfg))
        a, b = state(run(live, TICKS)), state(run(born, TICKS))
        if differing(a, b):
            stale.append((key, differing(a, b)))
        if not differing(b, untouched):
            inert.append(key)
    check(f'{len(keys)-2} live settings applied live equal a world created with them', not stale, str(stale))
    unexplained = [k for k in inert if k in NEW-NO_SIMULATION_EFFECT]
    check('each new setting changes the simulation', not unexplained, str(unexplained))
    print('     no effect within the run (older settings):', [k for k in inert if k not in NEW])


def genes(w):
    return {o.uid: (o.body.genes, o.digestion, o.swim, o.aquatic, o.thermal, o.smell_trait, o.night_trait,
                    inherited_traits(w, o), o.brain.hidden.tobytes(), o.brain.output.tobytes())
            for o in w.organisms}


def mid_run():
    w = run(world(copy.deepcopy(BUSY)), 300)
    check('the busy world has births and fights', w.history.births > 0 and w.web.strikes > 0,
          f'{w.history.births} births, {w.web.strikes} strikes')
    cfg = copy.deepcopy(BUSY)
    for key in sorted(NEW):
        before = genes(w)
        living = [(o.x, o.y, o.energy, o.oxygen, o.fatigue, o.ready_tick, o.body) for o in w.organisms]
        cfg = changed(cfg, key, new_value(key, cfg))
        apply(w, copy.deepcopy(cfg))
        if genes(w) != before:
            check(f'{key} leaves inherited genes alone', False)
        after = [(o.x, o.y, o.energy, o.oxygen, o.fatigue, o.ready_tick, o.body) for o in w.organisms]
        if key in FUTURE and after != living:
            check(f'{key} leaves living creatures alone', False)
        if [a[:6] for a in after] != [a[:6] for a in living]:
            check(f'{key} leaves positions and reserves alone', False)
        fresh, cached = vars(Physiology(w)), vars(w._physiology)
        if fresh.keys() != cached.keys() or any(json.dumps(v, default=str) != json.dumps(cached[k], default=str)
                                                  for k, v in fresh.items() if k != 'features'):
            check(f'{key} refreshes the cached physiology', False)
    check('genes, brains, reserves and caches survive each change',
          not any('leaves' in f or 'cached' in f for f in FAILED))
    check('climate, movement and respiration share the updated genetics',
          w.climate.genetics is w.genetics is w.mobility.genetics is w.respiration.genetics
          and w.genetics.chance == .9)
    run(w, 150)
    check('the world keeps running with all of them changed', bool(w.organisms))
    return w, cfg


def save_load(w, cfg, changes=len(NEW)):
    path = checkpoint.save(w, cfg, 1.)
    twin, loaded, _ = checkpoint.load(path, h.create_world)
    twin.survey = h.Survey(twin, loaded, vars(twin).pop('survey_state', None))
    check('the change history survives save and load', twin.settings_history == w.settings_history
          and len(w.settings_history) >= changes, str(len(w.settings_history)))
    run(w, 200)
    run(twin, 200)
    check('the reloaded world continues identically', not differing(state(w), state(twin)),
          str(differing(state(w), state(twin))))


def history():
    w = run(world(copy.deepcopy(BUSY)), 90)
    apply(w, changed(BUSY, ('brain', 'smell_land'), 70.))
    row = w.settings_history[0]
    check('a change is recorded with time, name, key and both values',
          row == dict(tick=90, seconds=3., section='brain', key='smell_land',
                      name='Smell range on land (units)', previous=BUSY['brain']['smell_land'], new=70.), str(row))
    check('history does not depend on CSV recording', not w.survey.path and len(w.settings_history) == 1)
    good = changed(BUSY, ('brain', 'smell_land'), 70.)
    before = state(w), list(w.settings_history), w.perception, w.structure, w.genetics.trade
    for name, bad in (('neuron chances over 100%', {('brain', 'add_neuron_pct'): 60., ('brain', 'remove_neuron_pct'): 50.}),
                      ('memory over 5 s', {('brain', 'recognition_seconds'): 6.}),
                      ('half-life over 10 s', {('evolution', 'scent_half_life'): 11.}),
                      ('fin saving over 75%', {('genetics', 'fin_saving_pct'): 80.}),
                      ('a locked key', {('world', 'width'): 900}), ('no change', {})):
        cfg = copy.deepcopy(good)
        for (s, k), v in bad.items():
            cfg[s][k] = v
        if bad:
            cfg['organisms']['max_speed'] = 99.  # A valid edit in the same batch must not slip through.
        try:
            apply(w, cfg)
            ok = False
        except ValueError:
            ok = (state(w), list(w.settings_history), w.perception, w.structure, w.genetics.trade) == before
        check(f'rejected whole, nothing recorded: {name}', ok and w.speed == BUSY['organisms']['max_speed'])


def recording():
    w = world(copy.deepcopy(BUSY))
    w.survey.toggle(w)
    run(w, 45)
    apply(w, changed(BUSY, ('evolution', 'csv_interval'), 7))
    check('a new CSV interval counts from the change', w.survey.delay == 7*30 and w.survey.next_write == 45+7*30)
    run(w, 7*30)
    rows = w.survey.path.read_text(encoding='utf-8').splitlines()
    times = [r.split(',')[1] for r in rows if r.startswith('world,')]
    check('snapshots: start, at the change, one interval later', times == ['0.0', '1.5', '8.5'], str(times))


def cycles():
    terrain = dict(BASE['terrain'], day_seconds=600, season_days=10)
    problems = []
    for tick in (0, 1, 899, 9000, 17999, 18000, 27000, 179999, 180000, 530000, 1234567):
        for day, season in ((60, 10), (1500, 10), (600, 3), (600, 25), (90, 40), (7, 1)):
            old = Daylight(terrain, 30, 0)
            old.enable_seasons(terrain, 0)
            old.update(tick)
            new = Daylight({**terrain, 'day_seconds': day, 'season_days': season}, 30, old.start)
            new.enable_seasons({**terrain, 'season_days': season}, old.season_start)
            new.keep_phase(old, tick)
            step = 2/min(new.period, old.period)  # One tick of rounding.
            # Rounding up may turn a season over one tick early.
            span = old.period*old.days
            boundary = span-(tick-old.season_start) % span <= 2
            same = (new.day == old.day and (boundary or (new.year, new.season) == (old.year, old.season))
                    and abs(new.minutes-old.minutes) % (1440-1) <= 1440*step+1
                    and abs(new.light-old.light) <= 8*step and abs(new.land_delta-old.land_delta) <= 80*step
                    and abs(new.water_delta-old.water_delta) <= 60*step
                    and all(abs(a-b) <= 4*step for a, b in zip(new.food_factors, old.food_factors)))
            if not same:
                problems.append((tick, day, season, old.day, new.day, old.season, new.season,
                                 old.land_delta, new.land_delta))
    check('day and season changes keep the day, hour, season and temperature', not problems, str(problems[:3]))

    w = run(world(copy.deepcopy(BUSY)), 1000)
    sun = w.daylight
    before = sun.day, sun.minutes, sun.season, sun.year, sun.light, sun.land_delta, w.history.tick
    cfg = changed(changed(BUSY, ('terrain', 'day_seconds'), 900), ('terrain', 'season_days'), 7)
    apply(w, copy.deepcopy(cfg))
    sun = w.daylight
    check('a running world keeps its clock', (sun.day, sun.season, sun.year, w.history.tick)
          == (before[0], before[2], before[3], before[6]) and abs(sun.minutes-before[1]) <= 1
          and abs(sun.land_delta-before[5]) < .05 and sun.start < 0, f'start {sun.start}')
    later = sun.minutes
    run(w, 900)
    check('time then advances at the new day length', abs((w.daylight.minutes-later) % 1440 - 48) <= 1,
          str((w.daylight.minutes-later) % 1440))
    save_load(w, cfg, 2)
    apply(w, changed(cfg, ('terrain', 'day_seconds'), 20))
    run(w, 30)
    check('shortening again works and time never goes back', w.daylight.day >= sun.day)


def loads():
    w = world(copy.deepcopy(BUSY))
    ui = editor(BUSY, live=w)
    click(ui, ui.buttons['Restore factory settings'])
    check('factory reset loads new live values and skips locked ones',
          float(ui.values[INDEX['terrain', 'day_seconds']]) == 600
          and ui.values[INDEX['world', 'width']] == '700' and INDEX['world', 'width'] in ui.skipped)
    check('the loaded draft applies', apply(w, ui.read()) > 0 and w.daylight.period == 600*30
          and w.width == 700)
    ui = editor(BUSY, live=world(copy.deepcopy(BUSY)))
    select_type(ui, 'evolution', 'mutation_probability_per_weight', '20')
    check('a % field reaches the world as a fraction', ('evolution', 'mutation_probability_per_weight') in SCALED
          and ui.read()['evolution']['mutation_probability_per_weight'] == .2)


def drawing():
    w = world(copy.deepcopy(BUSY))

    def show():
        from graphics.settings import PAGES, Settings
        for size in ((1200, 720), (1630, 1000)):
            ui = Settings(copy.deepcopy(BUSY), *size)
            ui.allow_live(w)
            ui.expand_all()
            for page in range(len(PAGES)):
                for i in ui.indices[page]:
                    ui.reveal(i)
                    ui.hover_field = i
                    ui.draw()
    h.stubbed(show)
    check('all pages and tooltips draw with the new markers', True)


def hotkeys():
    """Opens a real window: a feature switched on with its key is recorded too."""
    from pyglet.window import key
    from graphics.experiment import ExperimentWindow
    cfg = copy.deepcopy(BUSY)
    cfg['genetics']['appendages'] = 0
    window = ExperimentWindow(h.create_world, cfg)
    try:
        window.editor.agree() if window.editor.confirm else None
        window._action('Start simulation')
        window.paused = True
        window.on_key_press(key.L, 0)
        window.on_key_press(key.L, 0)  # Already on: nothing more to record.
        rows = window.world.settings_history
        check('a feature hotkey is recorded once',
              [(r['section'], r['key'], r['previous'], r['new']) for r in rows] == [('genetics', 'appendages', 0, 1)],
              str(rows))
        from graphics.settings import Settings
        window.editor = Settings(window.run_config, window.width, window.height)
        window.editor.allow_live(window.world)
        check('its settings then unlock', not window.editor.locked(INDEX['genetics', 'fin_upkeep']))
        select_type(window.editor, 'terrain', 'day_seconds', '45')
        window.on_key_press(key.ENTER, 0)
        check('Apply live in the paused window takes effect and is recorded once',
              window.editor is None and window.paused and window.world.daylight.period == 45*30
              and [r['key'] for r in rows] == ['appendages', 'day_seconds'], str([r['key'] for r in rows]))
    finally:
        window.close()


def main():
    classification()
    history()
    recording()
    w, cfg = mid_run()
    save_load(w, cfg)
    cycles()
    loads()
    drawing()
    hotkeys()
    if sys.argv[1:] != ['quick']:
        equivalence()
    print(f'\n{len(FAILED)} failed')
    return bool(FAILED)


if __name__ == '__main__':
    sys.exit(main())
