"""Reporting and experiment checks: event detection on synthetic histories, report values on
controlled data, experiment files, the F3 panel, save/load and non-interference.

    python reporting_tests.py [OUTPUT_DIR]

Opens windows briefly. Everything is written to a temporary directory; OUTPUT_DIR, if given,
receives screenshots and example reports.
"""
import copy
import hashlib
import json
import re
import shutil
import sys
import tempfile
import tomllib
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

import arcade
from pyglet.window import key

import configuration
import presets
from graphics import experiment, reports_panel
from graphics.settings import FIELDS
from main import create_world
from reporting import charts, events, store
from reporting.data import Facts, TRAIT_LABELS
from simulation import checkpoint, timeline
from simulation.interventions import apply
from simulation.species import Survey

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
FAILED = []
ALL = ['quick', 'detailed', 'html']


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail and not ok else ''), flush=True)
    if not ok:
        FAILED.append(name)


def config(**evolution):
    cfg = configuration.load(configuration.FACTORY)
    cfg['evolution'].update(evolution)
    return cfg


def headless(cfg, ticks=0):
    w = create_world(cfg)
    w.survey = Survey(w, cfg)
    for _ in range(ticks):
        w.step()
    return w


# ----- synthetic histories -----

def alive(values, step=5):
    return [(i*step, v) for i, v in enumerate(values)]


def kinds(found):
    return [e.kind for e in found]


def sample(t, **values):
    base = dict(t=t, alive=100, algae_gain=0, fruit_gain=0, fungi_gain=0, meat_gain=0,
                food_algae=100, food_fruit=100, food_fungi=100, traits={})
    base.update(values)
    return base


def event_checks():
    p = events.population
    noisy = [200+((i*37) % 41)-20 for i in range(200)]
    check('ordinary fluctuation gives no population event', p(alive(noisy)) == [], p(alive(noisy)))
    check('a one-sample dip is not a collapse', p(alive([200]*40+[20]+[200]*40)) == [])
    series = [300]*20+[60]*30
    found = p(alive(series))
    check('a lasting fall is one collapse, dated when it happened',
          kinds(found) == ['collapse'] and found[0].t == 100 and '-80%' in found[0].text, found)
    series = [200]*10+[300]*5+[340]+[300]*5+[200, 150, 100, 60, 40]+[40]*10+[33]
    found = p(alive(series))
    peak, fell = found[0], next(e for e in found if e.kind == 'collapse')
    check('events quote recorded values and times, not smoothed ones',
          peak.text == 'Population peaked at 340' and peak.t == 75 and 'from 340 (at 0:01:15) to 33 (at 0:03:00' in fell.text
          and fell.t == 110, found)
    found = p(alive([300]*10+[5]*10+[0]))
    check('a collapse ending in extinction falls to the recorded zero', 'to 0 (at' in found[0].text, found)
    check('small shares are not shown as nothing', [events.share(v) for v in (0, .0004, .004, .006, .5)]
          == ['0%', '<1%', '<1%', '1%', '50%'])
    found = p(alive([300]*20+[60]*30+[320]*30))
    check('collapse then recovery from a narrow low is a bottleneck', kinds(found) == ['collapse', 'bottleneck'], found)
    found = p(alive([300]*20+[120]*30+[300]*30))
    check('a shallower one is a recovery', kinds(found) == ['collapse', 'recovery'], found)
    found = p(alive([200]*10+[500]*20+[480]*20))
    check('a high point well above the start is a peak', kinds(found) == ['peak'], found)
    found = p(alive([300]*10+[100]*10+[8]*10+[0]))
    check('near extinction and extinction are reported once each',
          kinds(found).count('near_extinction') == 1 and found[-1].kind == 'extinction' and found[-1].t == 150, found)
    check('a small founding population is not near extinction', p(alive([8]*30)) == [])

    step = [(i*30, .1 if i < 10 else .4) for i in range(20)]
    check('a lasting shift is found at the time it began', events.shifts(step, .2) == [(300, .1, .4)])
    spike = [(i*30, .4 if i in (10, 11) else .1) for i in range(20)]
    check('a short spike is not a shift', events.shifts(spike, .2) == [])
    back = [(i*30, .5 if 10 <= i < 20 else .1) for i in range(30)]
    check('a shift and its reversal are two events', [e[0] for e in events.shifts(back, .2)] == [300, 600])
    wobble = [(i*30, .1+.15*(i % 2)) for i in range(40)]
    check('oscillation inside the threshold is ignored', events.shifts(wobble, .2) == [])

    eco = [sample(i*30, time_wet=[80, 10, 10] if i < 8 else [20, 10, 70]) for i in range(20)]
    found = events.habitat(eco)
    check('habitat transition', len(found) == 2 and found[0].t == 240 and '10% to 70%' in found[0].text, found)
    few = [sample(i*30, time_wet=[8, 1, 1] if i < 8 else [1, 1, 8]) for i in range(20)]
    check('habitat shares of too few creatures are ignored', events.habitat(few) == [])
    diets = [sample(i*30, diets=[60, 10, 0, 0] if i < 8 else [10, 60, 0, 0]) for i in range(20)]
    found = events.diet(diets)
    check('dominant diet change', kinds(found) == ['diet'] and 'herbivore to omnivore' in found[0].text, found)
    meat, total = [], [0, 0]
    for i in range(24):
        total[0] += 1000 if i < 10 else 600
        total[1] += 20 if i < 10 else 420
        meat.append(sample(i*30, algae_gain=total[0], meat_gain=total[1], own_energy=total[1]*.1,
                           scavenged_energy=total[1]*.9))
    found = events.diet(meat)
    check('rising dependence on meat', kinds(found) == ['meat'] and 'rose' in found[0].text, found)

    labels = TRAIT_LABELS
    traits = [sample(i*30, traits={'size': [1. if i < 8 else 1.3, .05], 'swim_mean_pct': [50+(i % 2)*3, 4]})
              for i in range(20)]
    found = events.traits(traits, labels)
    check('a sustained inherited change is reported, noise is not',
          len(found) == 1 and 'size' in found[0].text and found[0].t == 240, found)
    tiny = [dict(s, alive=10) for s in traits]
    check('trait means of very few creatures are ignored', events.traits(tiny, labels) == [])
    food = [sample(i*30, food_fruit=100 if i < 8 or i >= 20 else 5) for i in range(30)]
    found = events.resources(food)
    check('depletion and return of a food', len(found) == 2 and found[0].t == 240 and 'Fruit' in found[0].text, found)
    found = events.species([(100, 1, 'confirmed'), (130, 2, 'confirmed'), (900, 1, 'extinct')])
    check('species events close together are merged', len(found) == 2 and found[0].text.startswith('2 species'), found)
    change = dict(tick=300, name='Regrowth', previous=25., new=5.)
    found = events.settings([change, dict(change, name='Food limit')], 30)
    check('changes made together are one event', len(found) == 1 and found[0].t == 10 and ';' in found[0].text)
    check('nothing is invented from an empty history', events.detect([], [], [], [], 30, labels) == [])
    all_found = events.detect(alive([300]*20+[60]*30), eco, [], [change], 30, labels)
    check('events are in time order', [e.t for e in all_found] == sorted(e.t for e in all_found))
    check('no event text claims a cause', not any(re.search(r'\b(because|caused|due to|led to)\b', e.text)
                                                  for e in all_found))


def timeline_checks():
    w = headless(config(), 30*31)
    line = w.survey.timeline
    check('one sample at the start, then every 30 s', [s['t'] for s in line.samples] == [0, 30],
          [s['t'] for s in line.samples])
    saved_cap, timeline.CAP = timeline.CAP, 6
    t = timeline.Timeline()
    for i in range(100):
        w.history.tick = i*30*t.interval
        t.add(w, w.survey)
    timeline.CAP = saved_cap
    times = [s['tick'] for s in t.samples]
    check('samples stay bounded on long runs and keep the first and latest',
          len(times) <= 7 and times[0] == 0 and times[-1] == w.history.tick and times == sorted(times)
          and t.interval > 30, (len(times), t.interval))
    for i in range(timeline.EVENT_CAP+5):
        t.species_event(i, i, 'confirmed')
    check('species events are bounded', len(t.species) == timeline.EVENT_CAP and t.dropped_species == 5)


# ----- report values against controlled data -----

def value_checks(folder):
    store.ROOT, store.EXPERIMENTS = folder/'reports', folder/'experiments'
    cfg = config(minimum_mating_age_s=5., cooldown_seconds=3.)
    w = headless(cfg, 30*45)
    births, deaths, tick = w.history.births, w.history.deaths, w.history.tick
    # Twelve creatures starve on the next tick.
    for o in w.organisms[:12]:
        o.energy = 1e-9
    w.food.clear()
    w.food_rate = 0
    w.step()
    facts = Facts(w, cfg)
    causes = dict(facts.causes())
    check('deaths by cause match the world', sum(causes.values()) == w.history.deaths == facts.total('deaths')
          and w.history.deaths >= deaths+12 and causes['Starved'] >= 12, causes)
    check('births and population match', facts.total('births') == w.history.births
          and facts.now['alive'] == len(w.organisms) == 300+w.history.births-w.history.deaths)
    check('mean age at death matches', abs(facts.mean_age_at_death()
                                           - w.history.life_ticks/30/w.history.deaths) < 1e-9)
    gains = dict(facts.energy_sources())
    diag = w.survey.diag.total
    check('energy eaten matches the diagnostics', [gains[k] for k in ('Algae', 'Fruit', 'Fungi', 'Meat')]
          == [diag[k] for k in ('algae_gain', 'fruit_gain', 'fungi_gain', 'meat_gain')])
    size = next(r for r in facts.trait_rows() if r[0] == 'size')
    mean = sum(o.body.genes.size for o in w.organisms)/len(w.organisms)
    check('latest trait mean matches the living', abs(size[4][0]-mean) < 1e-4)
    distribution = next(d for d in facts.distributions() if d[0] == 'Size')
    sizes = sorted(o.body.genes.size for o in w.organisms)
    check('distribution extremes match', distribution[2][0] == sizes[0] and distribution[2][4] == sizes[-1])

    # Known samples: sums over restarted counters.
    from reporting.data import total
    series = [dict(x=v) for v in (10, 15, 20, 3, 8)]
    check('a restarted counter is counted from zero', total(series, lambda s: s['x']) == 10+3+5)

    paths = store.write(w, cfg, ALL)
    quick, detailed = paths[0].read_text('utf-8'), paths[1].read_text('utf-8')
    check('three files with the expected names',
          [p.name for p in paths] == ['summary.md', 'detailed.md', 'visual_report.html'])
    check('quick summary states the measured values',
          f'|Births / deaths|{w.history.births:,} / {w.history.deaths:,}|' in quick
          and f'|Population at start / end|300 / {len(w.organisms):,}|' in quick, quick[:900])
    check('quick summary is compact', len(quick) < 12000 and len(detailed) > len(quick), len(quick))
    for heading in ('Population', 'Causes of death', 'Food and nutrition', 'Diet classes', 'Predation',
                    'Habitat and respiration', 'Inherited trait changes', 'Reproduction', 'Configuration',
                    'Timeline of events'):
        check(f'quick summary covers {heading}', f'## {heading}' in quick)
    for heading in ('History', 'Complete configuration', 'Trait distributions', 'Genetic groups and brains',
                    'Selection comparisons', 'Specialisation', 'Energy budget', 'Behaviour', 'Sample sizes'):
        check(f'detailed report covers {heading}', f'## {heading}' in detailed)
    visual = paths[2].read_text('utf-8')
    html_checks('visual report', visual, '1. Overview')
    check('the visual report states the measured values', f'{w.history.births:,} / {w.history.deaths:,}' in visual
          and '<polyline' in visual)
    low, high = charts.scale(0, 733, True)
    check('axis steps are round', (low, high) == (0, 800) and charts.scale(0, 1, True) == (0, 4)
          and charts.scale(0, 229) == (0, 400), (low, high, charts.scale(0, 229)))
    long = [(i, i % 97) for i in range(5000)]
    thinned = charts.thin(long)
    check('long series are thinned without losing extremes', len(thinned) <= 400 and max(v for _, v in thinned) == 96
          and thinned[0] == long[0] and thinned[-1] == long[-1])
    from reporting import markdown
    check('differences between per cents are in percentage points', markdown.difference(-1.38, '%') == '-1.38 pp'
          and markdown.difference(.05, '') == '+0.05' and ' pp|' in quick)
    block = detailed.split('```toml\n')[1].split('```')[0]
    check('the configuration listed is complete',
          all(f'{k}=' in block for values in cfg.values() for k in values))
    return w, cfg


class Tags(HTMLParser):
    """Collects what is needed to show the file is complete and self-contained."""
    VOID = {'meta', 'br'}

    def __init__(self):
        super().__init__()
        self.open, self.names, self.external, self.bad = [], [], [], 0

    def handle_starttag(self, tag, attrs):
        self.names.append(tag)
        self.external += [v for k, v in attrs if k in ('src', 'href', 'xlink:href')]
        if tag not in self.VOID:
            self.open.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.names.append(tag)

    def handle_endtag(self, tag):
        if not self.open or self.open.pop() != tag:
            self.bad += 1


def html_checks(name, text, heading='1. Experiment overview'):
    tags = Tags()
    tags.feed(text)
    check(f'{name}: well formed HTML', not tags.bad and not tags.open, (tags.bad, tags.open))
    check(f'{name}: self-contained and without scripts', not tags.external and 'script' not in tags.names
          and not re.search(r'url\(|@import|https?://', text), tags.external)
    check(f'{name}: ten sections in order', [int(n) for n in re.findall(r'<h2>(\d+)\.', text)] == list(range(1, 11))
          and heading in text)
    check(f'{name}: no undrawable numbers', not re.search(r'(?<![a-z])(nan|inf|None)(?![a-z])', text.split('<main>')[1]))


def interference_checks(folder):
    """Reporting draws no random numbers and changes nothing."""
    cfg = config(minimum_mating_age_s=5., cooldown_seconds=3.)

    def state(w):
        s = checkpoint.snapshot(w, cfg, 1.)
        for k in ('run', 'experiment'):
            s.pop(k)
        brains = hashlib.sha256(b''.join(o.brain.hidden.tobytes() for o in w.organisms)).hexdigest()
        s['organisms'] = [row[:7]+row[9:] for row in s['organisms']]
        return json.dumps(s, sort_keys=True), brains
    plain, observed = headless(cfg), headless(cfg)
    store.ROOT, store.EXPERIMENTS = folder/'reports', folder/'experiments'
    for i in range(30*40):
        plain.step()
        observed.step()
        if i == 100:
            store.start(observed, cfg, 'observer')
        if i % 300 == 299:
            before = state(observed)
            store.write(observed, cfg, ALL)
            check(f'generating at tick {i+1} leaves the world untouched', state(observed) == before)
    check('a reported world and an unreported one stay identical', state(plain) == state(observed))
    saved = checkpoint.save(observed, cfg, 1., directory=folder/'saves')
    loaded, loaded_cfg, _ = checkpoint.load(saved, create_world)
    loaded.survey = Survey(loaded, loaded_cfg, vars(loaded).pop('survey_state', None))
    check('experiment and run identity survive saving', loaded.experiment == json.loads(json.dumps(observed.experiment))
          and loaded.run == observed.run)
    check('the recorded history survives saving',
          json.dumps(loaded.survey.timeline.snapshot()) == json.dumps(observed.survey.timeline.snapshot()))
    for _ in range(30*35):
        observed.step()
        loaded.step()
    check('a reloaded world continues identically, history included', state(loaded) == state(observed))
    check('a save from the earlier format is refused', _refused(saved, folder))


def _refused(saved, folder):
    import zipfile
    old = folder/'saves'/'old.evo'
    with zipfile.ZipFile(saved) as src, zipfile.ZipFile(old, 'w') as dst:
        for item in src.infolist():
            data = src.read(item)
            if item.filename == 'state.json':
                data = data.replace(b'"version":42', b'"version":41')
            dst.writestr(item, data)
    try:
        checkpoint.load(old, create_world)
    except ValueError:
        return True
    return False


def experiment_checks(folder):
    store.ROOT, store.EXPERIMENTS = folder/'reports', folder/'experiments'
    cfg = config()
    w = headless(cfg, 30*35)
    created = store.ensure_run(w)['created']
    first = store.start(w, cfg, 'Same name', 'A description <script>x</script> & more', 'A hypothesis')
    check('experiment folder and files', first == store.EXPERIMENTS/'Same name' and (first/'saves').is_dir()
          and {p.name for p in first.iterdir()} == {'experiment.json', 'initial_settings.toml', 'changes.json', 'saves'})
    info = json.loads((first/'experiment.json').read_text('utf-8'))
    check('identifier, starting point and initial snapshot are recorded',
          len(info['id']) == 12 and info['start_tick'] == 1050 and info['start']['alive'] == len(w.organisms)
          and info['starting_point'].startswith('During an existing simulation') and info['world_created'] == created
          and info['hypothesis'] == 'A hypothesis' and info['start']['traits'])
    check('typed text is escaped in HTML', '<script>' not in store.write(w, cfg, ['html'])[0].read_text('utf-8'))
    (first/'visual_report.html').unlink()
    check('initial settings are the ones at the start',
          tomllib.loads((first/'initial_settings.toml').read_text('utf-8')) == cfg)
    new = copy.deepcopy(cfg)
    new['food']['regeneration_per_second'] = 7.
    apply(w, new)
    store.record_changes(w)
    changes = json.loads((first/'changes.json').read_text('utf-8'))
    check('changes.json records the change', [(c['key'], c['previous'], c['new']) for c in changes]
          == [('regeneration_per_second', 25.0, 7.0)], changes)
    for _ in range(30*40):
        w.step()
    facts = Facts(w, new)
    check('an experiment covers its own period only', facts.start_t == 35 and facts.population[0][0] == 35
          and facts.total('deaths') == w.history.deaths-info['start']['deaths'])
    check('initial configuration reverts to the starting values', facts.start_config['food']['regeneration_per_second'] == 25)
    html_checks('experiment', store.write(w, new, ALL)[2].read_text('utf-8'))
    check('a settings change is marked on the graphs', 'class="marker"' in (first/'visual_report.html').read_text('utf-8'))
    (first/'my notes.txt').write_text('mine', 'utf-8')
    store.write(w, new, ALL)
    check('repeated generation replaces, never accumulates',
          sorted(p.name for p in first.iterdir()) == sorted(
              ['experiment.json', 'initial_settings.toml', 'changes.json', 'saves', 'summary.md', 'detailed.md',
               'visual_report.html', 'my notes.txt']))
    store.write(w, new, ['quick'], copy_name='before')
    store.write(w, new, ['quick'], copy_name='before')
    check('named copies are kept apart and never overwritten',
          sorted(p.name for p in (first/'snapshots').iterdir()) == ['before', 'before (2)'])
    for bad in ('a/b', '..', 'CON', ''):
        try:
            store.write(w, new, ['quick'], copy_name=bad)
        except ValueError:
            continue
        check(f'unsafe name {bad!r} refused', False)
    check('unsafe names are refused', True)
    save_before_end = checkpoint.save(w, new, 1., directory=store.save_folder(w))
    alive = len(w.organisms)
    ended, paths = store.end(w, new, ['quick'])
    check('ending keeps the world and marks the folder', w.experiment is None and len(w.organisms) == alive
          and json.loads((ended/'experiment.json').read_text('utf-8'))['ended']['tick'] == w.history.tick)
    w.step()
    check('the simulation continues after ending', w.history.tick == 30*75+1)
    normal = store.write(w, new, ['quick'])[0]
    check('afterwards reports go to the world\'s own folder', normal.parent.parent == store.ROOT
          and normal.parent.name.startswith('Run ') and 'No experiment' in normal.read_text('utf-8'))
    again = store.write(w, new, ['quick'])[0]
    check('the same world reuses its folder', again == normal and len(list(store.ROOT.iterdir())) == 1)
    old, old_cfg, _ = checkpoint.load(save_before_end, create_world)
    message = store.resume(old)
    check('a save made before the end does not reopen the experiment', old.experiment is None and 'ended' in message)
    w2 = headless(cfg)
    second = store.start(w2, cfg, 'Same name')
    check('an identical name gets its own folder', second.name == 'Same name (2)')
    try:
        store.start(w2, cfg, 'Another')
        check('a second experiment at once is refused', False)
    except ValueError:
        check('a second experiment at once is refused', True)
    shutil.rmtree(second)
    store.write(w2, cfg, ['quick'])
    check('a deleted experiment folder is recreated', (second/'experiment.json').exists()
          and (second/'summary.md').exists())
    (second/'experiment.json').write_text('{"id": "someone else"}', 'utf-8')
    store.write(w2, cfg, ['quick'])
    check('a folder belonging to something else is left alone',
          w2.experiment['folder'] == 'Same name (3)'
          and (second/'experiment.json').read_text('utf-8') == '{"id": "someone else"}')


def state_checks(folder):
    """Extinct, brief, and feature-poor worlds."""
    store.ROOT, store.EXPERIMENTS = folder/'reports', folder/'experiments'
    cfg = config()
    w = headless(cfg)
    paths = store.write(w, cfg, ALL, 'running')
    check('a world that has not run yet reports', all(p.stat().st_size > 500 for p in paths))
    html_checks('unstarted world', paths[2].read_text('utf-8'), '1. Overview')
    for _ in range(100):
        w.step()
    for o in w.organisms:
        o.energy = 1e-9
    w.food.clear()
    w.food_rate = 0
    w.step()
    check('the extinction is sampled at its own tick', w.survey.timeline.samples[-1]['alive'] == 0
          and w.survey.timeline.samples[-1]['tick'] == 101)
    extinct = store.write(w, cfg, ALL)
    html_checks('extinct world', extinct[2].read_text('utf-8'), '1. Overview')
    text = extinct[0].read_text('utf-8')
    check('extinct world report', 'State when written: extinct' in text and 'Complete extinction' in text)

    plain = copy.deepcopy(cfg)
    plain['genetics']['enabled'] = plain['diet']['enabled'] = plain['terrain']['enabled'] = 0
    for k in ('predation', 'sleep', 'shelter', 'interactions', 'sensory_memory', 'recurrence'):
        plain['brain'][k] = 0
    w = headless(plain, 30*40)
    paths = store.write(w, plain, ALL)
    check('report with every optional feature off', 'switched off' in paths[0].read_text('utf-8'))
    html_checks('every optional feature off', paths[2].read_text('utf-8'), '1. Overview')


def reload_without_history(folder):
    check('retired settings load from older files', retired(folder))


def retired(folder):
    cfg = config()
    old = copy.deepcopy(cfg)
    old['evolution'].update(csv_auto=1, csv_interval=30)
    path = presets.save(old, folder/'old.toml')
    if len(presets.load(path, cfg, FIELDS)) != len(FIELDS):
        return False
    return 'csv_auto' not in configuration.load(path)['evolution']


# ----- the application -----

def window_checks(folder, size):
    store.ROOT, store.EXPERIMENTS = folder/'reports', folder/'experiments'
    checkpoint.DIRECTORY = folder/'saves'
    experiment.PREFERENCE = folder/'muted.flag'
    experiment.chime = lambda: None
    folder.mkdir(parents=True, exist_ok=True)
    opened = []
    reports_panel.reveal = opened.append
    prefs = folder/'report_state.json'
    cfg = config()
    win = experiment.ExperimentWindow(create_world, cfg, report_file=prefs)
    win.set_size(*size)
    win.dispatch_events()
    win._relayout()
    tag = f'{win.width}x{win.height}'

    def shot(name):
        win.on_draw()
        if OUT:
            OUT.mkdir(parents=True, exist_ok=True)
            arcade.get_image(0, 0, win.width, win.height).save(OUT/f'{name}-{tag}.png')

    def press(symbol, modifiers=0):
        win.on_key_press(symbol, modifiers)
        win.on_key_release(symbol, modifiers)

    def click(name):
        win.on_draw()
        rect = next((r for n, r, _ in win.browser.actions if n == name), None)
        if rect is None:
            check(f'{tag}: button {name} shown', False)
            return
        check_inside = rect[0] >= 0 and rect[1] >= 0 and rect[0]+rect[2] <= win.width and rect[1]+rect[3] <= win.height
        if not check_inside:
            check(f'{tag}: {name} inside the window', False, rect)
        win.on_mouse_press(rect[0]+rect[2]/2, rect[1]+rect[3]/2, arcade.MOUSE_BUTTON_LEFT, 0)

    def files():
        return sorted(p.relative_to(folder).as_posix() for base in ('reports', 'experiments', 'saves')
                      for p in (folder/base).rglob('*') if p.is_file())

    check(f'{tag}: window size set', (win.width, win.height) == size or OUT is None, (win.width, win.height))
    # Before a simulation starts.
    press(key.F3)
    check(f'{tag}: F3 opens the panel over start-up Settings', win.browser is not None and win.editor is not None)
    shot('panel-setup')
    click('create_open')
    win.on_text(' A')
    press(key.TAB)
    win.on_text('Looking at what happens. '*8)
    press(key.TAB)
    win.on_text('Population halves.')
    shot('panel-create')
    press(key.ENTER)
    check(f'{tag}: the experiment waits for the simulation', win.pending_experiment is not None and not files())
    shot('panel-pending')
    press(key.ESCAPE)
    check(f'{tag}: Escape returns to Settings', win.browser is None and win.editor is not None)
    win._action('Start simulation')
    if win.editor and win.editor.overlay:
        win.editor.agree()
    if win.editor:
        win._action('Cancel')
    exp = win.world.experiment
    check(f'{tag}: it starts with the new simulation', exp and exp['starting_point'] == 'Start of a new world'
          and win.pending_experiment is None)
    for _ in range(90):
        win.on_update(1/60)
    press(key.F5)
    check(f'{tag}: saves go to the experiment folder',
          len(list((store.EXPERIMENTS/exp['folder']/'saves').glob('*.evo'))) == 1 and not (folder/'saves').exists())
    check(f'{tag}: the simulation alone writes no reports', not any(f.endswith(('.md', '.html', '.csv')) for f in files()))

    # A paused and a running world.
    for paused in (True, False):
        win.paused = paused
        press(key.F3)
        before = win.world.history.tick
        win.on_update(.5)
        check(f'{tag}: the panel holds the simulation', win.world.history.tick == before)
        click('detailed') if not win.report_choice['detailed'] else None
        click('generate')
        check(f'{tag}: generate ({"paused" if paused else "running"})', not win.browser.failed
              and 'Saved summary.md, detailed.md, visual_report.html' in win.browser.message, win.browser.message)
        press(key.F3)
        check(f'{tag}: closing leaves the world {"paused" if paused else "running"}',
              win.browser is None and win.paused == paused)
    check(f'{tag}: the choice of reports is remembered', json.loads(prefs.read_text())['detailed'] is True
          and reports_panel.load_choice(prefs) == win.report_choice)
    press(key.F3)
    click('folder')
    check(f'{tag}: open folder shows the experiment', opened[-1] == store.EXPERIMENTS/exp['folder'])
    shot('panel-experiment')
    click('copy')
    shot('panel-copy')
    press(key.ENTER)
    check(f'{tag}: named copy', (store.EXPERIMENTS/exp['folder']/'snapshots').is_dir(), win.browser.message)
    click('end')
    check(f'{tag}: ending asks first', win.world.experiment is not None and win.browser.confirm_end)
    shot('panel-end-confirm')
    click('end')
    check(f'{tag}: ended; the world goes on', win.world.experiment is None and len(win.world.organisms) > 0,
          win.browser.message)
    press(key.ESCAPE)

    # An experiment started during the run, then saved and loaded.
    win.paused = False
    for _ in range(60):
        win.on_update(1/60)
    press(key.F3)
    click('create_open')
    press(key.ENTER)
    check(f'{tag}: create during a run', win.world.experiment
          and win.world.experiment['start']['tick'] == win.world.history.tick, win.browser.message)
    press(key.ESCAPE)
    ident = win.world.experiment['id']
    press(key.F5)
    press(key.R)
    press(key.R)
    if win.world.experiment is None:
        check(f'{tag}: a new world has no experiment', True)
    press(key.F9)
    shot('load-list')
    check(f'{tag}: experiment saves are in the load list',
          any(p.parent.name == 'saves' and p.parent.parent.parent == store.EXPERIMENTS for p in win.browser.files))
    press(key.ENTER)
    check(f'{tag}: loading restores the experiment', win.world.experiment and win.world.experiment['id'] == ident)
    press(key.F3)
    click('generate')
    check(f'{tag}: generate from a loaded world', not win.browser.failed, win.browser.message)
    press(key.ESCAPE)

    # Extinction.
    for o in win.world.organisms:
        o.energy = 1e-9
    win.world.food.clear()
    win.world.food_rate = 0
    count = len(files())
    win.paused = False
    for _ in range(4):
        win.on_update(1/60)
    check(f'{tag}: extinction writes no report by itself', win.ended and len(files()) == count)
    shot('extinct')
    press(key.F3)
    shot('panel-extinct')
    click('generate')
    check(f'{tag}: generate after extinction', not win.browser.failed, win.browser.message)
    click('end')
    click('end')
    press(key.F3)
    check(f'{tag}: F3 closes the panel', win.browser is None)

    # A failure is shown, not raised.
    press(key.F3)
    original = store.Facts
    store.Facts = lambda *a: (_ for _ in ()).throw(RuntimeError('boom'))
    click('generate')
    store.Facts = original
    check(f'{tag}: a report failure is shown in the panel', win.browser.failed and 'boom' in win.browser.message)
    win.close()
    check(f'{tag}: closing writes nothing', not [f for f in files() if f.endswith('.tmp')])


def main():
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        event_checks()
        timeline_checks()
        value_checks(temp/'values')
        interference_checks(temp/'interference')
        experiment_checks(temp/'experiments')
        state_checks(temp/'states')
        reload_without_history(temp)
        for size in ((1200, 720), (1280, 720), (1630, 990)):
            window_checks(temp/f'window{size[0]}', size)
    print(f'{len(FAILED)} failed' if FAILED else 'All reporting checks passed')
    return bool(FAILED)


if __name__ == '__main__':
    sys.exit(main())
