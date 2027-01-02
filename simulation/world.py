"""Simulation space and food supply, independent of Arcade."""
from simulation.landscape import Landscape
from simulation.history import History, trend
from simulation import neighbours, accelerator
from simulation import senses, redesign
from simulation.mating import Mating, add_decision, trait_rows
from simulation.lineage import Lineage
from simulation.mobility import Mobility
from simulation.respiration import Respiration
from simulation.thermal import Climate
import math
from collections import Counter
from itertools import chain
from simulation.respiration import basal_factor, oxygen_delta, DEFAULTS as BREATHING
import numpy as np

from simulation.genetics import Genetics
from simulation.brain import Brain
from simulation.structure import Structure, BrainGroups
from simulation.memory import Memory
from simulation.rest import Shelter, Rest, sleep_rules, DEATH
from simulation.daylight import Daylight
from simulation.predation import FoodWeb, Hunter, rules, ArmourRules, MouthRules
from simulation.diet import Diet, KINDS, INDEX
from simulation.food import FoodSupply
from simulation.organism import Organism


def _band_candidates(w,x,y,fy,order,left,right,k):
    """Use one band per observer. Each target covers its own and both
    adjacent bands. Band height exceeds every search radius. Sorting by
    original x rank preserves contact order, including across world seams.
    """
    n = order.size
    targets=np.floor(fy[order]*(k/w.height)).astype(int)%k
    rank=np.arange(n)
    keys=np.sort(np.concatenate([((targets+d)%k)*n+rank for d in (-1,0,1)]))
    base=(np.floor(y*(k/w.height)).astype(int)%k)*n
    # each interval is at most one wrap; handle seams by splitting
    lo=left-n
    hi=right-n
    a=np.searchsorted(keys,base+np.maximum(0,lo))
    b=np.searchsorted(keys,base+np.minimum(n,hi))
    wraps=(lo<0)|(hi>n)
    if wraps.any():
        i=np.flatnonzero(wraps)
        aa=np.searchsorted(keys,base[i]+np.where(lo[i]<0,n+lo[i],0))
        bb=np.searchsorted(keys,base[i]+np.where(lo[i]<0,n,hi[i]-n))
        a=np.insert(a,i+(hi[i]>n),aa)
        b=np.insert(b,i+(hi[i]>n),bb)
        obs=np.insert(np.arange(x.size),i,i)
    else:obs=np.arange(x.size)
    counts=b-a
    rows=np.repeat(obs,counts)
    cols=order[keys%n][np.arange(len(rows))+np.repeat(a-np.cumsum(counts)+counts,counts)]
    return rows,cols


class TickData:
    """Measurements shared by sensing and physiology for one tick."""
    energy: np.ndarray
    water: np.ndarray
    cell: tuple
    deviation: np.ndarray
    pairs = None


class Physiology:
    """Inherited values are fixed between births, deaths and feature upgrades."""
    def __init__(self, world, pop=None):
        if pop is None:
            pop = world.organisms
        self.smell = np.array([o.smell_trait for o in pop])
        self.night = np.array([o.night_trait for o in pop])
        self.members = [o.uid for o in pop]
        self.features = self.signature(world)
        if world.genetics:
            self.capacity = np.array([o.body.capacity for o in pop])
            self.radius = np.array([o.body.range for o in pop])
            self.view = np.array([o.body.view_cos for o in pop])
            self.speed = np.array([o.body.speed for o in pop])
            self.turn = np.array([o.body.turn for o in pop])
            extra = world.genetics.trade['water_shape_extra']
            if extra:
                self.water_shape = np.array([o.body.genes.aspect**extra for o in pop])
            self.basal = np.array([o.body.basal for o in pop])
            self.turning = np.array([o.body.turning for o in pop])
            self.movement = np.array([o.body.movement for o in pop])
        else:
            self.capacity = world.max_energy
            self.radius = np.full(len(pop), world.sensory_range)
            self.speed = np.full(len(pop), world.speed, float)
            self.turn = world.max_turn
            self.basal = world.basal_rate
            self.turning = 0.
            self.movement = world.movement_rate
        if world.genetics and world.genetics.appendages:
            self.tails = np.array([o.body.genes.tail for o in pop])
            self.fins = np.array([o.body.genes.fins for o in pop])
        self.recovery = (np.array([o.body.genes.metabolism ** world.genetics.recovery_power for o in pop])
                         if world.genetics and world.genetics.metabolic else 1.)
        self.size = np.array([o.body.genes.size if o.body else 1. for o in pop])
        self.mouth_radius = np.array([o.body.reach if o.body else world.feeding_radius for o in pop])
        self.edible = (np.asarray([o.digestion for o in pop])>0 if world.diet else None)
        if world.web:
            hunters=[world.web.records[o.uid] for o in pop]
            self.jaw_trait=np.array([h.attack for h in hunters])
            self.armour_trait=np.array([h.armour for h in hunters])
            cfg=world.carcass
            limit=cfg['tissue_limit']
            scale=cfg['mass_scaling'] and world.genetics
            self.hunter_key=(world.mouth,world.armour,limit,bool(scale))
            self.caps=np.array([limit*o.body.genes.size**2 for o in pop]) if scale else limit
            records=world.web.records
            self.upkeep_rate=np.array([world.mouth.jaw_upkeep*h.attack**2 + world.armour.cost(h.armour)
                + world.mouth.meat_upkeep*h.meat**2 for h in (records[o.uid] for o in pop)])
        self.neural = world.structure.cost * np.array([len(o.brain.ids) for o in pop])
        self.digestion = np.array([world.diet.cost(o.digestion) for o in pop]) if world.diet else 0.
        if world.mobility:
            self.swim = np.array([.8*(o.swim-.5) for o in pop])
            self.swim_trait = np.array([o.swim for o in pop])
        if world.climate:
            self.optimum = np.array([o.thermal.optimum for o in pop])
            self.tolerance = np.array([o.thermal.tolerance for o in pop])
            self.upkeep = np.array([.08*(o.thermal.tolerance/6.)**2 for o in pop])
        if world.respiration:
            self.uptake = np.array([o.aquatic for o in pop])
        self.trait_matrix = trait_rows(world,pop)  # For mate-scent compatibility.


    @staticmethod
    def signature(w):
        return (w.mobility,w.climate,w.respiration,w.web,w.genetics,
                bool(w.genetics and w.genetics.appendages),w.diet,w.structure.cost,
                (w.mouth,w.armour,w.carcass['tissue_limit'],w.carcass['mass_scaling']) if w.web else None)

    def sync(self,w,ids):
        # Death removes rows without reordering. Babies are always appended.
        # If imported IDs aren't monotonic, do a full rebuild instead.
        old=self.members
        if len(ids)<80 or not old or old!=sorted(old) or ids!=sorted(ids):
            return Physiology(w)
        from bisect import bisect_right
        count=bisect_right(ids,old[-1])
        if count==0:
            return Physiology(w)
        if count!=len(old) or old!=ids[:count]:
            where=dict(zip(old,range(len(old))))
            try:
                indices=np.array([where[k] for k in ids[:count]],np.intp)
            except KeyError:
                return Physiology(w)
        else:
            indices=None
        added=Physiology(w,w.organisms[count:]) if count<len(ids) else None
        for key,value in vars(self).items():
            if isinstance(value,np.ndarray):
                if indices is not None:
                    value=value[indices]
                if added:
                    value=np.concatenate((value,getattr(added,key)))
                setattr(self,key,value)
        self.members=ids
        return self


class World:
    def __init__(self, settings: dict, food: dict, organisms: dict, brain: dict, evolution: dict, genetics=None, diet=None, terrain=None):
        self.width = settings["width"]
        self.height = settings["height"]
        self.ticks_per_second = settings["ticks_per_second"]
        if any(type(n) is not int or n <= 0
               for n in (self.width, self.height, self.ticks_per_second)):
            raise ValueError("World dimensions and tick rate must be positive integers.")

        self.rng = np.random.default_rng(settings["random_seed"])
        self.terrain = Landscape(self.width, self.height, terrain) if terrain and terrain["enabled"] else None
        self.max_food = food["max_count"]
        self.food_rate = food["regeneration_per_second"]
        initial = food["initial_count"]
        if initial < 0 or self.max_food < 0 or self.food_rate < 0:
            raise ValueError("Check food counts and regeneration rate.")
        self.sleep_rules = sleep_rules(brain)
        self.meat_energy = food.get('meat_energy',1.)
        self.meat_processing = food.get('meat_processing_pct',0.)/100.
        self.evasion = (genetics or {}).get('evasion_pct',32.)/100.
        self.strike_delay = (genetics or {}).get('strike_delay',.6)
        self.strike_range = (genetics or {}).get('strike_range',1.)
        self.heal_rate = (genetics or {}).get('heal_rate',.006)
        self.supply = FoodSupply(food, settings["random_seed"])
        self.food = []
        self._food_credit = 0.0
        self._spawn_food(initial)

        self.speed = organisms["max_speed"]
        self.max_energy = organisms["max_energy"]
        self.basal_rate = organisms["basal_energy_per_second"]
        self.movement_rate = organisms["extra_energy_per_second_at_max_speed"]
        self.feeding_radius = organisms["feeding_radius"]
        if not 0 < organisms["initial_energy"] <= self.max_energy:
            raise ValueError("Initial energy must be positive and at most max_energy.")
        if min(self.speed, self.basal_rate, self.movement_rate,
               self.feeding_radius) < 0:
            raise ValueError("Speed, energy costs, feeding radius and food energy must be nonnegative.")
        self.max_turn = math.radians(organisms["max_turn_degrees_per_second"])
        self.sensory_range = brain["sensory_range"]
        angle = brain["field_of_vision_degrees"]
        self.structure = Structure(brain, settings["random_seed"])
        hidden = brain["hidden_neurons"]
        if not (self.sensory_range >= 0 and 0 <= angle <= 360
                and type(hidden) is int and hidden > 0):
            raise ValueError("Check sensory range, field of vision and hidden neuron count.")
        self.base_angle = angle
        self.view_cos = math.cos(math.radians(angle / 2))
        self.mating = Mating(evolution,self.ticks_per_second)
        self.reproduction_threshold = evolution["reproduction_energy_threshold"]
        self.offspring_fraction = evolution["offspring_energy_fraction"]
        self.mutation_probability = evolution["mutation_probability_per_weight"]
        self.mutation_strength = evolution["mutation_strength"]
        if not (0 < self.reproduction_threshold <= self.max_energy
                and 0 < self.offspring_fraction < 1
                and 0 <= self.mutation_probability <= 1
                and 0 <= self.mutation_strength < math.inf):
            raise ValueError("Check reproduction and mutation settings.")
        self.evolution_rng = np.random.default_rng([settings["random_seed"], 2])

        # Keep initial positions and food independent of network size.
        self.diet = Diet(diet, settings["random_seed"]) if diet and diet["enabled"] else None
        self.extra = 0  # Redesign block; appended once every older input exists.
        self.inputs = 1 + 3 * len(KINDS) if self.diet else 4
        if self.terrain:
            self.inputs += 3
        self.neighbour_start = self.inputs
        self.carcass = rules(food)
        self.armour = ArmourRules.read(genetics)
        self.mouth = MouthRules.read(genetics)
        self.daylight = None
        self.shelter = self.rest = None
        self.memory = None
        self.recurrent_rng = None
        self.recurrent_seed = settings["random_seed"]
        self.web = None
        self.interactions = False
        brain_rng = np.random.default_rng([settings["random_seed"], 1])
        self.organisms = [
            Organism(self.rng.uniform(0, self.width),
                     self.rng.uniform(0, self.height),
                     self.rng.uniform(0, math.tau), organisms["initial_energy"],
                     Brain(brain_rng, hidden, self.inputs))
            for _ in range(organisms["initial_population"])
        ]

        decision_rng = np.random.default_rng([settings["random_seed"],1550])
        for o in self.organisms:
            add_decision(o.brain,decision_rng,2)

        self.genetics = Genetics(genetics, settings["random_seed"]) if genetics and genetics["enabled"] else None
        if self.genetics:
            for o in self.organisms:
                o.body = self.genetics.express(self.genetics.founder(), self)
                o.energy *= o.body.genes.size ** 2

        if self.diet:
            for o in self.organisms:
                o.digestion = self.diet.founder()

        self.climate = None
        self.respiratory_swing = (terrain or {}).get('respiratory_swing_pct', BREATHING['respiratory_swing_pct'])/100.
        if not 0 <= self.respiratory_swing <= .5:
            raise ValueError("Respiratory swing must be between 0 and 50%.")
        self.respiration = None
        self.mobility = None
        if self.terrain and terrain.get("movement", 0):
            self.enable_movement(settings["random_seed"])
        self.survey = None
        self.run = self.experiment = None  # Report identity and experiment (reporting/store.py).
        self.settings_history = []  # Live setting changes (simulation/settings_log.py).
        self.history = History(self)
        self.lineage = Lineage(self)
        if self.terrain and terrain.get("respiration", 0):
            self.enable_respiration(settings["random_seed"], fresh=True)

        if self.terrain and terrain.get("temperature", 0):
            self.enable_temperature(settings["random_seed"], fresh=True)

        if brain.get("interactions", 0):
            self.enable_interactions(settings["random_seed"], fresh=True)

        if terrain and terrain.get("seasons",0):
            self.enable_seasons(terrain)
        elif terrain and terrain.get("day_night",0):
            self.enable_daylight(terrain)

        seed = settings["random_seed"]
        if brain.get("predation"):
            self.enable_predation(seed)
        if brain.get("shelter"):
            self.enable_shelter(seed)
        if brain.get("sleep"):
            self.enable_rest(terrain)
        if brain.get("sensory_memory"):
            self.enable_memory()
        if brain.get("recurrence"):
            self.enable_recurrence()

        self.perception = senses.Perception(brain)
        if self.perception.vision:
            self.add_inputs(self.memory_input + (Memory.WIDTH if self.memory else 0), senses.WIDTH)
            rng = np.random.default_rng([seed,1620])
            for o in self.organisms:
                block = o.brain.hidden[self.vision_start:self.vision_start+senses.WIDTH]
                block[:] = rng.normal(0.,.18,block.shape)
        self.recognition = senses.Recognition()
        self.night_rng = np.random.default_rng([seed,17001])
        self.night_enabled = bool(self.genetics and self.perception.night)
        if self.night_enabled:
            spread = self.genetics.variation / 2
            initial = self.perception.initial
            for o in self.organisms:
                o.night_trait = float(self.night_rng.uniform(max(0.,initial-spread),min(1.,initial+spread)))
        self.smell_rng = np.random.default_rng([seed,17201])
        if self.perception.smell:
            initial = self.perception.smell_initial
            spread = self.genetics.variation/2 if self.genetics else 0.
            for o in self.organisms:
                o.smell_trait = float(self.smell_rng.uniform(max(0.,initial-spread),min(1.,initial+spread)))
        self.add_inputs(self.sense_start,11)
        rng = np.random.default_rng([seed,17002])
        for o in self.organisms:
            block = o.brain.hidden[self.sense_start:self.sense_start+2]
            block[:] = rng.normal(0.,.18,block.shape)

        rng = np.random.default_rng([seed,17101])
        for o in self.organisms:
            block = o.brain.hidden[self.sense_start+2:self.sense_start+5]
            block[:] = rng.normal(0.,.18,block.shape)

        rng = np.random.default_rng([seed,17202])
        for o in self.organisms:
            block = o.brain.hidden[self.sense_start+5:self.sense_start+11]
            block[:] = rng.normal(0.,.18,block.shape)

        # Same starting-weight rule as the other sensory blocks, on its own stream.
        self.add_inputs(self.inputs,redesign.WIDTH)
        self.extra = redesign.WIDTH
        rng = np.random.default_rng([seed,18001])
        for o in self.organisms:
            block = o.brain.hidden[self.extra_start:self.extra_start+redesign.WIDTH]
            block[:] = rng.normal(0.,.18,block.shape)

        self.history.trends[0] = trend(self, 0)  # Every feature now exists.

    def inherit_smell(self,a,b):
        if not self.perception.smell:
            return 0.
        rng = self.smell_rng
        value = (a if rng.random()<.5 else b).smell_trait
        if self.genetics and rng.random()<self.genetics.chance:
            value += rng.normal(0.,self.genetics.strength)
        return float(min(1.,max(0.,value)))

    @property
    def sense_start(self):
        return self.memory_input + (Memory.WIDTH if self.memory else 0)

    def visibility(self, trait):
        if not self.daylight:
            return 1.
        base = self.daylight.visibility
        return base + (1.-base)*trait

    def inherit_night(self,a,b):
        if not self.night_enabled:
            return 0.
        rng = self.night_rng
        value = (a if rng.random()<.5 else b).night_trait
        if rng.random()<self.genetics.chance:
            value += rng.normal(0.,self.genetics.strength)
        return float(min(1.,max(0.,value)))

    @property
    def vision_start(self):
        return self.inputs-self.extra-int(bool(self.respiration))-senses.WIDTH

    @property
    def extra_start(self):
        return self.inputs-self.extra

    @property
    def oxygen_input(self):
        return self.extra_start-1

    @property
    def cover_input(self):
        return self.thermal_input + int(bool(self.climate))

    @property
    def rest_input(self):
        return self.cover_input + 2*int(bool(self.shelter))

    @property
    def memory_input(self):
        return self.rest_input + int(bool(self.rest))

    def enable_recurrence(self):
        if self.recurrent_rng is None:
            self.recurrent_rng = np.random.default_rng([self.recurrent_seed, 1202])
            for o in self.organisms:
                o.brain.enable_recurrence()
            self._brain_cache = None

    def enable_memory(self):
        if self.memory is None:
            self.add_inputs(self.memory_input,Memory.WIDTH)
            self.memory = Memory(self)

    def add_inputs(self,index,count):
        for o in self.organisms:
            h = o.brain.hidden
            o.brain.hidden = np.vstack((h[:index],np.zeros((count,h.shape[1])),h[index:]))
        self.inputs += count
        self._brain_cache = None

    def enable_shelter(self,seed):
        if self.shelter or not self.terrain:
            return
        self.enable_interactions(seed)
        self.add_inputs(self.cover_input,2)
        rng = np.random.default_rng([seed,17301])
        for o in self.organisms:
            block = o.brain.hidden[self.cover_input:self.cover_input+2]
            block[:] = rng.normal(0.,.18,block.shape)
        self.shelter = Shelter(self.terrain)

    def enable_rest(self,terrain):
        if self.rest:
            return
        self.enable_daylight(terrain)
        self.add_inputs(self.rest_input,1)
        rng = np.random.default_rng([self.recurrent_seed,17302])
        for o in self.organisms:
            o.brain.output = np.pad(o.brain.output,((0,0),(0,1)))
            n = len(o.brain.ids)
            o.brain.hidden[self.rest_input] = rng.normal(0.,.18,n)
            if not o.brain.hidden[self.light_input].any():
                o.brain.hidden[self.light_input] = rng.normal(0.,.18,n)
            o.brain.output[:-1,-1] = rng.normal(0.,.25/n**.5,n)
        self.rest = Rest(self.history.tick)
        self.rest.sample(self)

    def enable_seasons(self, settings):
        self.enable_daylight(settings)
        if self.daylight.season_start is None:
            self.daylight.enable_seasons(settings,self.history.tick)

    def enable_daylight(self, settings):
        if self.daylight:
            return
        clock = Daylight(settings, self.ticks_per_second, self.history.tick)
        index = self.light_input
        for o in self.organisms:
            weights = o.brain.hidden
            o.brain.hidden = np.insert(weights,index,0.,axis=0)
        self.daylight = clock
        self.inputs += 1
        self._brain_cache = None

    def enable_predation(self, seed):
        if self.web:
            return
        self.enable_interactions(seed)
        start = self.light_input
        self.web = FoodWeb(seed)
        for o in self.organisms:
            brain = o.brain
            brain.hidden = np.vstack((brain.hidden[:start], np.zeros((3,brain.hidden.shape[1])), brain.hidden[start:]))
            brain.output = np.insert(brain.output,2,0.,axis=1)
            self.web.records[o.uid] = Hunter(attack=self.mouth.attack, armour=self.armour.initial, meat=self.mouth.meat)
        self.web.sample(self)
        self.web.start_diets(self)
        self.inputs += 3
        self._brain_cache = None

    def enable_interactions(self, seed, fresh=False):
        if self.interactions:
            return
        rng = np.random.default_rng([seed, 78])
        index = self.neighbour_start
        for organism in self.organisms:
            weights = organism.brain.hidden
            shape = (neighbours.INPUTS, weights.shape[1])
            extra = rng.normal(0., .3, shape) if fresh else np.zeros(shape)
            organism.brain.hidden = np.vstack((weights[:index], extra, weights[index:]))
        self.inputs += neighbours.INPUTS
        self.interactions = True

    @property
    def thermal_input(self):
        return self.light_input + int(self.daylight is not None)

    @property
    def light_input(self):
        return self.neighbour_start + (neighbours.INPUTS if self.interactions else 0) + (3 if self.web else 0)

    def enable_temperature(self, seed, fresh=False):
        if not self.terrain or self.climate:
            return
        self.climate = Climate(self.terrain, self.genetics, seed)
        # Keep oxygen last regardless of the order in which systems are enabled.
        index = self.thermal_input
        self.inputs += 1
        rng = np.random.default_rng([seed, 77])
        for o in self.organisms:
            weights = o.brain.hidden
            shape = (1, weights.shape[1])
            connection = rng.normal(0, .5, shape) if fresh else np.zeros(shape)
            o.brain.hidden = np.vstack((weights[:index], connection, weights[index:]))
            o.thermal = self.climate.founder()
            self.lineage.records[o.uid].thermal = o.thermal

    def enable_respiration(self, seed, fresh=False):
        if not self.terrain or self.respiration:
            return
        self.respiration = Respiration(self.genetics, seed)
        index = self.extra_start  # Oxygen sits just before the redesign block.
        self.inputs += 1
        weights_rng = np.random.default_rng([seed, 74])
        for o in self.organisms:
            weights = o.brain.hidden
            connection = np.zeros((1, weights.shape[1]))
            if fresh:
                connection = weights_rng.normal(0, .5, connection.shape)
            o.brain.hidden = np.vstack((weights[:index], connection, weights[index:]))
            o.aquatic = self.respiration.founder()
            self.lineage.records[o.uid].aquatic = o.aquatic

    def enable_movement(self, seed):
        if self.terrain and self.mobility is None:
            self.mobility = Mobility(self.terrain, self.genetics, seed)
            self.mobility.initialise(self.organisms)
            if hasattr(self, "lineage"):
                for organism in self.organisms:
                    self.lineage.records[organism.uid].swim = organism.swim

    def wrap(self, x, y):
        """Wrap coordinates into [0, width) and [0, height), preserving overshoot."""
        return x % self.width, y % self.height

    def _spawn_food(self, count, mix=None, limits=None):
        positions = self.rng.uniform((0, 0), (self.width, self.height), (count, 2))
        # A draw for a food already at its own limit is dropped, so the other
        # foods keep their share of the regeneration rate.
        have = Counter(f.kind for f in self.food) if limits else None
        for item in self.supply.spawn(positions.tolist(),mix):
            if limits:
                if item.kind in limits and have[item.kind] >= limits[item.kind]:
                    continue
                have[item.kind] += 1
            if self.terrain:
                self.terrain.place(item)
            self.food.append(item)

    def _food_positions(self):
        return (np.fromiter((f[0] for f in self.food), float, len(self.food)),
                np.fromiter((f[1] for f in self.food), float, len(self.food)))

    def _nearby(self, x, y, fx, fy, reach):
        """Conservative wrapped square search. Keep rows in organism order."""
        # Pad only the broad phase for rounding at exact wrap/radius boundaries.
        limit = reach + 1e-12 * max(self.width, self.height)
        if accelerator.lib and x.size*fx.size >= 256:
            return accelerator.nearby(self,x,y,fx,fy,limit)
        if x.size * fx.size <= 65536:
            dx = np.abs(x[:, None] - fx)
            rows, cols = np.nonzero((dx <= limit[:, None]) |
                                    (dx >= (self.width-limit)[:, None]))
        else:
            # Search a sorted circular x axis. Each interval spans at most one
            # circumference, so every food item appears at most once per row.
            order = np.argsort(fx)
            ordered = fx[order]
            extended = np.concatenate((ordered-self.width, ordered, ordered+self.width))
            width = np.minimum(limit, self.width/2)
            left = np.searchsorted(extended, x-width)
            right = np.searchsorted(extended, x+width, side="right")
            radius = float(limit.max())
            if (x.size*fx.size >= 200000 and 0 < radius < self.width/2
                    and radius*6.001 < self.height):
                k = min(65536,int(self.height/(radius*1.0001)))
                rows,cols = _band_candidates(self,x,y,fy,order,left,right,k)
            else:
                counts = np.minimum(right-left, fx.size)
                counts[limit >= self.width/2] = fx.size
                rows = np.repeat(np.arange(len(x)), counts)
                offsets = left - np.cumsum(counts) + counts
                cols = np.tile(order,3)[np.arange(rows.size) + offsets[rows]]
        dy = np.abs(y[rows] - fy[cols])
        keep = np.minimum(dy, self.height-dy) <= limit[rows]
        return rows[keep], cols[keep]

    def _edible(self, population, rows, cols):
        return np.fromiter((population[i].digestion[INDEX[self.food[j].kind]] > 0
                            for i, j in zip(rows, cols)), bool, len(rows))

    def _feed(self,positions=None):
        """Award each item once to its closest neighbour, randomly breaking ties."""
        if not self.food or not self.organisms:
            return
        population = self.organisms
        x = np.array([o.x for o in population],float)
        y = np.array([o.y for o in population],float)
        traits = getattr(self,"_physiology",None)
        if positions is not None and traits and len(traits.members)==len(population):
            reach = traits.mouth_radius
        else:
            reach = np.array([o.body.reach if o.body else self.feeding_radius for o in population],float)
        fx, fy = positions if positions is not None else self._food_positions()
        rows, cols = self._nearby(x, y, fx, fy, reach)
        if not rows.size:
            return

        dx = np.abs(x[rows] - fx[cols])
        dy = np.abs(y[rows] - fy[cols])
        distances = np.minimum(dx, self.width-dx)**2 + np.minimum(dy, self.height-dy)**2
        eligible = distances <= reach[rows]**2
        if self.diet:
            eligible &= self._edible(population, rows, cols)
        if self.rest:
            eligible &= np.array([not population[i].sleeping for i in rows],dtype=bool)
        for k in np.flatnonzero(eligible):
            eligible[k] = self.recognition.age(self,population[rows[k]],self.food[cols[k]])>=0
        if not eligible.any():
            return
        # Work in the original reverse item order, preserving tie and RNG order.
        nearest = np.full(len(self.food), np.inf)
        np.minimum.at(nearest, cols[eligible], distances[eligible])
        winners = eligible & (distances == nearest[cols])
        food_ids, competitors = cols[winners], rows[winners]
        for j in np.flatnonzero(np.isfinite(nearest))[::-1]:
            tied = competitors[food_ids == j]
            winner = tied[0] if len(tied) == 1 else self.rng.choice(tied)
            organism = self.organisms[winner]
            item = self.food.pop(j)
            self.history.eaten[item.kind] += 1
            self.lineage.records[organism.uid].meals[INDEX[item.kind]] += 1
            gain = self.supply.energy[item.kind]
            if self.diet:
                gain *= organism.digestion[INDEX[item.kind]]
            cap = organism.body.capacity if organism.body else self.max_energy
            previous = organism.energy
            organism.energy = min(cap, organism.energy + gain)
            if self.survey:
                diag=self.survey.diag
                diag.total[item.kind+'_gain']+=float(organism.energy-previous)
                diag.total[diag.phase+'_food_items']+=1
                self.recognition.count_meal(self,organism,item)
            if self.web and organism.energy > previous:
                record = self.web.records[organism.uid]
                record.nonmeat += float(organism.energy-previous)
                record.feeds += 1

    def _sense(self, selected=None, frame=None):
        """Read one organism for inspection or all for the next tick."""
        population = self.organisms if selected is None else [selected]
        signals = np.zeros((len(population), self.inputs))
        if frame is not None:
            frame.traits = self._physiology
            frame.energy = np.array([o.energy for o in population])
            signals[:, 3] = frame.energy / self._physiology.capacity
        else:
            signals[:, 3] = [o.energy / (o.body.capacity if o.body else self.max_energy) for o in population]
        radius = self.sensory_range
        if not population:
            return signals

        x = np.array([o.x for o in population],float)
        y = np.array([o.y for o in population],float)
        heading = np.array([o.heading for o in population],float)
        if frame is not None:
            reach = self._physiology.radius
        elif self.genetics:
            reach = np.fromiter((o.body.range for o in population), float, len(population))
        else:
            reach = np.full(len(population), radius)
        if self.daylight:
            night = self._physiology.night if frame is not None else np.array([o.night_trait for o in population])
            reach = reach*self.visibility(night)
            signals[:,self.light_input] = self.daylight.light
        c, s = np.cos(heading), np.sin(heading)
        if frame is not None:
            frame.water = np.zeros(len(population), dtype=bool)
        if self.terrain:
            terrain_start = 10 if self.diet else 4
            terrain_inputs = signals[:, terrain_start:terrain_start+3]
            if self.respiration:
                signals[:, self.oxygen_input] = [o.oxygen for o in population]
            rows, cols = self.terrain.elevation.shape
            cell = ((y*self.terrain.y_scale).astype(np.intp) % rows,
                    (x*self.terrain.x_scale).astype(np.intp) % cols)
            here = self.terrain.elevation[cell]
            if frame is not None:
                frame.cell = cell
                frame.water = here < 0
            if self.climate:
                optimum = (self._physiology.optimum if frame is not None else
                           np.array([o.thermal.optimum for o in population]))
                local = self.climate.temperature[cell]
                if self.daylight:
                    local = local + np.where(here < 0,self.daylight.water_delta,self.daylight.land_delta)
                deviation = local - optimum
                signals[:, self.thermal_input] = np.tanh(deviation/10.)
                if frame is not None:
                    frame.deviation = deviation
            terrain_inputs[:, 0] = np.tanh(np.maximum(-here, 0))
            if radius > 0:
                # Sample halfway through each organism's inherited sensory range.
                ahead = self.terrain.sample_elevation(x + .5*reach*c, y + .5*reach*s)
                terrain_inputs[:, 1] = np.tanh(ahead - here)
                terrain_inputs[:, 2] = np.tanh(np.maximum(-ahead, 0))
        if self.shelter:
            index = self.cover_input
            signals[:,index] = self.shelter.strength[cell]
            ahead_cell = self.shelter.cell(x+.5*reach*c,y+.5*reach*s)
            signals[:,index+1] = self.shelter.strength[ahead_cell]
        if self.extra:
            self._redesign_inputs(signals, population, x, y, reach, c, s, frame)
        if self.rest:
            # Fatigue as a share of its whole range, 0 to fatigue_limit.
            limit = self.sleep_rules['fatigue_limit']
            signals[:,self.rest_input] = [min(1.,o.fatigue/limit) for o in population]
        if self.memory:
            self.memory.write_inputs(self,signals,selected)
        if self.interactions:
            neighbours.observe(self, signals, x, y, reach, c, s, selected, frame)
            if self.rest and self.perception.vibration:
                # Sleepers feel movement more weakly.
                rows = np.flatnonzero([o.sleeping for o in population])
                start = self.sense_start+2
                signals[rows, start:start+3] *= self.sleep_rules['sleep_vibration_pct']/100.
        if self.perception.pain:
            signals[:,self.sense_start] = [o.pain for o in population]
        limits = wet = None
        if self.perception.smell:
            wet = frame.water if frame is not None else (here<0 if self.terrain else np.zeros(len(x),bool))
            trait = frame.traits.smell if frame is not None else np.array([o.smell_trait for o in population])
            limits = trait*np.where(wet,self.perception.smell_water,self.perception.smell_land)
        if self.web and self.web.remains:
            self.web.sense(self, signals, population, x, y, reach, c, s, frame, limits, wet)
        if not self.food or (radius == 0 and limits is None):
            return signals

        fx, fy = self._food_positions()
        if frame is not None:
            frame.food_positions = (fx,fy)
        rows, cols = self._nearby(x, y, fx, fy, reach if limits is None else np.maximum(reach,limits))
        if not rows.size:
            return signals
        dx = fx[cols] - x[rows]
        dy = fy[cols] - y[rows]
        dx -= self.width * np.rint(dx / self.width)
        dy -= self.height * np.rint(dy / self.height)
        distance = np.sqrt(dx * dx + dy * dy)
        if limits is not None:
            senses.smell_sources(self,frame,signals,self.food,0,limits,wet,rows,cols,fx,fy,distance,dx,dy,c,s)
        forward = dx * c[rows] + dy * s[rows]
        view = self.view_cos
        if self.genetics:
            angles = (self._physiology.view if frame is not None else
                      np.fromiter((o.body.view_cos for o in population), float, len(population)))
            view = angles[rows]
        if self.diet or self.perception.vision:
            kinds = np.array([INDEX[f.kind] for f in self.food],dtype=np.intp)
        if self.perception.vision:
            visible,limit = self.perception.food(self, signals, rows, cols, fx, fy, reach, distance,
                forward, None if accelerator.lib else dy*c[rows]-dx*s[rows], view, kinds[cols], reduce=bool(accelerator.lib))
            if accelerator.lib:
                k = np.flatnonzero(visible)
                if not k.size:
                    return signals
                left = dy[k]*c[rows[k]]-dx[k]*s[rows[k]]
                sector = self.perception.bins(forward[k],left,view if np.isscalar(view) else view[k])
                winners = accelerator.food(k,rows,cols,distance,limit,sector,kinds,
                    len(KINDS) if self.diet else 1,signals,self.vision_start)
        else:
            visible = (reach[rows]>0) & (distance <= reach[rows]) & (forward >= distance * view - 1e-10)
        if frame is not None:
            frame.sightings.append((self.food,rows[visible],cols[visible],senses.SIGHT))
        if not (accelerator.lib and self.perception.vision):
            if self.diet:
                group = rows * len(KINDS) + kinds[cols]
            else:
                group = rows

            # Select one nearest item per organism and kind. Equal distances favour
            # the first food in list order, just as in the dense argmin calculation.
            keys = group[visible]
            nearest = np.full(len(population) * (len(KINDS) if self.diet else 1), np.inf)
            np.minimum.at(nearest, keys, distance[visible])
            winners = np.flatnonzero(visible & (distance == nearest[group]))
            if not winners.size:
                return signals
            if np.any(np.bincount(group[winners]) > 1):
                first = np.full(nearest.size, len(self.food))
                np.minimum.at(first, group[winners], cols[winners])
                winners = winners[cols[winners] == first[group[winners]]]
        if self.diet:
            if frame is not None:
                winners = winners[frame.traits.edible[rows[winners],kinds[cols[winners]]]]
            else:
                winners = winners[self._edible(population, rows[winners], cols[winners])]
            start = np.array([0, 4, 7])[kinds[cols[winners]]]
        else:
            start = 0
        target = rows[winners]
        r = reach[target]
        signals[target, start] = forward[winners] / r
        signals[target, start+1] = (dy[winners]*c[target] - dx[winners]*s[target]) / r
        signals[target, start+2] = 1 - distance[winners] / r
        return signals

    def _redesign_inputs(self, signals, population, x, y, reach, c, s, frame):
        """Own state and side cover. Neighbour traits are written with the neighbour."""
        block = signals[:, self.extra_start:self.extra_start+redesign.WIDTH]
        silent = (0.,0.,0.,0)
        scent = np.fromiter(chain.from_iterable(
            [silent if o.sleeping else o.mate_scent for o in population]), float, 4*len(population))
        strength, ux, uy = scent.reshape(-1,4).T[:3]
        block[:, redesign.SCENT] = strength
        block[:, redesign.SCENT_FORWARD] = strength*(ux*c+uy*s)
        block[:, redesign.SCENT_LEFT] = strength*(uy*c-ux*s)
        if self.shelter:
            span = .5*reach*redesign.DIAGONAL
            # Left (heading + 45 degrees) then right, in one lookup.
            cell = self.shelter.cell(x+span*np.stack((c-s, c+s)), y+span*np.stack((s+c, s-c)))
            block[:, redesign.COVER_LEFT:redesign.COVER_RIGHT+1] = self.shelter.strength[cell].T
        traits = frame.traits if frame is not None else None
        if self.respiration:
            block[:, redesign.TREND] = [o.oxygen_trend for o in population]
            block[:, redesign.AQUATIC] = (traits.uptake if traits else
                                          [o.aquatic for o in population])
        if self.mobility:
            block[:, redesign.SWIM] = (traits.swim_trait if traits else
                                       [o.swim for o in population])

    def _decisions(self, signals, *, advance=False):
        """Batch independent brains. Weights are fixed for life except input upgrades."""
        if not self.organisms:
            return ()
        brains = [o.brain for o in self.organisms]
        cache = getattr(self, "_brain_cache", None)
        if cache is None or cache.inputs != signals.shape[1]:
            cache = self._brain_cache = BrainGroups(brains)
        elif cache.brains != brains:
            cache.sync(brains)
        return cache.decide(signals, advance)

    def _advance(self, dt):
        pop = self.organisms
        if not pop:
            return
        traits = getattr(self, "_physiology", None)
        ids = [o.uid for o in pop]
        if traits is None or traits.features != Physiology.signature(self):
            traits = self._physiology = Physiology(self)
        elif traits.members != ids:
            traits = self._physiology = traits.sync(self,ids)
        frame = TickData()
        frame.sightings = []
        signals = self._sense(frame=frame)
        if self.perception.touch and self.interactions:
            for o,hit in zip(pop, signals[:,self.sense_start+1].tolist()):
                o.touched = bool(hit)
        if self.perception.vibration and self.interactions:
            k = self.sense_start+2
            for o,reading in zip(pop,signals[:,k:k+3].tolist()):
                o.vibration = tuple(reading)
        if self.perception.smell:
            k = self.sense_start+5
            for o,reading in zip(pop,signals[:,k:k+6].tolist()):
                o.odours = tuple(reading)
        # Evaluate both passes from identical recurrent state. Only the real
        # decision advances that state. Preserve raw outputs before steering.
        masked = None
        if self.survey and self.memory and self.history.tick % self.ticks_per_second == 0:
            probe = signals.copy()
            probe[:, self.memory_input:self.memory_input+Memory.WIDTH] = 0.
            masked = self._decisions(probe, advance=False)[:, :2]
        actions = self._decisions(signals, advance=True).T
        if masked is not None:
            difference = np.abs(actions[:2].T - masked)
        # Output order is turn, thrust, optional attack, mate, optional sleep.
        scores = (actions[2+int(bool(self.web))]+1.)*.5
        for organism, score in zip(pop,scores.tolist()):
            organism.willingness = score
        maintenance=1.
        thermal=0.
        if self.rest:
            maintenance = self.rest.decide(self,actions,signals,frame)
        awake = ~np.asarray([o.sleeping for o in pop]) if self.rest else np.ones(len(pop),bool)
        if masked is not None:
            self.survey.diag.memory_probe(difference[awake])
        self.recognition.record(self,frame,awake)
        if self.memory:
            self.memory.remember(self,signals,awake)
        turn, thrust = actions[:2]
        self.mating.steer(self,turn,thrust,frame.energy,dt)
        if self.rest:
            self.rest.exert(self,turn,thrust,dt)
        base = traits.basal
        if self.respiration:
            extraction = np.where(frame.water, traits.uptake, 1.-traits.uptake)
            base = base * basal_factor(extraction, self.respiratory_swing)
        basal = base + np.abs(turn)*traits.turning
        if self.climate:
            excess = np.maximum(0., np.abs(frame.deviation) - traits.tolerance)
            # Match Python's scalar **2 rounding in ThermalTraits.penalty.
            squared = np.array([v**2 for v in (excess/14.).tolist()])
            thermal = traits.basal * (traits.upkeep + np.minimum(1.5, squared))
            basal += thermal

        if self.rest:
            core = basal
            basal = basal*maintenance
        # Neural maintenance continues during rest and contributes to oxygen demand.
        basal += traits.neural
        if self.perception.smell:
            basal += self.perception.smell_cost * traits.smell**2
        if self.daylight and self.night_enabled:
            basal += self.perception.cost * traits.night**2
        effort = traits.speed * thrust
        speed = effort
        movement = traits.movement
        if self.mobility:
            efficiency = 1. + traits.swim*self.mobility.preference[frame.cell]
            speed = effort * (self.mobility.drag[frame.cell] * efficiency)
            movement = movement * self.mobility.cost[frame.cell]

        angular = turn * traits.turn
        g = self.genetics
        if g and g.appendages:
            # Added propulsion grows with thrust. Passive fin drag applies everywhere.
            kick = traits.tails * thrust
            speed = speed * (1. + g.tail_boost*kick) * (1. - g.fin_drag*traits.fins)
            movement = movement * (1. + g.tail_cost*kick)
            steering = traits.fins * thrust * frame.water if self.mobility else 0.
            if self.mobility:
                movement = movement * (1. - g.fin_saving * traits.fins * frame.water)
            angular = angular * (1. + g.fin_turn*steering)
            basal += g.fin_upkeep*traits.fins

        if g and self.mobility and g.trade['water_shape_extra']:
            shape = np.where(frame.water,traits.water_shape,1.)
            speed = speed * shape
            angular /= shape
        if self.rest:
            speed = speed * self.rest.motor
            angular *= self.rest.turning

        # Preserve the original order of energy deductions and zero-speed rule.
        energy = frame.energy - traits.digestion*dt
        fraction = np.divide(effort, traits.speed, out=np.zeros_like(effort), where=traits.speed != 0)
        paid = movement*self.rest.move if self.rest else movement
        energy -= (basal + fraction*paid)*dt
        if self.survey and self.perception.vision:
            diag = self.survey.diag
            cells = signals[:, self.vision_start:self.vision_start+senses.WIDTH].reshape(len(pop),7,7)
            diag.total[diag.phase+'_food_seen_awake_ticks'] += int(np.count_nonzero(
                awake & cells[:,:,:4].any(axis=(1,2))))
            diag.total[diag.phase+'_creature_seen_awake_ticks'] += int(np.count_nonzero(
                awake & cells[:,:,4].any(axis=1)))
        if self.survey:
            diag=self.survey.diag
            diag.costs(self,traits,thermal,maintenance,basal,fraction*paid,dt)
            diag.total['unpaid_cost']+=float(np.maximum(-energy,0.).sum())
        energy[energy < 1e-10] = 0.
        if self.respiration:
            rate = basal + traits.digestion + np.where(traits.speed != 0, thrust*movement, 0.)
            if self.rest:
                rate = rate + core*self.rest.air
            previous = signals[:, self.oxygen_input]
            oxygen = np.clip(previous + oxygen_delta(extraction, rate, dt), 0., 1.)
            # Realised change per simulated second, read by the next tick's senses.
            trend = np.clip(redesign.OXYGEN_GAIN*(oxygen-previous)/dt, -1., 1.).tolist()
            oxygen = oxygen.tolist()
        else:
            oxygen = [1.] * len(pop)
            trend = [0.] * len(pop)

        if self.perception.pain and self.web:
            decay = .5**(dt/.5)
            for o in pop:
                o.pain *= decay
        if self.web:
            fade = .5**(dt/self.mating.injury_half_life_s)
            for o in pop:
                o.hurt *= fade
            self.web.resolve(self, frame, actions[2], energy, oxygen, dt)
        # Keep scalar trig and wrap order to preserve exact trajectories.
        death = False
        width,height = self.width,self.height
        cos,sin,tau = math.cos,math.sin,math.tau
        for organism, v, rotation, fuel, air, change, wet in zip(
                pop, speed.tolist(), angular.tolist(), energy.tolist(), oxygen, trend, frame.water.tolist()):
            if wet:
                self.lineage.records[organism.uid].wet += 1
            organism.heading = heading = (organism.heading + rotation*dt) % tau
            u,t = cos(heading),sin(heading)
            organism.vx,organism.vy = v*u,v*t
            step = v*dt
            organism.x = (organism.x+step*u)%width
            organism.y = (organism.y+step*t)%height
            organism.energy = fuel
            organism.oxygen = air
            organism.oxygen_trend = change
            if organism.energy <= 0 or organism.oxygen <= 0:
                death = True
                if organism.sleeping:
                    self.rest.end(self,organism,DEATH,self.history.tick+1)
                if organism.oxygen <= 0 and (organism.energy > 0 or self.web):
                    self.lineage.records[organism.uid].hypoxia = True
                if self.web:
                    self.web.finish_life(self,organism)
                if self.survey:
                    if not self.web:
                        self.survey.diag.total["reserve_at_death"]+=max(0.,fuel)
                    self.survey.leave(self,organism,wet)
                self.history.death(organism)
                self.lineage.records[organism.uid].death = self.history.tick
                self.mating.last_check.pop(organism.uid,None)
                del self.lineage.living[organism.uid]
                self.lineage.retire(organism.uid, self.web)
        if frame.pairs is not None:
            neighbours.separate(self, *frame.pairs)
        if death:
            self.organisms = [o for o in pop if o.energy > 0 and o.oxygen > 0]

        return getattr(frame,'food_positions',None)

    def step(self):
        """Advance one fixed simulation tick. Never bank food while full."""
        if not self.organisms:
            return
        self.history.tick += 1
        if self.daylight:
            self.daylight.update(self.history.tick)
        if self.web:
            self.web.decay(1.0/self.ticks_per_second,self.carcass)
        if self.survey:
            self.survey.diag.begin(self)
        positions = self._advance(1.0 / self.ticks_per_second)
        self._feed(positions)

        newborns = [self.mating.birth(self,a,b) for a,b in self.mating.pairs(self)]
        if self.survey and newborns:
            self.survey.diag.total['diagnostic_births']+=len(newborns)
            self.survey.diag.total['offspring_transfer']+=sum(o.energy for o in newborns)
        self.history.births += len(newborns)
        self.organisms.extend(newborns)
        if self.survey:
            for baby in newborns:
                self.survey.join(self,baby)
        if self.memory and (newborns or len(self.memory.ids)!=len(self.organisms)):
            self.memory.align(self.organisms)

        self._regenerate()
        if self.rest and (self.history.tick-self.rest.start) % (5*self.ticks_per_second)==0:
            self.rest.sample(self)
        if self.history.tick % (5 * self.ticks_per_second) == 0:
            self.history.sample(self)
        if self.web and (self.history.tick-self.web.start) % (5*self.ticks_per_second) == 0:
            self.web.sample(self)
        if self.web and (self.history.tick-self.web.diet_start) % (5*self.ticks_per_second) == 0:
            self.web.sample_diets(self)
        if self.survey:
            self.survey.tick(self)

    def _regenerate(self):
        space = self.max_food - len(self.food)
        if space <= 0:
            return
        mix = None
        rate = self.food_rate
        if self.daylight and self.daylight.season_start is not None:
            a,f,g = self.daylight.food_factors
            algae = max(0.,1.-self.supply.mixed)*a
            fruit = self.supply.fruit*f
            fungi = (self.supply.mixed-self.supply.fruit)*g
            total = algae+fruit+fungi
            if total <= 0:
                return
            rate *= total
            mix = fruit/total,(fruit+fungi)/total
        self._food_credit += rate
        count = int(self._food_credit // self.ticks_per_second)
        if count:
            self._spawn_food(min(count, space),mix,self.supply.limits)
            self._food_credit = 0.0 if count >= space else self._food_credit % self.ticks_per_second
