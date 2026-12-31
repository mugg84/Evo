"""Optional graphical weather effects (rain streaks and water-surface disturbances).

Strictly visual: uses an independent RNG and has zero effect on simulation state.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(slots=True)
class _SplashRipple:
    x: float
    y: float
    age: float
    lifetime: float
    max_radius: float


class RainEffect:
    """Lightweight, independently switchable rainfall overlay for Arcade 3.3.3.

    Features:
    - Subtle angled rainfall streaks rendered in a single batched draw_lines() call.
    - Expanding concentric water-surface disturbances spawned only over water pixels.
    - Configurable intensity in [0.0, 1.0].
    """

    def __init__(
        self,
        arcade_module,
        world_width: float,
        world_height: float,
        *,
        enabled: bool = False,
        intensity: float = 0.65,
        seed: int = 9001,
    ):
        self._arcade = arcade_module
        self.world_width = float(world_width)
        self.world_height = float(world_height)
        self.enabled = bool(enabled)
        self._intensity = max(0.0, min(1.0, float(intensity)))
        self._rng = np.random.default_rng(seed)

        self._max_drops = 240
        self._drop_x = self._rng.uniform(0.0, self.world_width, self._max_drops).astype(np.float32)
        self._drop_y = self._rng.uniform(0.0, self.world_height, self._max_drops).astype(np.float32)
        self._drop_speed = self._rng.uniform(220.0, 340.0, self._max_drops).astype(np.float32)
        self._drop_len = self._rng.uniform(14.0, 26.0, self._max_drops).astype(np.float32)

        self._ripples: list[_SplashRipple] = []
        self._ripple_spawn_credit = 0.0

        # Cached water pixel coordinates for O(1) water-ripple spawning
        self._water_mask_id: int | None = None
        self._water_xs: np.ndarray | None = None
        self._water_ys: np.ndarray | None = None

    @property
    def intensity(self) -> float:
        return self._intensity

    @intensity.setter
    def intensity(self, value: float) -> None:
        self._intensity = max(0.0, min(1.0, float(value)))

    def toggle(self) -> bool:
        self.enabled = not self.enabled
        return self.enabled

    def set_world_size(self, width: float, height: float) -> None:
        self.world_width = float(width)
        self.world_height = float(height)
        self._drop_x = self._rng.uniform(0.0, self.world_width, self._max_drops).astype(np.float32)
        self._drop_y = self._rng.uniform(0.0, self.world_height, self._max_drops).astype(np.float32)
        self._ripples.clear()

    def _sync_water_mask(self, water_mask: np.ndarray | None) -> None:
        if water_mask is None:
            self._water_mask_id = None
            self._water_xs = None
            self._water_ys = None
            return
        mid = id(water_mask)
        if mid == self._water_mask_id:
            return
        ys, xs = np.nonzero(water_mask)
        self._water_xs = xs.astype(np.float32)
        self._water_ys = ys.astype(np.float32)
        self._water_mask_id = mid

    def update(self, delta_time: float, water_mask: np.ndarray | None = None) -> None:
        """Advance rainfall streaks and water-surface disturbance rings."""
        if not self.enabled or self._intensity <= 0.0:
            return

        dt = min(0.1, max(0.0, float(delta_time)))
        active = max(1, int(self._max_drops * self._intensity))

        # Subtle diagonal drift (-x, -y in Arcade world coordinates where +y is up)
        vx_ratio = -0.24
        self._drop_x[:active] = (self._drop_x[:active] + self._drop_speed[:active] * vx_ratio * dt) % self.world_width
        self._drop_y[:active] = (self._drop_y[:active] - self._drop_speed[:active] * dt) % self.world_height

        # Advance existing water ripples
        kept: list[_SplashRipple] = []
        for rip in self._ripples:
            rip.age += dt
            if rip.age < rip.lifetime:
                kept.append(rip)
        self._ripples = kept

        # Spawn new water-surface ripples strictly over water
        self._sync_water_mask(water_mask)
        if self._water_xs is not None and len(self._water_xs) > 0:
            spawn_rate = 32.0 * self._intensity
            self._ripple_spawn_credit += spawn_rate * dt
            count = int(self._ripple_spawn_credit)
            self._ripple_spawn_credit -= count
            max_ripples = int(60 * self._intensity) + 4
            if count > 0 and len(self._ripples) < max_ripples:
                to_spawn = min(count, max_ripples - len(self._ripples))
                picks = self._rng.integers(0, len(self._water_xs), size=to_spawn)
                for idx in picks:
                    self._ripples.append(
                        _SplashRipple(
                            x=float(self._water_xs[idx]),
                            y=float(self._water_ys[idx]),
                            age=0.0,
                            lifetime=float(self._rng.uniform(0.55, 0.95)),
                            max_radius=float(self._rng.uniform(9.0, 16.0)),
                        )
                    )

    def draw(self) -> None:
        """Render rainfall streaks and water-surface disturbance rings under world_camera."""
        if not self.enabled or self._intensity <= 0.0:
            return

        arcade = self._arcade

        # 1. Water-surface concentric disturbances
        for rip in self._ripples:
            t = rip.age / rip.lifetime
            rad = 2.5 + t * rip.max_radius
            alpha = int((1.0 - t) * 110.0 * self._intensity)
            if alpha > 6:
                arcade.draw_circle_outline(rip.x, rip.y, rad, (145, 208, 245, alpha), border_width=1)
                if t > 0.22:
                    alpha2 = int((1.0 - t) * 65.0 * self._intensity)
                    if alpha2 > 6:
                        arcade.draw_circle_outline(
                            rip.x, rip.y, rad * 0.56, (175, 225, 255, alpha2), border_width=1
                        )

        # 2. Batched rainfall streaks (single draw_lines call)
        active = max(1, int(self._max_drops * self._intensity))
        xs = self._drop_x[:active]
        ys = self._drop_y[:active]
        lens = self._drop_len[:active]
        dx = -0.24 * lens
        dy = -lens

        points = []
        for x0, y0, ox, oy in zip(xs.tolist(), ys.tolist(), dx.tolist(), dy.tolist()):
            points.append((x0, y0))
            points.append((x0 + ox, y0 + oy))

        streak_alpha = int(30 + 36 * self._intensity)
        arcade.draw_lines(points, (175, 218, 242, streak_alpha), line_width=1)
