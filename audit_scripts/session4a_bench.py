"""Approved session 4A benchmarks. Seed 42, 300 creatures, same food at 1x, 4x, 9x area.

    python session4a_bench.py OUT_DIR [--resume]

--resume keeps the results already in OUT_DIR and runs only the rest of the plan.

Every run is a separate process. Stops for good after 20 minutes; finished results are kept.
"""
import ctypes
import gc
import json
import statistics
import subprocess
import sys
from pathlib import Path
from time import perf_counter

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SIZES = ((1400, 1000), (2800, 2000), (4200, 3000))
LIMIT = 20*60
# name: (evolution overrides, block births, warm-up ticks, timed ticks)
SCENARIOS = {'natural': ({}, False, 300, 1800),
             'scent': (dict(minimum_mating_age_s=1), True, 90, 1800)}


def memory():
    """(current, peak) working set of this process in MB (Windows)."""
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [('cb', wintypes.DWORD), ('faults', wintypes.DWORD)] + [
            (n, ctypes.c_size_t) for n in ('peak', 'current', 'a', 'b', 'c', 'd', 'e', 'f')]
    info = Counters(cb=ctypes.sizeof(Counters))
    kernel, psapi = ctypes.WinDLL('kernel32'), ctypes.WinDLL('psapi')
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
    if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(info), info.cb):
        raise OSError('memory query failed')
    return info.current/2**20, info.peak/2**20


def setup(size, evolution=None):
    sys.path.insert(0, str(ROOT))
    sys.dont_write_bytecode = True
    import configuration
    from main import create_world
    cfg = configuration.load()
    cfg['evolution']['csv_auto'] = 0
    cfg['evolution'].update(evolution or {})
    cfg['world']['width'], cfg['world']['height'] = size
    return cfg, create_world


def grids(w):
    t = w.terrain
    arrays = [t.elevation, t.depth, *t.cdf.values(), w.climate.temperature, w.mobility.cost, w.mobility.water,
              w.mobility.drag, w.mobility.preference, w.shelter.strength, w.shelter.kind]
    return sum(a.nbytes for a in arrays)/2**20


def run_ticks(size, scenario, parts=False):
    evolution, block, warm, ticks = SCENARIOS[scenario]
    cfg, create_world = setup(size, evolution)
    w = create_world(cfg)
    if block:
        w.mating.pairs = lambda world: ()
    for _ in range(warm):
        w.step()
    spent = {}
    if parts:
        def timed(owner, name, label):
            original = getattr(owner, name)

            def wrapper(*args, **kwargs):
                start = perf_counter()
                result = original(*args, **kwargs)
                spent[label] = spent.get(label, 0.) + perf_counter()-start
                return result
            setattr(owner, name, wrapper)
        from simulation import neighbours
        timed(w, '_nearby', 'spatial search (all uses)')
        timed(neighbours, 'observe', 'neighbour sensing (includes its search)')
        timed(w.mating, 'sense_mates', 'scent search')
        timed(w.mating, 'pairs', 'mating pairs')
        timed(w, '_sense', 'all sensing')
    start = perf_counter()
    for _ in range(ticks):
        w.step()
    result = dict(ms=1000*(perf_counter()-start)/ticks, alive=len(w.organisms), food=len(w.food),
                  pulses=len(w.mating.puffs))
    if parts:
        result['parts'] = {k: 1000*v/ticks for k, v in spent.items()}
        # Terrain lookups on their own: fresh random positions each time, as many as creatures.
        rng = np.random.default_rng(0)
        rows, cols = w.terrain.elevation.shape
        cells = [(rng.integers(0, rows, 300), rng.integers(0, cols, 300)) for _ in range(2000)]
        arrays = (w.terrain.elevation, w.climate.temperature, w.mobility.cost, w.mobility.drag,
                  w.mobility.preference, w.shelter.strength)
        start = perf_counter()
        for cell in cells:
            for a in arrays:
                a[cell]
        result['parts']['terrain lookups (6 grids x 300)'] = 1000*(perf_counter()-start)/len(cells)
    return result


def run_generation(size):
    cfg, create_world = setup(size)
    from graphics.landscape import shelter_image
    from simulation.landscape import Landscape
    gc.collect()
    base, _ = memory()
    start = perf_counter()
    w = create_world(cfg)
    world_s = perf_counter()-start
    _, peak_world = memory()
    gc.collect()
    steady_world, _ = memory()
    start = perf_counter()
    image = shelter_image(w.terrain, w.shelter)
    image_s = perf_counter()-start
    _, peak_image = memory()
    size_px = image.size
    del image
    gc.collect()
    steady, _ = memory()
    start = perf_counter()
    Landscape(*size, cfg['terrain'])
    terrain_s = perf_counter()-start
    return dict(world_s=world_s, terrain_s=terrain_s, image_s=image_s, image=size_px, base_mb=base,
                peak_world_mb=peak_world, peak_image_mb=peak_image, steady_mb=steady,
                steady_world_mb=steady_world, grids_mb=grids(w))


def run_render(size):
    cfg, create_world = setup(size)
    import graphics.background_music

    class Silent:
        def control(self, action):
            return ''
    graphics.background_music.BackgroundMusic = Silent
    from graphics.experiment import ExperimentWindow
    start_config = setup(SIZES[0])[0]
    win = ExperimentWindow(create_world, start_config)
    win._action('Cancel')
    win._reset_world_state(create_world(cfg))
    win.paused = True
    out = {}
    for name, zoom in (('overview', None), ('1x', 1.), ('4x', 4.)):
        c = win.camera_ctrl
        c.reset()
        if zoom:
            c.zoom = zoom
            c.cam_x = size[0]/2 + win.PANEL/(2*zoom)
            c.cam_y = size[1]/2
            c._clamp()
        for _ in range(5):
            win.on_draw()
        win.ctx.finish()
        times = []
        for _ in range(200):
            start = perf_counter()
            win.on_draw()
            win.ctx.finish()
            times.append(1000*(perf_counter()-start))
        out[name] = dict(median_ms=statistics.median(times), p95_ms=float(np.percentile(times, 95)),
                         zoom=c.zoom, creatures=len(win._org_body_sprites), food=len(win._food_sprites))
    current, peak = memory()
    out['memory'] = dict(current_mb=current, peak_mb=peak)
    win.close()
    return out


def child(kind, index, *extra):
    size = SIZES[int(index)]
    if kind == 'generation':
        return run_generation(size)
    if kind == 'render':
        return run_render(size)
    return run_ticks(size, extra[0], parts=kind == 'parts')


def main(out, resume=False):
    out.mkdir(parents=True, exist_ok=True)
    plan = [('natural', ['ticks', i, 'natural']) for _ in range(3) for i in range(3)]
    plan += [('scent', ['ticks', i, 'scent']) for _ in range(3) for i in range(3)]
    plan += [(f'parts_{s}', ['parts', i, s]) for s in SCENARIOS for i in range(3)]
    plan += [('generation', ['generation', i]) for _ in range(3) for i in range(3)]
    plan += [('render', ['render', i]) for i in range(3)]
    results, began = [], perf_counter()
    if resume:
        results = json.loads((out/'results.json').read_text())
        assert [(r['name'], r['size']) for r in results] == [(n, a[1]) for n, a in plan[:len(results)]]
    for number, (name, args) in enumerate(plan[len(results):], len(results)+1):
        left = LIMIT - (perf_counter()-began)
        if left <= 0:
            print('STOPPED at the 20-minute limit', flush=True)
            break
        try:
            done = subprocess.run([sys.executable, '-X', 'faulthandler', __file__, '--child', *map(str, args)],
                                  capture_output=True, text=True, timeout=left)
        except subprocess.TimeoutExpired:
            print(f'STOPPED at the 20-minute limit during {name} {args}', flush=True)
            break
        if done.returncode:
            # A crash can leave both streams empty, so the exit code is always recorded.
            report = (f'FAILED {name} {args}: exit {done.returncode} (0x{done.returncode & 0xffffffff:08X})\n'
                      f'stdout: {done.stdout[-2000:]}\nstderr: {done.stderr[-6000:]}')
            (out/'failure.txt').write_text(report)
            print(report, flush=True)
            break  # Report; do not retry.
        results.append(dict(name=name, size=args[1], result=json.loads(done.stdout.strip().splitlines()[-1])))
        (out/'results.json').write_text(json.dumps(results, indent=1))
        print(f'{number}/{len(plan)} {name} size {args[1]} done at {perf_counter()-began:.0f}s', flush=True)
    print(f'{len(results)}/{len(plan)} runs in {perf_counter()-began:.0f}s', flush=True)


if __name__ == '__main__':
    if sys.argv[1] == '--child':
        print(json.dumps(child(*sys.argv[2:])))
    else:
        main(Path(sys.argv[1]), '--resume' in sys.argv[2:])
