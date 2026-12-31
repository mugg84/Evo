"""Audit A6: does cover change which creatures can be targeted? Sensing only on saved states, no steps.

    .venv\\Scripts\\python.exe audit_scripts\\shelter_probe.py
Counts observers holding a target within strike range, with the saved cover field and with cover removed.
"""
from pathlib import Path
from common import saves
from simulation import checkpoint
from profile_evolution import create_world
import simulation.world as world_module

total = {True: [0, 0], False: [0, 0]}          # target in cover -> [with cover, cover removed]
for key in ('13-32-45', '14-12-37', '14-36-24', '17-10-45', '17-54-19', 'long test'):
    w = checkpoint.load(Path(next(p for p in saves() if key in Path(p).name)), create_world)[0]
    w._physiology = world_module.Physiology(w)
    pop = w.organisms
    covered = [w.shelter.strength[w.shelter.cell(o.x, o.y)] > .25 for o in pop]
    field = w.shelter.strength
    # Several one-second slots, since a sighting roll is held for one second.
    start = w.history.tick
    for slot in range(30):
        w.history.tick = start + slot * w.ticks_per_second
        for column, strength in ((0, field), (1, field * 0)):
            w.shelter.strength = strength
            frame = world_module.TickData()
            frame.sightings = []
            w._sense(frame=frame)
            for observer, target, distance in getattr(frame, 'targets', ()):
                a, b = pop[observer].body.genes, pop[target].body.genes
                if distance <= 4 * (a.size + b.size) + 2:
                    total[bool(covered[target])][column] += 1
for inside, (with_cover, without) in total.items():
    print(f'target {"in cover (>0.25)" if inside else "in open / light cover"}: in-reach targets {with_cover} with cover, '
          f'{without} with cover removed, change {with_cover / max(without, 1) - 1:+.1%}')
