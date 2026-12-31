"""Static temperatures in simulated degrees Celsius, with periodic map edges."""
from typing import NamedTuple
import numpy as np
from simulation.landscape import noise


class ThermalTraits(NamedTuple):
    optimum: float
    tolerance: float

    def penalty(self, temperature):
        # A broad comfort range costs energy even in favourable conditions.
        excess = max(0., abs(temperature - self.optimum) - self.tolerance)
        return .08 * (self.tolerance / 6.)**2 + min(1.5, (excess / 14.)**2)


class Climate:
    def __init__(self, terrain, genetics, seed):
        self.genetics = genetics
        self.rng = np.random.default_rng([seed, 75])
        self.x_scale = terrain.x_scale
        self.y_scale = terrain.y_scale
        z = terrain.elevation
        rows, cols = z.shape
        rng = np.random.default_rng([terrain.key[0], 76])
        latitude = (np.arange(rows)[:, None] + .5) / rows
        regional = noise(rng, rows, cols, 4, 6)
        anomaly = -10*np.cos(2*np.pi*latitude) + 4*np.tanh(regional)
        land = 22 + anomaly - 5*np.maximum(z, 0)
        water = 20 + .55*anomaly - 1.5*terrain.depth
        self.temperature = np.clip(np.where(z < 0, water, land), -10., 40.)

    def sample(self, x, y):
        rows, cols = self.temperature.shape
        return self.temperature[(y*self.y_scale).astype(np.intp) % rows,
                                (x*self.x_scale).astype(np.intp) % cols]

    def local(self, o):
        rows, cols = self.temperature.shape
        return float(self.temperature[int(o.y*self.y_scale) % rows, int(o.x*self.x_scale) % cols])

    def founder(self):
        spread = self.genetics.variation if self.genetics else 0.
        return ThermalTraits(20 + 20*spread*self.rng.uniform(-1, 1),
                             6 + 5*spread*self.rng.uniform(-1, 1))

    def inherit(self, traits):
        if not self.genetics:
            return traits
        optimum, tolerance = traits
        if self.rng.random() < self.genetics.chance:
            optimum += self.rng.normal(0, 20*self.genetics.strength)
        if self.rng.random() < self.genetics.chance:
            tolerance += self.rng.normal(0, 10*self.genetics.strength)
        return ThermalTraits(min(40., max(-10., optimum)), min(15., max(1., tolerance)))
