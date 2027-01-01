"""Mechanical tests for session 4A: world size, terrain, food limits, camera, culling.

    python session4a_tests.py BASELINE_DIR [SCREENSHOT_DIR]

BASELINE_DIR is a copy of commit 2eb35f0 (git archive 2eb35f0 | tar -x -C BASELINE_DIR).
Opens a window briefly. Writes only to temporary directories and SCREENSHOT_DIR.
"""
import copy
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HASH = len(sys.argv) > 2 and sys.argv[1] == '--hash'
ROOT = sys.argv[2] if HASH else str(Path(__file__).resolve().parents[1])
sys.path.insert(0, ROOT)
sys.dont_write_bytecode = True
import configuration
from main import create_world

BASE = configuration.load()
BASE['evolution']['csv_auto'] = 0
FAILED = []
SIZES = ((1400, 1000), (2800, 2000), (4200, 3000))


def digest(ticks):
    w = create_world(copy.deepcopy(BASE))
    terrain = w.terrain.elevation.tobytes()
    for _ in range(ticks):
        w.step()
    state = [(o.uid, o.x, o.y, o.energy, o.oxygen) for o in w.organisms]
    food = [(f[0], f[1], f.kind) for f in w.food]
    return hashlib.sha256(terrain + repr((state, food, w.history.births)).encode()).hexdigest()


if HASH:
    print(digest(int(sys.argv[3])))
    sys.exit()

from simulation import checkpoint, interventions
from simulation.landscape import Landscape, water_distance
from simulation.species import Survey


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail else ''))
    if not ok:
        FAILED.append(name)


def config(size=(1400, 1000), food=None, **terrain):
    cfg = copy.deepcopy(BASE)
    cfg['world']['width'], cfg['world']['height'] = size
    cfg['food'].update(food or {})
    cfg['terrain'].update(terrain)
    return cfg


def land(size=(1400, 1000), **terrain):
    return Landscape(*size, config(size, **terrain)['terrain'])


def shore_density(t):
    """Land/water changes per 1000 units travelled east or north."""
    water = t.elevation < 0
    changes = (water != np.roll(water, 1, 0)).mean() + (water != np.roll(water, 1, 1)).mean()
    return 1000 * changes / 4  # Cells are 2 units; two directions.


def defaults():
    for name, data in (('shipped', BASE), ('factory', configuration.load(configuration.FACTORY))):
        t, f = data['terrain'], data['food']
        got = (t['feature_size'], t['fungi_moisture_range'], t['algae_bias_pct'], t['fruit_bias_pct'],
               t['fungi_bias_pct'], f['algae_max'], f['fruit_max'], f['fungi_max'])
        check(f'{name} defaults', got == (250, 0, 90, 90, 90, 0, 0, 0), str(got))
    run = lambda root: subprocess.run([sys.executable, __file__, '--hash', root, '1800'], capture_output=True,
                                      text=True, check=True).stdout.strip()
    check('shipped defaults identical to 2eb35f0 (terrain and 1800 ticks)', run(sys.argv[1]) == run(ROOT))


def terrain():
    for size in SIZES:
        t = land(size)
        rows, cols = t.elevation.shape
        check(f'{size} cells are 2 units', (size[0]/cols, size[1]/rows) == (2., 2.), f'{cols}x{rows}')
    for pct in (0, 20, 45, 80, 100):
        got = 100 * (land(water_pct=pct).elevation < 0).mean()
        check(f'water {pct}%', abs(got-pct) < .01, f'{got:.3f}')
    density = {f: shore_density(land(feature_size=f)) for f in (60, 250, 700)}
    check('smaller features give more coastline', density[60] > 2*density[250] > 2*density[700]*.9
          and density[250] > density[700], str({k: round(v, 2) for k, v in density.items()}))
    by_size = [shore_density(land(s, feature_size=250)) for s in SIZES]
    check('feature size independent of world size', max(by_size)/min(by_size) < 1.35,
          str([round(v, 2) for v in by_size]))
    for feature, size in ((20, (400, 400)), (6000, (6000, 400)), (250, (401, 999))):
        t = land(size, feature_size=feature)
        check(f'feature {feature} on {size}', np.isfinite(t.elevation).all())

    rng = np.random.default_rng(5)
    for shape, share, reach in (((40, 60), .02, 12), ((33, 47), .3, 100), ((50, 50), 0., 9), ((20, 30), 1., 5)):
        water = rng.random(shape) < share
        got = water_distance(water, reach)
        rows, cols = np.indices(shape)
        want = np.full(shape, float(reach))
        for y, x in zip(*np.nonzero(water)):
            dy, dx = np.abs(rows-y), np.abs(cols-x)
            want = np.minimum(want, np.hypot(np.minimum(dy, shape[0]-dy), np.minimum(dx, shape[1]-dx)))
        check(f'water distance {shape} share {share} reach {reach}', np.allclose(got, want, atol=1e-4))


def placed(cfg, n=6000):
    """Where n fresh items of each food land: water share and distance to water by kind."""
    cfg = copy.deepcopy(cfg)
    cfg['food'].update(fruit_percent=100/3, fungi_percent=100/3, initial_count=3*n)
    cfg['organisms']['initial_population'] = 1
    w = create_world(cfg)
    t = w.terrain
    rows, cols = t.elevation.shape
    distance = water_distance(t.elevation < 0, 200) * w.width / cols
    out = {}
    for kind in ('algae', 'fruit', 'fungi'):
        xy = np.array([(f[0], f[1]) for f in w.food if f.kind == kind])
        cell = ((xy[:, 1]*t.y_scale).astype(int) % rows, (xy[:, 0]*t.x_scale).astype(int) % cols)
        out[kind] = ((t.elevation[cell] < 0).mean(), distance[cell][t.elevation[cell] >= 0])
    return w, out


def habitat():
    w, base = placed(config())
    check('algae mostly in water', base['algae'][0] > .9, f"{base['algae'][0]:.2%}")
    for kind in ('fruit', 'fungi'):
        check(f'{kind} mostly on land', base[kind][0] < .1, f"{base[kind][0]:.2%} in water")
    # Algae reach open water far from shore.
    t = w.terrain
    water = t.elevation < 0
    inland = water_distance(~water, 100)[water]*2
    offshore = water_distance(~water, 100)*2
    got = np.array([offshore[int(f[1]/2), int(f[0]/2)]
                    for f in w.food if f.kind == 'algae' and w.terrain.in_water(f[0], f[1])])
    far = np.quantile(inland, .75)
    check('algae spawn far from shore', (got > far).mean() > .2,
          f'{(got > far).mean():.1%} of algae beyond {far:.0f} units (water share 25%)')
    _, damp = placed(config(fungi_moisture_range=40.))
    before, after = np.median(base['fungi'][1]), np.median(damp['fungi'][1])
    anywhere = np.median(water_distance(water, 200)[~water])*2
    check('moisture range draws fungi towards water', after < anywhere/2,
          f'median {after:.0f} units, any land {anywhere:.0f}, elevation rule {before:.0f}')
    _, tight = placed(config(fungi_moisture_range=10.))
    check('smaller range is tighter', np.median(tight['fungi'][1]) < min(after, before), f"{np.median(tight['fungi'][1]):.0f}")
    check('moisture leaves other foods alone', np.array_equal(damp['fruit'][1], base['fruit'][1])
          and damp['algae'][0] == base['algae'][0])
    _, free = placed(config(algae_bias_pct=0.))
    check('strength 0 spawns anywhere, per food', abs(free['algae'][0]-.45) < .02 and free['fruit'][0] < .1
          and free['fungi'][0] < .1, f"algae {free['algae'][0]:.1%} in water")
    _, half = placed(config(fruit_bias_pct=50.))
    check('strength 50 is partial', .2 < half['fruit'][0] < .27, f"{half['fruit'][0]:.1%} of fruit in water")
    for bad in (dict(fungi_bias_pct=101.), dict(feature_size=0.), dict(fungi_moisture_range=-1.)):
        try:
            land(**bad)
            ok = False
        except ValueError:
            ok = True
        check(f'rejects {bad}', ok)


def kinds(w):
    return {k: sum(f.kind == k for f in w.food) for k in ('algae', 'fruit', 'fungi')}


def food_limits():
    base = dict(initial_count=0, max_count=600, regeneration_per_second=300., fruit_percent=25, fungi_percent=25)
    w = create_world(config(food=dict(base, algae_max=40, fruit_max=25)))
    peak = {k: 0 for k in ('algae', 'fruit', 'fungi')}
    for _ in range(600):
        w._regenerate()
        peak = {k: max(v, kinds(w)[k]) for k, v in peak.items()}
    got = kinds(w)
    check('own limits hold', (peak['algae'], peak['fruit']) == (40, 25), str(peak))
    check('unlimited food fills the total limit', len(w.food) == 600 and got['fungi'] == 535, str(got))
    open_, limited = (create_world(config(food=dict(base, max_count=10000, **extra)))
                      for extra in ({}, dict(algae_max=10)))
    for _ in range(300):
        open_._regenerate()
        limited._regenerate()
    check('a limit leaves other foods at their rate', all(kinds(open_)[k] == kinds(limited)[k]
          for k in ('fruit', 'fungi')), f'{kinds(open_)} / {kinds(limited)}')
    w = create_world(config(food=dict(base, initial_count=300, algae_max=10)))
    start = kinds(w)['algae']
    w._regenerate()
    check('initial food is not trimmed', start > 10 and kinds(w)['algae'] == start, f'{start}')
    cfg = config(food=base)
    w = create_world(cfg)
    w.survey = Survey(w, cfg)
    draft = copy.deepcopy(cfg)
    draft['food']['fungi_max'] = 7
    interventions.apply(w, draft)
    for _ in range(90):
        w._regenerate()
    check('limit is live-editable', kinds(w)['fungi'] == 7, str(kinds(w)))
    counts = []
    for size in SIZES:
        w = create_world(config(size))
        counts.append((len(w.organisms), len(w.food), w.max_food, w.food_rate))
    check('population and food do not scale with area', len(set(counts)) == 1, str(counts[0]))


def neighbours_large():
    w = create_world(config(SIZES[2]))
    rng = np.random.default_rng(9)
    for n, m in ((300, 300), (300, 900), (20, 20)):
        x, y = rng.uniform(0, w.width, n), rng.uniform(0, w.height, n)
        fx, fy = rng.uniform(0, w.width, m), rng.uniform(0, w.height, m)
        x[:4] = (0., w.width-1e-6, 1., w.width-1.)
        y[:4] = (0., w.height-1e-6, w.height-1., 1.)
        reach = rng.uniform(50, 300, n)
        rows, cols = w._nearby(x, y, fx, fy, reach)
        dx, dy = np.abs(x[:, None]-fx), np.abs(y[:, None]-fy)
        want = set(zip(*np.nonzero((np.minimum(dx, w.width-dx) <= reach[:, None])
                                   & (np.minimum(dy, w.height-dy) <= reach[:, None]))))
        got = list(zip(rows.tolist(), cols.tolist()))
        check(f'9x neighbour search {n}x{m} matches exhaustive', len(got) == len(set(got)) and set(got) == want,
              f'{len(got)} pairs')


def camera():
    from graphics.visuals import WorldCameraController
    P = 230
    windows = ((1630, 1000), (1430, 800), (1880, 1000))
    worlds = (*SIZES, (6000, 400), (400, 6000), (400, 400), (1200, 800))
    fit = centre = corners = cursor = clamp = True
    for ww, wh in windows:
        for W, H in worlds:
            c = WorldCameraController(W, H, ww, wh, P)
            vw = ww-P
            (x0, y0), (x1, y1) = c.world_to_screen(0, 0), c.world_to_screen(W, H)
            fit &= x0 >= -1e-6 and y0 >= -1e-6 and x1 <= vw+1e-6 and y1 <= wh+1e-6
            fit &= abs(x1-x0-vw) < 1e-6 or abs(y1-y0-wh) < 1e-6
            centre &= abs((x0+x1)/2-vw/2) < 1e-6 and abs((y0+y1)/2-wh/2) < 1e-6
            overview = (c.zoom, c.cam_x, c.cam_y)
            c.zoom_at(vw*.7, wh*.3, 100)
            corners &= c.zoom == c.max_zoom
            # Zooming in from inside the world keeps the point under an off-centre cursor.
            c.reset()
            c.zoom_at(vw*.5, wh*.5, 6)
            wide = W*c.zoom >= vw, H*c.zoom >= wh  # Narrower axes stay centred instead.
            before = c.screen_to_world(vw*.6, wh*.4)
            c.zoom_at(vw*.6, wh*.4, 1)
            after = c.screen_to_world(vw*.6, wh*.4)
            cursor &= all(not w or abs(a-b) < 1e-6 for w, a, b in zip(wide, before, after))
            for dx, dy in ((1e6, 1e6), (-1e6, -1e6)):
                c.pan(dx, dy)
                (x0, y0), (x1, y1) = c.world_to_screen(0, 0), c.world_to_screen(W, H)
                # Along each axis the view is either inside the world or the world is centred.
                clamp &= (x0 <= 1e-6 and x1 >= vw-1e-6) if W*c.zoom >= vw else abs((x0+x1)/2-vw/2) < 1e-6
                clamp &= (y0 <= 1e-6 and y1 >= wh-1e-6) if H*c.zoom >= wh else abs((y0+y1)/2-wh/2) < 1e-6
            c.reset()
            centre &= (c.zoom, c.cam_x, c.cam_y) == overview
    check('overview shows the whole world for every aspect ratio', bool(fit))
    check('overview centred and reset returns to it', bool(centre))
    check('close-up limit reached', bool(corners))
    check('zoom keeps the point under the cursor', bool(cursor))
    check('panning stays inside the world', bool(clamp))


def window(shots):
    import arcade
    import graphics.background_music

    class Silent:
        def control(self, action):
            return ''
    graphics.background_music.BackgroundMusic = Silent
    from graphics.experiment import ExperimentWindow

    cfg = config(SIZES[2], fungi_moisture_range=40.)
    win = ExperimentWindow(create_world, copy.deepcopy(BASE))
    # The wanted 1630 x 1000, reduced to what fits above the taskbar (session 5A).
    import pyglet
    from graphics import screen
    wanted, _ = screen.place(1630, 1000, screen.work_area(), screen.frame_margins(),
                             pyglet.display.get_display().get_default_screen().get_scale())
    check('default window size', (win.width, win.height) == wanted, f'{win.width}x{win.height}')
    win.on_draw()
    win.editor.values = [str(cfg[s][k]) for s, k, *_ in __import__('graphics.settings').settings.FIELDS]
    win._action('Start simulation')
    c = win.camera_ctrl
    check('Start simulation rebuilds camera for the new world',
          (c.world_width, c.world_height, c.zoom) == (4200., 3000., c.min_zoom) and win.width == wanted[0],
          f'zoom {c.zoom:.3f}')
    headless = create_world(copy.deepcopy(win.run_config))
    headless.survey = Survey(headless, win.run_config)
    rng = np.random.default_rng(1)
    key = arcade.key
    for tick in range(240):
        win.world.step()
        headless.step()
        if tick % 8 == 0:
            vw = win.width-win.PANEL
            win.on_mouse_scroll(rng.uniform(0, vw), rng.uniform(0, win.height), 0, float(rng.integers(-8, 9)))
            win.camera_ctrl.pan(*rng.uniform(-900, 900, 2))
            win.inspector.select(win.world.organisms[tick % len(win.world.organisms)].uid)
            win.inspector.follow = bool(tick % 16)
            win.inspector.expanded = {'Vision & feeding', 'Senses'} if tick % 24 else set()
            win.on_draw()
    state = lambda w: ([(o.uid, o.x, o.y, o.energy) for o in w.organisms], [tuple(f) for f in w.food])
    check('simulation independent of camera, drawing and inspection', state(win.world) == state(headless))

    win.inspector = type(win.inspector)()
    c = win.camera_ctrl
    picked = {}
    for name, steps in (('overview', 0), ('middle', 8), ('close', 30)):
        c.reset()
        o = win.world.organisms[7]
        for _ in range(steps):
            c.zoom_at(*c.world_to_screen(o.x, o.y), 1)
        sx, sy = c.world_to_screen(o.x, o.y)
        win.on_mouse_press(sx+2, sy-2, arcade.MOUSE_BUTTON_LEFT, 0)
        win.on_mouse_release(sx, sy, arcade.MOUSE_BUTTON_LEFT, 0)
        found = win.world.lineage.living.get(win.inspector.uid)
        # A closer neighbour may legitimately win when zoomed out.
        picked[name] = found is not None and np.hypot(found.x-o.x, found.y-o.y) < 12/c.zoom+9
    check('selection at every zoom level', all(picked.values()), str(picked))

    win.inspector.select(0)
    c.reset()
    win.on_draw()
    check('overview draws every creature and food item', win._view is None
          and len(win._org_body_sprites) == len(win.world.organisms)
          and len(win._food_sprites) == len(win.world.food))
    c.zoom_at(700, 500, 12)
    win.on_draw()
    left, bottom, right, top = win._view
    inside = lambda x, y: left <= x <= right and bottom <= y <= top
    orgs = [o for o in win.world.organisms if inside(o.x, o.y)]
    food = [f for f in win.world.food if inside(f[0], f[1])]
    check('close view draws only what is near the screen',
          len(win._org_body_sprites) == len(orgs) < len(win.world.organisms)
          and len(win._food_sprites) == len(food) < len(win.world.food), f'{len(orgs)} creatures, {len(food)} food')
    check('drawn positions match the culled creatures',
          [tuple(s.position) for s in win._org_body_sprites] == [(o.x, o.y) for o in orgs])

    # Session 5A bindings: arrows pan (held keys), Shift + Up / Down change speed.
    speed = win.speed
    for symbol, attr, sign in ((key.RIGHT, 'cam_x', 1), (key.LEFT, 'cam_x', -1), (key.UP, 'cam_y', 1),
                               (key.DOWN, 'cam_y', -1)):
        before = getattr(c, attr)
        win.on_key_press(symbol, 0)
        win._pan_time -= .05
        win._pan_keys()
        win.on_key_release(symbol, 0)
        check(f'arrow {attr} {sign:+d} pans', (getattr(c, attr)-before)*sign > 0 and win.speed == speed)
    win.on_key_press(key.UP, key.MOD_SHIFT)
    check('Shift+Up changes speed', win.speed > speed)
    win.on_key_press(key.C, 0)
    check('C returns to the overview', c.zoom == c.min_zoom)
    win.on_mouse_press(100, 100, arcade.MOUSE_BUTTON_RIGHT, 0)
    c.zoom_at(100, 100, 10)
    before = (c.cam_x, c.cam_y)
    win.on_mouse_drag(160, 160, 60, 60, arcade.MOUSE_BUTTON_RIGHT, 0)
    win.on_mouse_release(160, 160, arcade.MOUSE_BUTTON_RIGHT, 0)
    check('mouse drag pans', (c.cam_x, c.cam_y) != before)

    # Save, then load into a window showing a different world size.
    with tempfile.TemporaryDirectory() as folder:
        checkpoint.DIRECTORY = Path(folder)
        path = checkpoint.save(win.world, win.run_config, 1., title='four-a')
        saved_config = copy.deepcopy(win.run_config)
        loaded, cfg2, _ = checkpoint.load(path, create_world)
        check('reload keeps world and terrain', (loaded.width, loaded.height) == (4200, 3000)
              and np.array_equal(loaded.terrain.elevation, win.world.terrain.elevation)
              and cfg2['terrain'] == saved_config['terrain'] and cfg2['food'] == saved_config['food'])
        check('reload keeps fungi placement weights',
              np.array_equal(loaded.terrain.cdf['fungi'], win.world.terrain.cdf['fungi']))
        loaded.survey = Survey(loaded, cfg2, vars(loaded).pop('survey_state', None))
        for _ in range(90):
            win.world.step()
            loaded.step()
        check('reload continues identically', state(win.world) == state(loaded))
        win._reset_world_state(create_world(copy.deepcopy(BASE)))
        check('smaller world resets camera bounds', win.camera_ctrl.world_width == 1400.)
        win.browser = type('B', (), {'files': [path], 'index': 0, 'error': ''})()
        win.load_selected()
        check('load rebuilds camera', win.camera_ctrl.world_width == 4200. and win.browser is None)

    if shots:
        shots = Path(shots)
        shots.mkdir(parents=True, exist_ok=True)

        def shot(name):
            win.on_draw()
            arcade.get_image().save(shots/name)
        win.paused = True
        win.camera_ctrl.reset()
        shot('overview_9x.png')
        win.camera_ctrl.zoom_at(700, 500, 12)
        shot('close_9x.png')
        win._reset_world_state(create_world(config((6000, 800), feature_size=80., water_pct=70.)))
        win.paused = True
        shot('wide_islands.png')
        from graphics.settings import Settings, PAGES
        win.editor = Settings(win.run_config, win.width, win.height)
        for name in ('Habitat', 'Food'):
            win.editor.page = [p[0] for p in PAGES].index(name)
            shot(f'settings_{name}.png')
        win.editor = None
        flat = config(SIZES[2])
        flat['terrain']['enabled'] = 0
        flat['brain']['shelter'] = 0
        win._reset_world_state(create_world(flat))
        win.paused = True
        shot('no_terrain_9x.png')
    win.close()


def settings_and_presets():
    import presets
    from graphics.settings import Settings, FIELDS
    keys = [(s, k) for s, k, *_ in FIELDS]
    at = lambda s, k: keys.index((s, k))
    ui = Settings(copy.deepcopy(BASE), 1630, 1000)
    new = (('world', 'width', '2800'), ('world', 'height', '900'), ('terrain', 'feature_size', '90'),
           ('terrain', 'fungi_moisture_range', '35'), ('terrain', 'fruit_bias_pct', '60'), ('food', 'fungi_max', '12'))
    for s, k, v in new:
        ui.values[at(s, k)] = v
    draft = ui.read()
    check('settings page reads new fields', all(draft[s][k] == float(v) for s, k, v in new))
    for s, k, v in (('world', 'width', '399'), ('world', 'height', '6001'), ('terrain', 'feature_size', '19'),
                    ('terrain', 'fungi_moisture_range', '201')):
        bad = Settings(copy.deepcopy(BASE), 1630, 1000)
        bad.values[at(s, k)] = v
        try:
            bad.read()
            ok = False
        except ValueError:
            ok = True
        check(f'settings page rejects {k} {v}', ok)
    ui.defaults_action('Restore factory settings')
    check('factory reset restores', [ui.values[at(s, k)] for s, k, _ in new] == ['1200', '800', '250', '0', '90', '0'])
    with tempfile.TemporaryDirectory() as folder:
        path = presets.save(draft, Path(folder)/'preset.toml')
        values = presets.load(path, BASE, FIELDS)
        check('preset with another world size imports', all(float(values[at(s, k)]) == float(v) for s, k, v in new))
        original = configuration.CONFIG
        configuration.CONFIG = Path(folder)/'config.toml'
        configuration.CONFIG.write_bytes(original.read_bytes())
        try:
            configuration.save_defaults({(s, k): draft[s][k] for s, k, *_ in FIELDS})
            saved = configuration.load(configuration.CONFIG)
            check('saved defaults persist', all(saved[s][k] == float(v) for s, k, v in new))
        finally:
            configuration.CONFIG = original


def main():
    for part in (defaults, terrain, habitat, food_limits, neighbours_large, camera, settings_and_presets):
        part()
    window(sys.argv[2] if len(sys.argv) > 2 else None)
    print(f'\n{len(FAILED)} failed')
    return bool(FAILED)


if __name__ == '__main__':
    sys.exit(main())
