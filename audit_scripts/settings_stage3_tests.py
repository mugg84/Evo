"""Settings stage 3: every parameter stays reachable and connected to its key; sections, tables,
scrolling, search, filters, comparison, resets and layout at several window sizes.

    python settings_stage3_tests.py

Headless: no window opens, drawing is stubbed and no simulation tick runs. Label widths are
measured with the Arial font file, so on-screen appearance still needs a visual check.
"""
import copy
import json
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True

# Redirects the user's files and provides the editor helpers.
import settings_stage1_tests as h
from settings_stage1_tests import BASE, FAILED, at, check, click, editor, type_in, world

import configuration
from pyglet.window import key
from graphics import setting_view
from graphics.settings import FIELDS, INDEX, NAMES, PAGES, SWITCHES, Settings
from graphics.setting_layout import CATEGORIES, SCALED
from graphics.setting_view import ADVANCED, GROUP_OF

SIZES = ((1280, 720), (1366, 768), (1630, 1000), (1920, 1080), (2560, 1440))
FORCED = {('brain', 'interactions'), ('brain', 'shelter'), ('terrain', 'day_night')}


def fresh(width=1630, height=1000, live=None, groups=()):
    ui = Settings(copy.deepcopy(BASE), width, height)
    if live:
        ui.allow_live(live)
    ui.open_groups = set(groups)
    ui.layout()
    return ui


def flat(config):
    return {(s, k): v for s, values in config.items() for k, v in values.items()}


def advanced(i):
    page, number = GROUP_OF[i]
    return CATEGORIES[page][1][number].advanced


def coverage():
    raw = tomllib.loads(configuration.FACTORY.read_text(encoding='utf-8'))
    shipped = {(s, k) for s, values in raw.items() for k in values} - {('display', 'max_fps')}
    keys = [f[:2] for f in FIELDS]
    check('each shipped parameter has exactly one place', set(keys) == shipped and len(keys) == len(shipped),
          f'{len(keys)} fields, missing {shipped-set(keys)}, extra {set(keys)-shipped}')
    check('parameter names are unique', len(set(NAMES.values())) == len(FIELDS))
    check('stored fractions shown as % are real settings', SCALED <= set(keys))


def connected():
    """Editing one field changes exactly its own configuration key."""
    ui = fresh()
    baseline = flat(ui.read())
    check('an untouched draft returns the configuration unchanged', baseline == flat(ui.base))
    check('values shown as % are 100 times the stored value',
          all(float(ui.values[INDEX[k]]) == round(BASE[k[0]][k[1]]*100, 9) for k in SCALED))
    unconnected = []
    for i, (section, name, _, kind, _) in enumerate(FIELDS):
        ui = fresh()
        own = (section, name)
        start = float(ui.effective(i))
        if i in SWITCHES:
            tries = ['0' if ui.values[i] == '1' else '1']
        else:
            steps = (1, -1) if kind is int else (.01, -.01, 1, -1, .5)
            tries = [f'{start+step:.12g}' for step in steps] + [f'{start*.9:.12g}', f'{start*1.1:.12g}']
        changed = None
        for text in tries:
            if float(text) == start:
                continue
            ui.values[i] = text
            try:
                result = flat(ui.read())
            except ValueError:
                continue
            changed = {k for k in result if result[k] != baseline[k]}
            break
        if ui.forced(i):
            continue  # Decided by another switch; checked in stage 1.
        expected = float(ui.values[i])/(100 if own in SCALED else 1)
        if (changed is None or own not in changed or changed-{own}-(FORCED if i in SWITCHES else set())
                or abs(result[own]-expected) > 1e-9):
            unconnected.append((own, changed))
    check('every field writes its own key and no other', not unconnected, str(unconnected[:3]))


def reachable(w):
    for width, height in SIZES:
        ui = fresh(width, height, groups=ADVANCED)
        left, bottom, area_w, area_h = ui.area
        scrolled, outside, overlaps = set(), [], []
        for page in range(len(PAGES)):
            ui.show_category(page)
            while True:
                rects = list(ui.boxes.values())+list(ui.resets.values())
                scrolled |= set(ui.boxes)
                outside += [r for r in rects if not (r[0] >= left and r[0]+r[2] <= left+area_w
                            and r[1] >= bottom and r[1]+r[3] <= bottom+area_h)]
                overlaps += [(a, b) for n, a in enumerate(rects) for b in rects[n+1:]
                             if a[0] < b[0]+b[2] and b[0] < a[0]+a[2] and a[1] < b[1]+b[3] and b[1] < a[1]+a[3]]
                before = ui.offset
                ui.scroll(-1)
                if ui.offset == before:
                    break
        check(f'{width}x{height}: wheel scrolling reaches all {len(FIELDS)} fields',
              scrolled == set(range(len(FIELDS))), str(len(scrolled)))
        check(f'{width}x{height}: controls stay inside the scroll area without overlap',
              not outside and not overlaps, str((outside[:2], overlaps[:2])))
        fixed = list(ui.controls.values())+list(ui.categories)+list(ui.buttons.values())+list(ui.tools.values())
        check(f'{width}x{height}: fixed controls are on screen and clear of the fields',
              all(x >= 0 and y >= 0 and x+bw <= width and y+bh <= height for x, y, bw, bh in fixed)
              and all(y+bh <= bottom or y >= bottom+area_h or x+bw <= left for x, y, bw, bh in fixed))
    ui = fresh(groups=ADVANCED)
    unclickable = []
    for i in range(len(FIELDS)):
        ui.select(None)
        values = list(ui.values)
        box = h.box(ui, i)
        locked = ui.locked(i)
        click(ui, box)
        if not locked and (ui.focus != i):
            unclickable.append(FIELDS[i][:2])
        elif not locked and i not in SWITCHES:
            type_in(ui, '7')
            if [n for n, (a, b) in enumerate(zip(values, ui.values)) if a != b] not in ([i], []):
                unclickable.append(FIELDS[i][:2])
        ui.values = values
    check('clicking each box selects that field and typing edits only it', not unclickable, str(unclickable[:3]))


def sections(w):
    setting_view.STATE_FILE.unlink(missing_ok=True)
    ui = Settings(copy.deepcopy(BASE), 1630, 1000)
    check('advanced sections start collapsed', not ui.open_groups)
    ui.show_category(ui.pages[at('world', 'width')])
    check('basic settings show, advanced ones do not', at('world', 'width') in ui.boxes
          and at('terrain', 'feature_size') not in ui.boxes)
    name = 'World/Map detail'
    click(ui, ui.headers[name])
    check('a header opens its section', at('terrain', 'feature_size') in ui.boxes)
    again = Settings(copy.deepcopy(BASE), 1630, 1000)
    check('open sections are remembered', again.open_groups == {name}
          and json.loads(setting_view.STATE_FILE.read_text()) == [name])
    click(again, again.controls['expand'])
    check('Expand all opens every section', again.open_groups == set(ADVANCED)
          and Settings(copy.deepcopy(BASE), 1630, 1000).open_groups == set(ADVANCED))
    click(again, again.controls['collapse'])
    check('Collapse all closes them', not again.open_groups)
    setting_view.STATE_FILE.write_text('broken', encoding='utf-8')
    check('a damaged layout file is ignored', not Settings(copy.deepcopy(BASE), 1630, 1000).open_groups)
    setting_view.STATE_FILE.unlink()
    ui = fresh(1280, 720)
    ui.show_category(ui.pages[at('food', 'energy_per_item')])
    foods = [at('food', 'energy_per_item'), at('food', 'fruit_energy'), at('food', 'fungi_energy'),
             at('food', 'meat_energy')]
    rects = [ui.boxes[i] for i in foods]
    check('food energies share a row, one column each', len({r[1] for r in rects}) == 1
          and [r[0] for r in rects] == sorted(r[0] for r in rects))
    ui.open_groups = set(ADVANCED)
    ui.show_category(ui.page)
    pinned = []
    while True:
        ui.scroll(-.5)
        line = ui.lines[ui.offset]
        if line.kind == 'trow':
            pinned.append(ui.placed[0][0].kind == 'head')
        if ui.offset >= ui.max_offset:
            break
    check('table column captions stay while rows scroll', pinned and all(pinned), str(len(pinned)))


def search(w):
    ui = fresh(live=w)
    ui.text('/')
    type_in(ui, 'upkeep')
    found = {i for i, f in enumerate(FIELDS) if 'upkeep' in ' '.join(f[:3]).lower()}
    check('search spans categories and opens collapsed matches', found <= set(ui.visible_order())
          and len({ui.pages[i] for i in ui.visible_order()}) > 1 and not ui.open_groups)
    check('Enter in the search box only leaves the box', ui.key(key.ENTER, 0) is None and ui.confirm is None
          and not ui.searching and ui.query == 'upkeep')
    check('Esc clears the search before it cancels', ui.key(key.ESCAPE, 0) is None and ui.query == ''
          and ui.key(key.ESCAPE, 0) == 'Cancel')
    click(ui, ui.controls['search'])
    type_in(ui, 'zzzz')
    check('a search without results shows nothing', not ui.boxes and ui.scroll(1) is None)
    ui.key(key.ESCAPE, 0)
    click(ui, ui.controls['live'])
    ui.open_groups = set()
    ui.layout()
    check('live filter shows exactly the editable live fields',
          set(ui.visible_order()) == ui.live_fields, str(len(ui.visible_order())))
    click(ui, ui.controls['modified'])
    check('nothing is modified in a factory world', not ui.visible_order())
    click(ui, ui.controls['modified'])
    ui.select(at('food', 'fruit_energy'))
    type_in(ui, '31')
    click(ui, ui.controls['modified'])
    check('live and modified filters combine', ui.visible_order() == [at('food', 'fruit_energy')])
    ui.text('/')
    type_in(ui, 'algae')
    check('search combines with both', ui.visible_order() == [])
    ui.key(key.ESCAPE, 0)
    ui.select(at('world', 'width'))
    check('jumping to a hidden field drops the filters', at('world', 'width') in ui.boxes
          and not ui.filtering() and ui.focus is None)
    setup = fresh()
    click(setup, setup.controls['live'])
    check('live filter without a world shows nothing', not setup.visible_order())


def comparing(w):
    fruit, share = at('food', 'fruit_energy'), at('evolution', 'offspring_energy_fraction')
    ui = fresh()
    ui.show_category(ui.pages[fruit])
    check('factory values are unmarked and have no reset', not any(map(ui.modified, ui.boxes)) and not ui.resets)
    ui.select(fruit)
    type_in(ui, '31')
    ui.layout()
    check('a changed value is marked and offers reset', ui.modified(fruit) and set(ui.resets) == {fruit})
    click(ui, ui.resets[fruit])
    check('reset returns the compared value', ui.values[fruit] == ui.factory[fruit] and not ui.resets
          and ui.read()['food']['fruit_energy'] == BASE['food']['fruit_energy'])
    ui.select(fruit)
    type_in(ui, '31')
    ui.key(key.DELETE, 0)
    check('Delete resets the selected value', ui.values[fruit] == ui.factory[fruit])
    ui.select(share)
    type_in(ui, '40')
    check('a percentage is stored as a fraction', ui.read()['evolution']['offspring_energy_fraction'] == .4)
    mine = configuration.load(configuration.FACTORY)
    mine['food']['fruit_energy'] = 55.
    configuration.save_personal(mine)
    ui = fresh()
    check('a new world is compared with personal defaults', ui.compare == 'personal' and ui.modified(fruit)
          and 'Personal: 55' in ui.reference_note(fruit))
    ui.reset(fruit)
    check('reset follows the chosen comparison', ui.read()['food']['fruit_energy'] == 55)
    click(ui, ui.controls['compare'])
    check('the comparison can be picked by hand', ui.compare == 'factory' and not ui.modified(at('world', 'width')))
    live = fresh(live=w)
    check('an existing world is compared with itself', live.compare == 'world' and not live.modified(fruit))
    click(live, live.controls['compare'])
    picked = live.compare
    click(live, live.buttons['New world setup'])
    kept = live.compare
    click(live, live.tools['Back to live'])
    check('a picked comparison survives a change of mode', picked == kept == live.compare == 'factory')
    configuration.PERSONAL.unlink()
    check('without personal defaults a new world is compared with factory', fresh().compare == 'factory')
    ui = fresh(live=w)
    width = at('world', 'width')
    ui.values[width] = '2000'  # As a locked value that differs from factory.
    ui.reset(width)
    ui.reveal(width)
    check('a locked value offers no reset', ui.values[width] == '2000' and ui.modified(width)
          and width not in ui.resets)


def percent_round_trip():
    ui = fresh()
    factory = configuration.load(configuration.FACTORY)
    click(ui, ui.buttons['Restore factory settings'])
    check('loading factory values converts to % and back exactly', flat(ui.read()) == flat(factory))


def label_widths():
    """Captions end before their boxes, measured with Arial."""
    from PIL import ImageFont
    import os
    path = Path(os.environ.get('WINDIR', 'C:/Windows'))/'Fonts/arial.ttf'
    if not path.exists():
        print('SKIP label widths: Arial not found')
        return

    def pixels(text, size):
        return ImageFont.truetype(str(path), round(size*4/3)).getlength(text)

    for width, height in SIZES:
        ui = fresh(width, height, groups=ADVANCED)
        clipped = []
        for page in range(len(PAGES)):
            if pixels(PAGES[page][0], min(ui.font, 13))*1.08 > ui.side-40:
                clipped.append(PAGES[page][0])
            for i in ui.indices[page]:
                ui.reveal(i)
                for line, _ in ui.placed:
                    if line.kind == 'row' and line.data == i:
                        if ui.area[0]+16+pixels(FIELDS[i][2], ui.font) > ui.boxes[i][0]-8:
                            clipped.append(FIELDS[i][2])
                    elif line.kind == 'trow' and any(n == i for _, n in line.data[1]):
                        label = min(330, ui.area[2]*.34)
                        if 16+pixels(line.data[0], ui.font-1) > label:
                            clipped.append(line.data[0])
        check(f'{width}x{height}: captions fit', not clipped, str(clipped[:5]))


def drawing(w):
    def show():
        for width, height in SIZES:
            ui = fresh(width, height, live=w, groups=ADVANCED)
            for page in range(len(PAGES)):
                ui.show_category(page)
                while True:
                    ui.draw()
                    before = ui.offset
                    ui.key(key.PAGEDOWN, 0)
                    if ui.offset == before:
                        break
            ui.control('modified')
            ui.draw()
            ui.control('modified')
            ui.text('/')
            type_in(ui, 'food')
            ui.draw()
    h.stubbed(show)
    check('every scroll position, filter and size draws', True)


def main_checks():
    w = world(copy.deepcopy(BASE))
    coverage()
    connected()
    reachable(w)
    sections(w)
    search(w)
    comparing(w)
    percent_round_trip()
    label_widths()
    drawing(w)
    print(f'\n{len(FAILED)} failed')
    return bool(FAILED)


if __name__ == '__main__':
    sys.exit(main_checks())
