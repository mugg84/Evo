"""Organism snapshot checks: values against the live creature, edge cases, files,
non-interference and the inspector button.

    python snapshot_tests.py [OUTPUT_DIR]

Opens windows briefly. Everything is written to a temporary directory; OUTPUT_DIR, if given,
receives screenshots and example snapshots.
"""
import hashlib
import io
import json
import re
import shutil
import statistics
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/'audit_scripts'))
sys.dont_write_bytecode = True

import arcade
import numpy as np
from pyglet.window import key

from graphics import experiment, snapshot_dialog
from main import create_world
from reporting import organism, store
from simulation import checkpoint
from reporting_tests import Tags, check, config, headless, FAILED

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None


def html_ok(name, text):
    tags = Tags()
    tags.VOID = {*Tags.VOID, 'img'}
    tags.feed(text)
    external = [v for v in tags.external if not v.startswith('data:image/png;base64,')]
    body = re.sub(r'data:image/png;base64,[A-Za-z0-9+/=]+', '', text)
    check(f'{name}: well formed', not tags.bad and not tags.open, (tags.bad, tags.open))
    check(f'{name}: self-contained, no scripts', not external and 'script' not in tags.names
          and not re.search(r'url\(|@import|https?://', body))
    check(f'{name}: no undrawable numbers', not re.search(r'(?<![a-z])(nan|inf|None)(?![a-z])', body.split('<main>')[1]))


def value_checks(w, cfg, o, name):
    d = organism.capture(w, cfg, o.uid)
    life, h = w.lineage.records[o.uid], w.web.records[o.uid]
    t = d['traits']
    expected = dict(size=o.body.genes.size, muscle=o.body.genes.muscle, tail=100*o.body.genes.tail,
                    swim_mean_pct=100*o.swim, water_uptake_mean_pct=100*o.aquatic,
                    thermal_optimum_C=o.thermal.optimum, meat_digestion_mean_pct=100*h.meat,
                    algae_digestion_pct=100*o.digestion[0], attack_mean_pct=100*h.attack,
                    neurons=len(o.brain.ids))
    check(f'{name}: trait values are the creature\'s own',
          all(abs(t[k]['value']-v) < 1e-9 for k, v in expected.items()))
    sizes = [x.body.genes.size for x in w.organisms]
    others = [x.body.genes.size for x in w.organisms if x is not o]
    check(f'{name}: population mean, SD and place',
          abs(t['size']['mean']-statistics.fmean(sizes)) < 1e-9 and abs(t['size']['sd']-statistics.pstdev(sizes)) < 1e-9
          and abs(t['size']['above']-sum(v < o.body.genes.size-1e-9 for v in others)/len(others)) < 1e-9)
    b = d['behaviour']
    check(f'{name}: feeding and combat counters', (b['plants'], b['scavenged'], b['hunted'], b['meals'], b['strikes'],
          b['kills'], b['diet']) == (h.nonmeat, h.carrion, h.hunted, h.feeds, h.strikes, h.kills, h.strategy()))
    check(f'{name}: age, offspring, parents, items', abs(d['age']-(w.history.tick-o.born_tick)/30) < 1e-9
          and len(d['children']) == len(life.children)
          and [p['uid'] for p in d['parents']] == [p for p in (life.parent, life.second_parent) if p]
          and list(d['items'].values()) == life.meals)
    check(f'{name}: habitat time', abs(d['habitat']['wet']-life.wet/30) < 1e-9)
    text = organism.render(d)
    html_ok(name, text)
    check(f'{name}: numbers are readable in the page', f'{o.energy:.1f} of' in text
          and f'{100*o.swim:.1f}%' in text and f'#{o.uid}' in text)
    return d


def state(w, cfg):
    s = checkpoint.snapshot(w, cfg, 1.)
    for k in ('run', 'experiment'):
        s.pop(k)
    streams = {}
    for owner in (w, w.web, w.genetics, w.diet, w.climate, w.mobility, w.respiration, w.supply, w.structure):
        for k, v in vars(owner).items():
            if isinstance(v, np.random.Generator):
                streams[f'{type(owner).__name__}.{k}'] = str(v.bit_generator.state)
    brains = hashlib.sha256(b''.join(o.brain.hidden.tobytes() for o in w.organisms)).hexdigest()
    return json.dumps(s, sort_keys=True), brains, streams


def measured_checks(folder):
    store.ROOT, store.EXPERIMENTS = folder/'reports', folder/'experiments'
    cfg = config(minimum_mating_age_s=20., cooldown_seconds=5.)
    plain, w = headless(cfg), headless(cfg)

    first = organism.capture(w, cfg, w.organisms[0].uid)
    text = organism.render(first)
    html_ok('newborn', text)
    check('newborn: insufficient observations are stated', any('Newborn' in c for c in first['cautions'])
          and 'No feeding has been recorded.' in first['description'])
    check('newborn: no habitat or diet claim', not re.search(
        'aquatic|terrestrial|herbivore|carnivore|omnivore', first['description'][0]), first['description'][0])

    for i in range(30*150):
        plain.step()
        w.step()
        if i % 450 == 7 and w.organisms:
            organism.save(organism.capture(w, cfg, w.organisms[-1].uid), folder/'busy')
    check('snapshots change nothing: state and random streams equal an unobserved world',
          state(plain, cfg) == state(w, cfg))
    assert w.organisms and len(state(w, cfg)[2]) >= 5

    pop, records = w.organisms, w.web.records
    chosen = dict(parent=max(pop, key=lambda o: len(w.lineage.records[o.uid].children)),
                  meat=max(pop, key=lambda o: records[o.uid].carrion+records[o.uid].hunted),
                  aquatic=max(pop, key=lambda o: o.swim+o.aquatic),
                  young=max(pop, key=lambda o: o.born_tick))
    for name, o in chosen.items():
        value_checks(w, cfg, o, name)

    # Controlled patterns on one creature, restored afterwards.
    o = chosen['parent']
    h, life = records[o.uid], w.lineage.records[o.uid]
    keep = (h.nonmeat, h.carrion, h.hunted, h.feeds, h.strikes, h.kills, h.meat, o.swim, o.aquatic, life.wet,
            life.swim, life.aquatic)
    ticks = w.history.tick-life.born

    def case(nonmeat, carrion, hunted, strikes=0, kills=0, meat=.3, swim=.5, air=.5, wet=.5, feeds=10):
        h.nonmeat, h.carrion, h.hunted, h.feeds, h.strikes, h.kills, h.meat = \
            nonmeat, carrion, hunted, feeds, strikes, kills, meat
        o.swim, o.aquatic, life.wet = swim, air, round(wet*ticks)
        life.swim, life.aquatic = swim, air
        d = organism.capture(w, cfg, o.uid)
        return d, ' '.join(d['description'])

    d, text = case(100, 0, 0, meat=1.)
    check('efficient meat digestion is not carnivory', 'herbivore' in d['description'][0]
          and 'carnivore' not in text and 'depended very little on meat' in text, text)
    d, text = case(5, 95, 0, strikes=0)
    check('scavenging carnivore without aggression', 'carnivore' in d['description'][0]
          and 'all of it scavenged' in text and 'No strikes' in text, text)
    d, text = case(100, 0, 0, strikes=40, kills=3)
    check('aggression is separate from diet', 'herbivore' in d['description'][0]
          and 'struck 40 times and made 3 kills' in text, text)
    d, text = case(50, 10, 40, strikes=1, kills=1)
    check('omnivore, mostly own kills', 'omnivore' in d['description'][0] and 'mostly from its own kills' in text, text)
    d, text = case(10, 0, 0, feeds=2)
    check('too few meals: unclassified', 'too few to classify' in text and 'herbivore' not in text, text)
    d, text = case(10, 0, 0, swim=.95, air=.05, wet=.05)
    check('efficient swimming with air breathing and land use is kept as it is',
          'predominantly terrestrial' in d['description'][0] and d['adaptation'] == 'Opposing traits'
          and 'swimming is 95%' in text and '95% in air' in text, text)
    d, text = case(10, 0, 0, swim=.9, air=.9, wet=.95)
    check('aquatic adaptation and use', 'predominantly aquatic' in d['description'][0]
          and d['adaptation'] == 'Water specialist', text)
    h.nonmeat, h.carrion, h.hunted, h.feeds, h.strikes, h.kills, h.meat, o.swim, o.aquatic, life.wet, life.swim, life.aquatic = keep

    # Files: several snapshots of one creature, custom names, hostile text.
    d = organism.capture(w, cfg, o.uid)
    base = folder/'files'
    a = organism.save(d, base)
    original = a.read_bytes()
    b = organism.save(d, base)
    check('default name carries identifier and time', a.name.startswith(f'organism-{o.uid}_t') and a.suffix == '.html')
    check('a repeated snapshot never overwrites', b != a and '(2)' in b.name and a.read_bytes() == original)
    c = organism.save(d, base, 'My favourite.html', 'Bob <script>alert(1)</script>')
    check('custom file name', c.name == 'My favourite.html')
    html_ok('custom name is escaped', c.read_text('utf-8'))
    for bad in ('../escape', 'a/b', 'CON', 'x.'):
        try:
            organism.save(d, base, bad)
            check(f'unsafe file name refused: {bad}', False)
        except ValueError:
            pass
    later = d['seconds']
    for _ in range(300):
        w.step()
    if o.uid in w.lineage.living:
        e = organism.save(organism.capture(w, cfg, o.uid), base)
        check('a later age is a separate file', e.name not in (a.name, b.name) and w.history.tick/30 > later)
    check('a captured record does not follow the simulation', organism.render(d) == a.read_text('utf-8'))
    dead = next(u for u in range(1, len(w.lineage.records)) if u not in w.lineage.living)
    try:
        organism.capture(w, cfg, dead)
        check('dead creatures are refused', False)
    except ValueError:
        pass
    if OUT:
        (OUT/'examples').mkdir(parents=True, exist_ok=True)
        for name, o in (('parent', 'parent'), ('meat-eater', 'meat'), ('aquatic', 'aquatic'), ('newborn', 'young')):
            pick = chosen[o] if chosen[o].uid in w.lineage.living else w.organisms[0]
            d = organism.capture(w, cfg, pick.uid)
            (OUT/'examples'/f'{name}.html').write_text(organism.render(d), encoding='utf-8', newline='\n')


def disabled_checks(folder):
    cfg = config()
    cfg['genetics']['enabled'] = cfg['diet']['enabled'] = cfg['terrain']['enabled'] = 0
    for k in ('predation', 'sleep', 'shelter', 'interactions', 'sensory_memory', 'recurrence', 'smell',
              'sector_vision', 'night_gene'):
        cfg['brain'][k] = 0
    w = headless(cfg, 30*20)
    d = organism.capture(w, cfg, w.organisms[0].uid)
    text = organism.render(d)
    html_ok('every optional feature off', text)
    check('off features are not given values', set(d['traits']) == {'neurons'} and d['behaviour'] is None
          and d['habitat'] is None and d['sleep'] is None and 'Switched off' in text, sorted(d['traits']))
    alone = w.organisms[0]
    w.organisms = [alone]
    html_ok('a single living creature', organism.render(organism.capture(w, cfg, alone.uid)))


def window_checks(folder, size):
    store.ROOT, store.EXPERIMENTS = folder/'reports', folder/'experiments'
    checkpoint.DIRECTORY = folder/'saves'
    experiment.PREFERENCE = folder/'muted.flag'
    experiment.chime = lambda: None
    folder.mkdir(parents=True, exist_ok=True)
    cfg = config()
    win = experiment.ExperimentWindow(create_world, cfg)
    win.set_size(*size)
    win.dispatch_events()
    win._relayout()
    tag = f'{win.width}x{win.height}'
    if win.editor:
        win._action('Cancel')
    win.editor = None
    win.paused = False
    for _ in range(60):
        win.on_update(1/60)

    def shot(name):
        win.on_draw()
        if OUT:
            OUT.mkdir(parents=True, exist_ok=True)
            arcade.get_image(0, 0, win.width, win.height).save(OUT/f'{name}-{tag}.png')

    def press(symbol):
        win.on_key_press(symbol, 0)
        win.on_key_release(symbol, 0)

    def click(rect):
        win.on_mouse_press(rect[0]+rect[2]/2, rect[1]+rect[3]/2, arcade.MOUSE_BUTTON_LEFT, 0)

    uid = win.world.organisms[0].uid
    win.inspector.select(uid)
    for paused in (True, False):
        win.paused = paused
        win.on_draw()
        rect = next(r for r, a in win.inspector.controls if a == 'snapshot')
        inside = (rect[0] >= win.width-win.PANEL and rect[0]+rect[2] <= win.width and rect[1]+rect[3] <= win.height)
        clear = all(r[1]+r[3] <= rect[1] or r[1] >= rect[1]+rect[3] for r, a in win.inspector.controls if a != 'snapshot')
        check(f'{tag}: button inside the sidebar, over nothing', inside and clear)
        shot('inspector')
        tick = win.world.history.tick
        click(rect)
        check(f'{tag}: button opens the dialog', isinstance(win.browser, snapshot_dialog.SnapshotDialog))
        win.on_update(.5)
        check(f'{tag}: the dialog holds the simulation', win.world.history.tick == tick)
        win.on_text('Specimen A')
        press(key.TAB)
        shot('dialog')
        press(key.ENTER)
        saved = sorted((folder/'reports').glob('*/snapshots/*.html'))
        check(f'{tag}: saved into the run folder ({"paused" if paused else "running"})',
              win.browser is None and saved and 'Specimen A' in saved[-1].read_text('utf-8')
              and win.paused == paused, (saved, getattr(win.browser, 'error', '')))
        shot('saved')
    check(f'{tag}: two snapshots kept', len(saved) == 2)
    win.on_draw()
    click(next(r for r, a in win.inspector.controls if a == 'snapshot'))
    press(key.ESCAPE)
    check(f'{tag}: Escape cancels and writes nothing', win.browser is None and win.inspector.uid == uid
          and len(list((folder/'reports').glob('*/snapshots/*.html'))) == 2)
    # With an experiment the snapshot goes to its folder.
    exp = store.start(win.world, win.run_config, 'snap test')
    win.on_draw()
    click(next(r for r, a in win.inspector.controls if a == 'snapshot'))
    press(key.ENTER)
    check(f'{tag}: saved into the experiment folder', len(list((exp/'snapshots').glob('*.html'))) == 1)
    # Every inspector section still opens and scrolls with the button present.
    win.inspector.expanded = {'Overview', 'Family', 'Diet', 'Habitat', 'Advanced'}
    win.on_draw()
    win.inspector.offset = win.inspector.limit
    shot('inspector-scrolled')
    # A dead creature has no button.
    win.inspector.expanded.clear()
    win.world.organisms[0].energy = 1e-9
    gone = win.world.organisms[0].uid
    win.inspector.select(gone)
    win.paused = False
    for _ in range(4):
        win.on_update(1/60)
    win.on_draw()
    check(f'{tag}: no snapshot of a dead creature', gone not in win.world.lineage.living
          and not any(a == 'snapshot' for _, a in win.inspector.controls))
    win.close()


def main():
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        measured_checks(temp/'measured')
        disabled_checks(temp/'disabled')
        for size in ((1200, 720), (1280, 720), (1630, 990), (1900, 990)):
            window_checks(temp/f'window{size[0]}', size)
    print(f'{len(FAILED)} failed' if FAILED else 'All snapshot checks passed')
    return bool(FAILED)


if __name__ == '__main__':
    sys.exit(main())
