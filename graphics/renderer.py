"""Arcade display for Evolution."""
from collections.abc import Callable
import math
from time import perf_counter
import traceback

import arcade
import numpy as np
import zlib

from graphics.landscape import terrain_image, shelter_image, heat_image, TEMPERATURES, HEAT_COLORS
from graphics.help import Help
from graphics.inspector import Inspector
from graphics import display, screen
from graphics.batch import Shapes
from graphics.saves import SaveBrowser, SaveName, Hourly
from simulation import checkpoint
from version import VERSION

from simulation.species import Survey, schema
from graphics.statistics import Statistics
from graphics.settings import Settings, hit
from graphics.visuals import (
    AssetLibrary,
    OrganismMotionTracker,
    THEME,
    WorldCameraController,
    food_variant_index,
    resolve_food_kind,
    resolve_organism_visuals,
)
from simulation.world import World


def phenotype_colour(score):
    """Interpolate warm land colours through turquoise to blue."""
    stops = ((0, (255, 86, 30)), (35, (255, 184, 46)), (50, (54, 255, 198)),
             (65, (51, 193, 255)), (100, (89, 126, 255)))
    for (low, left), (high, right) in zip(stops, stops[1:]):
        if score <= high:
            t = (score-low)/(high-low)
            return tuple(round(a+(b-a)*t) for a,b in zip(left, right))
    return stops[-1][1]


# Cache the sprite tints so the draw loop only needs two indices.
PALETTE = tuple(phenotype_colour(i) for i in range(101))
TINTS = tuple(
    tuple((tuple(round(c*(.70+.30*energy/32)) for c in rgb) + (245,),
           tuple(round(c*.60 + (255-c*.60)*energy/32) for c in rgb) + (235,))
          for energy in range(33))
    for rgb in PALETTE
)


ARROWS = (arcade.key.UP, arcade.key.DOWN, arcade.key.LEFT, arcade.key.RIGHT)
# Lock keys (Caps, Num, Scroll) are deliberately absent.
MODIFIERS = (arcade.key.MOD_SHIFT | arcade.key.MOD_CTRL | arcade.key.MOD_ALT |
             arcade.key.MOD_WINDOWS | arcade.key.MOD_COMMAND | arcade.key.MOD_OPTION)
MODIFIER_KEYS = (arcade.key.LSHIFT, arcade.key.RSHIFT, arcade.key.LCTRL, arcade.key.RCTRL,
                 arcade.key.LALT, arcade.key.RALT, arcade.key.LWINDOWS, arcade.key.RWINDOWS,
                 arcade.key.LCOMMAND, arcade.key.RCOMMAND)
HINTS = (("Space", "Pause / resume"), ("Arrows", "Move camera"), ("Shift ↑ ↓", "Speed"),
         ("C", "Fit world"), ("F5 / F9", "Save / load"))


class EvolutionWindow(arcade.Window):
    PANEL = 230
    SPEEDS = (0.25, 0.5, 1, 2, 4, 8, 12, 20, 40)
    FOOD_SPRITE_SCALE = 0.52
    ORGANISM_SPRITE_SCALE = 0.34
    NUCLEUS_SPRITE_SCALE = 0.24
    NUCLEUS_FORWARD_OFFSET = 2.6
    PAN_SPEED = 600  # Screen pixels per second with the arrow keys.
    CULL_MARGIN = 64  # World units; wider than any creature or food sprite.
    FOOTER_TOP = 74  # Sidebar buttons occupy the space below this height.
    restart_armed = 0  # R replaces a living world only when pressed again before this time.
    restart_released = False  # A held key, repeating or not, never counts as a second press.
    _laid_out = None  # Window size the screen is arranged for; None until built.
    display_file = None  # Where the window is remembered; tests leave it unset.

    def __init__(self, create_world: Callable[[dict], World], config: dict, display_file=None):
        self.run_config = config
        world = create_world(config)
        max_fps = config["display"]["max_fps"]
        speed = config["display"]["simulation_speed"]
        if not 0.25 <= speed <= 40:
            raise ValueError("Set display.simulation_speed between 0.25 and 40.")
        interval = 1.0 / max_fps
        mode, remembered, maximized = display.load(display_file) if display_file else ('windowed', None, False)
        want = remembered or (world.width + self.PANEL, world.height)
        area, margins, scale = screen.work_area(), screen.frame_margins(), screen.units_per_pixel()
        (width, height), position = screen.place(*want, area, margins, scale)
        super().__init__(width, height, f"Evolution {VERSION}", draw_rate=interval, update_rate=interval,
                         resizable=True)
        self.set_location(*position)
        # The layout reference size, or what fits on a smaller screen.
        self.set_minimum_size(*screen.place(0, 0, area, margins, scale)[0])
        self._windowed = width, height  # Size to return to from maximised or fullscreen.
        self._maximized = False
        self.help_open = False
        self.help = Help()
        self._hover_button = None
        self._arrows = set()  # Arrow keys pressed without modifiers and still held.
        self.fast_view = False
        self.heatmap = False
        self.inspector = Inspector()
        self.shapes = Shapes()
        self.world = world
        world.survey = Survey(world,self.run_config,vars(world).pop("survey_state",None))
        self.create_world = create_world
        self.speed = speed
        self.paused = False
        self.tick_credit = 0.0
        self.elapsed_ticks = 0
        from pyglet.graphics import Batch
        self.labels: dict[object, arcade.Text] = {}
        self._sidebar_batch = Batch()
        self._sidebar_active = set()
        self._sidebar_next = None

        # Cameras (full-window Camera2D avoids HiDPI scissor/viewport scaling mismatches)
        self.world_camera = arcade.Camera2D()
        self.ui_camera = arcade.Camera2D()
        self.camera_ctrl = self._new_camera(world)
        self._panning = False
        self._world_view_bounds = None
        self._pan_time = perf_counter()

        # Visual assets, motion tracker, and pooled SpriteLists
        self.assets = AssetLibrary(arcade)
        self._visual_slots = []
        self._food_slots = []
        self.motion_tracker = OrganismMotionTracker()
        self._bg_sprites = arcade.SpriteList()
        self._food_sprites = arcade.SpriteList()
        self._org_body_sprites = arcade.SpriteList()
        self._org_core_sprites = arcade.SpriteList()
        self._armour_sprites = arcade.SpriteList()
        self._mouth_sprites = arcade.SpriteList()
        self._sensor_sprites = arcade.SpriteList()
        self._bg_size = None
        self._ensure_background_sprite()

        # Sidebar interactive elements
        self.browser = None
        self.hourly = Hourly()
        self.notice = ""
        self.notice_until = 0
        self.stats = Statistics(self)
        self._settings_hovered = False
        self._place_controls()

        self.editor: Settings | None = Settings(config, self.width, self.height)
        self.editor.mark_live(world)
        from graphics.background_music import BackgroundMusic
        self._background_music = BackgroundMusic()
        self._refresh_title()

        self._laid_out = width, height
        if mode == "maximized":
            self._maximized = True
            self.maximize()
        elif mode == "fullscreen":
            self._maximized = maximized
            self.set_fullscreen(True)
        self._relayout()
        self.display_file = display_file

    def _place_controls(self):
        """Positions that follow the window size."""
        panel_x = self.width - self.PANEL
        self.stats_button = (panel_x + 124, self.height - 42, 88, 28)
        self.settings_button = (panel_x + 124, self.height - 84, 88, 30)
        self.help_button = (panel_x + 18, 12, 194, 28)

    def on_resize(self, width, height):
        super().on_resize(width, height)
        if self._laid_out is None or width <= 0 or height <= 0:
            return
        # Read the state now: a queued event may describe an earlier size.
        if not self.fullscreen:
            self._maximized = display.is_maximized(self)
            if not self._maximized:
                self._windowed = self.get_size()
        self._relayout()

    def _relayout(self):
        """Arrange the screen for the window's size. The world and its settings are not touched."""
        size = self.get_size()
        if size == self._laid_out or min(size) <= 0:
            return
        self._laid_out = size
        width, height = size
        # The viewport is given: arcade only updates its own when the resize event arrives.
        view = arcade.LBWH(0, 0, width, height)
        self.world_camera = arcade.Camera2D(viewport=view)
        self.ui_camera = arcade.Camera2D(viewport=view)
        self.camera_ctrl.resize(width, height)
        self._place_controls()
        # Text objects keep the font size they were made with, so all are rebuilt.
        from pyglet.graphics import Batch
        self.labels.clear()
        self._sidebar_batch = Batch()
        self._sidebar_active = set()
        self.help = Help()
        self.stats.charts.clear()
        self.stats.actions = []  # Rebuilt by the next draw, like the inspector's.
        self.inspector.controls.clear()
        if self.editor:
            self.editor.resize(width, height)
        if isinstance(self.browser, SaveBrowser):
            self.browser.layout()
        self._settings_hovered = False
        self._hover_button = None
        self._panning = False

    def toggle_fullscreen(self):
        self._arrows.clear()
        self._panning = False
        if not self.fullscreen:
            self.set_fullscreen(True, screen=self._current_screen())
        else:
            width, height = self._windowed
            maximized = self._maximized
            self.set_fullscreen(False, width=width, height=height)
            if maximized:
                # Centred first, so that un-maximising has a sensible place to return to.
                self.set_location(*screen.place(width, height, screen.work_area(), screen.frame_margins(),
                                                screen.units_per_pixel())[1])
                self.maximize()
        self._relayout()
        self.save_display()
        self.notify("Fullscreen.  F2 returns to a window." if self.fullscreen else "Windowed.  F2 for fullscreen.")

    def _current_screen(self):
        """The monitor the window is on, where pyglet can tell."""
        find = getattr(self, "get_window_screen", None)
        try:
            return find() if find else None
        except (IndexError, OSError):
            return None

    def save_display(self):
        if self.display_file:
            mode = "fullscreen" if self.fullscreen else "maximized" if self._maximized else "windowed"
            display.save(self.display_file, mode, self._windowed, self._maximized)

    def close(self):
        if self.context:  # close() can be called again once the window has gone.
            self.save_display()
        self.display_file = None
        super().close()

    def _new_camera(self, world):
        return WorldCameraController(world.width, world.height, self.width, self.height, self.PANEL)

    def _pan_keys(self):
        now = perf_counter()
        elapsed, self._pan_time = min(.1, now-self._pan_time), now
        keys, key = self._arrows, arcade.key
        x = (key.RIGHT in keys) - (key.LEFT in keys)
        y = (key.UP in keys) - (key.DOWN in keys)
        if x or y:
            self.inspector.follow = False
            step = self.PAN_SPEED*elapsed
            self.camera_ctrl.pan(-x*step, -y*step)

    def _visible_bounds(self):
        """World rectangle worth drawing, or None when the whole world is on screen."""
        camera = self.camera_ctrl
        left, bottom = camera.screen_to_world(0, 0)
        right, top = camera.screen_to_world(camera.viewport_width, camera.window_height)
        if left <= 0 and bottom <= 0 and right >= self.world.width and top >= self.world.height:
            return None
        m = self.CULL_MARGIN
        return left-m, bottom-m, right+m, top+m

    def _ensure_background_sprite(self) -> None:
        terrain = self.world.terrain
        sun = self.world.daylight
        delta = (round(2*sun.land_delta)/2,round(2*sun.water_delta)/2) if sun and self.heatmap else None
        target = (self.world.width, self.world.height, terrain.key if terrain else None, self.heatmap, delta, bool(self.world.shelter))
        if self._bg_size == target and len(self._bg_sprites) == 1:
            return
        self._bg_sprites.clear()
        if self.heatmap:
            climate = self.world.climate
            if delta:
                from types import SimpleNamespace
                climate = SimpleNamespace(temperature=climate.temperature+
                                          np.where(terrain.elevation<0,delta[1],delta[0]))
            tex = arcade.Texture(heat_image(climate, terrain))
        elif terrain:
            cover = self.world.shelter
            tex = arcade.Texture(shelter_image(terrain,cover) if cover else terrain_image(terrain))
        else:
            scale = min(1., 2048 / max(self.world.width, self.world.height))
            tex = self.assets.background_texture(round(self.world.width*scale), round(self.world.height*scale))
        bg = arcade.Sprite(tex)
        bg.center_x = self.world.width * 0.5
        bg.center_y = self.world.height * 0.5
        bg.width = self.world.width
        bg.height = self.world.height
        self._bg_sprites.append(bg)
        self._bg_size = target

    def _refresh_title(self) -> None:
        self.sample_start = perf_counter()
        self.sample_ticks = self.elapsed_ticks
        self.actual_speed = None
        state = "Settings - " if self.editor else ("Paused - " if self.paused else "")
        self.set_caption(f"Evolution {VERSION} - {state}Target {self.speed:g}x")

    def _reset_world_state(self, world: World) -> None:
        self.stats.charts.clear()
        self.restart_armed = 0
        self.fast_view = False
        self.heatmap = False
        self.inspector = Inspector()
        resized = (world.width, world.height) != (self.world.width, self.world.height)
        self.world = world
        if resized:
            self.camera_ctrl = self._new_camera(world)
        world.survey = Survey(world,self.run_config,vars(world).pop("survey_state",None))
        self.hourly = Hourly()
        self.elapsed_ticks = 0
        self.tick_credit = 0.0
        self.motion_tracker.clear()
        self._visual_slots.clear()
        self._food_slots.clear()
        self._ensure_background_sprite()

    def _action(self, action) -> None:
        if action not in ("Cancel", "Start simulation", "Restart"):
            return
        if action != "Cancel":
            try:
                config = self.editor.read() if action == "Start simulation" else self.run_config
                world = self.create_world(config)
            except ValueError as exc:
                self.editor.error = str(exc)
                return
            self.run_config = config
            self._reset_world_state(world)
            self.speed = config["display"]["simulation_speed"]
            self.paused = False
            self.camera_ctrl.reset()
        self.editor = None
        self._panning = False
        self._refresh_title()

    def notify(self, message):
        self.notice = message
        self.notice_until = perf_counter() + 4

    def toggle_help(self):
        self.help_open = not self.help_open
        self._panning = False
        self._arrows.clear()
        self._refresh_title()  # Restart speed measurement; the clock waits while open.

    def footer_buttons(self):
        """(name, rectangle, caption, background, ink) for the buttons at the sidebar's foot."""
        return [("help", self.help_button, "Controls & help     F1", THEME["button_bg"], THEME["text_primary"])]

    def footer_click(self, name):
        if name == "help":
            self.toggle_help()

    def open_snapshot(self):
        """Capture the inspected creature now; the dialog then only names the file."""
        from graphics.snapshot_dialog import SnapshotDialog
        self._panning = False
        self._arrows.clear()
        try:
            self.browser = SnapshotDialog(self, self.inspector.uid)
        except Exception as exc:  # A report problem never stops the simulation.
            traceback.print_exc()
            self.notify(f"Snapshot failed. {type(exc).__name__}: {str(exc)[:60]}")

    def save_world(self, title=None, automatic=False):
        return checkpoint.save(self.world, self.run_config, self.speed, title=title,
                               automatic=automatic, directory=self.save_directory())

    def save_directory(self):
        """Where this world's saves go; None is the ordinary saves folder."""
        return None

    def save_directories(self):
        """Every folder the load list shows."""
        return [checkpoint.DIRECTORY]

    def load_selected(self):
        if not self.browser.files:
            return
        path = self.browser.files[self.browser.index]
        try:
            world, config, speed = checkpoint.load(path, self.create_world)
            camera = self._new_camera(world)
        except (OSError, EOFError, ValueError, KeyError, TypeError, IndexError,
                AttributeError, ArithmeticError, zlib.error) as exc:
            self.browser.error = f"Load failed. {str(exc)[:65]}"
            return
        self.run_config = config
        self._reset_world_state(world)
        self.elapsed_ticks = world.history.tick
        self.camera_ctrl = camera
        self.speed = speed
        self.paused = True
        self.editor = self.browser = None
        self.stats.open = False
        self._refresh_title()
        self.notify("Loaded paused. Press Space to resume.")

    def on_mouse_motion(self, x, y, dx, dy):
        if self.editor:
            self.editor.hover(x, y)
            self._settings_hovered = False
            self._hover_button = None
        else:
            self._settings_hovered = hit(self.settings_button, x, y)
            self._hover_button = next((name for name, rect, *_ in self.footer_buttons() if hit(rect, x, y)), None)

    def on_mouse_press(self, x, y, button, modifiers):
        if self.help_open:
            if button == arcade.MOUSE_BUTTON_LEFT and self.help.closes(x, y, self.width, self.height):
                self.toggle_help()
            return
        if self.browser:
            if button == arcade.MOUSE_BUTTON_LEFT:
                self.browser.click(x, y)
            return
        if self.editor:
            if button == arcade.MOUSE_BUTTON_LEFT:
                self._action(self.editor.click(x, y))
            return
        if self.stats.open:
            if button == arcade.MOUSE_BUTTON_LEFT:
                self.stats.click(x, y)
            return
        if self.fast_view:
            return
        if button == arcade.MOUSE_BUTTON_LEFT and hit(self.stats_button, x, y):
            self.stats.open = True
            self._panning = False
            return
        if button == arcade.MOUSE_BUTTON_LEFT and hit(self.settings_button, x, y):
            self._panning = False
            self.editor = Settings(self.run_config, self.width, self.height)
            self.editor.mark_live(self.world)
            self._refresh_title()
            return
        if button == arcade.MOUSE_BUTTON_LEFT:
            for name, rect, *_ in self.footer_buttons():
                if hit(rect, x, y):
                    self._panning = False
                    self.footer_click(name)
                    return
            if not self.camera_ctrl.is_in_world_view(x, y):
                if self.inspector.uid and self.inspector.click(x, y) == 'snapshot':
                    self.open_snapshot()
                return
            if self.camera_ctrl.is_on_world(x, y):
                self.inspector.pick(self, x, y)
        if button in (
            arcade.MOUSE_BUTTON_LEFT,
            arcade.MOUSE_BUTTON_MIDDLE,
            arcade.MOUSE_BUTTON_RIGHT,
        ) and self.camera_ctrl.is_on_world(x, y):
            self._panning = True

    def on_mouse_drag(self, x, y, dx, dy, buttons, modifiers):
        if self._panning and not (self.editor or self.help_open):
            self.inspector.follow = False
            self.camera_ctrl.pan(dx, dy)

    def on_mouse_release(self, x, y, button, modifiers):
        self._panning = False

    def on_mouse_scroll(self, x, y, scroll_x, scroll_y):
        if self.help_open:
            return
        if self.fast_view and not (self.editor or self.browser or self.stats.open):
            return
        if self.browser:
            self.browser.choose(-int(scroll_y))
        elif self.editor:
            self.editor.scroll(scroll_y)
        elif not self.editor and not self.stats.open:
            if self.inspector.uid and x >= self.width - self.PANEL:
                view = self.inspector
                view.offset = max(0, min(view.limit, view.offset - int(scroll_y)*3))
            else:
                self.camera_ctrl.zoom_at(x, y, scroll_y)

    def on_text(self, text):
        if self.help_open:
            return
        if self.browser:
            if hasattr(self.browser,"text"):
                self.browser.text(text)
        elif self.editor:
            self.editor.text(text)

    def on_key_release(self, symbol, modifiers):
        self._arrows.discard(symbol)
        if symbol == arcade.key.R:
            self.restart_released = True

    def on_deactivate(self):
        self._arrows.clear()

    def change_speed(self, faster):
        if faster:
            self.speed = next((v for v in self.SPEEDS if v > self.speed), self.SPEEDS[-1])
        else:
            self.speed = next((v for v in reversed(self.SPEEDS) if v < self.speed), self.SPEEDS[0])
        self._refresh_title()

    def on_key_press(self, symbol, modifiers):
        held = modifiers & MODIFIERS
        if symbol in MODIFIER_KEYS:
            self._arrows.clear()
            return
        # Shift + arrows (speed) and Shift + Tab (previous field) are the only combinations.
        if held and not (held == arcade.key.MOD_SHIFT and
                         symbol in (arcade.key.UP, arcade.key.DOWN, arcade.key.TAB)):
            return
        if symbol == arcade.key.F1 and not held:
            self.toggle_help()
            return
        if symbol == arcade.key.F2 and not held:  # F11 is already the music volume.
            self.toggle_fullscreen()
            return
        if symbol in (arcade.key.F10, arcade.key.F11, arcade.key.F12) and not held:
            action = {arcade.key.F10: 0, arcade.key.F11: -1, arcade.key.F12: 1}[symbol]
            self.notify(self._background_music.control(action))
            return
        if self.help_open:
            if symbol == arcade.key.ESCAPE:
                self.toggle_help()
            return
        if self.browser:
            if not held:
                self.browser.key(symbol)
            return
        if symbol == arcade.key.F9:
            self._panning = False
            self.browser = SaveBrowser(self)
            return
        if symbol == arcade.key.F6 and not self.editor:
            self._panning = False
            self.browser = SaveName(self)
            return
        if symbol == arcade.key.F7 and not self.editor:
            self.hourly.toggle(perf_counter())
            self.notify("Hourly autosave on. First snapshot in 60 real minutes."
                        if self.hourly.due is not None else "Hourly autosave off.")
            return
        if symbol == arcade.key.F5 and not self.editor:
            try:
                path = self.save_world()
                self.notify(f"Saved   /   {path.name}")
            except (OSError, ValueError, TypeError) as exc:
                self.notify(f"Save failed. {str(exc)[:65]}")
            return
        if self.editor:
            if not held or symbol == arcade.key.TAB:
                self._action(self.editor.key(symbol, modifiers))
            return
        if held:
            if symbol in (arcade.key.UP, arcade.key.DOWN):
                self.change_speed(symbol == arcade.key.UP)
            return
        if symbol in ARROWS:
            if not (self.fast_view or self.stats.open):
                self._arrows.add(symbol)
            return
        if symbol == arcade.key.F8 or (symbol == arcade.key.ESCAPE and self.fast_view and not self.stats.open):
            self.stats.open = False
            self.fast_view = not self.fast_view
            self._panning = False
            self.motion_tracker.clear()
            self._refresh_title()
            return
        if symbol == arcade.key.TAB or (self.stats.open and symbol == arcade.key.ESCAPE):
            self.stats.open = not self.stats.open
            self._panning = False
            return
        if not self.stats.open and self.inspector.uid:
            if symbol == arcade.key.ESCAPE:
                self.inspector.select(0)
                return
            if symbol == arcade.key.F and self.inspector.uid in self.world.lineage.living:
                self.inspector.follow = not self.inspector.follow
                return
        if symbol == arcade.key.L:
            g = self.world.genetics
            if not g:
                self.notify("Tails and fins require body genetics.")
            elif g.appendages:
                self.notify("Tails and fins are active.")
            elif not self.paused:
                self.notify("Pause and press L to enable tails and fins.")
            else:
                g.appendages = True
                self.world._physiology = None
                self.run_config["genetics"]["appendages"] = 1
                self.notify("Tails and fins enabled. Changes begin with offspring.")
            return
        if symbol == arcade.key.G:
            genes = self.world.genetics
            if not genes:
                self.notify("Body shape requires body genetics.")
            elif genes.shape_enabled:
                self.notify("Body shape evolution is active.")
            elif not self.paused:
                self.notify("Pause and press G to enable body shape evolution.")
            else:
                genes.shape_enabled = True
                self.run_config["genetics"]["shape_enabled"] = 1
                self.notify("Body shape enabled. New variations start at birth.")
            return
        if symbol == arcade.key.N:
            if self.world.recurrent_rng is not None:
                self.notify("Recurrent memory is active.")
            elif not self.paused:
                self.notify("Pause with Space and press N to enable recurrent memory.")
            else:
                self.world.enable_recurrence()
                self.run_config["brain"]["recurrence"] = 1
                self.notify("Recurrent memory enabled. Feedback starts at zero.")
            return
        if symbol == arcade.key.K:
            if self.world.memory:
                self.notify("Short-term memory is active.")
            elif not self.paused:
                self.notify("Pause with Space and press K to enable memory.")
            else:
                self.world.enable_memory()
                self.run_config["brain"]["sensory_memory"] = 1
                self.notify("Short-term memory enabled. Select an organism to inspect it.")
            return
        if symbol in (arcade.key.B,arcade.key.Z):
            if not self.paused:
                self.notify("Pause first. B enables shelter and Z enables sleep.")
            elif symbol == arcade.key.B:
                if not self.world.terrain:
                    self.notify("Shelter requires a terrain map.")
                else:
                    self.world.enable_shelter(self.run_config["world"]["random_seed"])
                    self.run_config["brain"]["shelter"] = 1
                    self.run_config["brain"]["interactions"] = 1
                    self._ensure_background_sprite()
                    self.notify("Shelter active. Green vegetation, grey rocks and teal kelp.")
            else:
                self.world.enable_rest(self.run_config["terrain"])
                self.run_config["brain"]["sleep"] = 1
                self.run_config["terrain"]["day_night"] = 1
                self.notify("Sleep active. See Statistics / Activity.")
            return
        if symbol == arcade.key.S:
            sun = self.world.daylight
            if sun and sun.season_start is not None:
                self.notify("Seasons are active.")
            elif not self.paused:
                self.notify("Pause with Space and press S to enable seasons.")
            else:
                self.world.enable_seasons(self.run_config["terrain"])
                self.run_config["terrain"].update(day_night=1,seasons=1)
                self.notify("Spring has begun. Press Space to resume.")
            return
        if symbol == arcade.key.D:
            if self.world.daylight:
                self.notify("Day and night are active.")
            elif not self.paused:
                self.notify("Pause with Space and press D to start the day cycle.")
            else:
                self.world.enable_daylight(self.run_config["terrain"])
                self.run_config["terrain"]["day_night"] = 1
                self.notify("Day cycle started at 09:00. Space resumes.")
            return
        if symbol == arcade.key.P:
            if self.world.web:
                self.notify("Predation is already active.")
            elif not self.paused:
                self.notify("Pause with Space and press P to enable predation.")
            else:
                self.world.enable_predation(self.run_config["world"]["random_seed"])
                self.run_config["brain"]["predation"] = 1
                self.run_config["brain"]["interactions"] = 1
                self.notify("Predation enabled. Press Space to resume.")
            return
        if symbol == arcade.key.I:
            if self.world.interactions:
                self.notify("Organism interactions are active.")
            elif not self.paused:
                self.notify("Pause with Space and press I to enable interactions.")
            else:
                self.world.enable_interactions(self.run_config["world"]["random_seed"])
                self.run_config["brain"]["interactions"] = 1
                self.notify("Interactions enabled. Press Space to resume.")
            return
        if symbol == arcade.key.T:
            if not self.world.terrain:
                self.notify("Temperature requires a terrain map.")
            elif self.world.climate:
                self.notify("Temperature is active. H toggles the heat map.")
            elif not self.paused:
                self.notify("Pause with Space, then press T to enable temperature.")
            else:
                self.world.enable_temperature(self.run_config["world"]["random_seed"])
                self.run_config["terrain"]["temperature"] = 1
                self.notify("Temperature enabled. H toggles the heat map. Space resumes.")
            return
        if symbol == arcade.key.H:
            if self.world.climate:
                self.heatmap = not self.heatmap
                self._ensure_background_sprite()
            else:
                self.notify("Enable temperature first with T while paused.")
            return
        if symbol == arcade.key.O:
            if not self.world.terrain:
                self.notify("Respiration requires terrain.")
            elif self.world.respiration:
                self.notify("Respiration is active.")
            elif not self.paused:
                self.notify("Pause with Space, then press O to enable respiration.")
            else:
                self.world.enable_respiration(self.run_config["world"]["random_seed"])
                self.run_config["terrain"]["respiration"] = 1
                self.notify("Respiration enabled. Press Space to resume.")
            return
        if symbol == arcade.key.M:
            if not self.world.terrain:
                self.notify("Terrain motion needs a terrain map.")
            elif self.world.mobility:
                self.notify("Terrain motion is already active.")
            elif not self.paused:
                self.notify("Pause with Space, then press M to enable terrain motion.")
            else:
                self.world.enable_movement(self.run_config["world"]["random_seed"])
                self.run_config["terrain"]["movement"] = 1
                self.notify("Terrain motion enabled. Space resumes this branch.")
            return
        if symbol == arcade.key.SPACE:
            self.paused = not self.paused
        elif symbol == arcade.key.R:
            if self.world.organisms and not (self.restart_released and perf_counter() <= self.restart_armed):
                self.restart_released = False
                self.restart_armed = perf_counter() + 4
                self.notify("Press R again to replace this world with a new one.")
                return
            self._reset_world_state(self.create_world(self.run_config))
        elif symbol == arcade.key.C:
            self.inspector.follow = False
            self.camera_ctrl.reset()
            return
        else:
            return
        self._refresh_title()

    def on_update(self, delta_time: float):
        if self.help_open or self.browser or self.editor or self.paused:
            return
        if self.world.survey.features != schema(self.world):
            self.world.survey = Survey(self.world,self.run_config,timeline=self.world.survey.timeline)
            self.notify("Trait set changed. Species tracking restarted.")
        self.hourly.poll(self,perf_counter())
        # Run whole fixed ticks. Bound catch-up work to keep input responsive.
        self.tick_credit += delta_time * self.world.ticks_per_second * self.speed
        ticks = int(self.tick_credit)
        self.tick_credit -= ticks
        deadline = perf_counter() + 0.05

        if self.fast_view:
            # Keep the fixed-tick clock and input deadline, skip display-only work.
            for i in range(ticks):
                if i and perf_counter() >= deadline:
                    break
                self.world.step()
                self.elapsed_ticks += 1
        elif ticks > 0:
            # Snapshot positions once per frame before the first tick to measure single-tick speed
            self.motion_tracker.snapshot_positions(self.world.organisms)
            self.world.step()
            self.elapsed_ticks += 1
            self.motion_tracker.sample_step_speeds(
                self.world.organisms,
                self.world.width,
                self.world.height,
                self.world.speed,
                1.0 / self.world.ticks_per_second,
            )
            for _ in range(ticks - 1):
                if perf_counter() >= deadline:
                    break  # Slow playback under load instead of accumulating a backlog.
                self.world.step()
                self.elapsed_ticks += 1

        if not self.fast_view:
            self.motion_tracker.advance_phases(self.world.organisms, delta_time)

        now = perf_counter()
        elapsed = now - self.sample_start
        if elapsed >= 1:
            self.actual_speed = (
                (self.elapsed_ticks - self.sample_ticks)
                / self.world.ticks_per_second
                / elapsed
            )
            self.sample_start = now
            self.sample_ticks = self.elapsed_ticks

    def _sync_pool(self, sprite_list: arcade.SpriteList, count: int, default_tex) -> None:
        current = len(sprite_list)
        if current < count:
            for _ in range(count - current):
                sprite_list.append(arcade.Sprite(default_tex))
        elif current > count:
            for _ in range(current - count):
                sprite_list.pop()

    def _draw_background_layer(self) -> None:
        """Render neutral substrate; future terrain, water, and obstacle layers draw here."""
        self._bg_sprites.draw()

    def _sky_tint(self, sun):
        # Shade only the landscape, leaving phenotype colours and food readable.
        fill = arcade.draw_lbwh_rectangle_filled
        night = 1.-sun.light
        glow = 4.*night*sun.light
        if night:
            fill(0,0,self.world.width,self.world.height,(4,9,36,round(149*night)))
        if glow:
            tint = (255,171,109) if sun.minutes<720 else (247,103,85)
            fill(0,0,self.world.width,self.world.height,(*tint,round(33*glow)))

    def _solar_panel(self, sun):
        x,y = 12,self.height-(126 if self.heatmap else 64)
        fill = arcade.draw_lbwh_rectangle_filled
        fill(x,y,354,52,(9,19,30,235))
        colour = (255,200,101) if sun.light>=.5 else (165,202,255)
        arcade.draw_circle_filled(x+20,y+33,7,colour)
        if sun.light<.5:
            arcade.draw_circle_filled(x+23,y+36,6,(9,19,30))
        self._label('solar_time',sun.label,x+36,y+33,10,THEME['text_primary'],True)
        self._label('solar_light',f'Light {sun.light:.0%}    Base sight {sun.visibility:.0%}',
                    x+342,y+33,9,colour,anchor_x='right')
        rise,fall = sun.rise,sun.set_hour
        if sun.season_start is not None:
            fill(x,y-25,354,25,(9,19,30,235))
            self._label('season_name',f'Year {sun.year}    {sun.season}   {sun.season_day}/{sun.days}',
                        x+12,y-10,10,THEME['accent_mint'],True)
            self._label('season_hours',f'{fall-rise:.1f} h daylight',x+342,y-10,9,
                        THEME['text_primary'],anchor_x='right')
        for left,right,tint in ((0,rise-2,(50,68,116)),(rise-2,rise+2,(216,142,107)),
                                (rise+2,fall-2,(253,205,111)),(fall-2,fall+2,(207,106,95)),
                                (fall+2,24,(50,68,116))):
            fill(x+12+330*left/24,y+10,330*(right-left)/24,4,tint)
        fill(x+11+330*sun.minutes/1440,y+7,2,10,(255,255,255))

    def _draw_food_layer(self) -> None:
        """Render batched food sprites using modular food-style texture registries."""
        food_items = self.world.food
        if self._world_view_bounds:
            left, bottom, right, top = self._world_view_bounds
            food_items = [f for f in food_items if left <= f[0] <= right and bottom <= f[1] <= top]
        count = len(food_items)
        if count == 0:
            return
        default = self.assets.food_textures("default")
        self._sync_pool(self._food_sprites, count, default[0])
        scale = self.FOOD_SPRITE_SCALE
        slots = self._food_slots
        del slots[count:]
        slots.extend([None]*(count-len(slots)))
        for i,(sprite,pos) in enumerate(zip(self._food_sprites,food_items)):
            key = (pos[0],pos[1],pos.kind)
            if slots[i]==key:
                continue
            slots[i]=key
            textures = self.assets.food_textures(resolve_food_kind(pos))
            variant_count = len(textures)
            fx, fy = pos[0], pos[1]
            sprite.position = fx,fy
            sprite.scale = scale
            sprite.texture = textures[food_variant_index(fx, fy, variant_count)]
        self._food_sprites.draw()

    def _draw_organism_layer(self) -> None:
        """Render batched organisms with movement-driven animation and modular traits."""
        organisms = self.world.organisms
        if self._world_view_bounds:
            left, bottom, right, top = self._world_view_bounds
            organisms = [o for o in organisms if left <= o.x <= right and bottom <= o.y <= top]
        count = len(organisms)
        if count == 0:
            return
        default_frames = self.assets.organism_frames("ciliate")
        nucleus_tex = self.assets.nucleus_texture()
        self._sync_pool(self._org_body_sprites, count, default_frames[0])
        self._sync_pool(self._org_core_sprites, count, nucleus_tex)
        show_sensors = self.world.sensory_range > 0 and self.world.base_angle > 0
        if show_sensors:
            self._sync_pool(self._sensor_sprites, count, self.assets.sensor_texture(1.,180.))
        elif len(self._sensor_sprites):
            self._sensor_sprites.clear()
        web = self.world.web
        if web:
            self._sync_pool(self._armour_sprites, count, self.assets.armour_texture(.5))
            self._sync_pool(self._mouth_sprites, count, self.assets.mouth_texture(0.,0.))
        elif len(self._armour_sprites):
            self._armour_sprites.clear()
            self._mouth_sprites.clear()

        swimming = bool(self.world.mobility)
        breathing = bool(self.world.respiration)
        total = swimming + breathing
        max_energy = self.world.max_energy
        base_body_scale = self.ORGANISM_SPRITE_SCALE
        base_core_scale = self.NUCLEUS_SPRITE_SCALE
        nuc_offset = self.NUCLEUS_FORWARD_OFFSET

        # Cache artwork per pool slot. Keys contain no references to old brains.
        slots = self._visual_slots
        del slots[count:]
        slots.extend([None]*(count-len(slots)))
        features = (show_sensors, bool(web), swimming, breathing,
                    bool(self.world.genetics and self.world.genetics.appendages))
        for i,(body_sp,core_sp,org) in enumerate(zip(
                self._org_body_sprites,self._org_core_sprites,organisms)):
            slot = slots[i]
            if slot is None or slot[0]!=org.uid or slot[1]!=features:
                traits,_,_ = resolve_organism_visuals(org,org.body.capacity if org.body else max_energy)
                frames = (default_frames if traits.shape_id=="ciliate"
                          else self.assets.organism_frames(traits.shape_id))
                genes = org.body.genes if org.body else None
                if genes and features[-1]:
                    frames = self.assets.locomotion_frames(traits.shape_id,genes.tail,genes.fins)
                stretch = math.sqrt(genes.aspect) if genes else 1.
                scale = base_body_scale*traits.scale
                body_sp.scale = (scale*stretch,scale/stretch)
                if show_sensors:
                    sensor = self._sensor_sprites[i]
                    sensor.texture = self.assets.sensor_texture(genes.senses if genes else 1.,
                        self.world.base_angle*(genes.vision if genes else 1.))
                    sensor.scale = body_sp.scale
                if web:
                    hunter = web.records[org.uid]
                    mouth,plate = self._mouth_sprites[i],self._armour_sprites[i]
                    mouth.texture = self.assets.mouth_texture(hunter.attack,hunter.meat)
                    plate.texture = self.assets.armour_texture(hunter.armour)
                    mouth.scale = plate.scale = body_sp.scale
                score = (org.swim*swimming+org.aquatic*breathing)/total if total else .5
                slots[i] = slot = (org.uid,features,frames,traits,stretch,TINTS[round(score*100)])
            _,_,frames,traits,stretch,tint = slot
            e_frac = org.energy/(org.body.capacity if org.body else max_energy)
            phase = self.motion_tracker.phase_of(org)
            frame_idx = int(phase * len(frames)) % len(frames)

            # Arcade 3.x uses clockwise degrees; simulation heading is CCW radians
            angle_deg = -math.degrees(org.heading)
            body_sp.position = org.x,org.y
            body_sp.angle = angle_deg
            body_sp.texture = frames[frame_idx]
            if show_sensors:
                sensor = self._sensor_sprites[i]
                sensor.position = body_sp.position
                sensor.angle = angle_deg
            if web:
                mouth,plate = self._mouth_sprites[i],self._armour_sprites[i]
                mouth.position = plate.position = body_sp.position
                mouth.angle = plate.angle = angle_deg
            energy = max(0., min(1., e_frac))
            body_sp.color, core_sp.color = tint[round(energy*32)]

            off = nuc_offset * traits.scale * stretch
            core_sp.position = org.x + math.cos(org.heading)*off, org.y + math.sin(org.heading)*off
            core = base_core_scale * traits.scale * (0.76 + 0.34 * energy)
            core_sp.scale = (core * stretch, core / stretch)

        self._org_body_sprites.draw()
        if web:
            self._armour_sprites.draw()
            self._mouth_sprites.draw()
        if show_sensors:
            self._sensor_sprites.draw()
        self._org_core_sprites.draw()

    def _draw_world_overlay(self) -> None:
        """Draw a subtle boundary frame around the toroidal simulation domain."""
        self.vision_cells = None
        o = self.world.lineage.living.get(self.inspector.uid)
        if o and self.world.perception.vision and 'Vision & feeding' in self.inspector.expanded:
            self._draw_vision(o)
        arcade.draw_lbwh_rectangle_outline(
            0, 0, self.world.width, self.world.height, THEME["world_border"], 1
        )

    def _draw_vision(self,o):
        # Maximum geometric range. Coloured arcs indicate detections, not exact positions.
        from simulation.senses import SECTORS, WIDTH
        w = self.world
        radius = (o.body.range if o.body else w.sensory_range)*(w.visibility(o.night_trait))
        if radius <= 0:
            return
        half = math.acos(o.body.view_cos if o.body else w.view_cos)
        self.vision_cells = cells = w._sense(o)[0,w.vision_start:w.vision_start+WIDTH].reshape(SECTORS,7)
        def point(i):
            a = o.heading+half*(2*i/SECTORS-1)
            return o.x+radius*math.cos(a),o.y+radius*math.sin(a)
        for i in range(SECTORS+1):
            arcade.draw_line(o.x,o.y,*point(i),(190,228,255,120),1.)
        for i,cell in enumerate(cells):
            colour = (255,187,94,255) if cell[4] else (80,255,180,255) if cell[:4].any() else (190,228,255,120)
            arcade.draw_line_strip([point(i+j/12) for j in range(13)],colour,2.)

    def _label(self, key, value, x, y, size, color, bold=False, anchor_x="left"):
        sidebar = self._sidebar_next is not None
        if sidebar:
            key = ('sidebar',key)
            self._sidebar_next.add(key)
        if key not in self.labels:
            self.labels[key] = arcade.Text(
                value,
                x,
                y,
                color,
                size,
                anchor_x=anchor_x,
                anchor_y="center",
                bold=bold,
                font_name="Arial",
                batch=self._sidebar_batch if sidebar else None,
            )
        label = self.labels[key]
        if label.text != value:
            label.text = value
        if label.color != color:
            label.color = color
        if label.x != x:
            label.x = x
        if label.y != y:
            label.y = y
        if not sidebar:
            label.draw()

    def _draw_panel(self) -> None:
        px = self.width - self.PANEL
        pw = self.PANEL
        pad = 18
        card_x = px + pad
        card_w = pw - 2 * pad
        # Boxes are collected and drawn together; the text batch goes on top.
        fill = self.shapes.rect
        outline = self.shapes.outline
        line = self.shapes.line

        # Sidebar background and left divider
        fill(px, 0, pw, self.height, THEME["panel_bg"])
        line(px, 0, px, self.height, THEME["panel_divider"], 2)

        fill(*self.stats_button, THEME["card_border"])
        self._label("stats", "Statistics", px + 168, self.height - 28, 10,
                    THEME["accent_mint"], bold=True, anchor_x="center")
        # Header title
        self._label("app_title", "EVOLUTION", card_x, self.height - 28, 13, THEME["text_primary"], bold=True)
        line(card_x, self.height - 46, self.width - pad, self.height - 46, THEME["panel_divider"], 1)

        # Status pill + Settings button row
        pill_y = self.height - 84
        pill_w, pill_h = 94, 30
        if self.paused:
            pill_bg = THEME["accent_amber_dim"]
            pill_fg = THEME["accent_amber"]
            status_text = "PAUSED"
        else:
            pill_bg = THEME["accent_mint_dim"]
            pill_fg = THEME["accent_mint"]
            status_text = "RUNNING"
        fill(card_x, pill_y, pill_w, pill_h, pill_bg)
        outline(card_x, pill_y, pill_w, pill_h, pill_fg, 1)
        self.shapes.discs([(card_x + 14, pill_y + pill_h * 0.5)], ((3.5, pill_fg),))
        self._label("state", status_text, card_x + 25, pill_y + pill_h * 0.5, 9, pill_fg, bold=True)

        bx, by, bw, bh = self.settings_button
        btn_bg = THEME["button_hover_bg"] if self._settings_hovered else THEME["button_bg"]
        btn_border = THEME["input_hover_border"] if self._settings_hovered else THEME["card_border"]
        fill(bx, by, bw, bh, btn_bg)
        outline(bx, by, bw, bh, btn_border, 1)
        self._label("settings", "Settings", bx + bw * 0.5, by + bh * 0.5, 10, THEME["text_primary"], bold=True, anchor_x="center")

        self._draw_footer()
        if self.inspector.uid:
            self.inspector.draw(self)
            self.shapes.draw()
            return

        # Simulation clock
        seconds = self.elapsed_ticks // self.world.ticks_per_second
        hours, remainder = divmod(seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        clock = f"{hours:02}:{minutes:02}:{seconds:02}"

        actual = (
            "0x"
            if self.paused
            else ("..." if self.actual_speed is None else f"{self.actual_speed:.2f}x")
        )

        # Metric cards
        top_cursor = self.height - 102
        compact = self.height < 860
        card_gap = 8 if not compact else 7
        metric_h = 62 if not compact else 54
        speed_h = 78 if not compact else 68
        # Shortcut hints stay visible whenever the fixed cards leave room for them.
        floor = self.FOOTER_TOP + 8
        core = 3*(metric_h+card_gap) + speed_h + card_gap
        # The evolution figures and colour legend come before the shortcut hints.
        vitals_step = 18 if not compact else 16
        vitals_h = 5*vitals_step + 14
        hints = top_cursor - core - floor >= 106 + vitals_h + card_gap + 60
        if hints:
            floor += 106

        metrics = (
            ("POPULATION", f"{len(self.world.organisms):,}", THEME["text_primary"]),
            ("FOOD AVAILABLE", f"{len(self.world.food):,}", THEME["accent_mint"]),
            ("SIMULATION TIME", clock, THEME["text_primary"]),
        )
        for i, (title, value, val_color) in enumerate(metrics):
            cy = top_cursor - metric_h
            fill(card_x, cy, card_w, metric_h, THEME["card_bg"])
            outline(card_x, cy, card_w, metric_h, THEME["card_border"], 1)
            self._label(("m_lbl", i), title, card_x + 12, cy + metric_h - 17, 9, THEME["text_muted"], bold=True)
            self._label(("m_val", i), value, card_x + 12, cy + 23 if not compact else cy + 18, 19 if not compact else 16, val_color, bold=True)
            top_cursor = cy - card_gap

        # Speed card (Target + Measured)
        cy = top_cursor - speed_h
        fill(card_x, cy, card_w, speed_h, THEME["card_bg"])
        outline(card_x, cy, card_w, speed_h, THEME["card_border"], 1)
        self._label("spd_lbl", "TARGET SPEED", card_x + 12, cy + speed_h - 17, 9, THEME["text_muted"], bold=True)
        self._label("spd_val", f"{self.speed:g}x", card_x + 12, cy + 39 if not compact else cy + 32, 19 if not compact else 16, THEME["accent_cyan"], bold=True)
        self._label("actual", f"Measured   {actual}", card_x + 12, cy + 15 if not compact else cy + 12, 10, THEME["text_muted"])
        top_cursor = cy - card_gap

        # Rates come from the 5 s history samples: simulated time, last full minute.
        population = self.world.organisms
        history, survey = self.world.history, self.world.survey
        row = history.rows[-1]
        def rate(value):
            return f"{value:,}" if population and value is not None else "—"
        records = self.world.lineage.records
        generation = (f"{sum(records[o.uid].generation for o in population) / len(population):.1f}"
                      if population else "—")
        vitals = (("Births / min", rate(row[3])), ("Deaths / min", rate(row[4])),
                  ("Mean generation", generation),
                  ("Species", f"{survey.total:,}"),
                  ("Candidate groups", f"{len(survey.rows) - survey.total:,}"))
        step = vitals_step
        if top_cursor - vitals_h >= floor:
            bottom = top_cursor - vitals_h
            fill(card_x, bottom, card_w, vitals_h, THEME["card_bg"])
            outline(card_x, bottom, card_w, vitals_h, THEME["card_border"], 1)
            for i, (name, value) in enumerate(vitals):
                y = top_cursor - 7 - step*(i+.5)
                self._label(("vital", i), name, card_x + 12, y, 10, THEME["text_secondary"])
                self._label(("vital_value", i), value, card_x + card_w - 12, y, 10,
                            THEME["text_primary"], bold=True, anchor_x="right")
            top_cursor = bottom - card_gap

        # Creature colour blends inherited swimming and water oxygen uptake.
        if top_cursor - 52 >= floor:
            self._label("colour_title", "COLOUR = HABITAT TRAITS", card_x, top_cursor-7,
                        9, THEME["text_muted"], bold=True)
            top_cursor -= 20
            for i in range(32):
                fill(card_x + i*card_w/32, top_cursor-13, card_w/32+0.5, 7,
                     PALETTE[round(i*100/31)])
            for i, (name, anchor) in enumerate((("Land", "left"), ("Mixed", "center"), ("Water", "right"))):
                self._label(("phenotype", i), name, card_x + i*card_w/2, top_cursor-27,
                            9, THEME["text_secondary"], anchor_x=anchor)
            top_cursor -= 40

        # Compact Camera Zoom card
        zoom_h = 40 if not compact else 36
        if top_cursor - zoom_h >= floor:
            cy = top_cursor - zoom_h
            fill(card_x, cy, card_w, zoom_h, THEME["card_bg"])
            outline(card_x, cy, card_w, zoom_h, THEME["card_border"], 1)
            self._label("cam_lbl", "CAMERA ZOOM", card_x + 12, cy + zoom_h * 0.5, 9, THEME["text_muted"], bold=True)
            self._label("cam_val", f"{self.camera_ctrl.zoom:.2f}x", card_x + card_w - 12, cy + zoom_h * 0.5, 11, THEME["text_primary"], bold=True, anchor_x="right")
            top_cursor = cy - card_gap
        # Bottom controls legend
        if hints:
            legend_top = floor - 22
            line(card_x, legend_top + 12, self.width - pad, legend_top + 12, THEME["panel_divider"], 1)
            for idx, (key_txt, desc_txt) in enumerate(HINTS):
                hy = legend_top - idx * 18
                self._label(("hk", idx), key_txt, card_x, hy, 9, THEME["text_secondary"], bold=True)
                self._label(("hd", idx), desc_txt, card_x + 82, hy, 9, THEME["text_muted"])
        self.shapes.draw()

    def _draw_footer(self):
        for name, rect, caption, background, ink in self.footer_buttons():
            x, y, width, height = rect
            self.shapes.rect(*rect, background)
            border = THEME["input_hover_border"] if self._hover_button == name else THEME["card_border"]
            self.shapes.outline(*rect, border)
            self._label(("footer", name), caption, x + width/2, y + height/2, 9, ink, bold=True, anchor_x="center")

    def on_draw(self):
        if self.help_open:
            self._arrows.clear()
            self.ui_camera.use()
            self.clear(color=THEME["bg_clear"])
            self.help.draw(self.width, self.height)
            return
        if self.browser:
            self._arrows.clear()
            self.clear(color=THEME["bg_clear"])
            self.ui_camera.use()
            self.browser.draw()
            return
        self._draw_scene()
        noticing = perf_counter() < self.notice_until
        if self.hourly.due is not None and not self.editor and not self.stats.open:
            self.ui_camera.use()
            x = self.width-self.PANEL-238
            y = 56 if noticing else 12  # Clear of the notice bar on narrow windows.
            arcade.draw_lbwh_rectangle_filled(x,y,226,30,THEME["card_bg"])
            self._label("hourly",self.hourly.label(perf_counter()),x+10,y+15,10,
                        THEME["accent_coral" if self.hourly.failed else "accent_mint"],True)
        if noticing and not self.editor:  # Settings has its own footer and buttons there.
            self.ui_camera.use()
            # Never cover the sidebar and its buttons.
            room = self.width if self.editor or self.stats.open or self.fast_view else self.width-self.PANEL
            arcade.draw_lbwh_rectangle_filled(12, 10, min(room-24, 700), 40, THEME["card_bg"])
            self._label("notice", self.notice, 24, 30, 11, THEME["accent_mint"], True)

    def _draw_fast_view(self):
        self.ui_camera.use()
        w = self.world
        x,y = self.width/2,self.height/2
        seconds = w.history.tick//w.ticks_per_second
        measured = "Paused" if self.paused else ("Measuring..." if self.actual_speed is None
                    else f"{self.actual_speed:.2f}x measured")
        rows = (
            (128, "FAST FORWARD   /   " + ("PAUSED" if self.paused else "RUNNING"), 13, "accent_mint"),
            (67, f"{len(w.organisms):,} alive", 32, "text_primary"),
            (15, f"{len(w.food):,} food     /     {seconds//3600:02}:{seconds//60%60:02}:{seconds%60:02} simulated", 15, "text_secondary"),
            (-42, f"{measured}     /     {self.speed:g}x target", 18, "accent_cyan"),
            (-120, "F8   Return to map      Space   Pause / resume      Shift + ↑ ↓   Speed", 12, "text_secondary"),
            (-150, "Tab   Statistics      F5   Quick save      F6   Named save      F1   Controls", 11, "text_muted"),
        )
        for offset,text,size,colour in rows:
            self._label(("fast",offset),text,x,y+offset,size,THEME[colour],offset>30,anchor_x="center")

    def _draw_scene(self):
        self.clear(color=THEME["bg_clear"])
        if self.editor or self.stats.open or self.fast_view:
            self._arrows.clear()
        if self.editor:
            self.ui_camera.use()
            self.editor.draw()
            return

        if self.stats.open:
            self.ui_camera.use()
            self.stats.draw()
            return

        if self.fast_view:
            self._draw_fast_view()
            return
        self._pan_keys()
        self.inspector.centre(self)
        self._world_view_bounds = view = self._visible_bounds()
        def shown(x, y):
            return view is None or (view[0] <= x <= view[2] and view[1] <= y <= view[3])
        # World pass
        self.camera_ctrl.apply_to(self.world_camera)
        self.world_camera.use()
        sun = self.world.daylight
        if sun and self.heatmap:
            self._ensure_background_sprite()
        self._draw_background_layer()
        if sun and not self.heatmap:
            self._sky_tint(sun)
        self._draw_food_layer()
        if self.world.web:
            self.shapes.discs(np.array([(b.x, b.y) for b in self.world.web.remains if shown(b.x, b.y)], 'f4'),
                              ((3.5, (65, 16, 43)), (2.4, (255, 115, 160))))
            self.shapes.draw()
        self._draw_organism_layer()
        if self.world.rest:
            # Seven sides, as arcade chose for this size.
            self.shapes.rings(np.array([(o.x, o.y) for o in self.world.organisms
                                        if o.sleeping and shown(o.x, o.y)], 'f4'), 7, (203, 178, 255), 1.3, 7)
            self.shapes.draw()
        self._draw_world_overlay()

        # Screen-space UI pass
        self.ui_camera.use()
        if self.heatmap:
            fill = arcade.draw_lbwh_rectangle_filled
            fill(12, self.height-62, 354, 50, THEME["card_bg"])
            for i, (value, color) in enumerate(zip(TEMPERATURES, HEAT_COLORS)):
                x = 21 + i*56
                fill(x, self.height-32, 56, 12, color)
                self._label(("degrees", i), f"{value}°C", x+28, self.height-46, 9,
                            THEME["text_primary"], anchor_x="center")
        if sun:
            self._solar_panel(sun)
        self.inspector.mark(self)
        # One draw for the sidebar glyphs. Hide rows left behind by a panel
        # switch or a collapsed section, keeping their cached layouts reusable.
        self._sidebar_next = set()
        try:
            self._draw_panel()
            for key in self._sidebar_active - self._sidebar_next:
                self.labels[key].visible = False
            for key in self._sidebar_next - self._sidebar_active:
                self.labels[key].visible = True
            self._sidebar_active = self._sidebar_next
            self._sidebar_batch.draw()
        finally:
            self._sidebar_next = None
