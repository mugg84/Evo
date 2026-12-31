"""One fixed-weight controller per organism."""
from copy import deepcopy

import numpy as np


class Brain:
    # Optional diagonal feedback, one connection per hidden neuron.
    feedback = state = None

    def enable_recurrence(self):
        if self.feedback is None:
            self.feedback = np.zeros(self.hidden.shape[1])
            self.state = np.zeros_like(self.feedback)

    def mutate_feedback(self, rng, probability, strength):
        mask = rng.random(self.feedback.shape) < probability
        self.feedback[mask] += rng.normal(0., strength, np.count_nonzero(mask))

    def __init__(self, rng, hidden_neurons, inputs=4):
        self.ids = tuple(range(hidden_neurons))
        # The last row of each matrix holds bias weights.
        self.hidden = rng.normal(0, 0.5, (inputs + 1, hidden_neurons))
        self.output = rng.normal(0, hidden_neurons ** -0.5, (hidden_neurons + 1, 2))

    def grow(self, identity, rng):
        # Preserve the last output row (bias). New outgoing weights start silent.
        column = rng.normal(0., .5, (self.hidden.shape[0], 1))
        self.hidden = np.hstack((self.hidden, column))
        self.output = np.insert(self.output, len(self.ids), 0., axis=0)
        self.ids += (identity,)
        if self.feedback is not None:
            self.feedback = np.append(self.feedback, 0.)
            self.state = np.append(self.state, 0.)

    def shrink(self, index):
        self.hidden = np.delete(self.hidden, index, axis=1)
        self.output = np.delete(self.output, index, axis=0)
        self.ids = self.ids[:index] + self.ids[index+1:]
        if self.feedback is not None:
            self.feedback = np.delete(self.feedback, index)
            self.state = np.delete(self.state, index)

    def decide(self, signals, *, use_state=True):
        """Return signed steering and a fraction of maximum speed."""
        # Inspector queries never advance the state.
        drive = signals @ self.hidden[:-1] + self.hidden[-1]
        if use_state and self.feedback is not None:
            drive += self.state * self.feedback
        hidden = np.tanh(drive)
        action = np.tanh(hidden @ self.output[:-1] + self.output[-1])
        return (float(action[0]), float((action[1]+1)/2), *map(float, action[2:]))

    def inherit(self, rng, probability, strength):
        """Copy both matrices and independently perturb selected weights and biases."""
        child = deepcopy(self)
        for weights in (child.hidden, child.output):
            mask = rng.random(weights.shape) < probability
            weights[mask] += rng.normal(0.0, strength, np.count_nonzero(mask))
        if child.feedback is not None:
            child.state.fill(0.)
        return child
