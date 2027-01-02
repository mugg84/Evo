"""Names one organism snapshot. The creature was captured when the dialog opened."""
import arcade

from graphics.settings import hit
from graphics.visuals import THEME
from reporting import organism, store

FIELDS = (('name', 'Custom name (optional)', 48), ('file', 'File name', 68))


class SnapshotDialog:
    def __init__(self, win, uid):
        self.win = win
        self.data = organism.capture(win.world, win.run_config, uid)
        self.values = dict(name='', file=organism.default_filename(self.data))
        self.active = 'name'
        self.error = ''
        self.actions = []   # (name, rectangle, function), rebuilt by every draw.

    def click(self, x, y):
        for _, rect, action in self.actions:
            if hit(rect, x, y):
                action()
                return

    def choose(self, delta):
        pass

    def text(self, value):
        limit = next(n for k, _, n in FIELDS if k == self.active)
        clean = ''.join(c for c in value if c.isprintable())
        self.values[self.active] = (self.values[self.active]+clean)[:limit]
        self.error = ''

    def key(self, symbol):
        if symbol == arcade.key.ESCAPE:
            self.cancel()
        elif symbol in (arcade.key.ENTER, arcade.key.NUM_ENTER):
            self.save()
        elif symbol == arcade.key.TAB:
            self.active = 'file' if self.active == 'name' else 'name'
        elif symbol == arcade.key.BACKSPACE:
            self.values[self.active] = self.values[self.active][:-1]
            self.error = ''

    def cancel(self):
        self.win.browser = None

    def save(self):
        win = self.win
        try:
            folder = store.folder_for(win.world, win.run_config)/'snapshots'
            path = organism.save(self.data, folder, self.values['file'], self.values['name'])
        except (OSError, ValueError) as exc:
            self.error = str(exc)[:90]
            return
        win.browser = None
        try:
            where = path.relative_to(store.HOME).as_posix()
        except ValueError:
            where = str(path)
        # Keep the file name visible when the folder path is long.
        win.notify('Snapshot saved   /   '+(where if len(where) <= 66 else f'…/snapshots/{path.name}'))

    def draw(self):
        win = self.win
        width = min(win.width-40, 760)
        x, y = (win.width-width)/2, win.height/2
        fill = arcade.draw_lbwh_rectangle_filled
        outline = arcade.draw_lbwh_rectangle_outline
        fill(x, y-150, width, 300, THEME['card_bg'])
        outline(x, y-150, width, 300, THEME['card_border'])
        self.actions = []

        def label(key, value, lx, ly, size=10, colour='text_primary', bold=False, align='left'):
            win._label(('snapshot', key), value, lx, ly, size, THEME[colour], bold, align)

        label('title', f'SAVE SNAPSHOT OF CREATURE #{self.data["uid"]}', x+28, y+122, 15, bold=True)
        label('hint', f'Captured at {self.data["time"]} simulated. One self-contained HTML file; '
              'earlier snapshots are never overwritten.', x+28, y+96, 10, 'text_muted')
        for i, (key, caption, _) in enumerate(FIELDS):
            top = y+74-70*i
            active = key == self.active
            box = (x+28, top-52, width-56, 34)
            label(('caption', key), caption, x+28, top-8, 10, 'text_secondary', True)
            fill(*box, THEME['input_active_bg' if active else 'input_bg'])
            outline(*box, THEME['accent_mint' if active else 'input_border'])
            label(('value', key), self.values[key]+('|' if active else ''), x+40, top-35, 11)
            self.actions.append((key, box, lambda key=key: setattr(self, 'active', key)))
        for name, caption, rect, action, background, ink in (
                ('save', 'Save snapshot', (x+28, y-116, 170, 34), self.save, 'button_primary_bg', 'text_dark'),
                ('cancel', 'Cancel   [Esc]', (x+208, y-116, 140, 34), self.cancel, 'button_bg', 'text_primary')):
            fill(*rect, THEME[background])
            label(name, caption, rect[0]+rect[2]/2, rect[1]+rect[3]/2, 10, ink, True, 'center')
            self.actions.append((name, rect, action))
        label('keys', 'Tab: next field    Enter: save', x+364, y-99, 10, 'text_muted')
        label('error', self.error, x+28, y-136, 10, 'accent_coral')
