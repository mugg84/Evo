"""Heritable multipliers and the physical characteristics fixed at birth."""
import math
from typing import NamedTuple
import numpy as np


METABOLISM = dict(metabolism_enabled=1, metabolic_speed_exponent=.5, recovery_exponent=.5)

TRADEOFFS = dict(agility_power=1., agility_upkeep=0., size_turn_power=1.,
                 muscle_turn_power=0., size_basal_power=1.5, muscle_effort_power=2.,
                 water_shape_extra=0., evasion_pct=32., strike_delay=.6,
                 strike_range=1., heal_rate=.006)
SHAPE_DEFAULTS = dict(shape_enabled=1, shape_exponent=0.20, **TRADEOFFS)


LOCOMOTION = dict(appendages=1, tail_boost_pct=25., tail_cost_pct=40.,
                  fin_turn_pct=40., fin_drag_pct=10., fin_upkeep=.04, fin_saving_pct=25.)


class Genes(NamedTuple):
    size: float = 1.
    muscle: float = 1.
    senses: float = 1.
    vision: float = 1.
    agility: float = 1.
    aspect: float = 1.  # Relative length-to-width ratio, independent of mass.


    tail: float = 0.
    fins: float = 0.
    metabolism: float = 1.


class Body(NamedTuple):
    genes: Genes
    capacity: float
    threshold: float
    reach: float
    speed: float
    turn: float
    range: float
    view_cos: float
    basal: float
    movement: float
    turning: float


def validate(g):
    for k,upper in zip(TRADEOFFS,(1,1e6,3,1,3,4,1,200,60,10,1)):
        if not 0 <= g.get(k,TRADEOFFS[k]) <= upper:
            raise ValueError(f"Invalid {k}")
    if g["metabolism_enabled"] not in (0,1) or not all(
            0 <= g[k] <= 1 for k in ("metabolic_speed_exponent","recovery_exponent")):
        raise ValueError("Check metabolism and its exponents (0 to 1).")
    if g["appendages"] not in (0,1) or not 0 <= g["fin_upkeep"] <= 1e6:
        raise ValueError("Check appendages and fin upkeep.")
    for key in ("tail_boost_pct","tail_cost_pct","fin_turn_pct","fin_drag_pct"):
        if not 0 <= g[key] <= 100:
            raise ValueError("Locomotion percentages must be between 0 and 100.")
    if not 0 <= g.get('fin_saving_pct',25.) <= 75:
        raise ValueError("Fin savings must be between 0 and 75%.")
    if g.get('shape_enabled', 1) not in (0, 1) or not 0 <= g.get('shape_exponent', .20) <= 1:
        raise ValueError("Body shape must be 0 or 1 and the speed/turn exponent between 0 and 1.")
    if not 0.25 <= g["minimum"] <= 1 <= g["maximum"] <= 3:
        raise ValueError("Gene limits must include 1. Minimum 0.25, maximum 3.")
    if g["enabled"] not in (0, 1) or not 0 <= g["turn_cost"] <= 1e6:
        raise ValueError("Check genetics switch and turning cost.")
    for key in ("variation_pct", "mutation_pct", "strength_pct", "sense_share_pct"):
        if not 0 <= g[key] <= 100:
            raise ValueError("Genetic percentages must be between 0 and 100.")


class Genetics:
    def __init__(self, settings, seed):
        settings = {**SHAPE_DEFAULTS, **LOCOMOTION, **METABOLISM, **settings}
        validate(settings)
        self.metabolic_rng = np.random.default_rng([seed, 16801])
        self.metabolic = bool(settings['metabolism_enabled'])
        self.speed_power = settings['metabolic_speed_exponent']
        self.recovery_power = settings['recovery_exponent']
        self.limb_rng = np.random.default_rng([seed, 1302])
        self.appendages = bool(settings['appendages'])
        self.tail_boost = settings['tail_boost_pct']/100.
        self.tail_cost = settings['tail_cost_pct']/100.
        self.fin_turn = settings['fin_turn_pct']/100.
        self.fin_drag = settings['fin_drag_pct']/100.
        self.fin_saving = settings['fin_saving_pct']/100.
        self.fin_upkeep = settings['fin_upkeep']
        self.shape_rng = np.random.default_rng([seed, 1301])
        self.shape_enabled = bool(settings['shape_enabled'])
        self.trade = settings
        self.exponent = settings['shape_exponent']
        self.rng = np.random.default_rng([seed, 4])
        self.low, self.high = settings["minimum"], settings["maximum"]
        self.variation = settings["variation_pct"] / 100
        self.chance = settings["mutation_pct"] / 100
        self.strength = settings["strength_pct"] / 100
        self.sense_share = settings["sense_share_pct"] / 100
        self.turn_cost = settings["turn_cost"]

    def founder(self):
        lo = max(self.low, 1 - self.variation)
        hi = min(self.high, 1 + self.variation)
        aspect = float(self.shape_rng.uniform(lo, hi)) if self.shape_enabled else 1.
        spread = self.variation/2
        limbs = self.limb_rng.uniform(.5-spread,.5+spread,2) if self.appendages else (0.,0.)
        return Genes(*map(float, self.rng.uniform(lo, hi, 5)), aspect, *map(float, limbs),
                     float(self.metabolic_rng.uniform(lo,hi)) if self.metabolic else 1.)

    def inherit(self, parent, donor=None):
        genes = []
        for i, original in enumerate(parent):
            if Genes._fields[i] in ('tail','fins'):
                if not self.appendages:
                    genes.append(0.)
                    continue
                rng = self.limb_rng
                value = donor[i] if donor is not None and rng.random() < .5 else original
                if rng.random() < self.chance:
                    value += rng.normal(0., self.strength)
                genes.append(float(min(1., max(0., value))))
                continue
            shape = Genes._fields[i] == 'aspect'
            if shape and not self.shape_enabled:
                genes.append(1.)
                continue
            rng = self.shape_rng if shape else self.rng
            if Genes._fields[i] == 'metabolism':
                if not self.metabolic:
                    genes.append(1.)
                    continue
                rng = self.metabolic_rng
            value = donor[i] if donor is not None and rng.random() < .5 else original
            if rng.random() < self.chance:
                value *= 1 + rng.normal(0, self.strength)
            genes.append(min(self.high, max(self.low, value)))
        return Genes(*genes)

    def express(self, genes, world):
        size, muscle, senses, vision, agility, aspect, tail, fins, metabolism = genes
        if not self.low <= metabolism <= self.high or (not self.metabolic and metabolism != 1.):
            raise ValueError("Invalid metabolism")
        # Scale full-thrust power and speed together to preserve energy per unit distance.
        pace = metabolism ** self.speed_power
        if not (0 <= tail <= 1 and 0 <= fins <= 1) or (not self.appendages and (tail or fins)):
            raise ValueError("Invalid tail or fins")
        if not self.low <= aspect <= self.high or (not self.shape_enabled and aspect != 1.):
            raise ValueError("Invalid inherited body shape")
        # A modelling choice. Equal and opposite changes on a logarithmic scale.
        factor = aspect ** self.exponent
        angle = min(360., world.base_angle * vision)
        coverage = angle / world.base_angle if world.base_angle else 0.
        share = self.sense_share if world.sensory_range and coverage else 0.
        t = self.trade
        turn_gain = agility**t['agility_power'] * muscle**t['muscle_turn_power']
        turn_gain /= size**t['size_turn_power']
        upkeep = size ** t['size_basal_power'] * (1 - share + share * senses ** 2 * coverage)
        return Body(genes, world.max_energy * size**2, world.reproduction_threshold * size**2,
                    world.feeding_radius * size, world.speed * muscle * factor * pace,
                    world.max_turn * turn_gain / factor, world.sensory_range * senses,
                    math.cos(math.radians(angle / 2)), world.basal_rate * upkeep * metabolism + t['agility_upkeep']*agility**2,
                    world.movement_rate * muscle**t["muscle_effort_power"] * pace,
                    self.turn_cost * agility**2 if world.max_turn else 0.)
