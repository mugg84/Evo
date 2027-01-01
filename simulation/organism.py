"""Organism movement in world coordinates. Angles are in radians."""
from dataclasses import dataclass
import math

from simulation.brain import Brain
from simulation.thermal import ThermalTraits
from simulation.diet import Digestion
from simulation.genetics import Body


@dataclass(slots=True)
class Organism:
    x: float
    y: float
    heading: float
    energy: float
    brain: Brain
    body: Body | None = None
    digestion: Digestion | None = None

    born_tick: int = 0
    swim: float = .5
    uid: int = 0
    vx: float = 0.
    vy: float = 0.
    oxygen: float = 1.
    aquatic: float = .5
    thermal: ThermalTraits | None = None
    sleeping: bool = False
    smell_trait: float = 0.
    odours: tuple = (0.,)*6
    night_trait: float = 0.
    pain: float = 0.
    touched: bool = False
    vibration: tuple = (0.,0.,0.)
    fatigue: float = 0.  # 1 = fatigue_seconds of normal activity
    wake_until: int = 0  # First tick on which sleep may start again.
    sleep_tick: int = 0  # Start of the current or last sleep bout.
    oxygen_lock: bool = False
    contacts: tuple = (0,)*8  # Identities touched on the last tick (rest.CONTACTS).
    days: int = 0
    day_rest: int = 0
    nights: int = 0
    night_rest: int = 0
    ready_tick: int = 0
    willingness: float | None = None
    oxygen_trend: float = 0.  # Normalised change over the last physiology update.
    mate_scent: tuple = (0.,0.,0.,0)  # Strength, unit direction in world axes, source identity.
    hurt: float = 0.  # Damage taken, fading with the injury half-life.
    @property
    def visual_scale(self):
        return self.body.genes.size if self.body else None

    def move(self, speed, angular_speed, dt, wrap):
        self.heading = (self.heading + angular_speed * dt) % math.tau
        distance = speed * dt
        cosine, sine = math.cos(self.heading), math.sin(self.heading)
        self.vx, self.vy = speed*cosine, speed*sine
        self.x, self.y = wrap(self.x + distance*cosine, self.y + distance*sine)

    def spend_energy(self, speed, max_speed, basal_rate, movement_rate, dt):
        fraction = abs(speed) / max_speed if max_speed else 0.0
        self.energy -= (basal_rate + fraction * movement_rate) * dt
        if self.energy < 1e-10:  # Remove floating-point residue at starvation.
            self.energy = 0.0
