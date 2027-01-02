"""Settings screen: search and filters, category list, scrolling lines and drawing.

The content area is a list of lines of fixed height. Scrolling moves by whole lines, so nothing
is ever drawn half outside it. Only placed lines have rectangles in boxes, rows and resets.
"""
from collections import namedtuple
import json
import math

import arcade

import configuration
from graphics.visuals import THEME
from graphics.tooltips import TEXTS
from graphics.setting_layout import CATEGORIES, Span, cells
from graphics.setting_rules import FUTURE

# Which advanced groups are open, remembered between visits and launches.
STATE_FILE = configuration.PERSONAL.with_name('ui_state.json')

FIELDS, PAGE_OF, GROUP_OF, HAYSTACK, INDICES = [], [], [], [], []
ADVANCED = []
for page, (category, groups) in enumerate(CATEGORIES):
    INDICES.append([])
    for number, group in enumerate(groups):
        if group.advanced:
            ADVANCED.append(f'{category}/{group.title}')
        for caption, column, field in cells(group):
            INDICES[page].append(len(FIELDS))
            PAGE_OF.append(page)
            GROUP_OF.append((page, number))
            HAYSTACK.append(' '.join((field[2], field[0], field[1], category, group.title, caption,
                                      column)).lower())
            FIELDS.append(field)
INDEX = {field[:2]: i for i, field in enumerate(FIELDS)}
SWITCHES = {i for i, (_, _, _, kind, upper) in enumerate(FIELDS) if kind is int and upper == 1}

ROW, HEADER, HEAD, TITLE, GAP = 32, 34, 26, 34, 8
TOOLTIP_WIDTH = 340
Line = namedtuple('Line', 'kind height group data')


def hit(rect, x, y):
    left, bottom, width, height = rect
    return left <= x < left + width and bottom <= y < bottom + height


class SettingsView:
    """Geometry and drawing. The editor supplies values, locking and actions."""

    def init_view(self, width, height):
        self.cache = {}
        self.page = 0
        self.offset = self.max_offset = 0
        self.query = ''
        self.searching = False  # Typing goes to the search box.
        self.modified_only = self.live_only = False
        self.chosen = None  # A comparison picked by hand; otherwise it follows the mode.
        self.open_groups = self.load_open()
        self.boxes, self.rows, self.resets, self.headers, self.placed = {}, {}, {}, {}, []
        self.place_view(width, height)

    def place_view(self, width, height):
        """Geometry that follows the window size."""
        self.width, self.height = width, height
        self.left = left = max(12, (width-1600)//2)
        self.font = 14 if width >= 1500 and height >= 860 else 13 if width >= 1200 else 11
        self.side = 210 if width >= 1200 else 170
        self.top, self.bottom = height-108, 84
        x = left+self.side+14
        self.area = (x, self.bottom, width-left-x-14, self.top-self.bottom)
        bar = height-28
        self.tools = {name: (width-left-394+n*134, bar-15, 126, 30)
                      for n, name in enumerate(('Presets', 'Import', 'Export'))}
        step = min(34, (self.top-self.bottom)/len(CATEGORIES))
        self.categories = [(left, self.top-(n+1)*step, self.side, step-3) for n in range(len(CATEGORIES))]
        self.controls, cx = {}, left
        for name, w in (('search', 300), ('modified', 128), ('live', 156), ('compare', 190),
                        ('expand', 100), ('collapse', 108)):
            w = w*min(1., (width-2*left-40)/982)
            self.controls[name] = (cx, height-100, w, 28)
            cx += w+8
        step = (width-2*left+8)/6
        self.slots = [(left+n*step, 12, step-8, 40) for n in range(6)]
        w, h = min(560, width-40), 190
        x, y = (width-w)/2, (height-h)/2
        self.dialog = (x, y, w, h)
        self.dialog_buttons = {'yes': (x+24, y+24, (w-64)/2, 44),
                               'no': (x+40+(w-64)/2, y+24, (w-64)/2, 44)}

    # Expansion state.
    def load_open(self):
        try:
            return set(json.loads(STATE_FILE.read_text(encoding='utf-8'))) & set(ADVANCED)
        except (OSError, ValueError, TypeError):
            return set()

    def save_open(self):
        try:
            STATE_FILE.write_text(json.dumps(sorted(self.open_groups)), encoding='utf-8')
        except OSError:
            pass  # Remembering the layout is a convenience only.

    def toggle_group(self, name):
        self.open_groups ^= {name}
        self.save_open()
        self.layout()

    def expand_all(self, expand=True):
        self.open_groups = set(ADVANCED) if expand else set()
        self.focus = None
        self.save_open()
        self.layout()

    # Filters.
    def filtering(self):
        return bool(self.query.strip() or self.modified_only or self.live_only)

    def matches(self, i):
        if i == self.focus:
            return True  # A field being edited never disappears under the cursor.
        words = self.query.lower().split()
        return (all(word in HAYSTACK[i] for word in words)
                and (not self.modified_only or self.modified(i))
                and (not self.live_only or self.live_ok(i)))

    def live_ok(self, i):
        return not self.locked(i) and i in (self.live_fields if self.live else self.live_capable)

    def filter_changed(self):
        self.focus = None
        self.offset = 0
        self.layout()

    def group_lines(self, page, number, shown):
        group = CATEGORIES[page][1][number]
        gid = (page, number)
        name = f'{CATEGORIES[page][0]}/{group.title}'
        opened = shown is not None or not group.advanced or name in self.open_groups
        members = [i for i in INDICES[page] if GROUP_OF[i] == gid]
        changed = sum(self.modified(i) for i in members)
        yield Line('group', HEADER, gid, (name, group.title, group.advanced, opened, len(members), changed))
        if opened:
            if group.columns is None:
                for i in members:
                    if shown is None or i in shown:
                        yield Line('row', ROW, gid, i)
            else:
                index = iter(members)
                for caption, row in group.rows:
                    placed = [(cell, next(index)) if cell is not None and not isinstance(cell, str)
                              else (cell, None) for cell in row]
                    if shown is None or any(i in shown for _, i in placed):
                        if shown is not None:
                            placed = [(cell, i if i in shown else None) if i is not None else (None, None)
                                      for cell, i in placed]
                        yield Line('trow', ROW, gid, (caption, placed))
        yield Line('gap', GAP, None, None)

    def build_lines(self):
        shown = {i for i in range(len(FIELDS)) if self.matches(i)} if self.filtering() else None
        self.shown = shown
        lines = []
        for page, (category, groups) in enumerate(CATEGORIES):
            if shown is None and page != self.page:
                continue
            if shown is not None:
                if not any(i in shown for i in INDICES[page]):
                    continue
                lines.append(Line('title', TITLE, None, page))
            for number, group in enumerate(groups):
                if shown is None or any(GROUP_OF[i] == (page, number) and i in shown for i in INDICES[page]):
                    for line in self.group_lines(page, number, shown):
                        # The column captions belong to the rows under a table's header.
                        lines.append(line)
                        if line.kind == 'group' and group.columns and line.data[3]:
                            lines.append(Line('head', HEAD, line.group, group.columns))
        while lines and lines[-1].kind == 'gap':
            lines.pop()
        return lines

    def layout(self):
        lines = self.lines = self.build_lines()
        x, bottom, width, height = self.area
        # The furthest scroll position that still fills the area up to the last line.
        total, self.max_offset = 0, len(lines)
        for k in range(len(lines)-1, -1, -1):
            total += lines[k].height
            if total > height - (HEAD if lines[k].kind == 'trow' else 0):
                break
            self.max_offset = k
        self.offset = max(0, min(self.offset, self.max_offset))
        visible = lines[self.offset:]
        if visible and visible[0].kind == 'trow':
            # Column captions stay on screen while their rows scroll.
            page, number = visible[0].group
            visible = [Line('head', HEAD, visible[0].group, CATEGORIES[page][1][number].columns), *visible]
        self.boxes, self.rows, self.resets, self.headers, self.placed = {}, {}, {}, {}, []
        y = bottom+height
        label_width = min(330, width*.34)
        for line in visible:
            if y-line.height < bottom:
                break
            y -= line.height
            self.placed.append((line, y))
            if line.kind == 'group' and line.data[2] and self.shown is None:
                self.headers[line.data[0]] = (x, y, width, line.height)
            elif line.kind == 'row':
                i = line.data
                box = (x+min(420, width*.44), y+3, 150, line.height-6)
                self.boxes[i] = box
                self.rows[i] = (x+6, y, width-12, line.height)
                self.resets[i] = (box[0]+box[2]+10, box[1], 52, box[3])
            elif line.kind == 'trow':
                page, number = line.group
                columns = len(CATEGORIES[page][1][number].columns)
                column_width = min(200, (width-label_width-16)/columns)
                column = 0
                for cell, i in line.data[1]:
                    span = cell.width if isinstance(cell, Span) else 1
                    if i is not None:
                        left = x+label_width+column*column_width
                        box = (left+12, y+3, min(120, column_width-62), line.height-6)
                        self.boxes[i] = box
                        self.rows[i] = (left+2, y, span*column_width-4, line.height)
                        self.resets[i] = (box[0]+box[2]+4, box[1], 44, box[3])
                    column += span
        self.resets = {i: rect for i, rect in self.resets.items() if not self.locked(i) and self.modified(i)}

    def reveal(self, i):
        """Bring a field on screen: its category, its group and the scroll position."""
        self.layout()
        if i in self.boxes:
            return
        if self.filtering() and i not in self.shown:
            self.query = ''
            self.modified_only = self.live_only = False
        if self.page != PAGE_OF[i]:
            self.page, self.offset = PAGE_OF[i], 0
        page, number = GROUP_OF[i]
        group = CATEGORIES[page][1][number]
        if group.advanced:
            self.open_groups.add(f'{CATEGORIES[page][0]}/{group.title}')
        self.layout()
        if i not in self.boxes:
            for k, line in enumerate(self.lines):
                if line.kind == 'row' and line.data == i or line.kind == 'trow' and any(
                        n == i for _, n in line.data[1]):
                    self.offset = max(0, k-3)
                    break
            self.layout()

    def visible_order(self):
        """Fields of the current view in screen order, including those scrolled out of sight."""
        order = []
        for line in self.lines:
            if line.kind == 'row':
                order.append(line.data)
            elif line.kind == 'trow':
                order.extend(i for _, i in line.data[1] if i is not None)
        return order

    def scroll_by(self, lines):
        self.layout()
        before = self.offset
        self.offset = max(0, min(self.max_offset, self.offset+lines))
        if self.offset != before:
            self.focus = self.hover_field = self.hover_box = None  # Never type into a hidden field.
            self.layout()

    def page_lines(self):
        return max(1, sum(line.kind in ('row', 'trow') for line, _ in self.placed)-1)

    def scrollbar(self):
        """(track, thumb), or None when everything fits."""
        if not self.max_offset:
            return None
        x, bottom, width, height = self.area
        track = (x+width+4, bottom, 8, height)
        total = sum(line.height for line in self.lines)
        size = max(24, height*min(1., height/total))
        top = bottom+height-(height-size)*self.offset/self.max_offset
        return track, (track[0], top-size, 8, size)

    # Drawing.
    def label(self, tag, text, x, y, size, color, center=False, bold=False):
        if tag not in self.cache:
            self.cache[tag] = arcade.Text(text, round(x), round(y), color, size, anchor_y="center",
                                          anchor_x="center" if center else "left", font_name="Arial",
                                          bold=bold)
        obj = self.cache[tag]
        if obj.text != text:
            obj.text = text
        if obj.color != color:
            obj.color = color
        if obj.position != (round(x), round(y)):
            obj.position = (round(x), round(y))
        obj.draw()

    def button(self, tag, rect, caption, active=False, size=12, hovered=False):
        arcade.draw_lbwh_rectangle_filled(*rect, THEME["button_hover_bg" if hovered else
                                                         "accent_mint_dim" if active else "button_bg"])
        x, y, w, h = rect
        self.label(tag, caption, x+w/2, y+h/2, size,
                   THEME["accent_mint" if active else "text_primary"], True, True)

    def draw(self):
        self.layout()
        fill = arcade.draw_lbwh_rectangle_filled
        fill(0, 0, self.width, self.height, THEME["panel_bg"])
        left, h = self.left, self.height
        title = "Live settings" if self.live else "New world setup" if self.has_world else "Simulation settings"
        self.label("title", title, left, h-28, 18, THEME["text_primary"], bold=True)
        if self.chooser is not None:
            self.draw_files()
            self.draw_overlay()
            return
        for action, rect in self.tools.items():
            self.button(('tool', action), rect, action)
        self.label("source", self.describe(), left, h-56, 11, THEME["text_secondary"])
        self.draw_toolbar()
        self.draw_categories()
        self.draw_content()
        default = ("Nothing changes until you start the new world and confirm. Restart repeats the current settings."
                   if self.has_world else
                   "Start simulation uses your edits in a new world. Restart uses the previous settings.")
        note = self.error or self.notice or (
            "Marked fields can change in this run. Grey fields are locked. Enter applies edits. Esc discards them."
            if self.live else default)
        self.label("message", note, left, 66, 12 if self.width >= 1180 else 10,
                   THEME["accent_coral" if self.error else "text_secondary"])
        for name, rect in self.buttons.items():
            primary = name in ("Start simulation", "Apply live")
            hovered = name == self.hover_button and not self.overlay()
            bg = (THEME["button_primary_hover_bg" if hovered else "button_primary_bg"] if primary else
                  THEME["button_hover_bg" if hovered else "button_bg"])
            fill(*rect, bg)
            x, y, w, bh = rect
            caption = {"Restore factory settings": "Factory defaults", "Restore defaults": "Personal defaults",
                       "Save as default": "Save personal default",
                       "Start simulation": "Start new world" if self.has_world else name}.get(name, name)
            self.label(name, caption, x+w/2, y+bh/2, min(13, max(9, int(w/15))),
                       THEME["text_dark" if primary else "text_primary"], True, True)
        if self.hover_field in self.boxes:
            self.draw_tooltip(self.hover_field)
        self.draw_overlay()

    def draw_toolbar(self):
        outline = arcade.draw_lbwh_rectangle_outline
        x, y, w, h = self.controls['search']
        arcade.draw_lbwh_rectangle_filled(x, y, w, h, THEME["input_active_bg" if self.searching else "input_bg"])
        outline(x, y, w, h, THEME["accent_mint" if self.searching else "input_border"], 1)
        shown = self.query+('|' if self.searching else '')
        self.label('query', shown or 'Search all settings  ( / )', x+10, y+h/2, 12,
                   THEME["text_primary" if shown else "text_muted"])
        captions = {'modified': ('Modified only', self.modified_only),
                    'live': ('Live-editable only', self.live_only),
                    'compare': (f'Compare with: {self.compare.title()}', False),
                    'expand': ('Expand all', False), 'collapse': ('Collapse all', False)}
        for name, (caption, active) in captions.items():
            self.button(('control', name), self.controls[name], caption, active, 11)

    def draw_categories(self):
        fill = arcade.draw_lbwh_rectangle_filled
        filtering = self.filtering()
        for page, rect in enumerate(self.categories):
            x, y, w, h = rect
            active = not filtering and page == self.page
            fill(*rect, THEME["button_bg" if active else "card_bg"])
            if active:
                fill(x, y, 3, h, THEME["accent_mint"])
            count = sum(i in self.shown if filtering else self.modified(i) for i in INDICES[page])
            dim = filtering and not count
            self.label(('category', page), CATEGORIES[page][0], x+12, y+h/2, min(self.font, 13),
                       THEME["text_muted" if dim else "accent_mint" if active else "text_primary"], bold=True)
            if count:
                self.label(('count', page), str(count), x+w-18, y+h/2, 11,
                           THEME["accent_mint"], True)
        legend = (("live_setting", "Solid bar: live"), ("future_setting", "Dashed: future offspring"),
                  ("locked_border", "Grey: locked (new world)" if self.live else "No bar: new world only"),
                  ("accent_mint", "Underline: modified"), ("accent_amber", "Dot: no effect or skipped"))
        y = self.categories[-1][1]-18
        for n, (colour, text) in enumerate(legend):
            if y-n*18 < self.bottom:
                break
            if colour == "future_setting":
                self.draw_dashes(self.left+4, y-n*18-5, 10)
            else:
                fill(self.left+4, y-n*18-5, 4, 10, THEME[colour])
            self.label(('legend', n), text, self.left+16, y-n*18, 10, THEME["text_secondary"])

    def draw_content(self):
        fill = arcade.draw_lbwh_rectangle_filled
        x, bottom, width, height = self.area
        cards = {}
        for line, y in self.placed:
            if line.group:
                low, high = cards.get(line.group, (y, y+line.height))
                cards[line.group] = min(low, y), max(high, y+line.height)
        for low, high in cards.values():
            fill(x, low, width, high-low, THEME["card_bg"])
            arcade.draw_lbwh_rectangle_outline(x, low, width, high-low, THEME["card_border"], 1)
        label_width = min(330, width*.34)
        for line, y in self.placed:
            middle = y+line.height/2
            if line.kind == 'title':
                self.label(('title', line.data), CATEGORIES[line.data][0].upper(), x+4, middle, 14,
                           THEME["text_primary"], bold=True)
            elif line.kind == 'group':
                name, title, advanced, opened, size, changed = line.data
                if advanced and self.shown is None:
                    title = ('▼  ' if opened else '►  ')+'Advanced: '+title
                if not opened:
                    title += f'   ({size} setting{"s"*(size != 1)}{f", {changed} modified" if changed else ""})'
                self.label(('group', name), title, x+14, middle, self.font, THEME["accent_mint"], bold=True)
            elif line.kind == 'head':
                column_width = min(200, (width-label_width-16)/len(line.data))
                for n, caption in enumerate(line.data):
                    self.label(('head', line.group, n), caption, x+label_width+n*column_width+14, middle, 11,
                               THEME["text_secondary"], bold=True)
            elif line.kind == 'row':
                i = line.data
                self.label(('field', i), FIELDS[i][2], x+16, middle, self.font, THEME[self.ink(i)])
                self.draw_value(i)
            elif line.kind == 'trow':
                caption, placed = line.data
                self.label(('row', line.group, caption), caption, x+16, middle, self.font-1,
                           THEME["text_primary"])
                column_width = min(200, (width-label_width-16) /
                                   len(CATEGORIES[line.group[0]][1][line.group[1]].columns))
                column = 0
                for cell, i in placed:
                    if i is not None:
                        self.draw_value(i)
                    elif isinstance(cell, str):
                        self.label(('text', line.group, caption), cell, x+label_width+column*column_width+14,
                                   middle, self.font-1, THEME["text_muted"])
                    column += cell.width if isinstance(cell, Span) else 1
        if not self.placed and self.shown is not None:
            self.label('nothing', 'No settings match the search and filters.', x+16, bottom+height-24, 13,
                       THEME["text_secondary"])
        bar = self.scrollbar()
        if bar:
            fill(*bar[0], THEME["card_bg"])
            fill(*bar[1], THEME["input_hover_border"])

    def ink(self, i):
        if self.locked(i):
            return "text_muted"
        return self.marker(i) if self.live_ok(i) else "text_primary"

    def marker(self, i):
        """Theme colour of a live-editable field: existing creatures, or later births only."""
        return "future_setting" if FIELDS[i][:2] in FUTURE else "live_setting"

    def draw_dashes(self, x, y, height):
        dash = height*.36
        for bottom in (y, y+height-dash):
            arcade.draw_lbwh_rectangle_filled(x, bottom, 4, dash, THEME["future_setting"])

    def draw_value(self, i):
        fill = arcade.draw_lbwh_rectangle_filled
        x, y, w, h = self.boxes[i]
        locked, live = self.locked(i), self.live_ok(i)
        active, hover = i == self.focus, i == self.hover_box
        switch = i in SWITCHES
        enabled = switch and self.effective(i) == '1'
        value = ('On' if enabled else 'Off') if switch else self.values[i]
        bg = (THEME["accent_mint_dim"] if enabled else
              THEME["input_active_bg" if active else "input_hover_bg" if hover else "input_bg"])
        fill(x, y, w, h, THEME["locked_bg"] if locked else bg)
        border = THEME["locked_border" if locked else
                       "accent_mint" if active else "input_hover_border" if hover else "input_border"]
        arcade.draw_lbwh_rectangle_outline(x, y, w, h, border, 2 if active else 1)
        if live:
            if self.marker(i) == "future_setting":
                self.draw_dashes(x, y, h)
            else:
                fill(x, y, 4, h, THEME["live_setting"])
        if self.modified(i):
            fill(x, y-2, w, 3, THEME["accent_mint"])
        self.label(('value', i), value, x+w/2-(6 if locked else 0), y+h/2, min(self.font, 13),
                   THEME["text_muted" if locked else "accent_mint" if enabled else "text_primary"], True, True)
        if locked:
            self.draw_padlock(x+w-11, y+h/2)
        if i in self.skipped or self.inactive_note(i):
            arcade.draw_circle_filled(x-7, y+h/2, 3.5, THEME["accent_amber"])
        if i in self.resets:
            rx, ry, rw, rh = self.resets[i]
            arcade.draw_lbwh_rectangle_outline(rx, ry, rw, rh, THEME["card_border"], 1)
            self.label(('reset', i), 'reset', rx+rw/2, ry+rh/2, 10, THEME["text_secondary"], True)

    def draw_padlock(self, x, y):
        colour = THEME["text_muted"]
        arcade.draw_arc_outline(x, y+1, 7, 10, colour, 0, 180, 2)
        arcade.draw_lbwh_rectangle_filled(x-5, y-6, 10, 7, colour)

    def draw_overlay(self):
        if self.confirm:
            c = self.confirm
            self.draw_dialog(c.title, c.body, c.yes, c.no, THEME["accent_coral"])
        elif self.prompt:
            p = self.prompt
            self.draw_dialog(p.title, p.value+'|', "Save", 'Cancel', THEME["accent_mint"], p.error)

    def draw_dialog(self, title, body, yes, no, accent, error=''):
        x, y, w, h = self.dialog
        arcade.draw_lbwh_rectangle_filled(0, 0, self.width, self.height, (0, 0, 0, 160))
        arcade.draw_lbwh_rectangle_filled(x, y, w, h, THEME["card_bg"])
        arcade.draw_lbwh_rectangle_outline(x, y, w, h, accent, 2)
        self.label("dialog_title", title, x+w/2, y+h-36, 16, THEME["text_primary"], True, True)
        self.label("dialog_body", body, x+w/2, y+h-76, 12, THEME["text_secondary"], True)
        self.label("dialog_error", error, x+w/2, y+h-101, 11, THEME["accent_coral"], True)
        for (name, rect), caption in zip(self.dialog_buttons.items(), (yes, no)):
            arcade.draw_lbwh_rectangle_filled(*rect, THEME["button_hover_bg" if name == self.hover_button
                                                             else "button_bg"])
            arcade.draw_lbwh_rectangle_outline(*rect, accent if name == 'yes' else THEME["card_border"], 1)
            bx, by, bw, bh = rect
            self.label(("dialog", name), caption, bx+bw/2, by+bh/2, 13, THEME["text_primary"], True, True)

    def tooltip_layout(self, i):
        section, key, title = FIELDS[i][:3]
        live = self.live_ok(i)
        parts = [(('tip_title', i), title, THEME["text_primary"], True),
                 (('tip_body', i), TEXTS[section, key], THEME["text_secondary"], False),
                 (('tip_status', i, live), self.status(i),
                  THEME[self.marker(i) if live else "text_muted"], False),
                 (('tip_refs', i), self.reference_note(i), THEME["text_secondary"], False)]
        notes = [self.inactive_note(i),
                 f'Skipped on load: {self.skipped[i]}' if i in self.skipped else None]
        parts += [(('tip_note', i, n), note, THEME["accent_amber"], False)
                  for n, note in enumerate(notes) if note]
        width = min(TOOLTIP_WIDTH, self.width-24)
        texts = []
        for tag, text, color, bold in parts:
            if tag not in self.cache:
                self.cache[tag] = arcade.Text(text, 0, 0, color, 11, width=width-24, multiline=True,
                                              anchor_y="top", font_name="Arial", bold=bold)
            obj = self.cache[tag]
            if obj.text != text:
                obj.text = text
            texts.append(obj)
        height = sum(t.content_height for t in texts)+12*2+6*(len(texts)-1)
        row_y, row_height = self.rows[i][1], self.rows[i][3]
        x = max(8, min(self.mouse[0]+14, self.width-width-8))
        # Below the hovered row, or above it when there is no room, so the value stays visible.
        y = row_y-4-height
        if y < 8:
            y = min(row_y+row_height+4, self.height-height-8)
        return (x, y, width, height), texts

    def draw_tooltip(self, i):
        rect, texts = self.tooltip_layout(i)
        x, y, width, height = rect
        arcade.draw_lbwh_rectangle_filled(*rect, THEME["tooltip_bg"])
        arcade.draw_lbwh_rectangle_outline(*rect, THEME["input_hover_border"], 1)
        top = y+height-12
        for obj in texts:
            obj.position = (round(x+12), round(top))
            obj.draw()
            top -= obj.content_height+6

    def draw_files(self):
        fill = arcade.draw_lbwh_rectangle_filled
        left = self.left
        width = self.width-2*left
        saved = self.panel == 'presets'
        self.file_actions = {}
        self.per_page = max(1, (self.height-220)//46)
        self.file_page = min(self.file_page, max(0, len(self.chooser)-1)//self.per_page)
        self.label('import_hint', 'Presets in presets/' if saved else
                   'Import from exports/ or reports/    •    A CSV gives its starting settings',
                   left, self.height-83, 13, THEME['text_secondary'])

        def button(action, rect, caption, tag):
            self.file_actions[action] = rect
            self.button(tag, rect, caption)

        start = self.file_page*self.per_page
        for j, path in enumerate(self.chooser[start:start+self.per_page]):
            y = self.height-132-j*46
            rect = (left, y-20, width, 40)
            fill(*rect, THEME['card_bg'])
            name = path.stem if saved else path.parent.name+'/'+path.name
            self.label(('file', j), name[:65], left+18, y, 13, THEME['text_primary'])
            if saved:
                for n, verb in enumerate(('load', 'rename', 'delete')):
                    button((verb, start+j), (left+width-330+n*108, y-16, 100, 32), verb.title(), ('row', verb, j))
            else:
                self.file_actions[start+j] = rect
                self.label(('kind', j), path.suffix.upper()[1:], left+width-60, y, 12, THEME['accent_mint'],
                           True, True)
        if not self.chooser:
            self.label('empty', 'No presets yet.' if saved else 'No files yet. Use Browse to pick one.',
                       left, self.height-140, 13, THEME['text_primary'])
        self.label('files_error', self.error or self.notice, left, 86, 11,
                   THEME['accent_coral' if self.error else 'text_secondary'])
        if saved:
            button('Save preset', (left, 20, 250, 38), 'Save current as preset', ('file_button', 'save'))
        else:
            button('Browse', (left, 20, 250, 38), 'Browse for a file...', ('file_button', 'browse'))
        self.label('file_page', f'Page {self.file_page+1} of {max(1, math.ceil(len(self.chooser)/self.per_page))}',
                   left+270, 39, 12, THEME['text_primary'])
        for j, name in enumerate(('Previous', 'Next', 'Back')):
            button(name, (left+width-420+j*142, 20, 136, 38), name, ('file_button', name))
