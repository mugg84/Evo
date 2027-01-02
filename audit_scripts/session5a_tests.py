"""Interface checks for session 5A: window fit, layout, keys, help, sidebar buttons, tooltips.

    python session5a_tests.py [SCREENSHOT_DIR]

Opens windows briefly. Saves, reports and the extinction-sound preference go to a temporary
directory; nothing in the project is written except SCREENSHOT_DIR, if given.
"""
import copy
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True

import arcade
from pyglet.window import key

import configuration
import presets
from graphics import experiment, help as guide, screen
from graphics.saves import SaveName
from graphics.settings import FIELDS, PAGES, Settings
from graphics.setting_view import ADVANCED
from graphics.tooltips import TEXTS
from main import create_world
from simulation import checkpoint, species

SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None
FAILED = []
# Free desktop areas: full HD, common laptop, small laptop, this layout's reference size.
AREAS = {'1920x1080': (0, 0, 1920, 1032), '1366x768': (0, 0, 1366, 728),
         '1280x720': (0, 0, 1280, 672), '1280x800': (0, 0, 1280, 752)}


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail else ''))
    if not ok:
        FAILED.append(name)


def redirect(folder):
    species.ROOT = presets.ROOT = folder / 'reports'
    checkpoint.DIRECTORY = folder / 'saves'
    experiment.PREFERENCE = folder / 'muted.flag'
    experiment.chime = lambda: None


def config():
    cfg = copy.deepcopy(configuration.load())
    cfg['evolution']['csv_auto'] = 0
    return cfg


def shot(win, name):
    win.on_draw()
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True)
        arcade.get_image(0, 0, win.width, win.height).save(SHOTS / f'{name}.png')


def press(win, symbol, modifiers=0):
    win.on_key_press(symbol, modifiers)
    win.on_key_release(symbol, modifiers)


def click(win, rect):
    x, y, w, h = rect
    win.on_mouse_press(x + w/2, y + h/2, arcade.MOUSE_BUTTON_LEFT, 0)
    win.on_mouse_release(x + w/2, y + h/2, arcade.MOUSE_BUTTON_LEFT, 0)


def box(label):
    """Bounding rectangle of an arcade.Text from its anchor."""
    w, h = label.content_width, label.content_height
    x = label.x - {'left': 0, 'center': w/2, 'right': w}[label.anchor_x]
    y = label.y - h/2
    return x, y, w, h


def overlap(a, b, slack=2):
    return (a[0] + slack < b[0] + b[2] and b[0] + slack < a[0] + a[2]
            and a[1] + slack < b[1] + b[3] and b[1] + slack < a[1] + a[3])


def sidebar_labels(win):
    return {k: box(win.labels[k]) for k in win._sidebar_active if win.labels[k].text}


def sidebar_clean(win, tag):
    labels = sidebar_labels(win)
    outside = [k for k, (x, y, w, h) in labels.items()
               if x < win.width - win.PANEL or x + w > win.width + 1 or y < 0 or y + h > win.height]
    check(f'{tag}: sidebar text inside the sidebar', not outside, str(outside[:4]))
    keys = list(labels)
    clashes = [(a, b) for i, a in enumerate(keys) for b in keys[i+1:] if overlap(labels[a], labels[b], 4)]
    check(f'{tag}: sidebar text does not overlap', not clashes, str(clashes[:3]))
    rects = [rect for _, rect, *_ in win.footer_buttons()]
    covered = [k for k, b in labels.items() if k[1][0] != 'footer' and any(overlap(b, r) for r in rects)]
    check(f'{tag}: sidebar text clear of the buttons', not covered, str(covered[:4]))
    wide = [name for name, rect, *_ in win.footer_buttons()
            if labels[('sidebar', ('footer', name))][2] > rect[2] - 4]
    check(f'{tag}: button captions fit their buttons', not wide, str(wide))


def placement():
    for name, area in AREAS.items():
        for scale in (1., 1.25, 1.5):
            margins = (8, 31, 8, 8)
            (w, h), (x, y) = screen.place(1630, 1000, area, margins, scale)
            pw, ph = round(w*scale), round(h*scale)
            ok = (x - margins[0] >= area[0] and y - margins[1] >= area[1]
                  and x + pw + margins[2] <= area[0] + area[2] and y + ph + margins[3] <= area[1] + area[3])
            check(f'framed window fits {name} at {scale:g}x', ok, f'{w}x{h} at {x},{y}')
    (w, h), _ = screen.place(1630, 1000, (0, 0, 2560, 1392), (8, 31, 8, 8))
    check('wanted size is kept when the screen has room', (w, h) == (1630, 1000), f'{w}x{h}')
    # A taskbar at the top or left moves the origin of the free area.
    _, (x, y) = screen.place(1630, 1000, (0, 48, 1920, 1032), (8, 31, 8, 8))
    check('window starts below a top taskbar', y - 31 >= 48, f'y={y}')


def real_window(win):
    if sys.platform != 'win32':
        return
    import ctypes
    from ctypes import wintypes
    outer = wintypes.RECT()
    # Visible frame, without Windows' invisible resize border.
    ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(win._hwnd), 9, ctypes.byref(outer), ctypes.sizeof(outer))
    left, top, width, height = screen.work_area()
    got = (outer.left, outer.top, outer.right, outer.bottom)
    ok = outer.left >= left and outer.top >= top and outer.right <= left+width and outer.bottom <= top+height
    check('real window sits above the taskbar', ok, f'frame {got}, free area {(left, top, width, height)}')


def layouts(tag, area):
    screen.work_area = lambda: area
    win = experiment.ExperimentWindow(create_world, config())
    try:
        shot(win, f'{tag}-editor-start')
        editor = win.editor
        editor.open_groups = set(ADVANCED)  # Not saved: the user's layout is left alone.
        floor = max(y + h for _, y, _, h in editor.buttons.values())
        for page in range(len(PAGES)):
            ok, bad, narrow = True, [], []
            for i in editor.indices[page]:
                editor.reveal(i)
                win.on_draw()
                rects = list(editor.boxes.values())
                ok = ok and all(x >= 0 and x+w <= win.width and y >= floor and y+h <= win.height
                                for x, y, w, h in rects)
                ok = ok and not any(overlap(a, b, 0) for n, a in enumerate(rects) for b in rects[n+1:])
                bx, by, bw, bh = editor.boxes[i]
                label = editor.cache.get(('field', i))  # Table cells are labelled by row and column.
                if label and label.x + label.content_width > bx - 2:
                    narrow.append(FIELDS[i][2])
                editor.hover(bx + bw/2, by + bh/2)
                (x, y, w, h), _ = editor.tooltip_layout(i)
                if x < 0 or y < 0 or x+w > win.width or y+h > win.height or overlap((x, y, w, h), editor.rows[i], 1):
                    bad.append(FIELDS[i][2])
            check(f'{tag}: settings page {PAGES[page][0]} fields fit', ok)
            check(f'{tag}: settings page {PAGES[page][0]} labels clear of values', not narrow, str(narrow[:3]))
            check(f'{tag}: settings page {PAGES[page][0]} tooltips stay visible', not bad, str(bad[:3]))
        press(win, key.ESCAPE)
        win.on_draw()
        sidebar_clean(win, f'{tag} map')
        shot(win, f'{tag}-map')
        labels = {k[1] for k in win._sidebar_active}
        if win.height >= 800:  # Shorter windows give this space to the evolution figures.
            check(f'{tag}: shortcut hints shown', ('hk', 0) in labels)
        uid = win.world.organisms[0].uid
        win.inspector.select(uid)
        win.inspector.expanded.update({'Overview', 'Vision & feeding'})
        for name in list(win.inspector.visible_rows(win.world)):
            if name[1] == '':
                win.inspector.expanded.add(name[0])
        win.on_draw()
        sidebar_clean(win, f'{tag} inspector')
        shot(win, f'{tag}-inspector')
        press(win, key.ESCAPE)
        press(win, key.F1)
        shot(win, f'{tag}-help')
        lines, _ = guide.layout(win.width, win.height)
        spill = []
        for i, (x, y, column, keys, action, heading) in enumerate(lines):
            items = [v for k, v in win.help.labels.items() if k[0] != 'title' and isinstance(k, tuple) and k[1] == i]
            if any(v.x + v.content_width > x + column - 4 or v.y < 30 or v.y > win.height-50 for v in items):
                spill.append(keys)
        check(f'{tag}: help lines fit their columns', not spill, str(spill[:4]))
        press(win, key.ESCAPE)
        for page in range(7):
            win.stats.open, win.stats.page = True, page
            shot(win, f'{tag}-stats-{page}')
        win.stats.open = False
        press(win, key.F9)
        shot(win, f'{tag}-load')
        press(win, key.ESCAPE)
    finally:
        win.close()


def keyboard(folder):
    win = experiment.ExperimentWindow(create_world, config())
    try:
        real_window(win)
        press(win, key.ESCAPE)
        camera = win.camera_ctrl
        camera.zoom_at(300, 300, 8)
        camera.pan(0, 0)
        moved = []
        for symbol, attr, sign in ((key.RIGHT, 'cam_x', 1), (key.LEFT, 'cam_x', -1),
                                   (key.UP, 'cam_y', 1), (key.DOWN, 'cam_y', -1)):
            speed, before = win.speed, getattr(camera, attr)
            win.on_key_press(symbol, key.MOD_NUMLOCK | key.MOD_CAPSLOCK)  # Lock keys must not matter.
            win._pan_time -= .05
            win._pan_keys()
            win.on_key_release(symbol, 0)
            moved.append((getattr(camera, attr) - before)*sign > 0 and win.speed == speed)
        check('arrows move the camera and leave speed alone', all(moved), str(moved))
        before = (camera.cam_x, camera.cam_y)
        win._pan_keys()
        check('camera stops when arrows are released', (camera.cam_x, camera.cam_y) == before)

        win.speed = 1
        press(win, key.UP, key.MOD_SHIFT)
        up = win.speed
        press(win, key.DOWN, key.MOD_SHIFT)
        press(win, key.DOWN, key.MOD_SHIFT)
        check('Shift + arrows change speed', up == 2 and win.speed == .5, f'{up} {win.speed}')
        win.on_key_press(key.UP, key.MOD_SHIFT)
        win._pan_time -= .05
        win._pan_keys()
        check('Shift + arrows do not pan', (camera.cam_x, camera.cam_y) == before)
        win.on_key_release(key.UP, 0)
        win.on_key_press(key.UP, 0)
        win.on_key_press(key.LSHIFT, key.MOD_SHIFT)
        check('pressing a modifier stops a pan', not win._arrows)

        def snapshot():
            w = win.world
            return (id(w), win.paused, win.speed, camera.cam_x, camera.cam_y, camera.zoom, win.stats.open,
                    win.fast_view, win.help_open, win.editor is None, win.browser is None, win.alert,
                    bool(w.web), bool(w.memory), win.inspector.uid)

        win.paused = True
        start = snapshot()
        letters = (key.SPACE, key.R, key.C, key.F, key.H, key.L, key.G, key.N, key.K, key.B, key.Z, key.S,
                   key.D, key.P, key.I, key.T, key.O, key.M, key.TAB, key.ESCAPE, key.F1, key.F3, key.F4,
                   key.F5, key.F6, key.F7, key.F8, key.F9, key.LEFT, key.RIGHT)
        for modifier in (key.MOD_CTRL, key.MOD_ALT, key.MOD_WINDOWS, key.MOD_SHIFT,
                         key.MOD_CTRL | key.MOD_SHIFT):
            for symbol in letters:
                press(win, symbol, modifier)
        for modifier in (key.MOD_CTRL, key.MOD_ALT, key.MOD_CTRL | key.MOD_SHIFT):
            press(win, key.UP, modifier)
            press(win, key.DOWN, modifier)
        check('modified keys trigger nothing', snapshot() == start and win.hourly.due is None,
              str([i for i, (a, b) in enumerate(zip(start, snapshot())) if a != b]))
        check('no save or report written by modified keys', not (folder/'saves').exists()
              and not (folder/'reports').exists())

        press(win, key.F6)
        start = snapshot()
        for symbol, char in ((key.R, 'r'), (key.C, 'c'), (key.SPACE, ' '), (key.P, 'p')):
            press(win, symbol)
            win.on_text(char)
        press(win, key.F3)
        press(win, key.F4)
        press(win, key.UP, key.MOD_SHIFT)
        press(win, key.LEFT)
        check('typing a save name triggers no shortcut',
              isinstance(win.browser, SaveName) and win.browser.value == 'rc p' and win.speed == start[2]
              and snapshot()[3:6] == start[3:6] and win.alert == start[11])
        press(win, key.F1)
        win.on_text('x')
        press(win, key.ESCAPE)
        check('help over a text field keeps the typed text', win.browser.value == 'rc p' and not win.help_open)
        press(win, key.ESCAPE)

        click(win, win.settings_button)
        editor = win.editor
        editor.select(next(i for i, f in enumerate(FIELDS) if f[:2] == ('food', 'max_count')))
        world, speed = win.world, win.speed
        for symbol, char in ((key.R, 'r'), (key.C, 'c'), (key.P, 'p')):
            press(win, symbol)
            win.on_text(char)
        press(win, key.UP, key.MOD_SHIFT)
        win.on_text('7')
        press(win, key.F3)
        press(win, key.F4)
        check('editing settings triggers no shortcut', win.world is world and win.speed == speed
              and editor.values[editor.focus] == '7' and win.editor is editor)
        focus = editor.focus
        press(win, key.TAB)
        press(win, key.TAB, key.MOD_SHIFT)
        page = editor.page
        press(win, key.RIGHT, key.MOD_CTRL)
        check('Tab and Shift + Tab move between fields; Ctrl + arrow does nothing',
              editor.focus == focus and editor.page == page)
        press(win, key.ESCAPE)
        click(win, win.settings_button)
        editor = win.editor
        jaw = next(i for i, f in enumerate(FIELDS) if f[1] == 'jaw_damage')
        editor.reveal(jaw)
        x, y, w, h = editor.boxes[jaw]
        win.on_mouse_motion(x - 60, y + h/2, 0, 0)
        shot(win, 'tooltip')
        win.on_draw()
        tissue = next(i for i, f in enumerate(FIELDS) if f[1] == 'tissue_limit')
        editor.reveal(tissue)
        x, y, w, h = editor.boxes[tissue]
        win.on_mouse_motion(x + 20, y + h/2, 0, 0)
        shot(win, 'tooltip-live-locked')
        check('locked fields have tooltips in live mode', editor.live and editor.hover_field is not None
              and editor.hover_box is None)
        press(win, key.ESCAPE)
        click(win, win.settings_button)
        editor = win.editor
        press(win, key.TAB)
        focus, page = editor.focus, editor.page
        press(win, key.F1)
        click(win, guide.close_rect(win.width, win.height))
        check('help opens over settings and closes back to them', not win.help_open and win.editor is editor)
        press(win, key.ESCAPE)

        win.paused = False
        click(win, win.help_button)
        tick = win.world.history.tick
        win.on_update(.5)
        press(win, key.SPACE)
        press(win, key.R)
        check('Help button opens the guide; the world waits', win.help_open and win.world.history.tick == tick
              and not win.paused and win.world is world)
        press(win, key.F1)
        win.on_update(.1)
        check('closing the guide resumes the world', not win.help_open and win.world.history.tick > tick)

        click(win, win.sound_button)
        muted = not win.alert and experiment.PREFERENCE.exists()
        win.on_draw()
        off = win.labels[('sidebar', ('footer', 'sound'))].text
        press(win, key.F4)
        win.on_draw()
        on = win.labels[('sidebar', ('footer', 'sound'))].text
        check('sound button and F4 toggle and show the state', muted and win.alert
              and off.startswith('Sound off') and on.startswith('Sound on'), f'{off} / {on}')
        click(win, win.report_button)
        pngs = list((folder/'reports').glob('*.png'))
        check('Report button writes CSV and PNG and pauses', win.paused and len(pngs) == 1, win.notice)
        press(win, key.F3)
        check('F3 still writes a report', 'saved' in win.notice, win.notice)
        shot(win, 'notice')
        press(win, key.F5)
        check('F5 saves', len(list((folder/'saves').glob('*.evo'))) == 1)
        press(win, key.F7)
        shot(win, 'hourly-notice')
        press(win, key.F7)

        press(win, key.TAB)
        speed = win.speed
        press(win, key.UP, key.MOD_SHIFT)
        before = (camera.cam_x, camera.cam_y)
        win.on_key_press(key.LEFT, 0)
        win.on_draw()
        check('statistics: speed works, arrows do not pan', win.stats.open and win.speed > speed
              and (camera.cam_x, camera.cam_y) == before and not win._arrows)
        press(win, key.ESCAPE)
        press(win, key.F8)
        speed = win.speed
        press(win, key.DOWN, key.MOD_SHIFT)
        shot(win, 'fast-view')
        check('fast view: speed works', win.fast_view and win.speed < speed)
        press(win, key.ESCAPE)

        win.world.organisms.clear()
        win.on_update(.1)
        shot(win, 'extinct')
        world, speed = win.world, win.speed
        press(win, key.SPACE)
        press(win, key.UP, key.MOD_SHIFT)
        check('extinct: simulation keys stay blocked', win.ended and win.paused and win.speed == speed)
        press(win, key.F1)
        press(win, key.ESCAPE)
        click(win, win.sound_button)
        check('extinct: help and sound still work', not win.help_open and not win.alert)
        press(win, key.R, key.MOD_CTRL)
        check('extinct: Ctrl + R does not restart', win.ended and win.world is world)
        press(win, key.R)
        check('extinct: R restarts', not win.ended and win.world is not world)
    finally:
        win.close()


def live_marks():
    check('every setting has a tooltip', set(TEXTS) == {f[:2] for f in FIELDS},
          str(set(TEXTS) ^ {f[:2] for f in FIELDS}))
    cfg = config()
    w = create_world(cfg)
    from simulation.species import Survey
    w.survey = Survey(w, cfg)
    editor = Settings(cfg, 1600, 900)
    editor.mark_live(w)
    index = {f[:2]: i for i, f in enumerate(FIELDS)}
    marked = editor.live_capable
    check('live fields marked before editing live', index['food', 'max_count'] in marked
          and index['world', 'width'] not in marked and not editor.live_fields)
    editor.allow_live(w)
    check('live editing allows exactly the marked fields', editor.live_fields == marked)
    off = copy.deepcopy(cfg)
    off['brain']['predation'] = 0
    plain = create_world(off)
    editor = Settings(off, 1600, 900)
    editor.mark_live(plain)
    jaw = index['genetics', 'jaw_damage']
    check('feature-dependent fields say why they are not live', jaw not in editor.live_capable
          and 'feature' in editor.status(jaw), editor.status(jaw))


def main():
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        redirect(folder)
        placement()
        live_marks()
        keyboard(folder)
        real = screen.work_area
        available = real()
        for name, area in AREAS.items():
            if area[2] <= available[2] and area[3] <= available[3]:
                redirect(folder / name)
                layouts(name, area)
            else:
                print(f'SKIP layouts at {name}: larger than this screen')
        screen.work_area = real
    print(f'{len(FAILED)} failed' if FAILED else 'ALL PASS')
    return bool(FAILED)


if __name__ == '__main__':
    sys.exit(main())
