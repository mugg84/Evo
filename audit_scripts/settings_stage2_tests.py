"""Settings stage 2: factory and personal defaults, named presets, export and import.

    python settings_stage2_tests.py

Headless: drawing is stubbed, no window or file window opens and no simulation tick runs. Personal
defaults, presets, exports and reports go to a temporary directory.
"""
import copy
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True

# Redirects the user's files and provides the editor helpers.
import settings_stage1_tests as h
from settings_stage1_tests import BASE, FAILED, at, check, click, editor, select_type, type_in, world

import configuration
import main
import presets
from pyglet.window import key
from simulation.interventions import apply

HOME = Path(__file__).resolve().parents[1]
FACTORY_BYTES = configuration.FACTORY.read_bytes()
REAL = {name: HOME/name for name in ('personal_defaults.toml', 'presets', 'exports')}
EXISTED = {name: path.exists() for name, path in REAL.items()}


def yes(ui):
    return click(ui, ui.dialog_buttons['yes'])


def no(ui):
    return click(ui, ui.dialog_buttons['no'])


def name_it(ui, name):
    ui.prompt.value = ''
    ui.text(name)
    ui.key(key.ENTER, 0)


def save_preset(ui, name):
    ui.file_action('Save preset')
    name_it(ui, name)


def row(ui, verb, name):
    ui.file_action('Presets')
    ui.file_action((verb, [p.stem for p in ui.chooser].index(name)))


def names():
    return [p.stem for p in presets.named()]


def read(name):
    return (presets.PRESETS/f'{name}.toml').read_text(encoding='utf-8')


def files():
    ignored = subprocess.run(['git', 'check-ignore', 'personal_defaults.toml', 'presets/a.toml', 'exports/a.toml'],
                             cwd=HOME, capture_output=True, text=True).stdout.split()
    check('personal files are outside Git', len(ignored) == 3, str(ignored))
    check('the old config.toml is gone', not (HOME/'config.toml').exists())
    check('without personal defaults the app starts from factory',
          main.startup_config() == (configuration.load(configuration.FACTORY), ''))


def personal():
    ui = editor()
    select_type(ui, 'food', 'fruit_energy', '33')
    click(ui, ui.buttons['Save as default'])
    check('first personal save needs no confirmation', configuration.PERSONAL.exists() and ui.confirm is None)
    check('startup uses personal defaults', main.startup_config()[0]['food']['fruit_energy'] == 33)
    select_type(ui, 'food', 'fruit_energy', '34')
    click(ui, ui.buttons['Save as default'])
    ui.key(key.ENTER, 0)
    check('overwriting personal defaults needs a click', ui.confirm is not None
          and configuration.load()['food']['fruit_energy'] == 33)
    no(ui)
    check('Cancel keeps the old file', configuration.load()['food']['fruit_energy'] == 33)
    click(ui, ui.buttons['Save as default'])
    yes(ui)
    check('Overwrite replaces it', configuration.load()['food']['fruit_energy'] == 34)
    ui = editor()
    click(ui, ui.buttons['Restore factory settings'])
    check('factory defaults stay available', ui.values[at('food', 'fruit_energy')] == '25'
          and 'Equals factory defaults' in ui.describe(), ui.describe())
    click(ui, ui.buttons['Restore defaults'])
    check('personal defaults load and are labelled', ui.values[at('food', 'fruit_energy')] == '34'
          and 'Loaded: Personal defaults' in ui.describe() and 'Equals personal defaults' in ui.describe(),
          ui.describe())
    select_type(ui, 'food', 'fruit_energy', '35')
    check('later edits are labelled', '(edited since)' in ui.describe())
    for label, text in (('broken', 'not toml ['), ('unknown key', '[food]\nnope = 1\n'),
                        ('text value', '[food]\nfruit_energy = "a"\n'), ('out of range', '[world]\nwidth = 5\n')):
        configuration.PERSONAL.write_text(text, encoding='utf-8')
        config, warning = main.startup_config()
        check(f'{label} personal file falls back to factory with a warning',
              config == configuration.load(configuration.FACTORY) and 'ignored' in warning
              and ' (at' not in warning and 'unusable' in editor().describe(), warning)
    configuration.PERSONAL.write_text('[food]\nfruit_energy = 36\n', encoding='utf-8')
    check('a partial personal file is filled from factory', configuration.load()['food']['fruit_energy'] == 36
          and configuration.load()['world']['width'] == 1400)
    configuration.PERSONAL.unlink()


def named_presets():
    ui = editor()
    select_type(ui, 'food', 'fruit_energy', '41')
    ui.file_action('Presets')
    save_preset(ui, 'First')
    check('a preset is saved under the typed name', names() == ['First'] and 'saved' in ui.notice)
    ui.file_action('Save preset')
    for name in ('', 'a/b', 'CON', 'trail.'):
        name_it(ui, name)
        check(f'name {name!r} is refused and the prompt stays', ui.prompt is not None and ui.prompt.error != ''
              and names() == ['First'])
    ui.key(key.ESCAPE, 0)
    check('Esc closes the name prompt only', ui.prompt is None and ui.chooser is not None)
    ui.file_action('Back')
    select_type(ui, 'food', 'fruit_energy', '42')
    before = read('First')
    save_preset(ui, 'First')
    ui.key(key.ENTER, 0)
    check('overwriting a preset needs a click', ui.confirm is not None and read('First') == before)
    no(ui)
    check('Cancel keeps the preset', read('First') == before)
    save_preset(ui, 'First')
    yes(ui)
    check('Overwrite replaces the preset', 'fruit_energy = 42' in read('First'))

    row(ui, 'rename', 'First')
    check('rename starts with the old name', ui.prompt.value == 'First')
    name_it(ui, 'Second')
    check('rename moves the file', names() == ['Second'])
    row(ui, 'rename', 'Second')
    name_it(ui, 'SECOND')
    check('changing only letter case keeps the preset', names() == ['SECOND'] and ui.confirm is None)
    ui.file_action('Back')
    select_type(ui, 'food', 'fruit_energy', '43')
    save_preset(ui, 'Other')
    row(ui, 'rename', 'Other')
    name_it(ui, 'SECOND')
    check('renaming onto a preset asks first', ui.confirm is not None and names() == ['Other', 'SECOND'])
    yes(ui)
    check('confirmed rename replaces it', names() == ['SECOND'] and 'fruit_energy = 43' in read('SECOND'))

    row(ui, 'delete', 'SECOND')
    ui.key(key.ENTER, 0)
    check('delete needs a click', ui.confirm is not None and names() == ['SECOND'])
    no(ui)
    check('Cancel keeps the preset after delete', names() == ['SECOND'])
    ui = editor()
    row(ui, 'load', 'SECOND')
    check('loading a preset fills the draft and names it', ui.values[at('food', 'fruit_energy')] == '43'
          and ui.chooser is None and "Preset 'SECOND'" in ui.describe(), ui.describe())
    row(ui, 'delete', 'SECOND')
    yes(ui)
    check('Delete removes the preset', names() == [] and ui.chooser == [])


def live_world():
    cfg = copy.deepcopy(BASE)
    cfg['organisms']['initial_population'] = 20
    w = world(cfg)
    other = copy.deepcopy(BASE)
    other['world']['width'] = 2400
    other['food']['fruit_energy'] = 44.
    presets.save(other, presets.PRESETS/'wide.toml')
    ui = editor(cfg, live=w)
    click(ui, ui.tools['Presets'])
    row(ui, 'load', 'wide')
    width = at('world', 'width')
    check('a preset in live mode skips locked values', ui.values[width] == '1400'
          and width in ui.skipped and float(ui.values[at('food', 'fruit_energy')]) == 44, ui.notice)
    click(ui, ui.buttons['New world setup'])
    select_type(ui, 'world', 'width', '3000')
    click(ui, ui.tools['Back to live'])
    save_preset(ui, 'now')
    saved = presets.load(presets.PRESETS/'now.toml', cfg, h.FIELDS)
    check('a preset saved in live mode holds the world, not a setup draft', saved[width] == '1400'
          and float(saved[at('food', 'fruit_energy')]) == 44)
    check('the loaded draft applies to the world', apply(w, ui.read()) == 1 and w.width == 1400
          and w.supply.energy['fruit'] == 44 and w.history.tick == 0)

    ui = editor(cfg, live=w)
    ui.file_action('Export')
    name_it(ui, 'shared.toml')
    path = presets.EXPORTS/'shared.toml'
    check('named export', path.exists() and 'exports/shared.toml' in ui.notice, ui.notice)
    ui.file_action('Export')
    name_it(ui, 'shared')
    check('exporting over a file asks first', ui.confirm is not None)
    no(ui)
    presets.save(other, presets.ROOT/'recording.toml')
    ui.file_action('Import')
    check('import lists exports and reports, not presets',
          {p.name for p in ui.chooser} == {'shared.toml', 'recording.toml'})
    outside = Path(h.SCRATCH.name)/'elsewhere.toml'
    presets.save(other, outside)
    ui.browse = lambda: str(outside)
    ui.file_action('Browse')
    check('browsed file imports under the same restrictions', ui.chooser is None and ui.values[width] == '1400'
          and width in ui.skipped and "File 'elsewhere.toml'" in ui.describe(), ui.describe())
    ui.file_action('Import')
    draft = list(ui.values)
    ui.browse = lambda: ''
    ui.file_action('Browse')
    check('cancelling the file window changes nothing', ui.values == draft and ui.chooser is not None)
    bad = Path(h.SCRATCH.name)/'bad.toml'
    bad.write_text('[food]\nfruit_energy = 1\n', encoding='utf-8')
    ui.browse = lambda: str(bad)
    ui.file_action('Browse')
    check('an incomplete file is rejected whole', ui.values == draft and 'keys differ' in ui.error, ui.error)
    ui.file_action('Back')
    return cfg, w


def drawing(cfg, w):
    def show():
        for ui in (editor(), editor(cfg, live=w)):
            ui.draw()
            ui.file_action('Export')
            ui.draw()
            ui.prompt = None
            ui.file_action('Presets')
            ui.draw()
            ui.file_action(('delete', 0))
            ui.draw()
            ui.key(key.ESCAPE, 0)
            ui.file_action('Save preset')
            ui.draw()
            ui.prompt = None
            ui.file_action('Import')
            ui.draw()
    h.stubbed(show)
    check('panels, prompt and confirmations draw', True)


def main_checks():
    files()
    personal()
    named_presets()
    cfg, w = live_world()
    drawing(cfg, w)
    check('factory file never written', configuration.FACTORY.read_bytes() == FACTORY_BYTES)
    check('the user\'s own files were not created', {n: p.exists() for n, p in REAL.items()} == EXISTED)
    print(f'\n{len(FAILED)} failed')
    return bool(FAILED)


if __name__ == '__main__':
    sys.exit(main_checks())
