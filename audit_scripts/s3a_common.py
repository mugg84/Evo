"""Shared helpers for the Session 3A audit. Read-only with respect to simulation/.

Populations are fresh worlds with the shipped (revised Session 2) settings.
Checkpoints go to the directory given on the command line, never to saves/.
Instrumentation wraps methods on one world instance and draws no random numbers.
"""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

import numpy as np

import configuration
from main import create_world
from simulation import checkpoint

SEEDS = (42, 7, 1, 2, 3)


def fresh(seed):
    cfg = configuration.load()
    cfg['evolution']['csv_auto'] = 0
    cfg['world']['random_seed'] = seed
    return create_world(cfg), cfg


def save(world, cfg, path):
    checkpoint.DIRECTORY = Path(path).parent
    return checkpoint.save(world, cfg, 1., title=Path(path).stem)


def load(path):
    world, cfg, _ = checkpoint.load(Path(path), create_world)
    return world, cfg


def digest(world):
    """Fingerprint of the simulation state, for instrumentation checks."""
    h = hashlib.sha256()
    for o in world.organisms:
        h.update(np.array([o.uid, o.x, o.y, o.heading, o.energy, o.oxygen, o.fatigue]).tobytes())
    h.update(str((world.history.births, world.history.deaths, len(world.food),
                  world.web.strikes, world.web.kills)).encode())
    return h.hexdigest()


def pct(values, points=(10, 50, 90)):
    if not len(values):
        return None
    return [round(float(v), 4) for v in np.percentile(values, points)]


def wrapped(world, ax, ay, bx, by):
    dx, dy = bx-ax, by-ay
    dx -= world.width*np.rint(dx/world.width)
    dy -= world.height*np.rint(dy/world.height)
    return dx, dy
