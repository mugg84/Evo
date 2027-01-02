"""Behaviour over the last WINDOW simulated seconds. Observation only.

Every 5 s the food web keeps each creature's cumulative feeding and combat counters.
Recent behaviour is the counter now minus the counter WINDOW ago, so nothing runs per
tick and the history never grows beyond the window.
"""
from typing import NamedTuple

WINDOW = 120    # Simulated seconds.
MARKS = WINDOW//5 + 1
OBSERVED = 60   # A creature watched for less than this says nothing about its habits.
RELIES = .5     # Share of feeding energy that makes a creature depend on one source.


class Counts(NamedTuple):
    plants: float = 0.  # Energy from plants and fungi.
    scavenged: float = 0.
    hunted: float = 0.  # Energy from own kills.
    meals: int = 0
    strikes: int = 0
    kills: int = 0


NONE = Counts()


def counts(h):
    return Counts(h.nonmeat, h.carrion, h.hunted, h.feeds, h.strikes, h.kills)


def mark(world, web):
    # Creatures which never fed or struck are left out: missing means zero.
    living = {}
    for o in world.organisms:
        h = web.records[o.uid]
        if h.feeds or h.strikes:
            living[o.uid] = counts(h)
    return (world.history.tick, living)


def restore(marks, now):
    result = [(tick, {int(uid): Counts(*values) for uid, values in living.items()})
              for tick, living in marks]
    ticks = [tick for tick, _ in result]
    if not 0 < len(result) <= MARKS or ticks != sorted(ticks) or not 0 <= ticks[0] <= ticks[-1] <= now:
        raise ValueError('Invalid recent behaviour data')
    return result


def _base(world, web):
    earliest = world.history.tick - WINDOW*world.ticks_per_second
    return next((m for m in web.marks if m[0] >= earliest), web.marks[-1])


def since(world, web, o, base=None):
    """(counter changes, seconds observed) of one living creature inside the window."""
    tick, living = base or _base(world, web)
    before = NONE if o.born_tick > tick else living.get(o.uid, NONE)
    changes = Counts(*(a-b for a, b in zip(counts(web.records[o.uid]), before)))
    return changes, (world.history.tick - max(o.born_tick, tick))/world.ticks_per_second


def living(world, web):
    """Seconds the window covers and (organism, changes, seconds observed) for the living."""
    base = _base(world, web)
    covered = (world.history.tick - base[0])/world.ticks_per_second
    return covered, [(o, *since(world, web, o, base)) for o in world.organisms]
