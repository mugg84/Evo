"""Reports & Experiments panel (F3). Takes the place of the screen while open, like the load list."""
import json
import os
from pathlib import Path
import subprocess
import sys
import textwrap
import traceback

import arcade

from graphics.settings import hit
from graphics.visuals import THEME
from reporting import store
from reporting.data import clock

DEFAULT_CHOICE = dict(quick=True, detailed=False, html=True)
FIELDS = (('name', 'Name', 1), ('description', 'Description (optional)', 3), ('hypothesis', 'Hypothesis (optional)', 3))


def load_choice(path):
    """Last selected report types. Anything unreadable gives the defaults."""
    choice = dict(DEFAULT_CHOICE)
    if path:
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            choice.update((k, bool(data[k])) for k in choice if k in data)
        except (OSError, ValueError, TypeError):
            pass
    return choice


def save_choice(path, choice):
    if path:
        try:
            path.write_text(json.dumps(choice), encoding='utf-8')
        except OSError:
            pass  # Remembering the choice is a convenience only.


def reveal(path):
    """Show a folder in the system's file manager."""
    if sys.platform == 'win32':
        os.startfile(path)
    else:
        subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', str(path)])


def shown(path):
    """A path relative to the application folder where possible."""
    try:
        return Path(path).relative_to(store.HOME).as_posix()
    except ValueError:
        return str(path)


class ReportsPanel:
    def __init__(self, win):
        self.win = win
        self.mode = 'main'      # main, create or copy.
        self.fields = {}
        self.active = 'name'
        self.message = ''
        self.failed = False
        self.confirm_end = False
        self.actions = []       # (name, rectangle, function), rebuilt by every draw.

    # ----- state -----

    @property
    def for_new_world(self):
        """Opened from New world setup: an experiment would start with that simulation."""
        editor = self.win.editor
        return bool(editor and not editor.live)

    def kinds(self):
        return [key for key, *_ in store.KINDS if self.win.report_choice[key]]

    def run_state(self):
        return 'paused' if self.win.paused else 'running'

    def say(self, message, failed=False):
        self.message, self.failed = message, failed

    def attempt(self, action):
        """A report problem is shown here; it never stops the simulation."""
        try:
            action()
        except (OSError, ValueError) as exc:
            self.say(str(exc), True)
        except Exception as exc:
            traceback.print_exc()
            self.say(f'Report failed: {type(exc).__name__}: {exc}', True)

    # ----- actions -----

    def close(self):
        self.win.browser = None

    def toggle(self, key):
        self.win.report_choice[key] = not self.win.report_choice[key]
        save_choice(self.win.report_file, self.win.report_choice)
        self.confirm_end = False

    def generate(self, copy_name=None):
        self.confirm_end = False
        paths = store.write(self.win.world, self.win.run_config, self.kinds(), self.run_state(), copy_name)
        self.say(f'Saved {", ".join(p.name for p in paths)}\nin {shown(paths[0].parent)}')
        self.mode = 'main'

    def open_folder(self):
        world = self.win.world
        if getattr(world, 'experiment', None):
            folder = store.experiment_folder(world)
        else:
            folder = store.run_folder(world, self.win.run_config)
            if not folder.is_dir():
                folder = store.ROOT
        folder.mkdir(parents=True, exist_ok=True)
        reveal(folder)
        self.say(f'Opened {shown(folder)}')

    def open_create(self):
        self.confirm_end = False
        self.mode, self.active = 'create', 'name'
        self.fields = dict(name=store.suggested_name(self.win.world, self.win.run_config),
                           description='', hypothesis='')
        self.say('')
        if self.win.pending_experiment:
            self.fields.update(self.win.pending_experiment)

    def open_copy(self):
        if not self.kinds():
            raise ValueError('Select at least one report.')
        self.mode, self.active = 'copy', 'name'
        seconds = self.win.world.history.tick//self.win.world.ticks_per_second
        self.fields = dict(name=f'At {clock(seconds).replace(":", "-")}')
        self.say('')

    def create(self):
        values = {k: self.fields[k] for k, *_ in FIELDS}
        store.clean_name(values['name'])
        if self.for_new_world:
            self.win.pending_experiment = values
            self.mode = 'main'
            self.say('The experiment starts when the new simulation starts.')
            return
        folder = store.start(self.win.world, self.win.run_config, **values)
        self.win.pending_experiment = None
        self.mode = 'main'
        self.say(f'Experiment started: {shown(folder)}')

    def cancel_pending(self):
        self.win.pending_experiment = None
        self.say('No experiment will be started.')

    def end(self):
        if not self.confirm_end:
            self.confirm_end = True
            kinds = self.kinds()
            self.say('Click again to end the experiment. The simulation continues.\n'
                     + ('The selected reports are written to its folder first.' if kinds else
                        'No reports are selected, so none are written.'))
            return
        self.confirm_end = False
        folder, paths = store.end(self.win.world, self.win.run_config, self.kinds(), self.run_state())
        written = f' with {len(paths)} report{"s"*(len(paths) != 1)}' if paths else ''
        self.say(f'Experiment ended{written}.\n{shown(folder)}')

    def submit(self):
        if self.mode == 'create':
            self.attempt(self.create)
        elif self.mode == 'copy':
            self.attempt(lambda: self.generate(self.fields['name']))
        else:
            self.attempt(self.generate)

    # ----- input, the same interface as the save browser -----

    def click(self, x, y):
        for _, rect, action in self.actions:
            if hit(rect, x, y):
                action()
                return

    def choose(self, delta):
        pass

    def text(self, value):
        if self.mode == 'main':
            return
        limit = store.LIMITS[self.active]
        clean = ''.join(c for c in value if c.isprintable())
        self.fields[self.active] = (self.fields[self.active]+clean)[:limit]
        self.say('')

    def key(self, symbol):
        if symbol == arcade.key.F3:
            self.close()
        elif symbol == arcade.key.ESCAPE:
            if self.mode == 'main':
                self.close()
            else:
                self.mode = 'main'
                self.say('')
        elif symbol in (arcade.key.ENTER, arcade.key.NUM_ENTER):
            self.submit()
        elif self.mode != 'main' and symbol == arcade.key.BACKSPACE:
            self.fields[self.active] = self.fields[self.active][:-1]
        elif self.mode == 'create' and symbol == arcade.key.TAB:
            keys = [k for k, *_ in FIELDS]
            self.active = keys[(keys.index(self.active)+1) % len(keys)]

    # ----- drawing -----

    def label(self, key, value, x, y, size=10, colour='text_primary', bold=False, align='left'):
        self.win._label(('reports', self.mode, key), value, x, y, size, THEME[colour], bold, align)

    def button(self, name, caption, rect, action, primary=False, enabled=True, ink=None):
        x, y, w, h = rect
        arcade.draw_lbwh_rectangle_filled(*rect, THEME['button_primary_bg' if primary and enabled else 'button_bg'])
        arcade.draw_lbwh_rectangle_outline(*rect, THEME['card_border'])
        colour = 'text_muted' if not enabled else 'text_dark' if primary else ink or 'text_primary'
        self.label(name, caption, x+w/2, y+h/2, 10, colour, True, 'center')
        if enabled:
            self.actions.append((name, rect, action))

    def draw(self):
        self.actions = []
        width = min(self.win.width-40, 760)
        height = 600
        x = (self.win.width-width)/2
        top = (self.win.height+height)/2
        arcade.draw_lbwh_rectangle_filled(x, top-height, width, height, THEME['card_bg'])
        arcade.draw_lbwh_rectangle_outline(x, top-height, width, height, THEME['card_border'])
        left, inner = x+28, width-56
        if self.mode == 'create':
            self.draw_create(left, top, inner)
        elif self.mode == 'copy':
            self.draw_copy(left, top, inner)
        else:
            self.draw_main(left, top, inner)
        for i, line in enumerate(self.message.split('\n')[:3]):
            limit = int(inner/7)
            if len(line) > limit:
                line = line[:limit//3]+' … '+line[-(limit*2//3-3):]
            self.label(('message', i), line, left, top-height+62-18*i, 10,
                       'accent_coral' if self.failed else 'accent_mint')

    def field(self, key, caption, lines, x, y, width):
        """A labelled text box whose top edge is y. Returns its bottom edge."""
        height = 16+18*lines
        active = key == self.active
        self.label(('caption', key), caption, x, y-8, 10, 'text_secondary', True)
        box = (x, y-20-height, width, height)
        arcade.draw_lbwh_rectangle_filled(*box, THEME['input_active_bg' if active else 'input_bg'])
        arcade.draw_lbwh_rectangle_outline(*box, THEME['accent_mint' if active else 'input_border'])
        text = self.fields[key]+('|' if active else '')
        wrapped = textwrap.wrap(text, max(10, int((width-24)/7.6)), drop_whitespace=False) or ['']
        for i in range(lines):
            part = wrapped[-lines:][i] if i < len(wrapped[-lines:]) else ''
            self.label(('value', key, i), part, x+12, y-36-18*i, 11)
        self.actions.append((key, box, lambda: setattr(self, 'active', key)))
        return box[1]

    def draw_create(self, x, top, width):
        self.label('title', 'CREATE EXPERIMENT', x, top-34, 15, bold=True)
        self.label('hint', 'Starts with the new simulation.' if self.for_new_world else
                   'Starts now, at the present moment of this world.', x, top-60, 10, 'text_muted')
        y = top-80
        for key, caption, lines in FIELDS:
            y = self.field(key, caption, lines, x, y, width)-10
        self.button('create', 'Create experiment', (x, y-44, 190, 34), self.submit, primary=True)
        self.button('back', 'Back   [Esc]', (x+200, y-44, 130, 34), lambda: self.key(arcade.key.ESCAPE))
        self.label('keys', 'Tab: next field    Enter: create', x+346, y-27, 10, 'text_muted')

    def draw_copy(self, x, top, width):
        self.label('title', 'KEEP A NAMED COPY', x, top-34, 15, bold=True)
        self.label('hint', 'The selected reports are also kept under snapshots/ and are never overwritten.',
                   x, top-60, 10, 'text_muted')
        y = self.field('name', 'Copy name', 1, x, top-80, width)
        self.button('save_copy', 'Save copy', (x, y-52, 150, 34), self.submit, primary=True)
        self.button('back', 'Back   [Esc]', (x+160, y-52, 130, 34), lambda: self.key(arcade.key.ESCAPE))

    def draw_main(self, x, top, width):
        world = self.win.world
        exp = getattr(world, 'experiment', None)
        pending = self.win.pending_experiment
        self.label('title', 'REPORTS & EXPERIMENTS', x, top-34, 15, bold=True)
        self.button('close_top', 'Close   [Esc]', (x+width-120, top-50, 120, 30), self.close)

        self.label('section_experiment', 'EXPERIMENT', x, top-82, 9, 'text_muted', True)
        lines = []
        if exp and not self.for_new_world:
            lines = [(exp['name'], 'accent_mint', 13),
                     (f'Started {exp["created"].replace("T", " ")}  /  {exp["starting_point"]}', 'text_secondary', 10),
                     (f'Hypothesis: {exp["hypothesis"]}' if exp['hypothesis'] else
                      exp['description'] or 'No hypothesis or description.', 'text_muted', 10)]
        elif pending:
            lines = [(pending['name'], 'accent_amber', 13),
                     ('Waiting: starts when the new simulation starts.', 'text_secondary', 10), ('', 'text_muted', 10)]
        else:
            lines = [('No experiment', 'text_primary', 13),
                     ('Optional. Reports work without one and cover everything this world has recorded.',
                      'text_secondary', 10), ('', 'text_muted', 10)]
        for i, (text, colour, size) in enumerate(lines):
            limit = int(width/(size*.68))
            self.label(('experiment', i), text if len(text) <= limit else text[:limit-1]+'…',
                       x, top-108-22*i, size, colour, i == 0)
        row = top-210
        if exp and not self.for_new_world:
            self.button('end', 'Click again to end' if self.confirm_end else 'End experiment', (x, row, 190, 34),
                        lambda: self.attempt(self.end), ink='accent_amber')
        elif pending:
            self.button('create_open', 'Edit', (x, row, 110, 34), self.open_create)
            self.button('cancel_pending', 'Cancel experiment', (x+120, row, 170, 34), self.cancel_pending)
        else:
            self.button('create_open', 'Create experiment', (x, row, 190, 34), self.open_create,
                        enabled=bool(world.organisms) or self.for_new_world)

        arcade.draw_lbwh_rectangle_filled(x, row-22, width, 1, THEME['panel_divider'])
        self.label('section_reports', 'REPORTS', x, row-44, 9, 'text_muted', True)
        notes = dict(quick='Compact, for sharing with an AI or a person',
                     detailed='Configuration, trends, distributions, diagnostics',
                     html='Charts in one offline file; prints to PDF')
        for i, (key, caption, filename, _) in enumerate(store.KINDS):
            y = row-84-42*i
            box = (x, y, width, 36)
            checked = self.win.report_choice[key]
            arcade.draw_lbwh_rectangle_filled(*box, THEME['panel_bg'])
            arcade.draw_lbwh_rectangle_outline(x+10, y+8, 20, 20, THEME['accent_mint' if checked else 'input_border'], 2)
            if checked:
                arcade.draw_lbwh_rectangle_filled(x+15, y+13, 10, 10, THEME['accent_mint'])
            self.label(('kind', key), caption, x+44, y+18, 11, 'text_primary', True)
            self.label(('note', key), notes[key], x+width-12, y+18, 9, 'text_muted', align='right')
            self.actions.append((key, box, lambda key=key: self.toggle(key)))

        row -= 220
        self.button('generate', 'Generate selected reports', (x, row, 220, 36),
                    lambda: self.attempt(self.generate), primary=True, enabled=bool(self.kinds()))
        self.button('copy', 'Keep named copy', (x+230, row, 150, 36), lambda: self.attempt(self.open_copy),
                    enabled=bool(self.kinds()))
        self.button('folder', 'Open reports folder', (x+390, row, 170, 36), lambda: self.attempt(self.open_folder))
        self.button('close', 'Close', (x+width-110, row, 110, 36), self.close)
        where = (f'experiments/{exp["folder"]}' if exp and not self.for_new_world else
                 shown(store.run_folder(world, self.win.run_config)))
        self.label('where', f'Reports are written to {where}/ and replace the earlier ones there.',
                   x, row-22, 9, 'text_muted')
