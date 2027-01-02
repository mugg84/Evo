"""Settings stage 1: locking, new world confirmation, loads, ranges and dependencies.

    python settings_stage1_tests.py

Headless: drawing is stubbed, no window opens and no simulation tick runs. Presets and the
saved-defaults file go to a temporary directory.
"""
import copy
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True

import pyglet
pyglet.options['shadow_window'] = False
import arcade
from pyglet.window import key

import configuration
import presets
from graphics import setting_view
from graphics.renderer import EvolutionWindow
from graphics.setting_rules import LOWS, NEEDS, POSITIVE
from graphics.settings import FIELDS, INDEX, PAGES, Settings
from main import create_world
from simulation.interventions import apply, fields
from simulation.species import Survey

FAILED = []
# Never read or write the user's own files.
SCRATCH = tempfile.TemporaryDirectory()
configuration.PERSONAL = Path(SCRATCH.name)/'personal_defaults.toml'
presets.PRESETS, presets.EXPORTS = Path(SCRATCH.name)/'presets', Path(SCRATCH.name)/'exports'
presets.ROOT = Path(SCRATCH.name)/'reports'
setting_view.STATE_FILE = Path(SCRATCH.name)/'ui_state.json'
BASE = configuration.load(configuration.FACTORY)
BASE['evolution']['csv_auto'] = 0


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail else ''))
    if not ok:
        FAILED.append(name)


def at(section, name):
    return INDEX[section, name]


def world(cfg):
    w = create_world(cfg)
    w.survey = Survey(w, cfg)
    return w


def editor(cfg=BASE, live=None):
    ui = Settings(copy.deepcopy(cfg), 1630, 1000)
    if live:
        ui.allow_live(live)
    return ui


def click(ui, rect):
    x, y, w, h = rect
    return ui.click(x + w/2, y + h/2)


def box(ui, i):
    """The field's rectangle, after bringing it on screen."""
    ui.reveal(i)
    return ui.boxes[i]


def click_field(ui, section, name):
    return click(ui, box(ui, at(section, name)))


def type_in(ui, text):
    for char in text:  # One character per key press.
        ui.text(char)


def select_type(ui, section, name, text):
    ui.select(at(section, name))
    type_in(ui, text)


def force(ui, i, text):
    """Try every keyboard edit on a field, as if it had somehow taken focus."""
    ui.page, ui.focus, ui.replace = ui.pages[i], i, True
    ui.text(text)
    ui.key(key.BACKSPACE, 0)
    ui.key(key.SPACE, 0)
    ui.toggle(i)


def rejected(ui):
    try:
        ui.read()
    except ValueError as exc:
        return str(exc)
    return ''


def live_locking(w):
    ui = editor(live=w)
    allowed = fields(w)
    check('a world opens straight in live mode', ui.live and 'Apply live' in ui.buttons
          and 'Edit live' not in ui.tools and 'Start simulation' not in ui.buttons)
    locked = [i for i, f in enumerate(FIELDS) if f[:2] not in allowed]
    before = list(ui.values)
    for i in locked:
        click(ui, box(ui, i))
        force(ui, i, '1')
        ui.select(i)
        ui.text('7')
    check(f'{len(locked)} locked fields resist click, typing, Backspace, Space and toggle', ui.values == before)
    ui.expand_all()
    seen = set()
    for delta in (0, key.MOD_SHIFT):
        for _ in range(len(FIELDS)):
            ui.key(key.TAB, delta)
            seen.add(ui.focus)
    check('Tab reaches exactly the live fields', seen == ui.live_fields, str(len(seen)))
    check('every locked field explains why', all(ui.status(i).startswith('Locked') for i in locked))
    click_field(ui, 'world', 'width')
    check('clicking a locked field gives the reason', 'World width' in ui.notice and 'map' in ui.notice, ui.notice)
    ui.select(at('food', 'fruit_energy'))
    type_in(ui, '31')
    check('Enter applies live, never replaces', ui.key(key.ENTER, 0) == 'Apply live')
    ui.select(at('evolution', 'offspring_energy_fraction'))
    type_in(ui, '500')
    message = rejected(ui)
    check('an invalid live value keeps the other edits', 'Offspring' in message
          and ui.values[at('food', 'fruit_energy')] == '31', message)
    ui.values[at('evolution', 'offspring_energy_fraction')] = '50'
    ui.values[at('world', 'width')] = '4000'  # Tampered: must not reach the result.
    check('live read keeps the world\'s own locked values', ui.read()['world']['width'] == BASE['world']['width'])
    odd = copy.deepcopy(BASE)
    odd['world']['width'] = 300  # Accepted by the world, below the editor's range.
    ui = editor(odd, live=w)
    check('a locked value outside editor bounds does not block live edits', rejected(ui) == '')


def new_world_setup(w):
    ui = editor(live=w)
    ui.select(at('food', 'fruit_energy'))
    type_in(ui, '31')
    click(ui, ui.buttons['New world setup'])
    check('new world setup unlocks the map', not ui.live and not ui.locked(at('world', 'width'))
          and 'Back to live' in ui.tools)
    ui.select(at('world', 'random_seed'))
    ui.text('7')
    check('Enter asks for confirmation', ui.key(key.ENTER, 0) is None and ui.confirm.action == 'Start simulation')
    repeated = [ui.key(s, 0) for s in (key.ENTER, key.NUM_ENTER, key.SPACE, key.TAB)]
    ui.text('9')
    check('no key confirms or edits behind the dialog', repeated == [None]*4 and ui.confirm is not None
          and ui.values[at('world', 'random_seed')] == '7')
    ui.key(key.ESCAPE, 0)
    check('Esc keeps the world and stays in Settings', ui.confirm is None)
    click(ui, ui.buttons['Start simulation'])
    click(ui, ui.buttons['Start simulation'])  # A double click is not a confirmation.
    check('a second click on Start does not confirm', ui.confirm.action == 'Start simulation')
    check('Keep current world cancels', click(ui, ui.dialog_buttons['no']) is None
          and ui.confirm is None)
    click(ui, ui.buttons['Restart'])
    check('Restart confirms too', ui.confirm.action == 'Restart'
          and click(ui, ui.dialog_buttons['yes']) == 'Restart')
    click(ui, ui.buttons['Start simulation'])
    check('Replace world returns the action',
          click(ui, ui.dialog_buttons['yes']) == 'Start simulation')
    ui.values[at('evolution', 'offspring_energy_fraction')] = '500'
    click(ui, ui.buttons['Start simulation'])
    check('invalid settings are reported before any confirmation', ui.confirm is None and 'Offspring' in ui.error)
    click(ui, ui.tools['Back to live'])
    check('Back to live restores the live draft', ui.live and ui.values[at('food', 'fruit_energy')] == '31'
          and ui.values[at('world', 'random_seed')] == str(BASE['world']['random_seed']))
    start = editor()
    check('startup has no world to protect', not start.has_world and start.key(key.ENTER, 0) == 'Start simulation')


def dependencies():
    ui = editor()
    interactions, shelter, night = (at('brain', 'interactions'), at('brain', 'shelter'),
                                    at('terrain', 'day_night'))
    ui.values[interactions] = ui.values[night] = '0'
    check('forced switches show their value and reason', ui.effective(interactions) == '1'
          and 'Predation' in ui.lock_note(interactions) and ui.effective(night) == '1' and ui.locked(night))
    force(ui, interactions, '0')
    check('a forced switch cannot be edited', ui.values[interactions] == '0')
    ui.values[at('terrain', 'enabled')] = '0'
    check('terrain off shows shelter off', ui.effective(shelter) == '0' and 'Terrain' in ui.lock_note(shelter)
          and ui.read()['brain']['shelter'] == 0)
    for s, k in (('brain', 'predation'), ('terrain', 'seasons'), ('brain', 'sleep')):
        ui.values[at(s, k)] = '0'
    check('the user\'s own choice returns when nothing forces it', ui.effective(interactions) == '0'
          and not ui.locked(night) and ui.read()['terrain']['day_night'] == 0)
    jaw, fatigue = at('genetics', 'jaw_damage'), at('brain', 'fatigue_seconds')
    check('dependent fields say why they have no effect', 'Predation' in ui.inactive_note(jaw)
          and 'Sleep' in ui.inactive_note(fatigue))
    ui = editor()
    ui.values[at('brain', 'exhaustion_full')] = '5'
    check('unreachable fatigue threshold is noted',
          'fatigue limit' in (ui.inactive_note(at('brain', 'exhaustion_full')) or ''))
    keys = {f[:2] for f in FIELDS}
    check('dependency and bound tables name real settings',
          set(NEEDS) | {k for v in NEEDS.values() for k in v} | set(LOWS) | POSITIVE <= keys)


def ranges():
    for s, k in sorted(LOWS.keys() | POSITIVE):
        ui = editor()
        i = at(s, k)
        ui.values[i] = '0'
        message = rejected(ui)
        if not message.startswith(FIELDS[i][2] + ' needs'):
            check(f'range message for {s}.{k}', False, message)
    check('values below each minimum are rejected with the field label', not any('range message' in f for f in FAILED))
    ui = editor()
    ui.values[at('brain', 'sleep_wake')] = '90'
    message = rejected(ui)
    check('rule messages use labels, not key names', 'sleep_' not in message and "'Wake below" in message, message)
    factory = configuration.load(configuration.FACTORY)
    check('shipped and factory settings still validate', rejected(editor()) == '' == rejected(editor(factory)))


def loads():
    cfg = copy.deepcopy(BASE)  # A world that differs from the defaults in a locked and a live value.
    cfg['world']['width'] = 2000
    cfg['organisms']['basal_energy_per_second'] = 1.0
    w = world(cfg)
    ui = editor(cfg, live=w)
    select_type(ui, 'food', 'fruit_energy', '31')
    click(ui, ui.buttons['Restore factory settings'])
    width, basal = at('world', 'width'), at('organisms', 'basal_energy_per_second')
    check('factory reset in live mode changes live fields only', ui.values[width] == '2000'
          and float(ui.values[basal]) == 0.3 and width in ui.skipped)
    check('skipped values are reported', 'locked skipped' in ui.notice and ui.skipped[width] == '1400'
          and all(ui.locked(i) for i in ui.skipped), ui.notice)
    click(ui, ui.buttons['Restore defaults'])
    check('personal defaults fall back to factory and say so', 'No personal defaults' in ui.notice
          and ui.values[width] == '2000', ui.notice)
    folder = presets.EXPORTS
    other = copy.deepcopy(cfg)
    other['world']['width'] = 2500
    other['food']['fruit_energy'] = 40.
    presets.save(other, folder/'good.toml')
    click(ui, ui.tools['Import'])
    ui.file_action(0)
    check('import in live mode skips locked values', ui.chooser is None and ui.skipped == {width: '2500'}
          and float(ui.values[at('food', 'fruit_energy')]) == 40 and ui.values[width] == '2000', ui.notice)
    (folder/'good.toml').unlink()
    other['food']['fruit_energy'] = 2e6  # Out of range.
    presets.save(other, folder/'bad.toml')
    draft = list(ui.values)
    click(ui, ui.tools['Import'])
    ui.file_action(0)
    check('a rejected import leaves the draft unchanged', ui.values == draft and 'Fruit energy' in ui.error,
          ui.error)
    (folder/'bad.toml').unlink()
    ui = editor(cfg)
    click(ui, ui.buttons['Restore factory settings'])
    check('factory reset at startup loads everything', ui.values[width] == '1400' and not ui.skipped)


def safeguard():
    cfg = copy.deepcopy(BASE)
    cfg['organisms']['initial_population'] = 20
    w = world(cfg)
    ui = editor(cfg, live=w)
    changed = ui.read()
    changed['world']['width'] = 2000
    try:
        apply(w, changed)
        ok = False
    except ValueError:
        ok = True
    check('apply() still rejects a locked change', ok and w.width == cfg['world']['width'])
    ui.select(at('food', 'fruit_energy'))
    type_in(ui, '31')
    check('a live draft applies to the world', apply(w, ui.read()) == 1 and w.supply.energy['fruit'] == 31
          and w.history.tick == 0)


def restart_key(w):
    made, notices = [], []
    window = SimpleNamespace(help_open=False, browser=None, editor=None, stats=SimpleNamespace(open=False),
                             inspector=SimpleNamespace(uid=0), world=w, restart_armed=0, restart_released=False, run_config=BASE,
                             create_world=lambda cfg: 'new', _reset_world_state=made.append,
                             notify=notices.append, _refresh_title=lambda: None, _arrows=set())
    EvolutionWindow.on_key_press(window, key.R, 0)
    first = not made and len(notices) == 1
    EvolutionWindow.on_key_press(window, key.R, 0)  # Auto-repeat: no release in between.
    EvolutionWindow.on_key_press(window, key.R, 0)
    held = not made
    EvolutionWindow.on_key_release(window, key.R, 0)
    EvolutionWindow.on_key_press(window, key.R, 0)
    check('R replaces a living world only on the second press', first and made == ['new'])
    check('a held or repeating R never confirms', held)


def stubbed(run):
    """Run with stubbed drawing: catches bad names and arguments without a window."""
    import inspect

    class Text:
        content_height = 14

        def __init__(self, text, x, y, color, size, **_):
            self.text, self.color, self.position = text, color, (x, y)

        def draw(self):
            pass

    real = {name: getattr(arcade, name) for name in ('draw_lbwh_rectangle_filled', 'draw_lbwh_rectangle_outline',
                                                     'draw_arc_outline', 'draw_circle_filled', 'Text')}
    for name, function in real.items():
        if name != 'Text':
            signature = inspect.signature(function)
            setattr(arcade, name, lambda *a, _s=signature, **k: _s.bind(*a, **k))
    arcade.Text = Text
    try:
        run()
    finally:
        for name, function in real.items():
            setattr(arcade, name, function)


def drawing(w):
    """Every category in every mode."""
    def show():
        setup = editor(live=w)
        setup.open_setup()
        for ui in (editor(), editor(live=w), setup):
            ui.expand_all()
            for page in range(len(PAGES)):
                for i in ui.indices[page]:
                    ui.reveal(i)
                    ui.hover_field = i
                    ui.draw()
        click(setup, setup.buttons['Restart'])
        setup.draw()
        live = editor(live=w)
        live.defaults_action('Restore factory settings')
        live.reveal(at('world', 'width'))
        live.hover_field = at('world', 'width')
        live.draw()
    stubbed(show)
    check('all pages, tooltips and the dialog draw', True)


def main():
    w = world(copy.deepcopy(BASE))
    live_locking(w)
    new_world_setup(w)
    dependencies()
    ranges()
    loads()
    safeguard()
    restart_key(w)
    drawing(w)
    print(f'\n{len(FAILED)} failed')
    return bool(FAILED)


if __name__ == '__main__':
    sys.exit(main())
