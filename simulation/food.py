"""Each item remains a two-coordinate sequence for sensors and drawing."""
import math
import numpy as np


MEAT = dict(meat_energy=1., meat_processing_pct=0.)
# Optional regeneration limit for each plant food. Zero means no separate limit.
LIMITS = dict(algae_max=0, fruit_max=0, fungi_max=0)


class Food(list):
    __slots__ = ("kind",)

    def __init__(self, xy, kind):
        super().__init__(xy)
        self.kind = kind


def validate_food(settings):
    if not (0 <= settings.get('meat_energy',1.) <= 1e6 and
            0 <= settings.get('meat_processing_pct',0.) <= 100):
        raise ValueError("Check meat energy and processing cost.")
    fruit, fungi = settings["fruit_percent"], settings["fungi_percent"]
    if not (0 <= fruit <= 100 and 0 <= fungi <= 100 and fruit + fungi <= 100):
        raise ValueError("Fruit and fungi must total at most 100%. The remainder is algae.")
    for key in ("energy_per_item", "fruit_energy", "fungi_energy"):
        if not 0 <= settings[key] < math.inf:
            raise ValueError("Food energy must be finite and nonnegative.")
    if not all(0 <= settings.get(key, 0) < math.inf for key in LIMITS):
        raise ValueError("Food limits must be finite and nonnegative.")


class FoodSupply:
    def __init__(self, settings, seed):
        validate_food(settings)
        self.fruit = settings["fruit_percent"] / 100
        self.mixed = (settings["fruit_percent"] + settings["fungi_percent"]) / 100
        self.energy = {"algae": settings["energy_per_item"],
                       "fruit": settings["fruit_energy"], "fungi": settings["fungi_energy"]}
        self.limits = {key[:-4]: settings[key] for key in LIMITS if settings.get(key)}
        # Type sampling must never advance the position or mutation generators.
        self.rng = np.random.default_rng([seed, 3])

    def spawn(self, positions, mix=None):
        fruit, mixed = mix if mix is not None else (self.fruit,self.mixed)
        for xy in positions:
            u = self.rng.random() if mixed else 1.0
            kind = "fruit" if u < fruit else "fungi" if u < mixed else "algae"
            yield Food(xy, kind)
