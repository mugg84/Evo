"""Fresh-world check for redesign session 1.  python session1_world.py SCRATCH_DIR [seconds]"""
import copy
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import configuration
from main import create_world
from simulation import checkpoint, redesign as R

FAILED = []


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail else ''))
    if not ok:
        FAILED.append(name)


def config():
    cfg = configuration.load()
    cfg['evolution']['csv_auto'] = 0
    return cfg


def state(w):
    return [(o.uid, o.x, o.y, o.heading, o.energy, o.oxygen, o.oxygen_trend, tuple(o.mate_scent), o.sleeping,
             o.brain.hidden.tobytes(), o.brain.output.tobytes()) for o in w.organisms]


def main(scratch, seconds):
    cfg = config()
    w = create_world(cfg)
    stats = dict(births=0, changed=0, expected=0., block=0, block_changed=0)
    original = w.mating.birth

    def birth(world, a, b):
        child = original(world, a, b)
        brain = child.brain
        stats['births'] += 1
        assert brain.hidden.shape == (117, len(brain.ids)) and brain.output.shape == (len(brain.ids)+1, 5)
        for column, identity in enumerate(brain.ids):
            sources = [p.hidden[:, p.ids.index(identity)] for p in (a.brain, b.brain) if identity in p.ids]
            if not sources:
                continue          # A neuron added by this birth.
            mine = brain.hidden[:, column]
            best = max(sources, key=lambda s: int((s == mine).sum()))
            stats['changed'] += int((mine != best).sum())
            stats['expected'] += mine.size
            rows = slice(world.extra_start, world.extra_start+R.WIDTH)
            stats['block'] += R.WIDTH
            stats['block_changed'] += int((mine[rows] != best[rows]).sum())
        return child

    w.mating.birth = birth
    hz = w.ticks_per_second
    seen = np.zeros(R.WIDTH, int)
    low, high = np.full(R.WIDTH, np.inf), np.full(R.WIDTH, -np.inf)
    sense = w._sense

    def watched(selected=None, frame=None):
        signals = sense(selected, frame)
        if frame is not None:
            block = signals[:, w.extra_start:w.extra_start+R.WIDTH]
            seen[:] += (block != 0).any(axis=0)
            low[:] = np.minimum(low, block.min(axis=0))
            high[:] = np.maximum(high, block.max(axis=0))
        return signals

    w._sense = watched
    for _ in range(seconds*hz):
        w.step()
    w._sense, w.mating.birth = sense, original
    print(f'ran {seconds} s: population {len(w.organisms)}, births {w.history.births}, deaths {w.history.deaths}')
    for name, n, a, b in zip(R.NAMES, seen, low, high):
        print(f'    {name:20} nonzero in {n:6} ticks, range {a:+.3f} .. {b:+.3f}')
    check('reproduction occurred', stats['births'] > 0, str(stats['births']))
    rate = stats['changed']/max(1, stats['expected'])
    block = stats['block_changed']/max(1, stats['block'])
    check('child weights inherited from a parent, about 5% mutated (all rows)', .04 < rate < .06, f'{rate:.4f}')
    check('same mutation rate in the new rows', .04 < block < .06, f'{block:.4f}')
    check('every new input was used and stayed in range',
          bool((seen > 0).all() and (low >= -1).all() and (high <= 1).all()))
    check('all living brains keep 116 inputs',
          all(o.brain.hidden.shape[0] == 117 for o in w.organisms))

    checkpoint.DIRECTORY = scratch
    for old in scratch.glob('session1*.evo'):
        old.unlink()
    path = checkpoint.save(w, cfg, 1.0, title='session1')
    loaded = checkpoint.load(path, create_world)[0]
    check('saves and reloads with identical creature state', state(loaded) == state(w))
    for _ in range(20*hz):
        w.step()
        loaded.step()
    check('reloaded world continues identically for 20 s', state(loaded) == state(w),
          f'{len(w.organisms)} vs {len(loaded.organisms)}')

    old = sorted((Path(__file__).resolve().parents[1]/'saves').glob('*.evo'))
    if old:
        try:
            checkpoint.load(old[0], create_world)
            check('pre-redesign save is rejected', False)
        except ValueError as exc:
            check('pre-redesign save is rejected', 'before the redesign' in str(exc), str(exc))

    # Features switched off, then on mid-run through the same calls the hotkeys use.
    cfg = config()
    cfg['organisms']['initial_population'] = 40
    cfg['terrain'].update(respiration=0, movement=0, temperature=0)
    cfg['brain'].update(predation=0, shelter=0, sensory_memory=0, recurrence=0)
    w = create_world(cfg)
    for _ in range(30):
        w.step()
    block = w._sense(w.organisms[0])[0][w.extra_start:]
    check('features off: new inputs read 0', not block[R.JAW:].any(), f'{w.inputs} inputs')
    before = [o.brain.hidden[w.extra_start:].copy() for o in w.organisms]
    seed = cfg['world']['random_seed']
    w.enable_predation(seed)
    w.enable_shelter(seed)
    w.enable_memory()
    w.enable_recurrence()
    w.enable_movement(seed)
    w.enable_temperature(seed)
    w.enable_respiration(seed)
    same = all(np.array_equal(o.brain.hidden[w.extra_start:], old) for o, old in zip(w.organisms, before))
    for _ in range(30):
        w.step()
    o = w.organisms[0]
    signals = w._sense(o)[0]
    check('enabled mid-run: 116 inputs, block and bias rows unmoved', w.inputs == 116 and same, f'{w.inputs}')
    check('enabled mid-run: oxygen just before the new block', signals[w.oxygen_input] == o.oxygen)

    print('\nFAILED:', FAILED if FAILED else 'none')
    sys.exit(bool(FAILED))


if __name__ == '__main__':
    main(Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 600)
