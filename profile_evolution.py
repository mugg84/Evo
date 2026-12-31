"""Read-only benchmark of Evolution's simulation loop, excluding graphics and loading."""
import argparse
from contextlib import ExitStack
import cProfile
from datetime import datetime
import io
from pathlib import Path
import platform
import pstats
from statistics import median
from time import perf_counter
from unittest.mock import patch

import numpy as np
from simulation import checkpoint
from simulation.world import World
from simulation.species import Survey
from simulation.mating import Mating
from simulation.predation import FoodWeb
from simulation import neighbours, accelerator
from presets import VERSION

ROOT = Path(__file__).resolve().parent


def create_world(config):
    return World(config["world"], config["food"], config["organisms"], config["brain"],
                 config["evolution"], config["genetics"], config["diet"], config.get("terrain"))


def simulate(world, ticks):
    for _ in range(ticks):
        world.step()


def timed(method, totals, label):
    def measure(*args, **kwargs):
        start = perf_counter()
        result = method(*args, **kwargs)
        totals[label] += perf_counter() - start
        return result
    return measure


def benchmark(path, ticks):
    def reload_world():
        world,config,_ = checkpoint.load(path, create_world)
        # Reproduce in-memory reports without creating CSVs or touching the save.
        config['evolution']['csv_auto']=0
        world.survey=Survey(world,config,vars(world).pop("survey_state",None))
        return world

    start = perf_counter()
    world = reload_world()
    loading = perf_counter()-start
    hz = world.ticks_per_second
    lines = [f"Evolution {VERSION} CPU benchmark | {path.name}",
             f"Python {platform.python_version()} | NumPy {np.__version__} | {platform.system()}",
             f"Spatial backend {accelerator.status}",
             f"Load and setup {loading:.3f}s | Save size {path.stat().st_size/1e6:.2f} MB",
             f"Initial population {len(world.organisms)}, food {len(world.food)}, {hz} ticks/s",
             f"{ticks} ticks per pass from the same save. Rendering, CSV writes and loading excluded."]
    simulate(world, min(15, ticks))
    elapsed = []
    for _ in range(3):
        world = reload_world()
        start = perf_counter()
        simulate(world, ticks)
        elapsed.append(perf_counter() - start)
    per_tick = median(elapsed) / ticks
    lines.extend([f"Final population {len(world.organisms)}, food {len(world.food)}",
                  "Passes (ms/tick) " + ", ".join(f"{1000*t/ticks:.3f}" for t in elapsed),
                  f"Median {1000*per_tick:.3f} ms/tick | {1/(per_tick*hz):.2f}x real time",
                  f"40x budget {1000/(40*hz):.3f} ms/tick",
                  "", "Approximate time shares, separate instrumented pass"])
    world = reload_world()
    totals = {}
    with ExitStack() as stack:
        for cls, name, label in [(World,'_advance','Movement and metabolism'),
                                 (World,'_decisions','Neural decisions'), (World,'_sense','Sensing'),
                                 (Mating,'steer','Scent and steering'), (FoodWeb,'resolve','Predation and tissue'),
                                 (neighbours,'observe','Neighbour vision'),
                                 (World,'_feed','Feeding'), (World,'_regenerate','Food regeneration')]:
            totals[label] = 0.
            stack.enter_context(patch.object(cls, name, timed(getattr(cls, name), totals, label)))
        start = perf_counter()
        simulate(world, ticks)
        duration = perf_counter() - start
    # _advance includes both sensing and neural decisions. Count each only once.
    totals['Movement and metabolism'] -= (totals['Sensing'] + totals['Neural decisions']
                                          + totals['Scent and steering'] + totals['Predation and tissue'])
    totals['Sensing'] -= totals['Neighbour vision']
    totals['Other tick work and timing overhead'] = duration - sum(totals.values())
    for label, seconds in sorted(totals.items(), key=lambda item: -item[1]):
        lines.append(f"{seconds/duration:6.1%}  {label}")
    world = reload_world()
    profiler = cProfile.Profile()
    profiler.runcall(simulate, world, ticks)
    detail = io.StringIO()
    stats = pstats.Stats(profiler, stream=detail).strip_dirs()
    stats.sort_stats('tottime').print_stats(25)
    stats.sort_stats('cumulative').print_stats(25)
    return "\n".join(lines), detail.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("save", nargs="?", type=Path, default=None)
    parser.add_argument("--ticks", type=int, default=120)
    args = parser.parse_args()
    if args.save is None:
        args.save=max((ROOT/"saves").glob("*.evo"),key=lambda p:p.stat().st_mtime_ns,default=None)
    if args.save is None or not args.save.is_file():
        parser.error("Save missing. Drag your .evo file onto Profile Evolution.bat.")
    if args.ticks < 1:
        parser.error("Use a positive tick count.")
    print(f"Profiling {args.save.name} ...", flush=True)
    summary, detail = benchmark(args.save, args.ticks)
    report = ROOT / datetime.now().strftime("Evolution-Profile-%Y%m%d-%H%M%S-%f.txt")
    report.write_text(summary + "\n" + detail, encoding="utf8")
    print(summary, "\n\nReport saved to", report)
