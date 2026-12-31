"""Movement in a periodic height field. A swimming allocation of 0.5 is neutral."""
import numpy as np


class Mobility:
    def __init__(self, terrain, genetics, seed):
        self.genetics = genetics
        self.rng = np.random.default_rng([seed, 72])
        z = terrain.elevation
        rows, cols = z.shape
        self.x_scale = cols / terrain.width
        self.y_scale = rows / terrain.height
        # Central differences wrap across the world edges.
        dx = (np.roll(z, -1, 1) - np.roll(z, 1, 1)) * self.x_scale / 2
        dy = (np.roll(z, -1, 0) - np.roll(z, 1, 0)) * self.y_scale / 2
        slope = np.hypot(dx, dy)
        self.cost = np.where(z < 0, 1., 1. + .6 * slope / (.045 + slope))
        self.water = z < 0
        self.drag = 1. - .25 * np.minimum(terrain.depth, 1.)
        self.preference = np.where(self.water, 1., -1.)

    def initialise(self, organisms):
        if self.genetics:
            spread = self.genetics.variation
            for o in organisms:
                o.swim = float(self.rng.uniform(.5-spread/2, .5+spread/2))

    def inherit(self, parent):
        value = parent.swim
        if self.genetics and self.rng.random() < self.genetics.chance:
            value += self.rng.normal(0., self.genetics.strength)
        return float(min(1., max(0., value)))

    def cell(self, organism):
        rows, cols = self.water.shape
        return (int(organism.y*self.y_scale) % rows, int(organism.x*self.x_scale) % cols)

    def factors(self, organism):
        cell = self.cell(organism)
        efficiency = 1. + .8 * (organism.swim - .5) * self.preference[cell]
        return float(self.drag[cell] * efficiency), float(self.cost[cell])
