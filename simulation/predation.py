"""Optional food web. All targeting uses the same periodic geometry as vision."""
from dataclasses import dataclass, asdict, field
import numpy as np
from simulation.genetics import Genes
from simulation import recent

ARMOUR = dict(initial_armour_pct=18., armour_strength=2., armour_upkeep=.15)


@dataclass(frozen=True, slots=True)
class ArmourRules:
    initial: float
    strength: float
    upkeep: float

    @classmethod
    def read(cls, settings):
        cfg = {**ARMOUR, **(settings or {})}
        initial = cfg["initial_armour_pct"]
        strength = cfg["armour_strength"]
        upkeep = cfg["armour_upkeep"]
        if not (0 <= initial <= 100 and 0 <= strength <= 100 and 0 <= upkeep <= 1e6):
            raise ValueError("Check initial armour, protection strength and armour upkeep.")
        return cls(initial / 100, strength, upkeep)

    def divisor(self, trait):
        return 1. + self.strength * trait

    def cost(self, trait):
        return self.upkeep * trait**2


MOUTH = dict(initial_attack_pct=24., initial_meat_pct=30., jaw_damage=2.8,
             jaw_upkeep=.12, meat_upkeep=.12, strike_base=.6, strike_extra=1.6)


@dataclass(frozen=True, slots=True)
class MouthRules:
    attack: float
    meat: float
    damage: float
    jaw_upkeep: float
    meat_upkeep: float
    strike_base: float
    strike_extra: float

    @classmethod
    def read(cls, settings):
        cfg = {**MOUTH, **(settings or {})}
        for key in MOUTH:
            if not 0 <= cfg[key] <= (100 if key.endswith('_pct') else 1e6):
                raise ValueError("Invalid jaw or feeding setting: " + key)
        return cls(cfg['initial_attack_pct']/100, cfg['initial_meat_pct']/100,
                   cfg['jaw_damage'], cfg['jaw_upkeep'], cfg['meat_upkeep'],
                   cfg['strike_base'], cfg['strike_extra'])

    def strike_cost(self, attack):
        return self.strike_base + attack*self.strike_extra


TRIGGER = .12
# Dietary class from the meat share of lifetime feeding energy. Hunting, scavenging
# and attacking are separate behaviour measurements, not classes.
STRATEGIES = ('Herbivore', 'Omnivore', 'Carnivore', 'Unclassified')
UNCLASSIFIED = STRATEGIES.index('Unclassified')
MIN_FEEDS = 3  # Plant or fungus items plus distinct carcasses.
HERBIVORE_BELOW, CARNIVORE_ABOVE = .10, .90
CARCASS = dict(recovery_pct=80., tissue_limit=12., tissue_growth=.08,
               decay_base=.08, decay_pct=1.5, mass_scaling=1)


def rules(food):
    values = {k: food.get(k, v) for k,v in CARCASS.items()}
    for k,v in values.items():
        limit = 100 if k.endswith('_pct') else 1e6
        if not 0 <= v <= limit or (k == 'mass_scaling' and v not in (0,1)):
            raise ValueError('Invalid carcass setting ' + k)
    return values

@dataclass(slots=True)
class Hunter:
    attack: float = MOUTH["initial_attack_pct"]/100
    armour: float = ARMOUR["initial_armour_pct"] / 100
    meat: float = MOUTH["initial_meat_pct"]/100
    health: float = 1.
    tissue: float = 0.
    ready: int = 0
    strikes: int = 0
    kills: int = 0
    gained: float = 0.
    scavenged: float = 0.
    killer: int = 0
    nonmeat: float = 0.
    carrion: float = 0.
    hunted: float = 0.
    feeds: int = 0

    def strategy(self):
        meat = self.carrion + self.hunted
        total = self.nonmeat + meat
        if self.feeds < MIN_FEEDS or total <= 0:
            return UNCLASSIFIED
        if meat < HERBIVORE_BELOW*total:
            return 0
        if meat > CARNIVORE_ABOVE*total:
            return 2
        return 1

@dataclass(slots=True)
class Remains:
    x: float
    y: float
    energy: float
    killer: int
    eaters: list = field(default_factory=list)  # Observation only: one meal per eater.

class FoodWeb:
    def __init__(self, seed):
        self.rng = np.random.default_rng([seed, 103])
        self.records = {}
        self.remains = []
        self.strikes = self.kills = self.meals = 0
        self.own_energy = self.other_energy = 0.
        self.rows, self.window = [], []

    def start_diets(self, world):
        self.diet_start = world.history.tick
        self.completed = [[0,0] for _ in STRATEGIES]
        self.diet_rows = []
        self.marks = []  # Recent behaviour (simulation/recent.py).
        self.sample_diets(world)

    def sample_diets(self, world):
        counts = [0]*len(STRATEGIES)
        for o in world.organisms:
            counts[self.records[o.uid].strategy()] += 1
        self.diet_rows.append(((world.history.tick-self.diet_start)//world.ticks_per_second,*counts))
        self.marks.append(recent.mark(world,self))
        del self.marks[:-recent.MARKS]

    def finish_life(self, world, organism):
        # Lives that began before tracking are incomplete. Founders count when
        # tracking started with the world.
        if self.diet_start and organism.born_tick <= self.diet_start:
            return
        result = self.completed[self.records[organism.uid].strategy()]
        result[0] += 1
        result[1] += len(world.lineage.records[organism.uid].children)

    def sample(self, world):
        # Use a relative clock, including for activation partway through a second.
        tick = world.history.tick
        if not self.rows:
            self.start = tick
        totals = (self.strikes, self.meals, self.kills, self.own_energy, self.other_energy)
        rates = [None]*5
        if len(self.window) == 12:
            rates = [n-old for n,old in zip(totals,self.window.pop(0))]
        self.window.append(totals)
        living = [self.records[o.uid] for o in world.organisms]
        means = [None]*3
        if living:
            means = [100*sum(getattr(h,key) for h in living)/len(living)
                     for key in ('attack','armour','meat')]
        self.rows.append(((tick-self.start)//world.ticks_per_second,*rates,*means))


    def snapshot(self):
        return dict(records={str(k): asdict(v) for k,v in self.records.items()},
                    remains=[asdict(v) for v in self.remains],
                    diets=dict(start=self.diet_start,rows=self.diet_rows,completed=self.completed,
                               marks=self.marks),
                    trends=dict(start=self.start, rows=self.rows, window=self.window,
                                own=self.own_energy, other=self.other_energy),
                    strikes=self.strikes, kills=self.kills, meals=self.meals)

    def restore(self, data, world):
        self.records = {int(k): Hunter(**v) for k,v in data['records'].items()}
        self.remains = [Remains(**v) for v in data['remains']]
        self.strikes, self.kills, self.meals = data['strikes'], data['kills'], data['meals']
        if 'diets' in data:
            d = data['diets']
            self.diet_start = d['start']
            self.diet_rows = list(map(tuple,d['rows']))
            self.completed = d['completed']
            self.marks = recent.restore(d['marks'],world.history.tick)
            elapsed = world.history.tick-self.diet_start
            if (elapsed < 0 or len(self.diet_rows)!=1+elapsed//(5*world.ticks_per_second)
                    or any(len(row)!=1+len(STRATEGIES) for row in self.diet_rows)
                    or len(self.completed)!=len(STRATEGIES) or any(len(pair)!=2 for pair in self.completed)):
                raise ValueError('Invalid diet tracking data')
        else:
            self.start_diets(world)
        if 'trends' in data:
            t = data['trends']
            self.start = t['start']
            self.rows = list(map(tuple,t['rows']))
            self.window = list(map(tuple,t['window']))
            self.own_energy,self.other_energy = t['own'],t['other']
            elapsed = world.history.tick-self.start
            if (elapsed < 0 or len(self.rows)!=1+elapsed//(5*world.ticks_per_second)
                    or len(self.window)!=min(12,len(self.rows))
                    or any(len(row)!=9 for row in self.rows)
                    or any(len(row)!=5 for row in self.window)):
                raise ValueError('Invalid predation history')
        else:
            # Older saves retained individual meals but never timestamped them.
            self.rows, self.window = [], []
            self.other_energy = sum(h.scavenged for h in self.records.values())
            self.own_energy = sum(h.gained-h.scavenged for h in self.records.values())
            self.sample(world)
        for o in world.organisms:
            h = self.records[o.uid]
            if not (0 < h.health <= 1 and 0 <= h.tissue < float("inf")
                    and all(0 <= z <= 1 for z in (h.attack,h.armour,h.meat))):
                raise ValueError('Invalid predation traits')
        if any(not (0 < r.energy < float('inf')) for r in self.remains):
            raise ValueError('Invalid carcass')

    def inherit(self, world, parent, child, donor):
        p = self.records[parent.uid]
        chance, strength = ((world.genetics.chance, world.genetics.strength)
                            if world.genetics else (.1,.05))
        q = self.records[donor.uid]
        def mutate(x,y):
            if self.rng.random()<.5:
                x=y
            if self.rng.random() < chance:
                return max(0., min(1., x + float(self.rng.normal(0.,strength))))
            return x
        self.records[child.uid] = Hunter(mutate(p.attack,q.attack),mutate(p.armour,q.armour),mutate(p.meat,q.meat))

    def sense(self, w, signals, pop, x, y, reach, c, s, frame, limits=None, wet=None):
        if not self.remains:
            return
        fx = np.array([b.x for b in self.remains])
        fy = np.array([b.y for b in self.remains])
        traits = getattr(frame,'traits',None)
        mouths = traits.mouth_radius if traits else np.array([o.body.reach if o.body else w.feeding_radius for o in pop])
        search = np.maximum(reach,mouths)
        i,j = w._nearby(x,y,fx,fy,search if limits is None else np.maximum(search,limits))
        dx,dy = fx[j]-x[i],fy[j]-y[i]
        dx -= w.width*np.rint(dx/w.width)
        dy -= w.height*np.rint(dy/w.height)
        d = np.hypot(dx,dy)
        if frame is not None:
            frame.bites = sorted((float(d[k]),int(i[k]),int(j[k]))
                                 for k in np.flatnonzero(d <= mouths[i]))
        if limits is not None:
            from simulation.senses import smell_sources
            smell_sources(w,frame,signals,self.remains,3,limits,wet,i,j,fx,fy,d,dx,dy,c,s)
        f = dx*c[i]+dy*s[i]
        view = traits.view if traits and w.genetics else np.array([o.body.view_cos if o.body else w.view_cos for o in pop])
        valid = np.flatnonzero((reach[i]>0)&(d<=reach[i])&(f>=view[i]*d-1e-10))
        if w.perception.vision:
            valid = np.flatnonzero(w.perception.food(w,signals,i,j,fx,fy,reach,d,f,
                                                      dy*c[i]-dx*s[i],view[i],3))
        if frame is not None:
            from simulation.senses import SIGHT
            frame.sightings.append((self.remains,i[valid],j[valid],SIGHT))
        if valid.size:
            ordered = valid[np.lexsort((j[valid],d[valid],i[valid]))]
            k = ordered[np.r_[True,np.diff(i[ordered])!=0]]
            r = i[k]
            start = w.light_input-3
            signals[r,start] = 1.
            signals[r,start+1] = f[k]/reach[r]
            signals[r,start+2] = (dy[k]*c[r]-dx[k]*s[r])/reach[r]

    def decay(self, dt, cfg):
        for b in self.remains:
            b.energy -= dt*(cfg['decay_base'] + b.energy*(cfg['decay_pct']/100))
        self.remains = [b for b in self.remains if b.energy>.01]

    def resolve(self, w, frame, urge, energy, oxygen, dt):
        pop, tick = w.organisms,w.history.tick
        stats = [self.records[o.uid] for o in pop]
        diag=w.survey.diag if w.survey else None
        initial=float(energy.sum()) if diag else 0.
        cfg = w.carcass
        growth_step = cfg['tissue_growth']*dt
        limit = cfg['tissue_limit']
        scale = cfg['mass_scaling'] and w.genetics
        # Cache only lifetime constants. Keep the scalar powers and operation
        # order used by the original energy accounting.
        traits = getattr(frame,'traits',None)
        key = (w.mouth,w.armour,limit,bool(scale))
        if traits is None or getattr(traits,'hunter_key',None)!=key:
            caps = np.array([limit*o.body.genes.size**2 for o in pop]) if scale else limit
            upkeep = np.array([w.mouth.jaw_upkeep*h.attack**2 + w.armour.cost(h.armour)
                               + w.mouth.meat_upkeep*h.meat**2 for h in stats])
            if traits is not None:
                traits.hunter_key,traits.caps,traits.upkeep_rate = key,caps,upkeep
        else:
            caps,upkeep = traits.caps,traits.upkeep_rate
        tissue = np.fromiter((h.tissue for h in stats),float,len(stats))
        health = np.fromiter((h.health for h in stats),float,len(stats))
        recovery = traits.recovery if traits is not None else 1.
        growth = np.minimum(growth_step*recovery,np.minimum(np.maximum(0.,caps-tissue),np.maximum(0.,energy*.01)))
        heal = np.minimum(w.heal_rate*dt*recovery,np.minimum(1.-health,np.maximum(0.,energy-growth)/20.))
        energy -= growth + heal*20 + dt*upkeep
        for hunter,t,hp in zip(stats,(tissue+growth).tolist(),(health+heal).tolist()):
            hunter.tissue,hunter.health = t,hp
        if diag:
            diag.total['body_upkeep']+=initial-float(energy.sum())
        # Decide all strikes before applying wounds, so mutual kills are possible.
        wounds = {}
        urges = urge.tolist()  # Most creatures do not want to strike.
        for a,b,d in getattr(frame,'targets',()):
            if urges[a] <= TRIGGER:
                continue
            h = stats[a]
            if (tick < h.ready or energy[a]<=0 or oxygen[a]<=0
                    or energy[b]<=0 or oxygen[b]<=0):
                continue
            attacker, victim = pop[a],pop[b]
            g = attacker.body.genes if attacker.body else Genes()
            v = victim.body.genes if victim.body else Genes()
            if d > w.strike_range*(4*(g.size+v.size)+2):
                continue
            cost=w.mouth.strike_cost(h.attack)
            energy[a] -= cost
            if diag:
                diag.total['striking']+=cost
                diag.total['strikes_on_sleepers']+=int(victim.sleeping)
            h.ready = tick + max(1,round(w.strike_delay*w.ticks_per_second))
            h.strikes += 1
            self.strikes += 1
            if w.rest:
                w.rest.strike(w,attacker)
            evasion = 0. if victim.sleeping else w.evasion*v.agility
            if self.rng.random() > g.agility/(g.agility+evasion):
                continue
            damage = w.mouth.damage*h.attack*g.muscle*g.size/(v.size*w.armour.divisor(stats[b].armour))
            if victim.sleeping:
                damage *= w.sleep_rules['sleeping_damage_pct']/100.
            if diag:
                diag.total['strike_hits']+=1
            wounds.setdefault(b,[]).append((damage,a))
        for b,hits in wounds.items():
            h = stats[b]
            loss = sum(value for value,_ in hits)
            if w.perception.pain:
                pop[b].pain = min(1.,pop[b].pain+loss)
            pop[b].hurt += loss
            if loss>0 and w.rest:
                w.rest.hurt(w,pop[b])
            h.health -= loss
            if h.health <= 0:
                a = max(hits)[1]
                h.killer = pop[a].uid
                stats[a].kills += 1
                self.kills += 1
        fed = set()
        for _,i,j in getattr(frame,'bites',()):
            h, body = stats[i], self.remains[j]
            if pop[i].sleeping or i in fed or h.health<=0 or energy[i]<=0 or oxygen[i]<=0 or h.meat<=0:
                continue
            room = (pop[i].body.capacity if pop[i].body else w.max_energy)-energy[i]
            age=w.recognition.age(w,pop[i],body)
            if age<0:
                continue
            efficiency = h.meat*w.meat_energy*(1.-w.meat_processing)
            if efficiency<=0:
                continue
            bite = min(body.energy,room/efficiency)
            if bite <= 0:
                continue
            gain = float(bite*efficiency)
            energy[i] += gain
            body.energy -= float(bite)
            # Later bites of the same carcass add energy, not another meal.
            first = pop[i].uid not in body.eaters
            if first:
                body.eaters.append(pop[i].uid)
                h.feeds += 1
                self.meals += 1
            if diag:
                diag.total['meat_gain']+=gain
                if first:
                    diag.total[diag.phase+'_meat_meals']+=1
                    w.recognition.count_meal(w,pop[i],body)
            h.gained += gain
            if body.killer != pop[i].uid:
                h.scavenged += gain
                h.carrion += gain
                self.other_energy += gain
            else:
                self.own_energy += gain
                h.hunted += gain
            fed.add(i)
        # Each pass changes only its own creature's energy, so a copy is safe to test.
        for i,(h,reserve,air) in enumerate(zip(stats,energy.tolist(),oxygen)):
            if reserve<=0 or air<=0 or h.health<=0:
                if diag:
                    diag.total['reserve_at_death']+=max(0.,float(energy[i]))
                    diag.total['unpaid_cost']+=max(0.,-float(energy[i]))
                    if energy[i]<=0 and oxygen[i]<=0:
                        diag.air_and_energy.add(pop[i].uid)
                value = (cfg["recovery_pct"]/100)*(h.tissue+max(0.,float(energy[i])))
                if value>.01:
                    self.remains.append(Remains(pop[i].x,pop[i].y,value,h.killer))
                energy[i] = 0.
        self.remains = [b for b in self.remains if b.energy>.01]
