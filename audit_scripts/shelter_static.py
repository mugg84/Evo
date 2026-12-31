"""Audit A6: what cover and sleeping change for a strike, computed from the rules. No simulation steps."""
from pathlib import Path
import numpy as np
from common import saves
from simulation import checkpoint
from profile_evolution import create_world

for key in ('13-32-45', '17-54-19', 'long test'):
    w = checkpoint.load(Path(next(p for p in saves() if key in Path(p).name)), create_world)[0]
    agility = np.array([o.body.genes.agility for o in w.organisms])
    size = np.array([o.body.genes.size for o in w.organisms])
    reach = 8 * size.mean() + 2                    # strike range between two average bodies
    a, v = agility.mean(), agility.mean()
    level = w.shelter.strength
    covered = level[level > .25].mean()
    print(f'{key}: evasion {w.evasion}, hit chance awake {a/(a+w.evasion*v):.2f} asleep 1.00; strike range {reach:.1f}; '
          f'cover>0.25 on {np.mean(level>.25):.1%} of map, mean strength there {covered:.2f}; '
          f'chance a covered target is missed by sight at strike range {0.75*covered*min(1, reach/12):.2f}, far away {0.75*covered:.2f}')
