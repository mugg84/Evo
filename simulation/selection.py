"""Which inherited traits went with breeding or being killed. Observation only.

Each parent link is compared with the adults alive at that time, and each killed
creature with everyone alive, so trait drift over a long run is not read as selection.
The comparison population is refreshed every 5 simulated seconds.
"""
import math
from simulation.report_metrics import TRAITS

KINDS = ('parent', 'killed')
MIN_EVENTS = 30


def _moments(values):
    mean = sum(values)/len(values)
    return mean, math.sqrt(sum((v-mean)**2 for v in values)/len(values))


class Selection:
    def __init__(self, w, state=None):
        if state:
            self.reference = state['reference']
            # Per trait: events, difference sum, squared sum, population SD sum.
            self.sums = state['sums']
            self.events = state['events']
        else:
            self.sums = {kind: {} for kind in KINDS}
            self.events = dict.fromkeys(KINDS, 0)
            self.refresh(w)

    def snapshot(self):
        return dict(reference=self.reference, sums=self.sums, events=self.events)

    def refresh(self, w):
        pop = w.organisms
        tick = w.history.tick
        adults = [k for k, o in enumerate(pop) if not w.mating.immature(o, tick)]
        self.reference = {kind: {} for kind in KINDS}
        if not pop:
            return
        for name, (active, value) in TRAITS.items():
            if not active(w):
                continue
            values = [float(value(w, o)) for o in pop]
            self.reference['killed'][name] = _moments(values)
            # Founders are all "young" at the start; fall back to everyone.
            self.reference['parent'][name] = _moments([values[k] for k in adults] or values)

    def event(self, w, kind, o):
        self.events[kind] += 1
        for name, (mean, sd) in self.reference[kind].items():
            difference = float(TRAITS[name][1](w, o)) - mean
            total = self.sums[kind].setdefault(name, [0, 0., 0., 0.])
            total[0] += 1
            total[1] += difference
            total[2] += difference*difference
            total[3] += sd

    def compare(self, kind, name):
        """(events, mean difference or None, verdict)."""
        n, total, squares, sd = self.sums[kind].get(name, (0, 0., 0., 0.))
        if n < MIN_EVENTS:
            return n, None, 'Too few'
        mean = total/n
        spread = sd/n
        if spread <= 1e-9:
            return n, None, 'No variation'
        error = math.sqrt(max(0., squares/n - mean*mean)/(n-1))
        # Small against both the trait's spread and the sampling noise.
        if abs(mean) < .1*spread or abs(mean) < 2*error:
            return n, mean, 'No clear difference'
        return n, mean, 'Higher' if mean > 0 else 'Lower'
