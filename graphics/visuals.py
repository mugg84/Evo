"""Procedural visuals, modular appearance registries, animation tracking, and camera math.

Kept strictly independent of simulation logic and simulation RNG streams.
Backward-compatible with Phase 1 graphics/renderer.py and graphics/settings.py.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Callable

import numpy as np
from PIL import Image


# Shared dark-field microscopy UI palette
THEME = {
    "bg_clear": (7, 15, 22, 255),
    "world_border": (38, 62, 78, 255),
    "panel_bg": (12, 20, 29, 255),
    "panel_divider": (32, 49, 66, 255),
    "card_bg": (17, 27, 38, 255),
    "card_border": (34, 52, 70, 255),
    "input_bg": (13, 21, 31, 255),
    "input_hover_bg": (18, 30, 43, 255),
    "input_active_bg": (20, 45, 53, 255),
    "input_border": (44, 64, 84, 255),
    "input_hover_border": (74, 108, 136, 255),
    "button_bg": (28, 43, 59, 255),
    "button_hover_bg": (39, 59, 80, 255),
    "button_primary_bg": (72, 214, 152, 255),
    "button_primary_hover_bg": (96, 232, 172, 255),
    "live_setting": (122, 190, 255, 255),
    "future_setting": (196, 156, 255, 255),
    "locked_bg": (38, 43, 50, 255),
    "locked_border": (86, 94, 105, 255),
    "tooltip_bg": (24, 37, 52, 255),
    "text_primary": (235, 243, 250, 255),
    "text_secondary": (184, 202, 218, 255),
    "text_muted": (136, 159, 182, 255),
    "text_dark": (11, 20, 28, 255),
    "accent_mint": (78, 226, 156, 255),
    "accent_mint_dim": (22, 62, 49, 255),
    "accent_cyan": (116, 198, 255, 255),
    "accent_amber": (245, 176, 82, 255),
    "accent_amber_dim": (66, 46, 22, 255),
    "accent_coral": (238, 106, 98, 255),
    "error_bg": (56, 24, 28, 255),
    "error_border": (146, 58, 62, 255),
}

# Biological energy tier colours (preserving exact >=0.5, >=0.2, <0.2 thresholds)
ENERGY_HIGH_RGB = (212, 242, 255)
ENERGY_MED_RGB = (245, 168, 72)
ENERGY_LOW_RGB = (235, 86, 82)


def energy_color(fraction: float) -> tuple[int, int, int]:
    """Map normalized organism energy [0, 1] to its biological indicator colour."""
    if fraction >= 0.5:
        return ENERGY_HIGH_RGB
    if fraction >= 0.2:
        return ENERGY_MED_RGB
    return ENERGY_LOW_RGB


@dataclass(frozen=True, slots=True)
class OrganismVisualTraits:
    """Modular visual descriptor so future inherited traits can vary independently of energy."""

    shape_id: str = "herbivore"
    scale: float = 1.0
    base_color: tuple[int, int, int] | None = None


DEFAULT_ORGANISM_TRAITS = OrganismVisualTraits()


def resolve_organism_visuals(
    organism, max_energy: float
) -> tuple[OrganismVisualTraits, tuple[int, int, int], float]:
    """Return (traits, energy_rgb, energy_fraction) for an organism.

    Supports either a `visual_traits: OrganismVisualTraits` attribute or individual
    optional attributes (`shape_id`, `visual_scale`, `base_color`).
    """
    fraction = organism.energy / max_energy if max_energy > 0 else 0.0
    e_rgb = energy_color(fraction)
    traits = getattr(organism, "visual_traits", None)
    if isinstance(traits, OrganismVisualTraits):
        return traits, e_rgb, fraction
    shape_id = getattr(organism, "shape_id", None)
    visual_scale = getattr(organism, "visual_scale", None)
    base_color = getattr(organism, "base_color", None)
    if shape_id is not None or visual_scale is not None or base_color is not None:
        return (
            OrganismVisualTraits(
                shape_id=shape_id or "herbivore",
                scale=float(visual_scale) if visual_scale is not None else 1.0,
                base_color=base_color,
            ),
            e_rgb,
            fraction,
        )
    return DEFAULT_ORGANISM_TRAITS, e_rgb, fraction


@dataclass(frozen=True, slots=True)
class FoodStyle:
    """Visual definition for a food category (adaptable for future dietary specialisation)."""

    name: str
    core_rgb: tuple[int, int, int]
    rim_rgb: tuple[int, int, int]
    halo_rgb: tuple[int, int, int]
    shape: str = "circle"
    radius_scale: float = 1.0
    variants: int = 4


ALGAE_FOOD_STYLE = FoodStyle(
    name="algae",
    core_rgb=(196, 255, 224),
    rim_rgb=(66, 228, 146),
    halo_rgb=(26, 146, 94),
    shape="circle",
    radius_scale=1.0,
    variants=4,
)

FRUIT_FOOD_STYLE = FoodStyle(
    name="fruit",
    core_rgb=(228, 255, 184),
    rim_rgb=(132, 232, 86),
    halo_rgb=(58, 152, 46),
    shape="diamond",
    radius_scale=1.05,
    variants=4,
)

FUNGI_FOOD_STYLE = FoodStyle(
    name="fungi",
    core_rgb=(194, 255, 238),
    rim_rgb=(74, 212, 178),
    halo_rgb=(28, 126, 108),
    shape="triangle",
    radius_scale=1.05,
    variants=4,
)

# Backward-compatible default alias
DEFAULT_FOOD_STYLE = ALGAE_FOOD_STYLE

BUILTIN_FOOD_STYLES: dict[str, FoodStyle] = {
    "default": ALGAE_FOOD_STYLE,
    "algae": ALGAE_FOOD_STYLE,
    "fruit": FRUIT_FOOD_STYLE,
    "fungi": FUNGI_FOOD_STYLE,
}


def resolve_food_kind(food_item) -> str:
    """Extract food kind string from a food object (`.kind`) or fallback to 'algae'."""
    kind = getattr(food_item, "kind", None)
    if isinstance(kind, str) and kind:
        return kind
    return "algae"


def food_variant_index(x: float, y: float, variant_count: int) -> int:
    """Deterministic, order-independent visual variant index for a stationary food item."""
    if variant_count <= 1:
        return 0
    h = (int(x * 13.73) * 73856093) ^ (int(y * 29.17) * 19349663)
    return abs(h) % variant_count


def _edge_fade(xx: np.ndarray, yy: np.ndarray, size: int) -> np.ndarray:
    c = (size - 1) * 0.5
    r_norm = np.sqrt((xx - c) ** 2 + (yy - c) ** 2) / (size * 0.48)
    return np.clip((1.0 - r_norm) * 3.5, 0.0, 1.0)


def _upsample_noise(
    rng: np.random.Generator, grid_w: int, grid_h: int, width: int, height: int
) -> np.ndarray:
    """Generate smooth 2D value noise in [0, 1] via PIL bicubic upsampling."""
    coarse = rng.random((grid_h, grid_w), dtype=np.float32)
    img = Image.fromarray((coarse * 255.0).astype(np.uint8), mode="L")
    up = img.resize((width, height), Image.Resampling.BICUBIC)
    return np.asarray(up, dtype=np.float32) / 255.0


def generate_background_image(
    width: int, height: int, seed: int = 104729
) -> Image.Image:
    """Generate a neutral, subtly textured dark-field fluid background as an RGBA PIL Image."""
    rng = np.random.default_rng(seed)

    n1 = _upsample_noise(rng, max(4, width // 160), max(4, height // 160), width, height)
    n2 = _upsample_noise(rng, max(8, width // 72), max(8, height // 72), width, height)
    n3 = _upsample_noise(rng, max(16, width // 28), max(16, height // 28), width, height)
    field = 0.55 * n1 + 0.30 * n2 + 0.15 * n3

    yy, xx = np.ogrid[:height, :width]
    nx = (xx - width * 0.5) / max(1.0, width * 0.5)
    ny = (yy - height * 0.5) / max(1.0, height * 0.5)
    r2 = nx * nx + ny * ny
    vignette = np.clip(1.0 - 0.18 * r2, 0.72, 1.0).astype(np.float32)

    base_r = (8.0 + 7.5 * field) * vignette
    base_g = (19.0 + 13.5 * field) * vignette
    base_b = (27.0 + 16.5 * field) * vignette

    grain = rng.normal(0.0, 0.45, (height, width)).astype(np.float32)
    img_arr = np.empty((height, width, 4), dtype=np.uint8)
    img_arr[..., 0] = np.clip(base_r + grain, 0, 255).astype(np.uint8)
    img_arr[..., 1] = np.clip(base_g + grain, 0, 255).astype(np.uint8)
    img_arr[..., 2] = np.clip(base_b + grain, 0, 255).astype(np.uint8)
    img_arr[..., 3] = 255

    mote_count = max(40, (width * height) // 14000)
    mx = rng.uniform(4, max(5, width - 4), mote_count)
    my = rng.uniform(4, max(5, height - 4), mote_count)
    mr = rng.uniform(0.9, 2.1, mote_count)
    ma = rng.uniform(0.04, 0.10, mote_count)
    mote_rgb = np.array([120.0, 175.0, 195.0], dtype=np.float32)

    for cx, cy, rad, alpha in zip(mx, my, mr, ma):
        x0 = max(0, int(cx - rad - 2))
        x1 = min(width, int(cx + rad + 3))
        y0 = max(0, int(cy - rad - 2))
        y1 = min(height, int(cy + rad + 3))
        py, px = np.ogrid[y0:y1, x0:x1]
        d2 = (px - cx) ** 2 + (py - cy) ** 2
        w = np.exp(-d2 / (2.0 * (rad * 0.65) ** 2)) * alpha
        patch = img_arr[y0:y1, x0:x1, :3].astype(np.float32)
        patch = patch * (1.0 - w[..., None]) + mote_rgb * w[..., None]
        img_arr[y0:y1, x0:x1, :3] = np.clip(patch, 0, 255).astype(np.uint8)

    return Image.fromarray(img_arr, mode="RGBA")


def _generate_circle_food(style: FoodStyle, size: int) -> list[Image.Image]:
    """Circular organic green algae particles."""
    yy, xx = np.mgrid[:size, :size].astype(np.float32)
    cx = cy = (size - 1) * 0.5
    scale = (size / 32.0) * style.radius_scale
    edge = _edge_fade(xx, yy, size)

    layouts = [
        [(0.0, 0.0, 5.2)],
        [(0.0, 0.0, 4.5)],
        [(-1.2, -0.4, 4.2), (1.8, 0.6, 3.0)],
        [(0.6, -0.6, 4.8), (-1.9, 1.2, 2.4)],
    ]
    core_rgb = np.array(style.core_rgb, dtype=np.float32)
    rim_rgb = np.array(style.rim_rgb, dtype=np.float32)
    halo_rgb = np.array(style.halo_rgb, dtype=np.float32)

    images: list[Image.Image] = []
    for idx in range(style.variants):
        blobs = layouts[idx % len(layouts)]
        halo = np.zeros((size, size), dtype=np.float32)
        body = np.zeros((size, size), dtype=np.float32)
        core = np.zeros((size, size), dtype=np.float32)
        for bx, by, brad in blobs:
            dx = xx - (cx + bx * scale)
            dy = yy - (cy + by * scale)
            r = np.sqrt(dx * dx + dy * dy)
            rad = brad * scale
            halo = np.maximum(halo, np.exp(-(r / (rad * 1.85)) ** 2) * 0.30)
            disc = np.clip((rad - r) / (1.05 * scale) + 0.5, 0.0, 1.0)
            body = np.maximum(body, disc)
            inner = np.exp(-((dx + 0.45 * scale) ** 2 + (dy + 0.45 * scale) ** 2) / (2.0 * (rad * 0.45) ** 2))
            core = np.maximum(core, inner * disc)

        alpha = np.clip(halo * edge + body * 0.95, 0.0, 1.0)
        w_body = np.clip(body, 0.0, 1.0)[..., None]
        w_core = np.clip(core * 0.85, 0.0, 1.0)[..., None]
        rgb = halo_rgb * (1.0 - w_body) + rim_rgb * w_body
        rgb = rgb * (1.0 - w_core) + core_rgb * w_core
        rgba = np.empty((size, size, 4), dtype=np.uint8)
        rgba[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
        rgba[..., 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
        images.append(Image.fromarray(rgba, mode="RGBA"))
    return images


def _generate_diamond_food(style: FoodStyle, size: int) -> list[Image.Image]:
    """Diamond seed-like fruit particles with internal seam and embryo detail."""
    yy, xx = np.mgrid[:size, :size].astype(np.float32)
    cx = cy = (size - 1) * 0.5
    scale = (size / 32.0) * style.radius_scale
    edge = _edge_fade(xx, yy, size)

    variants = [
        (0.0, 5.4, 7.6, 0.0),
        (15.0, 5.2, 7.4, 0.4),
        (-13.0, 5.6, 7.2, -0.3),
        (6.0, 5.0, 7.7, 0.2),
    ]
    core_rgb = np.array(style.core_rgb, dtype=np.float32)
    rim_rgb = np.array(style.rim_rgb, dtype=np.float32)
    halo_rgb = np.array(style.halo_rgb, dtype=np.float32)

    images: list[Image.Image] = []
    for idx in range(style.variants):
        ang_deg, rx_base, ry_base, soff = variants[idx % len(variants)]
        rad_a = math.radians(ang_deg)
        ca, sa = math.cos(rad_a), math.sin(rad_a)
        dx0 = xx - cx
        dy0 = yy - cy
        ux = dx0 * ca + dy0 * sa
        uy = -dx0 * sa + dy0 * ca
        rx = rx_base * scale
        ry = ry_base * scale

        d = (np.abs(ux) / rx) ** 1.06 + (np.abs(uy) / ry) ** 1.06
        body = np.clip((1.0 - d) * 6.5 + 0.5, 0.0, 1.0)
        halo = np.exp(-((np.maximum(0.0, d - 0.85)) / 0.72) ** 2) * 0.28 * edge
        rim_highlight = np.exp(-((d - 0.86) / 0.14) ** 2) * body
        seam = (
            np.exp(-((ux - soff * scale) / (0.85 * scale)) ** 2)
            * np.clip(1.0 - (np.abs(uy) / (ry * 0.78)) ** 2, 0.0, 1.0)
            * body
        )
        embryo = np.exp(-((ux / (rx * 0.36)) ** 2 + ((uy + 0.5 * scale) / (ry * 0.34)) ** 2)) * body
        chamber = np.clip(1.0 - np.maximum(rim_highlight, embryo), 0.0, 1.0) * body

        alpha = np.clip(halo + body * 0.96, 0.0, 1.0)
        w_body = body[..., None]
        w_core = np.clip(embryo * 0.88 + seam * 0.35 + rim_highlight * 0.25, 0.0, 1.0)[..., None]
        rgb = halo_rgb * (1.0 - w_body) + rim_rgb * w_body
        rgb = rgb * (1.0 - 0.25 * chamber[..., None])
        rgb = rgb * (1.0 - w_core) + core_rgb * w_core
        rgba = np.empty((size, size, 4), dtype=np.uint8)
        rgba[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
        rgba[..., 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
        images.append(Image.fromarray(rgba, mode="RGBA"))
    return images


def _generate_triangle_food(style: FoodStyle, size: int) -> list[Image.Image]:
    """Triangular clustered microscopic fungal spores."""
    yy, xx = np.mgrid[:size, :size].astype(np.float32)
    cx = cy = (size - 1) * 0.5
    scale = (size / 32.0) * style.radius_scale
    edge = _edge_fade(xx, yy, size)

    rotations = [0.0, 18.0, -15.0, 10.0]
    base_tri = [
        (0.0, -4.6, 2.75),
        (-4.2, 2.8, 2.65),
        (4.2, 2.8, 2.65),
        (0.0, 0.4, 2.0),
    ]
    extra_nodes = [
        [],
        [(-2.0, -0.9, 1.75), (2.0, -0.9, 1.75), (0.0, 2.8, 1.75)],
        [(-1.9, -0.7, 1.8), (1.9, -0.7, 1.8)],
        [(0.0, 2.9, 1.9), (-2.1, -0.8, 1.6)],
    ]
    core_rgb = np.array(style.core_rgb, dtype=np.float32)
    rim_rgb = np.array(style.rim_rgb, dtype=np.float32)
    halo_rgb = np.array(style.halo_rgb, dtype=np.float32)

    images: list[Image.Image] = []
    for idx in range(style.variants):
        ang_deg = rotations[idx % len(rotations)]
        rad_a = math.radians(ang_deg)
        ca, sa = math.cos(rad_a), math.sin(rad_a)
        nodes = base_tri + extra_nodes[idx % len(extra_nodes)]

        ux = (xx - cx) * ca + (yy - cy) * sa
        uy = -(xx - cx) * sa + (yy - cy) * ca
        ty = (uy - 0.3 * scale) / (6.4 * scale)
        tx = np.abs(ux) / (6.4 * scale)
        tri_d = np.maximum(ty + 0.55, tx * 0.8660254 - ty * 0.5 + 0.35)
        web = np.clip((0.76 - tri_d) * 5.0, 0.0, 1.0) * 0.48
        halo = np.exp(-((np.maximum(0.0, tri_d - 0.65)) / 0.50) ** 2) * 0.26 * edge

        body = web.copy()
        core = np.zeros((size, size), dtype=np.float32)
        for bx, by, brad in nodes:
            rx = bx * ca - by * sa
            ry = bx * sa + by * ca
            dx = xx - (cx + rx * scale)
            dy = yy - (cy + ry * scale)
            r = np.sqrt(dx * dx + dy * dy)
            rad = brad * scale
            disc = np.clip((rad - r) / (0.95 * scale) + 0.5, 0.0, 1.0)
            body = np.maximum(body, disc)
            inner = np.exp(-((dx + 0.2 * scale) ** 2 + (dy + 0.2 * scale) ** 2) / (2.0 * (rad * 0.42) ** 2))
            core = np.maximum(core, inner * disc)

        alpha = np.clip(halo + body * 0.94, 0.0, 1.0)
        w_body = np.clip(body, 0.0, 1.0)[..., None]
        w_core = np.clip(core * 0.86, 0.0, 1.0)[..., None]
        rgb = halo_rgb * (1.0 - w_body) + rim_rgb * w_body
        rgb = rgb * (1.0 - w_core) + core_rgb * w_core
        rgba = np.empty((size, size, 4), dtype=np.uint8)
        rgba[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
        rgba[..., 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
        images.append(Image.fromarray(rgba, mode="RGBA"))
    return images


def generate_food_images(style: FoodStyle = DEFAULT_FOOD_STYLE, size: int = 32) -> list[Image.Image]:
    """Generate crisp, anti-aliased biological food particle variants as RGBA images."""
    if style.shape == "diamond":
        return _generate_diamond_food(style, size)
    if style.shape == "triangle":
        return _generate_triangle_food(style, size)
    return _generate_circle_food(style, size)


def _seg_dist(xx: np.ndarray, yy: np.ndarray, x0: float, y0: float, x1: float, y1: float):
    vx = x1 - x0
    vy = y1 - y0
    l2 = vx * vx + vy * vy + 1e-8
    t = np.clip(((xx - x0) * vx + (yy - y0) * vy) / l2, 0.0, 1.0)
    px = x0 + t * vx
    py = y0 + t * vy
    return np.sqrt((xx - px) ** 2 + (yy - py) ** 2), t


def generate_organism_frames(
    shape_id: str = "herbivore",
    frame_count: int = 12,
    width: int = 96,
    height: int = 48,
    tail: float | None = None,
    fins: float = 0.,
) -> list[Image.Image]:
    """Generate neutral-luma animated microscopic organism frames pointing RIGHT (+x).

    Supports:
    - 'herbivore' (alias 'ciliate'): rounded translucent ciliate body
    - 'omnivore': intermediate oval body with compact feeding palps
    - 'predator': elongated streamlined body with prominent curved mandibles & whip tail
    """
    yy, xx = np.mgrid[:height, :width].astype(np.float32)
    cy = (height - 1) * 0.5
    sx = width / 96.0
    sy = height / 48.0

    frames: list[Image.Image] = []
    for f in range(frame_count):
        phase = (f / frame_count) * math.tau

        if shape_id in ("herbivore", "ciliate"):
            cx = width * 0.52
            rx = 18.5 * sx
            ry = 9.2 * sy
            rel_x = (xx - cx) / rx
            flex = np.where(rel_x < 0.2, (0.2 - rel_x) * 1.15 * math.sin(phase), 0.0)
            rel_y = (yy - cy - flex) / ry
            taper = np.clip(1.0 + 0.24 * rel_x - 0.12 * rel_x * rel_x, 0.35, 1.30)
            r_body = np.sqrt(rel_x * rel_x + (rel_y / taper) ** 2)

            body_mask = np.clip((1.0 - r_body) * 10.5 + 0.5, 0.0, 1.0)
            rim = np.exp(-((r_body - 0.90) / 0.11) ** 2) * body_mask
            cytoplasm = np.clip(1.0 - r_body * 0.45, 0.0, 1.0) * body_mask * 0.38
            anterior = np.exp(-((rel_x - 0.68) ** 2 / 0.09 + (rel_y ** 2) / 0.28)) * body_mask * 0.52
            outer_halo = np.exp(-((np.maximum(0.0, r_body - 0.92)) / 0.30) ** 2) * 0.12
            appendages = np.zeros_like(body_mask)

            tail_start = cx - rx * 0.86
            tail_len = width * 0.30
            t = (tail_start - xx) / tail_len
            in_tail = (t >= -0.05) & (t <= 1.05)
            tc = np.clip(t, 0.0, 1.0)
            amp = (1.5 + 5.8 * (tc ** 1.25)) * sy
            tail_y = cy + amp * np.sin(tc * 5.2 - phase)
            tail_dist = np.abs(yy - tail_y)
            tail_thick = (2.1 * (1.0 - 0.72 * tc)) * sy
            tail_fade = np.clip(1.0 - tc * 0.92, 0.0, 1.0) * np.clip((t + 0.05) * 12.0, 0.0, 1.0)
            tail_alpha = np.where(
                in_tail,
                np.exp(-((tail_dist / np.maximum(0.45, tail_thick)) ** 2)) * tail_fade * 0.82,
                0.0,
            )

        elif shape_id == "predator":
            # Elongated, streamlined spindle with bold curved mandibles readable at 1x zoom
            cx = width * 0.48
            rx = 24.0 * sx
            ry = 6.2 * sy
            rel_x = (xx - cx) / rx
            flex = np.where(rel_x < 0.15, (0.15 - rel_x) * 1.50 * math.sin(phase), 0.0)
            rel_y = (yy - cy - flex) / ry
            taper = np.clip(0.92 + 0.30 * rel_x - 0.30 * rel_x * rel_x, 0.20, 1.12)
            r_body = np.sqrt(rel_x * rel_x + (rel_y / taper) ** 2)

            body_mask = np.clip((1.0 - r_body) * 11.0 + 0.5, 0.0, 1.0)
            rim = np.exp(-((r_body - 0.87) / 0.13) ** 2) * body_mask
            cytoplasm = np.clip(1.0 - r_body * 0.38, 0.0, 1.0) * body_mask * 0.44
            ridge = np.exp(-((rel_y / 0.22) ** 2)) * np.clip(1.0 - rel_x * rel_x, 0.0, 1.0) * body_mask * 0.30
            anterior = np.exp(-((rel_x - 0.72) ** 2 / 0.08 + (rel_y ** 2) / 0.35)) * body_mask * 0.48 + ridge
            outer_halo = np.exp(-((np.maximum(0.0, r_body - 0.92)) / 0.26) ** 2) * 0.11

            # Prominent curved 2-segment mandibles with clear silhouette gap at 1x zoom
            jaw_open = 0.75 * math.sin(phase * 2.0)
            appendages = np.zeros_like(body_mask)
            for sign in (-1.0, 1.0):
                p0x, p0y = cx + rx * 0.74, cy + sign * (4.2 * sy)
                p1x, p1y = cx + rx * 1.20, cy + sign * ((9.2 + jaw_open) * sy)
                p2x, p2y = cx + rx * 1.54, cy + sign * ((3.4 + jaw_open * 0.7) * sy)
                d1, t1 = _seg_dist(xx, yy, p0x, p0y, p1x, p1y)
                d2, t2 = _seg_dist(xx, yy, p1x, p1y, p2x, p2y)
                w1 = (2.45 - 0.55 * t1) * sy
                w2 = (1.85 - 1.15 * t2) * sy
                m1 = np.exp(-((d1 / np.maximum(0.50, w1)) ** 2))
                m2 = np.exp(-((d2 / np.maximum(0.42, w2)) ** 2))
                appendages = np.maximum(appendages, np.maximum(m1, m2) * 0.98)

            tail_start = cx - rx * 0.84
            tail_len = width * 0.34
            t = (tail_start - xx) / tail_len
            in_tail = (t >= -0.05) & (t <= 1.05)
            tc = np.clip(t, 0.0, 1.0)
            amp = (1.4 + 7.4 * (tc ** 1.15)) * sy
            tail_y = cy + amp * np.sin(tc * 6.0 - phase)
            tail_dist = np.abs(yy - tail_y)
            tail_thick = (2.55 * (1.0 - 0.76 * tc)) * sy
            tail_fade = np.clip(1.0 - tc * 0.86, 0.0, 1.0) * np.clip((t + 0.05) * 12.0, 0.0, 1.0)
            tail_alpha = np.where(
                in_tail,
                np.exp(-((tail_dist / np.maximum(0.42, tail_thick)) ** 2)) * tail_fade * 0.90,
                0.0,
            )

        else:  # omnivore
            # Intermediate fuller oval body with short, compact feeding palps
            cx = width * 0.52
            rx = 20.0 * sx
            ry = 8.8 * sy
            rel_x = (xx - cx) / rx
            flex = np.where(rel_x < 0.18, (0.18 - rel_x) * 1.20 * math.sin(phase), 0.0)
            rel_y = (yy - cy - flex) / ry
            taper = np.clip(1.0 + 0.22 * rel_x - 0.16 * rel_x * rel_x, 0.32, 1.24)
            r_body = np.sqrt(rel_x * rel_x + (rel_y / taper) ** 2)

            body_mask = np.clip((1.0 - r_body) * 10.5 + 0.5, 0.0, 1.0)
            rim = np.exp(-((r_body - 0.89) / 0.115) ** 2) * body_mask
            cytoplasm = np.clip(1.0 - r_body * 0.43, 0.0, 1.0) * body_mask * 0.40
            anterior = np.exp(-((rel_x - 0.70) ** 2 / 0.09 + (rel_y ** 2) / 0.32)) * body_mask * 0.48
            outer_halo = np.exp(-((np.maximum(0.0, r_body - 0.92)) / 0.28) ** 2) * 0.12

            palp_wiggle = 0.45 * math.sin(phase)
            appendages = np.zeros_like(body_mask)
            for sign in (-1.0, 1.0):
                p0x, p0y = cx + rx * 0.80, cy + sign * (4.0 * sy)
                p1x, p1y = cx + rx * 1.15, cy + sign * ((5.6 + palp_wiggle) * sy)
                d1, t1 = _seg_dist(xx, yy, p0x, p0y, p1x, p1y)
                w1 = (1.65 - 0.70 * t1) * sy
                appendages = np.maximum(appendages, np.exp(-((d1 / np.maximum(0.42, w1)) ** 2)) * 0.90)

            tail_start = cx - rx * 0.86
            tail_len = width * 0.32
            t = (tail_start - xx) / tail_len
            in_tail = (t >= -0.05) & (t <= 1.05)
            tc = np.clip(t, 0.0, 1.0)
            amp = (1.5 + 6.2 * (tc ** 1.2)) * sy
            tail_y = cy + amp * np.sin(tc * 5.6 - phase)
            tail_dist = np.abs(yy - tail_y)
            tail_thick = (2.25 * (1.0 - 0.74 * tc)) * sy
            tail_fade = np.clip(1.0 - tc * 0.90, 0.0, 1.0) * np.clip((t + 0.05) * 12.0, 0.0, 1.0)
            tail_alpha = np.where(
                in_tail,
                np.exp(-((tail_dist / np.maximum(0.44, tail_thick)) ** 2)) * tail_fade * 0.85,
                0.0,
            )

        if tail is not None:
            # Replace the stock filament with a tapered, undulating membrane.
            length = (10 + 22*tail)*sx
            u = (tail_start-xx)/length
            t = np.clip(u,0.,1.)
            mid = cy + sy*(1.4+(3.+4.*tail)*t)*np.sin(5.2*t-phase)
            d = abs(yy-mid)/sy
            blade = tail*4.2*np.exp(-((t-.79)/.16)**2)
            radius = (.9 + 1.6*tail)*(1.-.6*t) + blade
            tail_alpha = np.clip(radius+.6-d,0.,1.)*(.46+.47*np.exp(-d*d))
            tail_alpha *= np.clip((1.-u)*13.,0.,1.)*np.clip((u+.08)*15.,0.,1.)
            if fins:
                # A pair of swept, translucent vanes with a bright leading edge.
                v = (abs(yy-cy)/sy-4.) / (4.+12.*fins)
                sweep = (xx-cx)/sx + (9.+2.*math.sin(phase))*v
                edge = (8.+3.*fins)*(1.-v*v) - abs(sweep)
                fin = np.clip(edge+.6,0.,1.)*(v>0)*(v<1)
                fin *= (.35+.55*np.exp(-((edge-.7)/.85)**2))*(1.-body_mask)
                appendages = np.maximum(appendages,fin)
        alpha = np.clip(outer_halo + cytoplasm + rim * 0.88 + anterior * 0.52 + appendages + tail_alpha, 0.0, 1.0)
        luma = np.clip(0.75 + 0.25 * np.maximum(np.maximum(rim, anterior), appendages), 0.0, 1.0)

        rgba = np.empty((height, width, 4), dtype=np.uint8)
        val = np.clip(luma * 255.0, 0, 255).astype(np.uint8)
        rgba[..., 0] = val
        rgba[..., 1] = val
        rgba[..., 2] = val
        rgba[..., 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
        frames.append(Image.fromarray(rgba, mode="RGBA"))

    return frames


def _local_grid(detail):
    """Pixel centres of a 96x48 body, optionally sampled `detail` times finer."""
    y, x = (np.mgrid[:48*detail, :96*detail].astype(np.float32) - (detail-1)/2) / detail
    return y.astype(np.float32), x.astype(np.float32)


def limb_levels(tail, fins):
    return round(tail*6), round(fins*6)


def sensor_levels(senses, degrees):
    return max(0,min(12,round(8*(senses-.5)))), max(0,min(12,round(degrees/30)))


def mouth_levels(attack, meat):
    return round(attack*10), round(meat*10)


def sensor_image(length_bin: int, angle_bin: int, detail: int = 1) -> Image.Image:
    """Paired sensory stalks in body coordinates. The spread is symbolic."""
    y,x = _local_grid(detail)
    y = np.abs(y-23.5)
    length = 3.5 + .81*length_bin
    theta = np.deg2rad(22. + 8.*angle_bin)
    tx,ty = 59.+length*np.cos(theta), 7.+length*np.sin(theta)
    d,t = _seg_dist(x,y,59.,7.,tx,ty)
    r = np.hypot(x-tx,y-ty)
    radius = 1.65+.07*length_bin
    rgba = np.zeros((*x.shape,4),np.uint8)
    rgba[:,:,:3] = (174,139,249)
    rgba[:,:,3] = 235*np.maximum(np.clip(1.48-.35*t-d,0.,1.),
                                  np.clip(radius+.5-r,0.,1.))
    rgba[r < radius-.45,:3] = (61,34,112)
    rgba[np.hypot(x-tx-.36,y-ty-.36)<radius*.56,:3] = (245,238,255)
    return Image.fromarray(rgba)


def mouth_image(jaw_level: int, palp_level: int, detail: int = 1) -> Image.Image:
    """Body-local ivory mandibles and inner cyan feeding palps, facing right."""
    y, x = _local_grid(detail)
    y = np.abs(y-23.5)
    rgba = np.zeros((*x.shape,4),np.uint8)
    jaw, palp = jaw_level/10., palp_level/10.
    if palp:
        d,t = _seg_dist(x,y,66.,1.4,68.+12.*palp,1.3+1.4*palp)
        tip = np.hypot(x-(68.+12.*palp), y-(1.3+1.4*palp))
        alpha = np.maximum(np.clip(1.45+.45*palp-d,0.,1.),
                           np.clip(1.45+palp-tip,0.,1.))
        rgba[:,:,:3] = (113,229,245)
        rgba[:,:,3] = alpha*225
    if jaw:
        # Quadratic arc tapering to a fine inward-facing tooth.
        t = np.clip((x-63.)/(6.+23.*jaw),0.,1.)
        centre = 5.2 + (3.+16.*jaw)*t*(1.-t) - 3.4*t*t
        dist = np.hypot(x-(63.+(6.+23.*jaw)*t), y-centre)
        radius = (.9+2.35*jaw)*(1.-t**2)+.32
        alpha = np.clip(radius+.6-dist,0.,1.)
        bright = .66+.34*np.exp(-((y-centre-.45)/1.1)**2)
        mask = alpha > rgba[:,:,3]/255
        rgba[mask,:3] = bright[mask,None]*np.array([255,221,157])
        rgba[mask,3] = alpha[mask]*255
    return Image.fromarray(rgba)


def armour_image(level: int, detail: int = 1) -> Image.Image:
    """Segmented side plates, in the same local coordinates as a 96x48 body."""
    y, x = _local_grid(detail)
    image = np.zeros((*x.shape,4), dtype=np.uint8)
    if not level:
        return Image.fromarray(image)
    coverage = level / 10
    # Follow the tapered outline, with the plates overlapping towards the rear.
    u = (x - 49.92) / 18.5
    contour = 9.2 * np.sqrt(np.maximum(0., 1.-u*u)) * (1.+.24*u-.12*u*u)
    d = np.abs(y-23.5) - contour
    for i, centre in enumerate((0., .30, -.30, .60, -.60)):
        growth = min(1., max(0., coverage*5 - i))
        if not growth:
            continue
        half = (.115 + .045*coverage) * np.sqrt(growth)
        along = (u-centre-.018*d) / half
        edge = np.abs(along)**3 + np.abs((d-.4)/(1.1 + 2.4*coverage))**2
        alpha = np.clip((1.-edge)*4.,0.,1.) * (.58+.40*coverage)
        shine = np.exp(-((d-1.25)/1.1)**2)
        lip = np.clip((edge-.48)*2.1,0.,1.)
        brightness = 0.46 + .39*shine + .15*lip
        mask = alpha > image[:,:,3]/255
        image[mask,:3] = brightness[mask,None] * np.array([202,234,255])
        image[mask,3] = alpha[mask]*255
    return Image.fromarray(image)


def generate_nucleus_image(size: int = 32) -> Image.Image:
    """Generate a neutral-luma internal organelle/energy core sprite with clean edge fade."""
    yy, xx = np.mgrid[:size, :size].astype(np.float32)
    c = (size - 1) * 0.5
    r = np.sqrt((xx - c) ** 2 + (yy - c) ** 2) / (size * 0.36)
    edge = _edge_fade(xx, yy, size)

    core = np.exp(-(r ** 2) * 2.6)
    halo = np.exp(-(r ** 2) * 0.95) * 0.35
    alpha = np.clip((core * 0.92 + halo) * edge, 0.0, 1.0)

    rgba = np.empty((size, size, 4), dtype=np.uint8)
    rgba[..., 0] = 255
    rgba[..., 1] = 255
    rgba[..., 2] = 255
    rgba[..., 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA")


@dataclass(slots=True)
class _MotionState:
    phase: float
    speed_ratio: float
    prev_x: float
    prev_y: float


class OrganismMotionTracker:
    """Tracks per-organism visual animation phase driven by actual movement."""

    def __init__(self, seed: int = 7919):
        self._rng = np.random.default_rng(seed)
        self._states: dict[int, _MotionState] = {}
        self._snapshot: dict[int, tuple[float, float]] = {}

    def clear(self) -> None:
        self._states.clear()
        self._snapshot.clear()

    def snapshot_positions(self, organisms) -> None:
        self._snapshot = {id(o): (o.x, o.y) for o in organisms}

    def sample_step_speeds(
        self,
        organisms,
        world_width: float,
        world_height: float,
        max_speed: float,
        tick_dt: float,
    ) -> None:
        max_step = max(1e-6, max_speed * tick_dt)
        half_w = world_width * 0.5
        half_h = world_height * 0.5

        for org in organisms:
            oid = id(org)
            state = self._states.get(oid)
            if state is None:
                state = _MotionState(
                    phase=float(self._rng.random()),
                    speed_ratio=0.35,
                    prev_x=org.x,
                    prev_y=org.y,
                )
                self._states[oid] = state

            prev = self._snapshot.get(oid)
            if prev is not None:
                dx = org.x - prev[0]
                dy = org.y - prev[1]
                if dx > half_w:
                    dx -= world_width
                elif dx < -half_w:
                    dx += world_width
                if dy > half_h:
                    dy -= world_height
                elif dy < -half_h:
                    dy += world_height
                dist = math.hypot(dx, dy)
                instant_ratio = min(1.0, dist / max_step)
                state.speed_ratio = 0.65 * state.speed_ratio + 0.35 * instant_ratio
            state.prev_x = org.x
            state.prev_y = org.y

    def advance_phases(self, organisms, frame_dt: float) -> None:
        active_ids: set[int] = set()
        for org in organisms:
            oid = id(org)
            active_ids.add(oid)
            state = self._states.get(oid)
            if state is None:
                state = _MotionState(
                    phase=float(self._rng.random()),
                    speed_ratio=0.35,
                    prev_x=org.x,
                    prev_y=org.y,
                )
                self._states[oid] = state
            cycles_per_sec = 0.40 + 2.80 * state.speed_ratio
            state.phase = (state.phase + frame_dt * cycles_per_sec) % 1.0

        if len(self._states) > len(active_ids):
            for oid in list(self._states.keys()):
                if oid not in active_ids:
                    del self._states[oid]

    def phase_of(self, organism) -> float:
        oid = id(organism)
        state = self._states.get(oid)
        if state is None:
            phase = float(self._rng.random())
            self._states[oid] = _MotionState(phase, 0.35, organism.x, organism.y)
            return phase
        return state.phase


class WorldCameraController:
    """DPI-safe 2D world camera math supporting cursor-centred zoom, panning, and reset."""

    def __init__(
        self,
        world_width: float,
        world_height: float,
        window_width: float,
        window_height: float,
        panel_width: float,
        max_zoom: float = 8.0,
    ):
        self.world_width = float(world_width)
        self.world_height = float(world_height)
        self.window_width = float(window_width)
        self.window_height = float(window_height)
        self.panel_width = float(panel_width)
        # Furthest zoom shows the whole world, whatever the two aspect ratios.
        self.min_zoom = min(self.viewport_width / self.world_width,
                            self.window_height / self.world_height)
        self.zoom_limit = float(max_zoom)
        self.max_zoom = max(self.zoom_limit, self.min_zoom)
        self.zoom = 1.0
        self.cam_x = 0.0
        self.cam_y = 0.0
        self.reset()

    @property
    def viewport_width(self) -> float:
        return self.window_width - self.panel_width

    def is_in_world_view(self, screen_x: float, screen_y: float) -> bool:
        return 0.0 <= screen_x < self.viewport_width and 0.0 <= screen_y <= self.window_height

    def is_on_world(self, screen_x: float, screen_y: float) -> bool:
        """On the drawn world, not the sidebar or the dark border around a smaller world."""
        wx, wy = self.screen_to_world(screen_x, screen_y)
        return (self.is_in_world_view(screen_x, screen_y)
                and 0 <= wx <= self.world_width and 0 <= wy <= self.world_height)

    def resize(self, window_width: float, window_height: float) -> None:
        """Keep the view across a window size change; a fitted world stays fitted."""
        fitted = self.zoom <= self.min_zoom * 1.000001
        focus_x = self.cam_x - (self.panel_width * 0.5) / self.zoom
        self.window_width = float(window_width)
        self.window_height = float(window_height)
        self.min_zoom = min(self.viewport_width / self.world_width,
                            self.window_height / self.world_height)
        self.max_zoom = max(self.zoom_limit, self.min_zoom)
        self.zoom = min(self.zoom, self.max_zoom)
        if fitted or self.zoom <= self.min_zoom:
            self.reset()
            return
        self.cam_x = focus_x + (self.panel_width * 0.5) / self.zoom
        self._clamp()

    def reset(self) -> None:
        self.zoom = self.min_zoom
        self.cam_x = self.world_width * 0.5 + (self.panel_width * 0.5) / self.zoom
        self.cam_y = self.world_height * 0.5

    def screen_to_world(self, sx: float, sy: float) -> tuple[float, float]:
        wx = self.cam_x + (sx - self.window_width * 0.5) / self.zoom
        wy = self.cam_y + (sy - self.window_height * 0.5) / self.zoom
        return wx, wy

    def world_to_screen(self, wx: float, wy: float) -> tuple[float, float]:
        sx = self.window_width * 0.5 + (wx - self.cam_x) * self.zoom
        sy = self.window_height * 0.5 + (wy - self.cam_y) * self.zoom
        return sx, sy

    def _clamp(self) -> None:
        focus_x = self.cam_x - (self.panel_width * 0.5) / self.zoom
        focus_y = self.cam_y
        dx=min(self.world_width,self.viewport_width/self.zoom)/2
        dy=min(self.world_height,self.window_height/self.zoom)/2
        focus_x=max(dx,min(self.world_width-dx,focus_x))
        focus_y=max(dy,min(self.world_height-dy,focus_y))
        self.cam_x = focus_x + (self.panel_width * 0.5) / self.zoom
        self.cam_y = focus_y

    def zoom_at(self, sx: float, sy: float, scroll_y: float) -> bool:
        if scroll_y == 0 or not self.is_in_world_view(sx, sy):
            return False
        old_zoom = self.zoom
        factor = 1.15 ** scroll_y
        new_zoom = max(self.min_zoom, min(self.max_zoom, old_zoom * factor))
        if abs(new_zoom - old_zoom) < 1e-6:
            return False
        inv_delta = (1.0 / old_zoom) - (1.0 / new_zoom)
        self.cam_x += (sx - self.window_width * 0.5) * inv_delta
        self.cam_y += (sy - self.window_height * 0.5) * inv_delta
        self.zoom = new_zoom
        self._clamp()
        return True

    def pan(self, dx: float, dy: float) -> None:
        self.cam_x -= dx / self.zoom
        self.cam_y -= dy / self.zoom
        self._clamp()

    def apply_to(self, camera) -> None:
        camera.position = (self.cam_x, self.cam_y)
        camera.zoom = self.zoom


class AssetLibrary:
    """Caches GPU textures for background, modular organism morphologies, and food types."""

    def __init__(self, arcade_module):
        self._arcade = arcade_module
        self._background_cache: dict[tuple[int, int], object] = {}
        self._food_styles: dict[str, FoodStyle] = dict(BUILTIN_FOOD_STYLES)
        self._food_textures: dict[str, list] = {}
        self._organism_generators: dict[str, Callable[[], list[Image.Image]]] = {
            "ciliate": lambda: generate_organism_frames("herbivore", frame_count=12, width=96, height=48),
            "herbivore": lambda: generate_organism_frames("herbivore", frame_count=12, width=96, height=48),
            "omnivore": lambda: generate_organism_frames("omnivore", frame_count=12, width=96, height=48),
            "predator": lambda: generate_organism_frames("predator", frame_count=12, width=96, height=48),
        }
        self._organism_frames: dict[str, list] = {}
        self._plates = {}
        self._mouths = {}
        self._sensors = {}
        self._nucleus_texture = None

    def register_food_style(self, style: FoodStyle) -> None:
        """Register or override a visual food style."""
        self._food_styles[style.name] = style
        self._food_textures.pop(style.name, None)

    def register_organism_shape(
        self, shape_id: str, generator: Callable[[], list[Image.Image]]
    ) -> None:
        """Register or override an organism morphology frame generator."""
        self._organism_generators[shape_id] = generator
        self._organism_frames.pop(shape_id, None)

    def background_texture(self, width: int, height: int):
        key = (int(width), int(height))
        tex = self._background_cache.get(key)
        if tex is None:
            img = generate_background_image(key[0], key[1])
            tex = self._arcade.Texture(img, name=f"bg_{key[0]}x{key[1]}")
            self._background_cache[key] = tex
        return tex

    def food_textures(self, food_type: str = "default") -> list:
        key = food_type if food_type in self._food_styles else "default"
        # Share GPU textures between "default" and "algae"
        canonical = "algae" if key == "default" else key
        textures = self._food_textures.get(canonical)
        if textures is None:
            style = self._food_styles[canonical]
            images = generate_food_images(style)
            textures = [
                self._arcade.Texture(img, name=f"food_{canonical}_{i}")
                for i, img in enumerate(images)
            ]
            self._food_textures[canonical] = textures
        return textures

    def organism_frames(self, shape_id: str = "herbivore") -> list:
        key = shape_id if shape_id in self._organism_generators else "herbivore"
        canonical = "herbivore" if key == "ciliate" else key
        frames = self._organism_frames.get(canonical)
        if frames is None:
            images = self._organism_generators[canonical]()
            frames = [
                self._arcade.Texture(img, name=f"org_{canonical}_{i}")
                for i, img in enumerate(images)
            ]
            self._organism_frames[canonical] = frames
        return frames

    def locomotion_frames(self, shape, tail, fins):
        # Quantise only the artwork. All movement calculations remain continuous.
        shape = "herbivore" if shape == "ciliate" else shape
        key = (shape, *limb_levels(tail, fins))
        if key not in self._organism_frames:
            images = generate_organism_frames(shape, tail=key[1]/6, fins=key[2]/6)
            self._organism_frames[key] = [self._arcade.Texture(img, name=f"limbs_{key}_{i}")
                                           for i,img in enumerate(images)]
        return self._organism_frames[key]

    def sensor_texture(self, senses, degrees):
        # Quantise only the artwork. Keep the simulation traits at full precision.
        key = sensor_levels(senses, degrees)
        if key not in self._sensors:
            self._sensors[key] = self._arcade.Texture(sensor_image(*key), name=f"sensors_{key}")
        return self._sensors[key]

    def mouth_texture(self, attack, meat):
        key = mouth_levels(attack, meat)
        if key not in self._mouths:
            self._mouths[key] = self._arcade.Texture(mouth_image(*key), name=f"mouth_{key}")
        return self._mouths[key]

    def armour_texture(self, value):
        # Only the graphic is quantised. Combat uses the exact inherited value.
        level = round(value*10)
        if level not in self._plates:
            self._plates[level] = self._arcade.Texture(armour_image(level), name=f"armour_{level}")
        return self._plates[level]

    def nucleus_texture(self):
        if self._nucleus_texture is None:
            img = generate_nucleus_image()
            self._nucleus_texture = self._arcade.Texture(img, name="org_nucleus")
        return self._nucleus_texture
