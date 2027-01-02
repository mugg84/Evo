"""Statistics stage 2: every tab and view draws without overlapping text, and the controls work.

    python stats_stage2_tests.py [SCREENSHOT_DIR]

Writes only to temporary directories and SCREENSHOT_DIR.
"""
import copy
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True

import arcade

import configuration
import presets
from graphics import experiment
from graphics.statistics import TABS, TRAIT_TAB, SPECIES, OVER_TIME_VIEWS
from main import create_world
from simulation import checkpoint, species

SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None
FAILED = []
BREED = {'evolution': {'minimum_mating_age_s': 5., 'cooldown_seconds': 3.}, 'genetics': {'jaw_damage': 5.}}


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail else ''), flush=True)
    if not ok:
        FAILED.append(name)


def click(win, rect):
    x, y, w, h = rect
    win.stats.click(x+w/2, y+h/2)


def drawn_text(win):
    """Draw once; return the rectangle and string of every label used."""
    used = {}
    original = win._label

    def spy(key, value, *args, **kwargs):
        original(key, value, *args, **kwargs)
        used[key] = win.labels[key]
    win._label = spy
    try:
        win.on_draw()
    finally:
        win._label = original
    boxes = []
    for label in used.values():
        if label.text:
            w, h = label.content_width, label.content_height
            x = label.x - {'left': 0, 'center': w/2, 'right': w}[label.anchor_x]
            boxes.append((x, label.y-h/2, w, h, label.text))
    return boxes


def problems(win):
    boxes = drawn_text(win)
    outside = [b[4] for b in boxes if b[0] < 0 or b[0]+b[2] > win.width+1 or b[1] < -2 or b[1]+b[3] > win.height]
    clashes = [(a[4], b[4]) for i, a in enumerate(boxes) for b in boxes[i+1:]
               if a[0]+2 < b[0]+b[2] and b[0]+2 < a[0]+a[2] and a[1]+4 < b[1]+b[3] and b[1]+4 < a[1]+a[3]]
    return outside[:3] + clashes[:3]


def each_view(stats):
    for page, (name, views) in enumerate(TABS):
        for view in range(max(1, len(views))):
            trends = (False, True) if page == TRAIT_TAB and view in OVER_TIME_VIEWS else (False,)
            for over_time in trends:
                stats.page, stats.over_time, stats.views[page] = page, over_time, view
                tag = f'{page+1}{chr(97+view)}{"-time" if over_time else ""}'
                yield tag, f'{name}{" / "+views[view] if views else ""}{" over time" if over_time else ""}'


def window(changes, size, seconds):
    config = copy.deepcopy(configuration.load())
    config['evolution']['csv_auto'] = 0
    for section, values in {**BREED, **changes}.items():
        config[section].update(values)
    win = experiment.ExperimentWindow(create_world, config)
    win.set_size(*size)
    win.on_resize(*size)
    win.editor = None
    win.paused = True
    for _ in range(int(seconds*win.world.ticks_per_second)):
        win.world.step()
    win.stats.open = True
    return win


def main():
    folder = Path(tempfile.mkdtemp())
    species.ROOT = presets.ROOT = folder/'reports'
    checkpoint.DIRECTORY = folder/'saves'
    experiment.PREFERENCE = folder/'muted.flag'
    experiment.chime = lambda: None
    off = {'brain': {'predation': 0, 'sleep': 0}, 'diet': {'enabled': 0}, 'genetics': {'enabled': 0}}
    for tag, changes, size, seconds in (('720', {}, (1280, 720), 120), ('1000', {}, (1630, 1000), 75),
                                        ('off', off, (1280, 720), 10), ('start', {}, (1280, 720), 0)):
        win = window(changes, size, seconds)
        try:
            bad = {}
            for name, title in each_view(win.stats):
                found = problems(win)
                if found:
                    bad[title] = found
                if SHOTS and tag != 'start':
                    SHOTS.mkdir(parents=True, exist_ok=True)
                    arcade.get_image(0, 0, win.width, win.height).save(SHOTS/f'{tag}-{name}.png')
            check(f'{tag}: {len(TABS)} tabs and their views draw cleanly', not bad, str(bad))
        finally:
            win.close()

    win = window({}, (1280, 720), 40)
    try:
        stats = win.stats
        stats.page = 0

        def buttons():
            win.on_draw()
            return [rect for rect, _ in stats.actions]
        tabs = buttons()[1:1+len(TABS)]
        seen = []
        for rect in tabs:
            buttons()
            click(win, rect)
            seen.append(stats.page)
        check('each tab button opens its tab', seen == list(range(len(TABS))), str(seen))
        stats.page = TRAIT_TAB
        stats.views[TRAIT_TAB] = 0
        rects = buttons()[1+len(TABS):]
        click(win, rects[1])
        ok = stats.views[TRAIT_TAB] == 1
        over_time = buttons()[-1]
        click(win, over_time)
        check('view and over-time buttons work', ok and stats.over_time)
        stats.page = SPECIES
        buttons()
        row = next(rect for rect, _ in stats.actions if rect[2] > 600)  # Group rows span the screen.
        click(win, row)
        check('a species row opens a living creature', not stats.open and win.inspector.uid in win.world.lineage.living)
        stats.open, stats.page, stats.views[2] = True, 2, 1
        buttons()
        leader = stats.actions[-1][0]
        win.inspector.uid = 0
        click(win, leader)
        check('a leader row opens that creature', not stats.open and win.inspector.uid > 0)
        stats.open = True
        click(win, buttons()[0])
        check('Back closes the statistics', not stats.open)
    finally:
        win.close()
    print(f'{len(FAILED)} failed')
    sys.exit(bool(FAILED))


if __name__ == '__main__':
    main()
