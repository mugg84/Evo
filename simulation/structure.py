"""One optional structural change per birth, with stable inherited neuron IDs."""
import numpy as np

DEFAULTS = dict(min_neurons=4, max_neurons=24, add_neuron_pct=2.,
                remove_neuron_pct=2., neuron_cost=.0025)


def validate(cfg):
    lo, start, hi = (cfg[k] for k in ('min_neurons', 'hidden_neurons', 'max_neurons'))
    if not all(type(v) is int for v in (lo, start, hi)) or not 1 <= lo <= start <= hi <= 512:
        raise ValueError('Brain size must satisfy 1 ≤ minimum ≤ starting neurons ≤ maximum ≤ 512.')
    add, remove = cfg['add_neuron_pct'], cfg['remove_neuron_pct']
    if not (0 <= add <= 100 and 0 <= remove <= 100 and add + remove <= 100):
        raise ValueError('Neuron addition and removal probabilities must total at most 100%.')
    if not 0 <= cfg['neuron_cost'] <= 1e6:
        raise ValueError('Invalid neuron upkeep.')


class Structure:
    def __init__(self, cfg, seed):
        validate(cfg)
        self.low, self.high = cfg['min_neurons'], cfg['max_neurons']
        self.add = cfg['add_neuron_pct'] / 100
        self.remove = cfg['remove_neuron_pct'] / 100
        self.cost = cfg['neuron_cost']
        self.next_id = cfg['hidden_neurons']
        self.rng = np.random.default_rng([seed, 1203])

    def mutate(self, brain):
        # A blocked change at a bound is a no-op, never a forced opposite change.
        roll = self.rng.random()
        n = len(brain.ids)
        if roll < self.add:
            if n < self.high:
                brain.grow(self.next_id, self.rng)
                self.next_id += 1
        elif roll < self.add + self.remove and n > self.low:
            brain.shrink(int(self.rng.integers(n)))


class _Bucket:
    """Packed, fixed-width network rows. Only changed members need copying."""
    def __init__(self, sample, count):
        self.members = []
        self.slots = {}
        self.capacity = count + max(2,count//8)
        self.first = np.empty((self.capacity,*sample.hidden.shape))
        self.last = np.empty((self.capacity,*sample.output.shape))
        self.states = self.feedback = None
        if sample.feedback is not None:
            self.states = np.empty((self.capacity,len(sample.ids)))
            self.feedback = np.empty_like(self.states)

    def sync(self, members, indices):
        positions = dict(zip(members,indices))
        for brain in self.slots.keys()-positions.keys():
            i = self.slots.pop(brain)
            tail = self.members.pop()
            if tail is brain:
                continue
            j = len(self.members)
            self.members[i] = tail
            self.slots[tail] = i
            self.first[i],self.last[i] = self.first[j],self.last[j]
            if self.states is not None:
                self.feedback[i],self.states[i] = self.feedback[j],self.states[j]
                tail.state = self.states[i]
        for brain in members:
            if brain in self.slots:
                continue
            i = len(self.members)
            self.slots[brain] = i
            self.members.append(brain)
            self.first[i],self.last[i] = brain.hidden,brain.output
            if self.states is not None:
                self.feedback[i],self.states[i] = brain.feedback,brain.state
                brain.state = self.states[i]
        self.rows = np.array([positions[b] for b in self.members],dtype=np.intp)


class BrainGroups:
    """Organise by hidden width, scatter decisions in simulation order."""
    def __init__(self, brains):
        self.inputs = brains[0].hidden.shape[0] - 1
        self.outputs = brains[0].output.shape[1]
        self.groups = {}
        self.sync(brains)

    def sync(self,brains):
        self.brains = brains
        buckets = {}
        for i,b in enumerate(brains):
            buckets.setdefault(len(b.ids),[]).append(i)
        for width in self.groups.keys()-buckets.keys():
            del self.groups[width]
        for width,indices in buckets.items():
            group = self.groups.get(width)
            n = len(indices)
            if group is None or group.capacity<n or group.capacity>max(8,2*n):
                group = self.groups[width] = _Bucket(brains[indices[0]],n)
            group.sync([brains[i] for i in indices],indices)

    def decide(self, signals, advance):
        result = np.empty((len(self.brains), self.outputs))
        for group in self.groups.values():
            rows = group.rows
            n = len(rows)
            first,last = group.first[:n],group.last[:n]
            drive = (signals[rows, None, :] @ first[:, :-1])[:, 0] + first[:, -1]
            if group.states is not None:
                drive += group.states[:n]*group.feedback[:n]
            hidden = np.tanh(drive)
            if advance and group.states is not None:
                group.states[:n] = hidden
            result[rows] = np.tanh((hidden[:, None, :] @ last[:, :-1])[:, 0] + last[:, -1])
        result[:, 1] = (result[:, 1] + 1) / 2
        return result
