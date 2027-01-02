"""F1 guide to every keyboard and mouse control."""
import arcade

from graphics.settings import hit
from graphics.visuals import THEME

# Columns of (category, ((keys, action), ...)).
COLUMNS = (
    (("Simulation", (
        ("Space", "Pause / resume"),
        ("Shift + ↑", "Faster"),
        ("Shift + ↓", "Slower"),
        ("R", "Restart, same settings (press twice)"),
        ("F8", "Fast-forward view on / off (Esc leaves)"),
    )),
     ("Camera & selection", (
         ("↑ ↓ ← →", "Move the camera (hold)"),
         ("C", "Reset camera and fit the world"),
         ("F", "Follow the selected creature"),
         ("Esc", "Close the inspector"),
     )),
     ("Mouse on the map", (
         ("Click", "Inspect a creature"),
         ("Drag", "Move the camera (any button)"),
         ("Wheel", "Zoom at the pointer"),
         ("Wheel on panel", "Scroll the inspector"),
     ))),
    (("Panels & reports", (
        ("F1", "This guide (Esc closes)"),
        ("F2", "Fullscreen on / off"),
        ("Tab", "Statistics (Esc closes)"),
        ("H", "Temperature heat map"),
        ("F3", "Reports & experiments (waits while open)"),
        ("F4", "Extinction sound on / off"),
    )),
     ("Saving & loading", (
         ("F5", "Quick save"),
         ("F6", "Named save (Enter saves, Esc cancels)"),
         ("F7", "Hourly autosave on / off"),
         ("F9", "Load a save (arrows, Enter, Esc)"),
     )),
     ("Music", (
         ("F10", "Play / pause"),
         ("F11 / F12", "Volume down / up"),
     )),
     ("Settings editor", (
         ("Click / digits", "Select a field and type a value"),
         ("Tab / Shift + Tab", "Next / previous field"),
         ("← →", "Previous / next category"),
         ("Wheel / Page keys", "Scroll"),
         ("/", "Search all settings"),
         ("Delete", "Reset the selected value"),
         ("Space", "Flip the selected switch"),
         ("Enter / Esc", "Start or apply / cancel"),
     ))),
    (("Add to a running world  (pause first)", (
        ("I", "Creature interactions"),
        ("P", "Predation"),
        ("K", "Short-term memory"),
        ("N", "Recurrent memory"),
        ("L", "Tails and fins"),
        ("G", "Body shape"),
        ("M", "Terrain movement"),
        ("O", "Respiration"),
        ("T", "Temperature"),
        ("D", "Day and night"),
        ("S", "Seasons"),
        ("B", "Shelter"),
        ("Z", "Sleep"),
    )),),
)
NOTE = ("Shortcuts ignore Ctrl, Alt and Windows combinations; Shift applies only where shown. "
        "The simulation waits while this guide is open.")


def close_rect(width, height):
    return width-132, height-50, 114, 32


def layout(width, height):
    """(x, y, key width, key, action, heading) for every line, top to bottom per column."""
    column = (width-36)/len(COLUMNS)
    rows = max(sum(len(items)+1.6 for _, items in groups) for groups in COLUMNS)
    step = min(27., (height-104)/rows)
    lines = []
    for c, groups in enumerate(COLUMNS):
        x, y = 18+c*column, height-74
        for title, items in groups:
            lines.append((x, y, column, title, "", True))
            y -= step*1.15
            for key, action in items:
                lines.append((x, y, column, key, action, False))
                y -= step
            y -= step*.45
    return lines, step


class Help:
    def __init__(self):
        self.labels = {}

    def label(self, tag, text, x, y, size, color, bold=False, anchor="left"):
        obj = self.labels.get(tag)
        if obj is None:
            obj = self.labels[tag] = arcade.Text(text, x, y, color, size, anchor_x=anchor,
                                                 anchor_y="center", bold=bold, font_name="Arial")
        if obj.position != (x, y):
            obj.position = x, y
        obj.draw()
        return obj

    def draw(self, width, height):
        fill = arcade.draw_lbwh_rectangle_filled
        fill(0, 0, width, height, THEME["panel_bg"])
        self.label("title", "CONTROLS", 18, height-34, 17, THEME["text_primary"], True)
        close = close_rect(width, height)
        fill(*close, THEME["button_bg"])
        self.label("close", "Close  [F1]", close[0]+57, close[1]+16, 11, THEME["accent_mint"], True, "center")
        lines, step = layout(width, height)
        size = 11 if step >= 22 and width >= 1200 else 10
        for i, (x, y, column, key, action, heading) in enumerate(lines):
            if heading:
                self.label(("line", i, size), key, x, y, size+1, THEME["accent_mint"], True)
                fill(x, y-step*.55, column-22, 1, THEME["card_border"])
            else:
                self.label(("key", i, size), key, x, y, size, THEME["text_primary"], True)
                self.label(("act", i, size), action, x+min(138, column*.34), y, size, THEME["text_secondary"])
        self.label("note", NOTE, 18, 18, 10, THEME["text_muted"])

    def closes(self, x, y, width, height):
        return hit(close_rect(width, height), x, y)
