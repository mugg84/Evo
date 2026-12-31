"""Standalone Phase 2 visual asset demonstration for Evolution.

Displays all Phase 2 graphical assets independently of the main simulation:
- 3 food types ("algae", "fruit", "fungi") identified via `.kind`
- 3 organism morphologies ("herbivore", "omnivore", "predator") with energy nuclei
- 4 terrain types (Open ground, Water with ripples, Sand, Rock) from a deterministic seed
- Optional rainfall effect with water-surface disturbances

Run from the project root:
    uv run python demo_phase2.py [--seed 4201]

Controls:
    Space          Pause / resume animation
    W              Toggle rain on / off
    [ / ]          Decrease / increase rain intensity
    T              Toggle terrain vs neutral open-ground substrate
    N              Cycle deterministic terrain seed (+1)
    Mouse Wheel    Zoom centred on cursor
    Click + Drag   Pan camera
    C              Reset camera
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import math

import arcade
import numpy as np

from graphics.terrain import TerrainRenderer, TerrainType, generate_demo_terrain_map
from graphics.visuals import (
    AssetLibrary,
    OrganismMotionTracker,
    OrganismVisualTraits,
    THEME,
    WorldCameraController,
    food_variant_index,
    resolve_food_kind,
    resolve_organism_visuals,
)
from graphics.weather import RainEffect


@dataclass(slots=True)
class DemoFood:
    x: float
    y: float
    kind: str


@dataclass(slots=True)
class DemoOrganism:
    x: float
    y: float
    heading: float
    energy: float
    speed: float
    turn_rate: float
    visual_traits: OrganismVisualTraits


class Phase2DemoWindow(arcade.Window):
    PANEL = 230
    WORLD_W = 1200
    WORLD_H = 800
    MAX_ENERGY = 200.0
    MAX_SPEED = 60.0
    FOOD_SPRITE_SCALE = 0.52
    ORGANISM_SPRITE_SCALE = 0.34
    NUCLEUS_SPRITE_SCALE = 0.24
    NUCLEUS_FORWARD_OFFSET = 2.6

    def __init__(self, terrain_seed: int = 4201):
        super().__init__(
            self.WORLD_W + self.PANEL,
            self.WORLD_H,
            "Evolution — Phase 2 Visual Asset Demo",
            draw_rate=1.0 / 60.0,
            update_rate=1.0 / 60.0,
            center_window=True,
        )
        self.terrain_seed = int(terrain_seed)
        self.paused = False
        self.show_terrain = True
        self._panning = False
        self.labels: dict[object, arcade.Text] = {}

        # Cameras
        self.world_camera = arcade.Camera2D()
        self.ui_camera = arcade.Camera2D()
        self.camera_ctrl = WorldCameraController(
            self.WORLD_W, self.WORLD_H, self.width, self.height, self.PANEL
        )

        # Graphical modules
        self.assets = AssetLibrary(arcade)
        self.terrain_renderer = TerrainRenderer(arcade, ripple_fps=5.0)
        self.rain = RainEffect(arcade, self.WORLD_W, self.WORLD_H, enabled=False, intensity=0.65)
        self.motion_tracker = OrganismMotionTracker(seed=7919)

        # Sprite pools
        self._bg_sprites = arcade.SpriteList()
        self._food_sprites = arcade.SpriteList()
        self._org_body_sprites = arcade.SpriteList()
        self._org_core_sprites = arcade.SpriteList()

        bg_tex = self.assets.background_texture(self.WORLD_W, self.WORLD_H)
        bg = arcade.Sprite(bg_tex)
        bg.center_x = self.WORLD_W * 0.5
        bg.center_y = self.WORLD_H * 0.5
        bg.width = self.WORLD_W
        bg.height = self.WORLD_H
        self._bg_sprites.append(bg)

        self.terrain_map: np.ndarray | None = None
        self.food: list[DemoFood] = []
        self.organisms: list[DemoOrganism] = []
        self._build_scene(self.terrain_seed)

    def _build_scene(self, seed: int) -> None:
        self.terrain_seed = int(seed)
        self.terrain_map = generate_demo_terrain_map(cols=36, rows=24, seed=self.terrain_seed)
        self.terrain_renderer.set_terrain_map(
            self.terrain_map,
            self.WORLD_W,
            self.WORLD_H,
            seed=104729 + self.terrain_seed,
            origin="bottom",
        )
        self.motion_tracker.clear()

        rng = np.random.default_rng(self.terrain_seed + 55)
        rows, cols = self.terrain_map.shape

        def is_rock(wx: float, wy: float) -> bool:
            c = min(cols - 1, max(0, int(wx / self.WORLD_W * cols)))
            r = min(rows - 1, max(0, int(wy / self.WORLD_H * rows)))
            return self.terrain_map[r, c] == TerrainType.ROCK

        # Spawn 3 food types using `.kind` ("algae", "fruit", "fungi")
        self.food = []
        for kind in ("algae", "fruit", "fungi"):
            placed = 0
            while placed < 85:
                fx = float(rng.uniform(24.0, self.WORLD_W - 24.0))
                fy = float(rng.uniform(24.0, self.WORLD_H - 24.0))
                if is_rock(fx, fy):
                    continue
                self.food.append(DemoFood(fx, fy, kind))
                placed += 1

        # Spawn 3 organism morphologies with varied energy tiers & subtle scale variation
        self.organisms = []
        specs = (("herbivore", 32), ("omnivore", 24), ("predator", 20))
        for shape_id, count in specs:
            placed = 0
            while placed < count:
                ox = float(rng.uniform(40.0, self.WORLD_W - 40.0))
                oy = float(rng.uniform(40.0, self.WORLD_H - 40.0))
                if is_rock(ox, oy):
                    continue
                heading = float(rng.uniform(0.0, math.tau))
                energy = float(rng.choice([170.0, 140.0, 72.0, 26.0], p=[0.45, 0.25, 0.20, 0.10]))
                speed = float(rng.uniform(18.0, self.MAX_SPEED))
                turn_rate = float(rng.uniform(-0.8, 0.8))
                scale = float(rng.uniform(0.92, 1.12))
                traits = OrganismVisualTraits(shape_id=shape_id, scale=scale, base_color=None)
                self.organisms.append(DemoOrganism(ox, oy, heading, energy, speed, turn_rate, traits))
                placed += 1

    def on_mouse_press(self, x, y, button, modifiers):
        if button in (
            arcade.MOUSE_BUTTON_LEFT,
            arcade.MOUSE_BUTTON_MIDDLE,
            arcade.MOUSE_BUTTON_RIGHT,
        ) and self.camera_ctrl.is_in_world_view(x, y):
            self._panning = True

    def on_mouse_drag(self, x, y, dx, dy, buttons, modifiers):
        if self._panning:
            self.camera_ctrl.pan(dx, dy)

    def on_mouse_release(self, x, y, button, modifiers):
        self._panning = False

    def on_mouse_scroll(self, x, y, scroll_x, scroll_y):
        self.camera_ctrl.zoom_at(x, y, scroll_y)

    def on_key_press(self, symbol, modifiers):
        if symbol == arcade.key.SPACE:
            self.paused = not self.paused
        elif symbol == arcade.key.C:
            self.camera_ctrl.reset()
        elif symbol == arcade.key.W:
            self.rain.toggle()
        elif symbol == arcade.key.BRACKETLEFT:
            self.rain.intensity = max(0.0, round(self.rain.intensity - 0.1, 2))
        elif symbol == arcade.key.BRACKETRIGHT:
            self.rain.intensity = min(1.0, round(self.rain.intensity + 0.1, 2))
        elif symbol == arcade.key.T:
            self.show_terrain = not self.show_terrain
        elif symbol == arcade.key.N:
            self._build_scene(self.terrain_seed + 1)

    def on_update(self, delta_time: float):
        if self.paused:
            return
        dt = min(0.05, delta_time)

        # Simple visual-only steering so organisms swim smoothly around the demo canvas
        self.motion_tracker.snapshot_positions(self.organisms)
        rows, cols = self.terrain_map.shape
        for org in self.organisms:
            org.heading = (org.heading + org.turn_rate * dt) % math.tau
            nx = (org.x + math.cos(org.heading) * org.speed * dt) % self.WORLD_W
            ny = (org.y + math.sin(org.heading) * org.speed * dt) % self.WORLD_H
            if self.show_terrain:
                c = min(cols - 1, max(0, int(nx / self.WORLD_W * cols)))
                r = min(rows - 1, max(0, int(ny / self.WORLD_H * rows)))
                if self.terrain_map[r, c] == TerrainType.ROCK:
                    org.heading = (org.heading + math.pi * 0.75) % math.tau
                    continue
            org.x, org.y = nx, ny

        self.motion_tracker.sample_step_speeds(
            self.organisms, self.WORLD_W, self.WORLD_H, self.MAX_SPEED, max(1e-4, dt)
        )
        self.motion_tracker.advance_phases(self.organisms, dt)

        if self.show_terrain:
            self.terrain_renderer.update(dt)
        self.rain.update(dt, water_mask=self.terrain_renderer.water_mask if self.show_terrain else None)

    def _sync_pool(self, sprite_list: arcade.SpriteList, count: int, default_tex) -> None:
        current = len(sprite_list)
        if current < count:
            for _ in range(count - current):
                sprite_list.append(arcade.Sprite(default_tex))
        elif current > count:
            for _ in range(current - count):
                sprite_list.pop()

    def _draw_food(self) -> None:
        if not self.food:
            return
        default_tex = self.assets.food_textures("algae")[0]
        self._sync_pool(self._food_sprites, len(self.food), default_tex)
        for sprite, item in zip(self._food_sprites, self.food):
            textures = self.assets.food_textures(resolve_food_kind(item))
            sprite.center_x = item.x
            sprite.center_y = item.y
            sprite.scale = self.FOOD_SPRITE_SCALE
            sprite.texture = textures[food_variant_index(item.x, item.y, len(textures))]
        self._food_sprites.draw()

    def _draw_organisms(self) -> None:
        if not self.organisms:
            return
        default_tex = self.assets.organism_frames("herbivore")[0]
        nuc_tex = self.assets.nucleus_texture()
        self._sync_pool(self._org_body_sprites, len(self.organisms), default_tex)
        self._sync_pool(self._org_core_sprites, len(self.organisms), nuc_tex)

        for body_sp, core_sp, org in zip(self._org_body_sprites, self._org_core_sprites, self.organisms):
            traits, e_rgb, e_frac = resolve_organism_visuals(org, self.MAX_ENERGY)
            frames = self.assets.organism_frames(traits.shape_id)
            phase = self.motion_tracker.phase_of(org)
            frame_idx = int(phase * len(frames)) % len(frames)

            body_sp.center_x = org.x
            body_sp.center_y = org.y
            body_sp.angle = -math.degrees(org.heading)
            body_sp.scale = self.ORGANISM_SPRITE_SCALE * traits.scale
            body_sp.texture = frames[frame_idx]
            body_rgb = traits.base_color if traits.base_color is not None else e_rgb
            body_sp.color = (body_rgb[0], body_rgb[1], body_rgb[2], 245)

            off = self.NUCLEUS_FORWARD_OFFSET * traits.scale
            core_sp.center_x = org.x + math.cos(org.heading) * off
            core_sp.center_y = org.y + math.sin(org.heading) * off
            core_sp.scale = self.NUCLEUS_SPRITE_SCALE * traits.scale * (0.76 + 0.34 * max(0.0, min(1.0, e_frac)))
            core_sp.color = (
                min(255, e_rgb[0] + 28),
                min(255, e_rgb[1] + 28),
                min(255, e_rgb[2] + 28),
                235,
            )

        self._org_body_sprites.draw()
        self._org_core_sprites.draw()

    def _label(self, key, value, x, y, size, color, bold=False, anchor_x="left"):
        if key not in self.labels:
            self.labels[key] = arcade.Text(
                value, x, y, color, size,
                anchor_x=anchor_x, anchor_y="center", bold=bold, font_name="Arial",
            )
        lbl = self.labels[key]
        if lbl.text != value:
            lbl.text = value
        if lbl.color != color:
            lbl.color = color
        lbl.x, lbl.y = x, y
        lbl.draw()

    def _draw_panel(self) -> None:
        px = self.width - self.PANEL
        pad = 18
        cx = px + pad
        cw = self.PANEL - 2 * pad
        fill = arcade.draw_lbwh_rectangle_filled
        outline = arcade.draw_lbwh_rectangle_outline

        fill(px, 0, self.PANEL, self.height, THEME["panel_bg"])
        arcade.draw_line(px, 0, px, self.height, THEME["panel_divider"], 2)
        self._label("title", "PHASE 2 DEMO", cx, self.height - 28, 14, THEME["text_primary"], bold=True)
        arcade.draw_line(cx, self.height - 46, self.width - pad, self.height - 46, THEME["panel_divider"], 1)

        cards = [
            ("TERRAIN", "Enabled" if self.show_terrain else "Neutral BG", THEME["accent_mint"] if self.show_terrain else THEME["text_muted"]),
            ("TERRAIN SEED", str(self.terrain_seed), THEME["text_primary"]),
            ("RAIN EFFECT", f"ON ({int(self.rain.intensity * 100)}%)" if self.rain.enabled else "OFF", THEME["accent_cyan"] if self.rain.enabled else THEME["text_muted"]),
            ("CAMERA ZOOM", f"{self.camera_ctrl.zoom:.2f}x", THEME["text_primary"]),
            ("STATUS", "PAUSED" if self.paused else "RUNNING", THEME["accent_amber"] if self.paused else THEME["accent_mint"]),
        ]
        top = self.height - 64
        for i, (k, v, col) in enumerate(cards):
            cy = top - 56
            fill(cx, cy, cw, 56, THEME["card_bg"])
            outline(cx, cy, cw, 56, THEME["card_border"], 1)
            self._label(("ck", i), k, cx + 12, cy + 40, 9, THEME["text_muted"], bold=True)
            self._label(("cv", i), v, cx + 12, cy + 19, 14, col, bold=True)
            top = cy - 10

        hints = (
            ("Space", "Pause / resume"),
            ("W", "Toggle rain"),
            ("[ / ]", "Rain intensity"),
            ("T", "Toggle terrain"),
            ("N", "Next terrain seed"),
            ("Wheel/Drag", "Zoom / pan"),
            ("C", "Reset camera"),
        )
        legend_top = 174
        arcade.draw_line(cx, legend_top + 14, self.width - pad, legend_top + 14, THEME["panel_divider"], 1)
        for i, (k, desc) in enumerate(hints):
            hy = legend_top - i * 22
            self._label(("hk", i), k, cx, hy, 9, THEME["text_secondary"], bold=True)
            self._label(("hd", i), desc, cx + 78, hy, 9, THEME["text_muted"])

    def on_draw(self):
        self.clear(color=THEME["bg_clear"])
        self.camera_ctrl.apply_to(self.world_camera)
        self.world_camera.use()
        if self.show_terrain:
            self.terrain_renderer.draw()
        else:
            self._bg_sprites.draw()
        self._draw_food()
        self._draw_organisms()
        self.rain.draw()
        arcade.draw_lbwh_rectangle_outline(0, 0, self.WORLD_W, self.WORLD_H, THEME["world_border"], 1)

        self.ui_camera.use()
        self._draw_panel()


def main():
    parser = argparse.ArgumentParser(description="Evolution Phase 2 standalone visual asset demo.")
    parser.add_argument("--seed", type=int, default=4201, help="Deterministic terrain seed.")
    args = parser.parse_args()
    Phase2DemoWindow(terrain_seed=args.seed).run()


if __name__ == "__main__":
    main()
