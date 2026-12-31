"""Environmental terrain textures and rendering for Evolution.

Accepts externally supplied 2D integer terrain maps while keeping visual boundaries
tightly aligned with physical terrain cells and avoiding square-grid artifacts.
All procedural generation is cached; per-frame rendering draws only 2 GPU quads.
"""
from __future__ import annotations

from enum import IntEnum
import math

import numpy as np
from PIL import Image


class TerrainType(IntEnum):
    OPEN_GROUND = 0
    WATER = 1
    SAND = 2
    ROCK = 3


def _upsample_noise(
    rng: np.random.Generator, grid_w: int, grid_h: int, width: int, height: int
) -> np.ndarray:
    coarse = rng.random((grid_h, grid_w), dtype=np.float32)
    img = Image.fromarray((coarse * 255.0).astype(np.uint8), mode="L")
    up = img.resize((width, height), Image.Resampling.BICUBIC)
    return np.asarray(up, dtype=np.float32) / 255.0


def generate_demo_terrain_map(
    cols: int = 36, rows: int = 24, seed: int = 4201
) -> np.ndarray:
    """Generate a deterministic demonstration terrain map (row 0 = bottom, y = 0).

    Values follow TerrainType: 0=OPEN_GROUND, 1=WATER, 2=SAND, 3=ROCK.
    """
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[:rows, :cols].astype(np.float32)
    nx = xx / max(1, cols - 1)
    ny = yy / max(1, rows - 1)

    tmap = np.zeros((rows, cols), dtype=np.uint8)

    # Seeded organic offsets so different seeds yield distinct deterministic maps
    wx1 = float(rng.uniform(0.24, 0.38))
    wy1 = float(rng.uniform(0.42, 0.62))
    wx2 = wx1 + float(rng.uniform(0.12, 0.22))
    wy2 = wy1 - float(rng.uniform(0.12, 0.22))

    d_water = ((nx - wx1) / 0.23) ** 2 + ((ny - wy1) / 0.28) ** 2
    d_water2 = ((nx - wx2) / 0.16) ** 2 + ((ny - wy2) / 0.18) ** 2
    water_field = np.minimum(d_water, d_water2)
    tmap[water_field < 0.72] = TerrainType.WATER

    # Sand shoreline + secondary sandy patch
    tmap[(water_field >= 0.72) & (water_field < 1.15)] = TerrainType.SAND
    sx = float(rng.uniform(0.65, 0.80))
    sy = float(rng.uniform(0.18, 0.35))
    d_sand2 = ((nx - sx) / 0.21) ** 2 + ((ny - sy) / 0.18) ** 2
    tmap[d_sand2 < 0.82] = TerrainType.SAND

    # Three irregular rock outcrops
    rx1, ry1 = float(rng.uniform(0.72, 0.84)), float(rng.uniform(0.66, 0.80))
    rx2, ry2 = float(rng.uniform(0.12, 0.22)), float(rng.uniform(0.14, 0.26))
    rx3, ry3 = float(rng.uniform(0.50, 0.60)), float(rng.uniform(0.62, 0.74))
    r1 = ((nx - rx1) / 0.13) ** 2 + ((ny - ry1) / 0.16) ** 2
    r2 = ((nx - rx2) / 0.10) ** 2 + ((ny - ry2) / 0.12) ** 2
    r3 = ((nx - rx3) / 0.07) ** 2 + ((ny - ry3) / 0.08) ** 2
    tmap[(r1 < 0.74) | (r2 < 0.72) | (r3 < 0.72)] = TerrainType.ROCK

    return tmap


def bake_terrain_assets(
    terrain_map: np.ndarray,
    width: int,
    height: int,
    seed: int = 104729,
    ripple_frames: int = 8,
    max_warp_cells: float = 0.25,
    origin: str = "bottom",
) -> tuple[Image.Image, list[Image.Image], np.ndarray]:
    """Bake a base terrain RGBA image, animated water-ripple overlays, and world water mask.

    Parameters
    ----------
    terrain_map : np.ndarray
        2D integer array of shape (rows, cols) with TerrainType values (0..3).
    width, height : int
        Output world pixel dimensions.
    seed : int
        Independent visual RNG seed for surface texture and grain.
    ripple_frames : int
        Number of pre-baked translucent water-ripple overlay frames.
    max_warp_cells : float
        Maximum boundary warp amplitude as a fraction of one terrain cell (clamped to <=0.35)
        so visual boundaries stay faithful to physical terrain cells without grid artifacts.
    origin : {"bottom", "top"}
        "bottom" (default) maps terrain_map[0, :] to world y=0 (Arcade convention).

    Returns
    -------
    base_image : PIL.Image.Image (RGBA, width x height)
    ripple_images : list[PIL.Image.Image] (RGBA, width x height)
    water_mask_world : np.ndarray (bool, shape (height, width), row 0 = world y=0)
    """
    tmap = np.asarray(terrain_map, dtype=np.uint8)
    if tmap.ndim != 2:
        raise ValueError("terrain_map must be a 2D integer array of shape (rows, cols).")
    rows, cols = tmap.shape

    # Convert to image-top-down row order for PIL rendering
    tmap_img = np.flipud(tmap) if origin == "bottom" else tmap

    rng = np.random.default_rng(seed)

    # Multi-octave organic surface noise
    n_low = _upsample_noise(rng, max(4, width // 160), max(4, height // 160), width, height)
    n_mid = _upsample_noise(rng, max(8, width // 64), max(8, height // 64), width, height)
    n_hi = _upsample_noise(rng, max(16, width // 22), max(16, height // 22), width, height)
    n_fine = _upsample_noise(rng, max(32, width // 6), max(32, height // 6), width, height)
    field = 0.52 * n_low + 0.32 * n_mid + 0.16 * n_hi

    # Tightly bounded domain warp (<= 0.35 cell) removes square edges while preserving physical alignment
    cell_w = width / max(1, cols)
    cell_h = height / max(1, rows)
    warp_frac = max(0.0, min(0.35, float(max_warp_cells)))
    max_wx = cell_w * warp_frac
    max_wy = cell_h * warp_frac

    wx_noise = (_upsample_noise(rng, max(6, cols // 2), max(6, rows // 2), width, height) - 0.5) * 2.0
    wy_noise = (_upsample_noise(rng, max(6, cols // 2), max(6, rows // 2), width, height) - 0.5) * 2.0
    warp_x = np.clip((wx_noise * 0.75 + (n_hi - 0.5) * 0.5) * max_wx, -max_wx, max_wx)
    warp_y = np.clip((wy_noise * 0.75 + (n_mid - 0.5) * 0.5) * max_wy, -max_wy, max_wy)

    yy, xx = np.mgrid[:height, :width].astype(np.float32)
    sx = np.clip(xx + warp_x, 0, width - 1).astype(np.int32)
    sy = np.clip(yy + warp_y, 0, height - 1).astype(np.int32)

    def soft_mask(tid: int) -> np.ndarray:
        m = (tmap_img == tid).astype(np.float32)
        im = Image.fromarray((m * 255.0).astype(np.uint8), mode="L")
        up = np.asarray(im.resize((width, height), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0
        return up[sy, sx]

    w_ground = soft_mask(TerrainType.OPEN_GROUND)
    w_water = soft_mask(TerrainType.WATER)
    w_sand = soft_mask(TerrainType.SAND)
    w_rock_raw = soft_mask(TerrainType.ROCK)

    # Smooth transitions among compatible terrains (open ground, water, sand)
    compat_sum = np.maximum(1e-5, w_ground + w_water + w_sand)
    g_w = w_ground / compat_sum
    wa_w = w_water / compat_sum
    sa_w = w_sand / compat_sum

    wa_w = np.clip((wa_w - 0.36) / 0.32, 0.0, 1.0)
    rem = 1.0 - wa_w
    gs_sum = np.maximum(1e-5, g_w + sa_w)
    g_w = rem * (g_w / gs_sum)
    sa_w = rem * (sa_w / gs_sum)

    # Crisp, clearly defined rock boundaries tightly aligned to physical rock cells
    rock_field = w_rock_raw + (n_hi - 0.5) * 0.14 + (n_fine - 0.5) * 0.04
    rock_mask = np.clip((rock_field - 0.50) * 20.0 + 0.5, 0.0, 1.0)
    rock_ao = np.clip((rock_field - 0.40) / 0.12, 0.0, 1.0) * (1.0 - rock_mask)

    # Material 0: Open ground (matches existing dark microscopic substrate)
    ground_rgb = np.stack([
        8.0 + 7.5 * field,
        19.0 + 13.5 * field,
        27.0 + 16.5 * field,
    ], axis=-1)

    # Material 1: Water (deep blue with shore-to-center depth shading)
    depth = np.clip((w_water - 0.36) / 0.64, 0.0, 1.0)
    shore_rim = np.exp(-((wa_w - 0.46) / 0.15) ** 2) * (0.4 + 0.6 * n_hi)
    water_rgb = np.stack([
        9.0 + (1.0 - depth) * 12.0 + shore_rim * 11.0,
        26.0 + (1.0 - depth) * 24.0 + shore_rim * 22.0,
        52.0 + (1.0 - depth) * 32.0 + shore_rim * 26.0,
    ], axis=-1)

    # Material 2: Sand (muted golden-brown, granular organic texture)
    grain_sand = rng.normal(0.0, 4.0, (height, width)).astype(np.float32)
    sand_var = 0.6 * field + 0.4 * n_fine
    sand_rgb = np.stack([
        48.0 + 24.0 * sand_var + grain_sand,
        41.0 + 20.0 * sand_var + grain_sand * 0.9,
        27.0 + 13.0 * sand_var + grain_sand * 0.6,
    ], axis=-1)

    # Material 3: Rock (dark grey, irregular mineral facets & directional bevel)
    gy, gx = np.gradient(rock_field)
    bevel = np.clip((-gx * 16.0 - gy * 16.0), -1.0, 1.0)
    facets = np.abs(n_hi - 0.5) * 2.0
    rock_grain = rng.normal(0.0, 2.8, (height, width)).astype(np.float32)
    rock_base = 44.0 + 18.0 * facets + 14.0 * bevel + rock_grain
    rock_rgb = np.stack([
        rock_base * 0.96,
        rock_base * 1.00,
        rock_base * 1.07,
    ], axis=-1)
    rock_rim = np.exp(-((rock_field - 0.515) / 0.025) ** 2) * rock_mask
    rock_rgb += rock_rim[..., None] * np.array([18.0, 21.0, 25.0], dtype=np.float32)

    # Composite base terrain
    rgb = ground_rgb * g_w[..., None] + water_rgb * wa_w[..., None] + sand_rgb * sa_w[..., None]
    rgb *= (1.0 - 0.36 * rock_ao[..., None])
    rgb = rgb * (1.0 - rock_mask[..., None]) + rock_rgb * rock_mask[..., None]

    # Subtle dark-field optical vignette
    nx = (xx - width * 0.5) / max(1.0, width * 0.5)
    ny = (yy - height * 0.5) / max(1.0, height * 0.5)
    vignette = np.clip(1.0 - 0.14 * (nx * nx + ny * ny), 0.78, 1.0).astype(np.float32)
    rgb *= vignette[..., None]

    base_rgba = np.empty((height, width, 4), dtype=np.uint8)
    base_rgba[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    base_rgba[..., 3] = 255
    base_image = Image.fromarray(base_rgba, mode="RGBA")

    # Pre-bake lightweight animated water-ripple overlay frames (alpha > 0 only over water)
    water_alpha_mask = np.clip(wa_w * (1.0 - rock_mask), 0.0, 1.0)
    ripple_images: list[Image.Image] = []
    if ripple_frames > 0 and np.any(water_alpha_mask > 0.05):
        base_r1 = xx * 0.055 + yy * 0.032 + n_mid * 5.2
        base_r2 = -xx * 0.041 + yy * 0.058 + n_hi * 4.0
        for f in range(ripple_frames):
            phase = (f / ripple_frames) * math.tau
            rip = np.clip((np.sin(base_r1 + phase) * np.sin(base_r2 - phase)) * 0.5 + 0.5, 0.0, 1.0) ** 2.6
            a = rip * water_alpha_mask * 0.24
            r_arr = np.empty((height, width, 4), dtype=np.uint8)
            r_arr[..., 0] = 95
            r_arr[..., 1] = 165
            r_arr[..., 2] = 225
            r_arr[..., 3] = np.clip(a * 255.0, 0, 255).astype(np.uint8)
            ripple_images.append(Image.fromarray(r_arr, mode="RGBA"))

    # Water mask in world coordinates (row 0 = y=0)
    water_mask_img = (wa_w > 0.55) & (rock_mask < 0.25)
    water_mask_world = np.flipud(water_mask_img)

    return base_image, ripple_images, water_mask_world


class TerrainRenderer:
    """Cached GPU terrain renderer with subtle animated water ripples.

    Usage
    -----
    renderer = TerrainRenderer(arcade)
    renderer.set_terrain_map(terrain_map, world_width, world_height)
    # In on_update(dt) when not paused:
    renderer.update(dt)
    # In on_draw() under world_camera:
    renderer.draw()
    """

    def __init__(self, arcade_module, ripple_fps: float = 5.0, seed: int = 104729):
        self._arcade = arcade_module
        self._ripple_fps = float(ripple_fps)
        self._seed = int(seed)
        self._base_list = arcade_module.SpriteList()
        self._ripple_list = arcade_module.SpriteList()
        self._ripple_textures: list = []
        self._ripple_time = 0.0
        self._water_mask: np.ndarray | None = None
        self._world_width = 0
        self._world_height = 0
        self._cache_key: tuple | None = None

    @property
    def water_mask(self) -> np.ndarray | None:
        """Boolean array of shape (world_height, world_width) with row 0 = world y=0."""
        return self._water_mask

    def is_water(self, wx: float, wy: float) -> bool:
        """Return True if world coordinate (wx, wy) lies over water."""
        if self._water_mask is None:
            return False
        ix = int(wx)
        iy = int(wy)
        if 0 <= ix < self._world_width and 0 <= iy < self._world_height:
            return bool(self._water_mask[iy, ix])
        return False

    def set_terrain_map(
        self,
        terrain_map: np.ndarray,
        world_width: int,
        world_height: int,
        *,
        seed: int | None = None,
        ripple_frames: int = 8,
        max_warp_cells: float = 0.25,
        origin: str = "bottom",
    ) -> None:
        """Bake and cache GPU sprites for an externally supplied terrain map."""
        tmap = np.asarray(terrain_map, dtype=np.uint8)
        use_seed = self._seed if seed is None else int(seed)
        key = (tmap.shape, tmap.tobytes(), int(world_width), int(world_height), use_seed, ripple_frames, max_warp_cells, origin)
        if key == self._cache_key:
            return

        base_img, ripple_imgs, water_mask = bake_terrain_assets(
            tmap,
            int(world_width),
            int(world_height),
            seed=use_seed,
            ripple_frames=ripple_frames,
            max_warp_cells=max_warp_cells,
            origin=origin,
        )

        self._world_width = int(world_width)
        self._world_height = int(world_height)
        self._water_mask = water_mask
        self._ripple_time = 0.0

        base_tex = self._arcade.Texture(base_img, name=f"terrain_base_{world_width}x{world_height}_{use_seed}")
        self._base_list.clear()
        bg_sp = self._arcade.Sprite(base_tex)
        bg_sp.center_x = world_width * 0.5
        bg_sp.center_y = world_height * 0.5
        bg_sp.width = world_width
        bg_sp.height = world_height
        self._base_list.append(bg_sp)

        self._ripple_textures = [
            self._arcade.Texture(im, name=f"terrain_ripple_{i}_{use_seed}")
            for i, im in enumerate(ripple_imgs)
        ]
        self._ripple_list.clear()
        if self._ripple_textures:
            rip_sp = self._arcade.Sprite(self._ripple_textures[0])
            rip_sp.center_x = world_width * 0.5
            rip_sp.center_y = world_height * 0.5
            rip_sp.width = world_width
            rip_sp.height = world_height
            self._ripple_list.append(rip_sp)

        self._cache_key = key

    def update(self, delta_time: float) -> None:
        """Advance subtle water-ripple animation (skip while paused)."""
        if not self._ripple_textures:
            return
        self._ripple_time = (self._ripple_time + delta_time * self._ripple_fps) % len(self._ripple_textures)
        idx = int(self._ripple_time) % len(self._ripple_textures)
        self._ripple_list[0].texture = self._ripple_textures[idx]

    def draw(self) -> None:
        """Draw cached terrain base and animated water-ripple layer."""
        if self._base_list:
            self._base_list.draw()
        if self._ripple_list:
            self._ripple_list.draw()
