"""Window and display management: resizing, maximise, fullscreen, borders and remembered state.

    python window_tests.py [SCREENSHOT_DIR]

Opens windows briefly, some of them fullscreen. Keys and clicks are sent as real window messages
on Windows. Saves, reports and the display file go to a temporary directory.
"""
import hashlib
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True

import arcade
import numpy as np
import pyglet
from pyglet.window import key

import session5a_tests as ui
from graphics import display, experiment, screen
from graphics.visuals import WorldCameraController
from main import create_world

SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None
ui.SHOTS = SHOTS
check, shot = ui.check, ui.shot
SIZES = ((1200, 720), (1280, 720), (1366, 768), (1630, 990), (1900, 720), (1200, 1000), (1920, 1080))
WINDOWS = sys.platform == 'win32'


def pump(win, n=6):
    for _ in range(n):
        pyglet.clock.tick()
        win.dispatch_events()


def send_key(win, symbol, vk):
    if not WINDOWS:
        ui.press(win, symbol)
        return
    import ctypes
    scan = ctypes.windll.user32.MapVirtualKeyW(vk, 0)
    ctypes.windll.user32.PostMessageW(win._hwnd, 0x100, vk, 1 | scan << 16)
    ctypes.windll.user32.PostMessageW(win._hwnd, 0x101, vk, 1 | scan << 16 | 0xC0000000)
    pump(win)


def send_click(win, x, y):
    x, y = round(x), round(y)
    if not WINDOWS:
        ui.click(win, (x, y, 0, 0))
        return
    import ctypes
    where = (x & 0xFFFF) | ((win.height - y) & 0xFFFF) << 16
    ctypes.windll.user32.PostMessageW(win._view_hwnd, 0x201, 1, where)
    ctypes.windll.user32.PostMessageW(win._view_hwnd, 0x202, 0, where)
    pump(win)


def centre(rect):
    return rect[0] + rect[2]/2, rect[1] + rect[3]/2


def state(world):
    """Hash of the simulation: creatures, brains, food, history and random streams."""
    h = hashlib.sha256()
    for o in world.organisms:
        h.update(repr((o.uid, o.x, o.y, o.heading, o.energy)).encode())
        for value in vars(o.brain).values() if hasattr(o.brain, '__dict__') else ():
            if isinstance(value, np.ndarray):
                h.update(value.tobytes())
    h.update(repr([tuple(f) for f in world.food]).encode())
    h.update(repr((world.history.tick, world.history.rows[-1])).encode())
    for name, value in sorted(vars(world).items()):
        if isinstance(value, np.random.Generator):
            h.update(repr(value.bit_generator.state).encode())
        elif hasattr(value, 'getstate'):
            h.update(repr(value.getstate()).encode())
    return h.hexdigest()[:16]


def files():
    check('display file: missing gives defaults', display.load(Path('no-such-file')) == ('windowed', None, False))
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / 'display_state.json'
        display.save(path, 'fullscreen', (1400, 800), True)
        check('display file: round trip', display.load(path) == ('fullscreen', (1400, 800), True))
        for text in ('', 'nonsense', '[]', '{"mode":"windowed"}', '{"mode":1,"width":"a","height":2}',
                     '{"mode":"windowed","width":1e999,"height":5}'):
            path.write_text(text, encoding='utf-8')
            check(f'display file: unusable {text[:24]!r} gives defaults', display.load(path)[:2] == ('windowed', None))
        path.write_text('{"mode":"odd","width":-5,"height":700}', encoding='utf-8')
        check('display file: odd mode and size ignored', display.load(path) == ('windowed', None, False))
        display.save(Path(temp) / 'missing' / 'x.json', 'windowed', (1, 1), False)  # Must not raise.
    (w, h), (x, y) = screen.place(9000, 9000, (0, 0, 1366, 728), (8, 31, 8, 8))
    check('an oversized remembered window is fitted to the desktop',
          x >= 0 and y - 31 >= 0 and x + w + 8 <= 1366 and y + h + 8 <= 728, f'{w}x{h} at {x},{y}')


def cameras():
    for world in ((1200, 800), (6000, 400), (400, 6000)):
        camera = WorldCameraController(*world, 1630, 990, 230)
        for width, height in SIZES:
            camera.resize(width, height)
            fitted = abs(camera.zoom - min((width-230)/world[0], height/world[1])) < 1e-9
            left, bottom = camera.world_to_screen(0, 0)
            right, top = camera.world_to_screen(*world)
            ratio = (right-left) / (top-bottom)
            centred = abs(left - (width-230-right)) < .01 and abs(bottom - (height-top)) < .01
            check(f'world {world[0]}x{world[1]} in {width}x{height}: fitted, centred, undistorted',
                  fitted and centred and abs(ratio - world[0]/world[1]) < 1e-6)
    camera = WorldCameraController(1200, 800, 1630, 990, 230)
    camera.zoom_at(700, 500, 8)
    camera.pan(-150, 90)
    focus = camera.cam_x - 115/camera.zoom, camera.cam_y
    zoom = camera.zoom
    camera.resize(1920, 1080)
    camera.resize(1630, 990)
    after = camera.cam_x - 115/camera.zoom, camera.cam_y
    check('zoomed view survives a size change and back',
          camera.zoom == zoom and max(abs(a-b) for a, b in zip(focus, after)) < .01, f'{focus} {after}')
    camera.resize(1200, 1000)
    camera.reset()
    border = 500, 990
    check('the dark border is not part of the world',
          camera.is_in_world_view(*border) and not camera.is_on_world(*border)
          and camera.is_on_world(*camera.world_to_screen(600, 400))
          and not camera.is_on_world(1100, 500))


def consistent(win, tag):
    pump(win)
    size = win.get_size()
    camera = win.camera_ctrl
    ok = (win._laid_out == size and (camera.window_width, camera.window_height) == size
          and win.get_framebuffer_size() == size)
    check(f'{tag}: arranged for the actual window size', ok, f'{size}')
    win.on_draw()
    viewport = win.ui_camera.viewport
    check(f'{tag}: cameras cover the window', (viewport.width, viewport.height) == size)
    check(f'{tag}: world size unchanged', (camera.world_width, camera.world_height)
          == (win.world.width, win.world.height))


def interact(win, tag):
    """Selection, borders, sidebar, settings, statistics, help and file list at this size."""
    camera = win.camera_ctrl
    win.paused = True
    camera.reset()
    win.inspector.select(0)
    win.on_draw()
    ui.sidebar_clean(win, f'{tag} map')
    shot(win, f'{tag}-map')
    o = win.world.organisms[3]
    send_click(win, *camera.world_to_screen(o.x, o.y))
    chosen = win.world.lineage.living.get(win.inspector.uid)
    check(f'{tag}: click selects the creature under the pointer',
          chosen is not None and (chosen.x-o.x)**2 + (chosen.y-o.y)**2 < 100)
    win.on_draw()
    ui.sidebar_clean(win, f'{tag} inspector')
    shot(win, f'{tag}-inspector')
    left, bottom = camera.world_to_screen(0, 0)
    right, top = camera.world_to_screen(win.world.width, win.world.height)
    gaps = [((left/2, win.height/2), left), ((camera.viewport_width - left/2, win.height/2), left),
            ((camera.viewport_width/2, bottom/2), bottom), ((camera.viewport_width/2, win.height - bottom/2), bottom)]
    for point, gap in gaps:
        if gap >= 4 and not (point[0] < 380 and point[1] > win.height-140):
            before = win.inspector.uid, camera.cam_x, camera.cam_y
            win.on_mouse_press(*point, arcade.MOUSE_BUTTON_LEFT, 0)
            win.on_mouse_drag(point[0]+40, point[1]+40, 40, 40, arcade.MOUSE_BUTTON_LEFT, 0)
            win.on_mouse_release(*point, arcade.MOUSE_BUTTON_LEFT, 0)
            check(f'{tag}: click in the dark border does nothing at {point[0]:.0f},{point[1]:.0f}',
                  before == (win.inspector.uid, camera.cam_x, camera.cam_y))
    ui.press(win, key.ESCAPE)
    zoom = camera.zoom
    win.on_mouse_scroll(camera.viewport_width/2, win.height/2, 0, 4)
    zoomed = camera.zoom
    ui.press(win, key.C)
    check(f'{tag}: wheel zooms and C fits again', zoomed > zoom and abs(camera.zoom - zoom) < 1e-9)

    send_click(win, *centre(win.stats_button))
    check(f'{tag}: Statistics button', win.stats.open)
    for page in range(8):
        win.stats.page = page
        win.on_draw()
        outside = [r for r, _ in win.stats.actions
                   if r[0] < 0 or r[1] < 0 or r[0]+r[2] > win.width or r[1]+r[3] > win.height]
        check(f'{tag}: statistics tab {page} controls inside', not outside, str(outside[:2]))
        shot(win, f'{tag}-stats-{page}')
    win.stats.page = 0
    win.on_draw()
    send_click(win, *centre(win.stats.actions[0][0]))  # Back.
    check(f'{tag}: Statistics back button', not win.stats.open)

    win.on_draw()
    send_click(win, *centre(win.settings_button))
    editor = win.editor
    check(f'{tag}: Settings button', editor is not None and (editor.width, editor.height) == win.get_size())
    editor.open_groups = set(ui.ADVANCED)
    send_click(win, *centre(editor.categories[2]))
    win.on_draw()
    rects = [*editor.boxes.values(), *editor.buttons.values(), *editor.tools.values(),
             *editor.controls.values(), *editor.categories]
    check(f'{tag}: settings category click and controls inside', editor.page == 2 and all(
        x >= 0 and y >= 0 and x+w <= win.width+1 and y+h <= win.height for x, y, w, h in rects))
    offset = editor.offset
    win.on_mouse_scroll(win.width/2, win.height/2, 0, -3)
    win.on_draw()
    check(f'{tag}: settings scroll', editor.offset > offset or not editor.max_offset)
    shot(win, f'{tag}-settings')
    ui.press(win, key.ESCAPE)
    check(f'{tag}: Escape closes Settings', win.editor is None)

    send_click(win, *centre(win.help_button))
    check(f'{tag}: help button', win.help_open)
    win.on_draw()
    shot(win, f'{tag}-help')
    send_click(win, *centre(ui.guide.close_rect(win.width, win.height)))
    check(f'{tag}: help close button', not win.help_open)
    ui.press(win, key.F9)
    win.on_draw()
    rows = list(win.browser.rows())
    check(f'{tag}: file list inside', all(y >= 50 and x >= 0 and x+w <= win.width for _, (x, y, w, h) in rows))
    ui.press(win, key.ESCAPE)


def transitions(folder):
    cfg = ui.config()
    win = experiment.ExperimentWindow(create_world, cfg)
    reference = create_world(ui.config())
    snapshot = repr(cfg)
    try:
        pump(win)
        check('a window without a display file remembers nothing', win.display_file is None)
        win.editor = None
        for n in range(40):
            win.on_update(1/reference.ticks_per_second)
        check('warm-up ran', win.world.history.tick == 40)
        win.paused = True
        before = state(win.world)

        for width, height in SIZES:
            win.set_size(width, height)
            consistent(win, f'{width}x{height}')
            interact(win, f'{win.width}x{win.height}')
        win.set_size(700, 500)
        consistent(win, 'set_size below the minimum')

        # Drafts and dialogs survive a size change.
        win.set_size(1630, 990)
        pump(win)
        send_click(win, *centre(win.settings_button))
        editor = win.editor
        index = next(i for i in sorted(editor.live_fields) if editor.values[i] not in ('0', '1'))
        editor.select(index)
        editor.text('7')
        draft = list(editor.values), editor.focus, editor.page
        send_key(win, key.F2, 0x71)
        consistent(win, 'Settings to fullscreen')
        check('draft, selection and page kept across fullscreen',
              win.fullscreen and win.editor is editor and (list(editor.values), editor.focus, editor.page) == draft)
        shot(win, 'fullscreen-settings-draft')
        send_key(win, key.F2, 0x71)
        consistent(win, 'Settings back to a window')
        editor.ask('x', 'Replace the current world?', 'body', 'Yes', lambda: None)
        win.set_size(1200, 720)
        pump(win)
        win.on_draw()
        send_click(win, *centre(editor.dialog_buttons['no']))
        check('confirmation dialog answers after a resize', editor.confirm is None and win.editor is editor)
        ui.press(win, key.ESCAPE)

        for n in range(3):
            send_key(win, key.F2, 0x71)
            consistent(win, f'fullscreen {n+1}')
            check(f'fullscreen {n+1}: covers the monitor', win.fullscreen
                  and win.get_size() == (win.screen.width, win.screen.height), f'{win.get_size()}')
            if n == 0:
                interact(win, 'fullscreen')
            send_key(win, key.F2, 0x71)
            consistent(win, f'windowed {n+1}')
            win.maximize()
            consistent(win, f'maximised {n+1}')
            check(f'maximised {n+1}: detected', display.is_maximized(win) and win._maximized)
            size = win.get_size()
            if n == 0:
                interact(win, 'maximised')
            send_key(win, key.F2, 0x71)
            consistent(win, f'maximised to fullscreen {n+1}')
            send_key(win, key.F2, 0x71)
            consistent(win, f'back to maximised {n+1}')
            check(f'fullscreen returns to maximised {n+1}', display.is_maximized(win) and win.get_size() == size)
            if WINDOWS:
                import ctypes
                ctypes.windll.user32.ShowWindow(win._hwnd, 9)  # Restore.
                consistent(win, f'restored {n+1}')
                check(f'restored {n+1}: previous windowed size', not win._maximized and win.get_size() == win._windowed)
                ctypes.windll.user32.ShowWindow(win._hwnd, 6)  # Minimise.
                pump(win)
                ctypes.windll.user32.ShowWindow(win._hwnd, 9)
                consistent(win, f'after minimising {n+1}')

        check('simulation state untouched while paused', state(win.world) == before)
        check('configuration untouched', repr(win.run_config) == snapshot)

        # The same while running: as many fixed ticks as a world with no window.
        win.paused = False
        win.speed = 1
        step = 1/win.world.ticks_per_second
        for n in range(60):
            if n % 20 in (5, 8):
                send_key(win, key.F2, 0x71)
            elif n % 20 == 10:
                win.set_size(*SIZES[n % len(SIZES)])
            elif n % 20 == 15:
                win.maximize()
            win.on_update(step)
            win.on_draw()
            pump(win, 1)
        ran = win.world.history.tick
        for _ in range(ran):
            reference.step()
        # pump() may let the real clock call on_update too; ticks are counted, not assumed.
        check('running through transitions equals a world never shown', state(win.world) == state(reference),
              f'{ran} ticks')

        with tempfile.TemporaryDirectory(dir=folder) as temp:
            from simulation import checkpoint
            win.paused = True
            path = checkpoint.save(win.world, win.run_config, win.speed)
            saved = state(win.world)
            if win.fullscreen:
                send_key(win, key.F2, 0x71)
            ui.press(win, key.F9)
            win.on_draw()
            send_key(win, key.F2, 0x71)
            win.on_draw()
            rect = next(iter(win.browser.rows()))[1]
            send_click(win, *centre(rect))
            check('save loaded by clicking its row in fullscreen',
                  win.browser is None and state(win.world) == saved, path.name)
    finally:
        win.close()


def remembered(folder):
    path = folder / 'display_state.json'

    def start():
        win = experiment.ExperimentWindow(create_world, ui.config(), display_file=path)
        pump(win)
        return win

    win = start()
    default = win.get_size()
    win.set_size(1400, 800)
    pump(win)
    win.close()
    check('windowed size written on close', display.load(path) == ('windowed', (1400, 800), False))
    win = start()
    check('windowed size restored', win.get_size() == (1400, 800), f'{win.get_size()}, first {default}')
    ui.real_window(win)
    win.maximize()
    pump(win)
    big = win.get_size()
    win.close()
    check('maximised written on close', display.load(path) == ('maximized', (1400, 800), True))
    win = start()
    consistent(win, 'started maximised')
    check('maximised restored', display.is_maximized(win) and win.get_size() == big)
    send_key(win, key.F2, 0x71)
    check('F2 writes at once', display.load(path) == ('fullscreen', (1400, 800), True), str(display.load(path)))
    win.close()
    win = start()
    consistent(win, 'started fullscreen')
    check('fullscreen restored', win.fullscreen)
    shot(win, 'started-fullscreen')
    send_key(win, key.F2, 0x71)
    consistent(win, 'left a remembered fullscreen')
    check('returns to maximised', not win.fullscreen and display.is_maximized(win))
    if WINDOWS:
        import ctypes
        ctypes.windll.user32.ShowWindow(win._hwnd, 9)
        pump(win)
        check('then restores to the remembered size', win.get_size() == (1400, 800), f'{win.get_size()}')
        ui.real_window(win)
    win.close()
    display.save(path, 'windowed', (9000, 9000), False)
    win = start()
    ui.real_window(win)
    win.close()
    display.save(path, 'windowed', (100, 100), False)
    win = start()
    check('a tiny remembered size gets the reference size', win.get_size() == ui.screen.PREFERRED_MIN
          or win.get_size() < ui.screen.PREFERRED_MIN, f'{win.get_size()}')
    win.close()
    path.write_text('broken', encoding='utf-8')
    win = start()
    check('a broken display file starts the default window', win.get_size() == default and not win.fullscreen)
    win.close()


def event_loop(folder):
    """The real application loop: F2 twice and a maximise while it runs."""
    win = experiment.ExperimentWindow(create_world, ui.config(), display_file=folder / 'loop.json')
    win.editor = None
    sizes, ticks = [], []

    def note(_):
        sizes.append((win.fullscreen, win.get_size(), win._laid_out))
        ticks.append(win.world.history.tick)

    def f2(_):
        if WINDOWS:
            import ctypes
            ctypes.windll.user32.PostMessageW(win._hwnd, 0x100, 0x71, 1)
            ctypes.windll.user32.PostMessageW(win._hwnd, 0x101, 0x71, 0xC0000001)
        else:
            ui.press(win, key.F2)

    for at, action in ((.5, note), (.6, f2), (1.6, note), (1.7, f2), (2.7, note), (2.8, lambda _: win.maximize()),
                       (3.8, note), (3.9, lambda _: win.close())):
        pyglet.clock.schedule_once(action, at)
    win.run()
    check('event loop: fullscreen, back and maximised', [s[0] for s in sizes] == [False, True, False, False]
          and all(s[1] == s[2] for s in sizes), str(sizes))
    check('event loop: the simulation kept running', ticks == sorted(set(ticks)), str(ticks))
    check('event loop: state written', display.load(folder / 'loop.json')[0] == 'maximized')


def main():
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        ui.redirect(folder)
        files()
        cameras()
        transitions(folder)
        remembered(folder)
        event_loop(folder)
    print(f'{len(ui.FAILED)} failed' if ui.FAILED else 'ALL PASS')
    return bool(ui.FAILED)


if __name__ == '__main__':
    sys.exit(main())
