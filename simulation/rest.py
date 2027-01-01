"""Periodic shelter fields, sleep and fatigue. No preferred activity phase.

Per organism (fixed size): sleeping, fatigue, sleep_tick (bout start),
wake_until (first tick sleep is allowed again), oxygen_lock, and CONTACTS
identities touched on the last tick. All rates are per simulated second.
"""
from bisect import bisect_right
from operator import attrgetter
import numpy as np
from simulation.landscape import noise


# Name: (default, lowest, highest).
RULES = dict(
    sleep_entry=(.65, 0, 1), sleep_wake=(.55, 0, 1), sleep_fatigue_bias=(.08, 0, 1),
    min_sleep_seconds=(5., 0, 600), sleep_basal_pct=(45., 0, 100),
    wake_damage=(1, 0, 1), wake_contact=(1, 0, 1), wake_vibration=(.30, 0, 1),
    sleep_vibration_pct=(50., 0, 100), wake_oxygen_pct=(25., 0, 100),
    resume_oxygen_pct=(35., 0, 100), resleep_seconds=(2., 0, 600),
    sleeping_damage_pct=(100., 0, 500),
    fatigue_seconds=(300., 1, 100000), recovery_seconds=(35., 1, 100000),
    rest_fatigue_rate=(.25, 0, 10), normal_effort=(.5, .01, .99), max_fatigue_rate=(2., 0, 10),
    turn_exertion=(.25, 0, 1), strike_fatigue_seconds=(.6, 0, 100), fatigue_limit=(2., .1, 10),
    exhaustion_onset=(.5, 0, 10), exhaustion_full=(1.5, 0, 10), exhaustion_exponent=(2., .1, 10),
    exhaustion_speed_pct=(15., 0, 95), exhaustion_turn_pct=(15., 0, 95),
    exhaustion_basal_pct=(15., 0, 500), exhaustion_oxygen_pct=(15., 0, 500),
    exhaustion_move_pct=(0., 0, 500),
    shelter_recovery_pct=(50., 0, 500), shelter_energy_pct=(20., 0, 100),
    sleep_concealment_pct=(0., 0, 100))
DEFAULTS = {key: rule[0] for key, rule in RULES.items()}

CONTACTS = 8
NO_CONTACTS = (0,)*CONTACTS
# Why a sleep bout ended.
REASONS = ('voluntary', 'damage', 'oxygen', 'contact', 'vibration', 'death')
VOLUNTARY, DAMAGE, OXYGEN, CONTACT, VIBRATION, DEATH = range(len(REASONS))
# Bout length histogram: below 1 s, 1-5, 5-10, 10-20, 20-35, 35-60, 60 or more.
BOUT_EDGES = (1, 5, 10, 20, 35, 60)
SLEEPING, FATIGUE, WAKE_UNTIL, SLEEP_TICK, OXYGEN_LOCK = map(
    attrgetter, ('sleeping', 'fatigue', 'wake_until', 'sleep_tick', 'oxygen_lock'))


def sleep_rules(brain):
    values = {k: brain.get(k, v) for k, v in DEFAULTS.items()}
    for key, (_, low, high) in RULES.items():
        if not low <= values[key] <= high:
            raise ValueError(f"{key} must be between {low:g} and {high:g}")
    if values['sleep_wake'] > values['sleep_entry'] - values['sleep_fatigue_bias'] + 1e-9:
        raise ValueError("sleep_wake must not exceed sleep_entry minus sleep_fatigue_bias")
    if values['resume_oxygen_pct'] < values['wake_oxygen_pct']:
        raise ValueError("resume_oxygen_pct must be at least wake_oxygen_pct")
    if values['exhaustion_full'] <= values['exhaustion_onset']:
        raise ValueError("exhaustion_full must be above exhaustion_onset")
    return values


class Shelter:
    def __init__(self, terrain):
        z = terrain.elevation
        rng = np.random.default_rng([terrain.key[0],117])
        rows,cols = z.shape
        field = noise(rng,rows,cols,max(4,rows//23),max(4,cols//23))
        field += .38*noise(rng,rows,cols,max(5,rows//8),max(5,cols//8))
        field += .13*noise(rng,rows,cols,max(5,rows//3),max(5,cols//3))
        self.strength = np.clip((field-.32)/.88,0.,1.)
        self.kind = np.where(z<0,2,np.where(z>.75,1,0))
        self.sx,self.sy = terrain.x_scale,terrain.y_scale

    def cell(self,x,y):
        # Floor before wrapping, as Landscape.lookup does. Truncating toward zero made
        # samples just past the west or south edge read the near edge.
        rows,cols = self.strength.shape
        return (np.floor(np.asarray(y)*self.sy).astype(np.intp)%rows,
                np.floor(np.asarray(x)*self.sx).astype(np.intp)%cols)

    def describe(self,o):
        cell = self.cell(o.x,o.y)
        level = self.strength[cell]
        name = ('Vegetation','Rocks','Kelp')[self.kind[cell]] if level else 'Open'
        return name,level

    def detected(self,world,observers,targets,level,distance):
        # Hold a sighting stable for one simulated second. The inspector uses
        # the same pair and interval without advancing any simulation RNG.
        pop = world.organisms
        ids = np.array([o.uid for o in pop],dtype=np.int64)
        slot = world.history.tick//world.ticks_per_second
        mix = (ids[observers]*73856093) ^ (ids[targets]*19349663) ^ ((slot*83492791)&0x7fffffff)
        mix = ((mix ^ (mix>>16))*2654435761)&0xffffffff
        roll = ((mix ^ (mix>>16))&65535)/65536.
        cover = .75
        extra = world.sleep_rules['sleep_concealment_pct'] if world.rest else 0.
        if extra:
            # Strengthen the same roll for sleepers; never a second roll.
            cover = .75+.25*extra/100.*np.array([pop[i].sleeping for i in targets],dtype=float)
        return roll >= cover*level*np.minimum(1.,distance/12.)


class Rest:
    def __init__(self,tick):
        self.start = tick
        # Per hour, total organism ticks, sleeping ticks, sleeping under cover.
        self.hours = [[0,0,0] for _ in range(24)]
        self.rows = []
        self.reasons = [0]*len(REASONS)
        self.bouts = [0]*(len(BOUT_EDGES)+1)
        self.bout_seconds = 0.

    def end(self,w,o,reason,tick):
        """Close the current bout. tick is the first one spent awake."""
        seconds = (tick-o.sleep_tick)/w.ticks_per_second
        self.reasons[reason] += 1
        self.bouts[bisect_right(BOUT_EDGES,seconds)] += 1
        self.bout_seconds += seconds
        o.sleeping = False

    def hurt(self,w,o):
        """Positive damage, resolved after this tick's sleep decision."""
        cfg = w.sleep_rules
        if not cfg['wake_damage']:
            return
        tick = w.history.tick+1
        if o.sleeping:
            self.end(w,o,DAMAGE,tick)
        o.wake_until = tick+round(cfg['resleep_seconds']*w.ticks_per_second)

    def strike(self,w,o):
        cfg = w.sleep_rules
        o.fatigue = min(cfg['fatigue_limit'],
                        o.fatigue+cfg['strike_fatigue_seconds']/cfg['fatigue_seconds'])

    def new_contacts(self,w,frame):
        """True where an organism touches someone it did not touch on the last tick."""
        pop = w.organisms
        touching = {}
        if w.perception.touch and frame.pairs is not None:
            rows,cols,_,_,distance,size = frame.pairs
            k = np.flatnonzero((distance <= 4.*(size[rows]+size[cols])) & (rows != cols))
            for i,j in zip(rows[k].tolist(),cols[k].tolist()):
                touching.setdefault(i,[]).append(pop[j].uid)
        new = np.zeros(len(pop),bool)
        for i,o in enumerate(pop):
            old = o.contacts
            others = touching.get(i)
            if others is None:
                if old[0]:  # Identities start at 1; an empty record starts with 0.
                    o.contacts = NO_CONTACTS
                continue
            # A larger crowd than CONTACTS is tracked by its lowest identities.
            others.sort()
            del others[CONTACTS:]
            now = (*others,*NO_CONTACTS[len(others):])
            if now != old:
                for uid in others:
                    if uid not in old:
                        new[i] = True
                        break
                o.contacts = now
        return new

    def decide(self,w,actions,signals,frame):
        pop = w.organisms
        tick = w.history.tick
        hz = w.ticks_per_second
        cfg = w.sleep_rules
        count = len(pop)
        sleeping = np.fromiter(map(SLEEPING,pop),bool,count)
        load = np.fromiter(map(FATIGUE,pop),float,count)
        ready = tick >= np.fromiter(map(WAKE_UNTIL,pop),np.int64,count)
        age = tick-np.fromiter(map(SLEEP_TICK,pop),np.int64,count)
        drive = (actions[-1]+1.)*.5

        contact = self.new_contacts(w,frame)
        if not cfg['wake_contact']:
            contact[:] = False
        shaking = np.zeros(count,bool)
        if w.perception.vibration and w.interactions:
            # Sleepers' inputs are already reduced; judge the awake as if asleep.
            felt = signals[:,w.sense_start+2]
            felt = np.where(sleeping,felt,felt*(cfg['sleep_vibration_pct']/100.))
            shaking = felt > cfg['wake_vibration']
        hypoxic = locked = np.zeros(count,bool)
        if w.respiration:
            air = signals[:,w.oxygen_input]
            hypoxic = air < cfg['wake_oxygen_pct']/100.
            locked = (np.fromiter(map(OXYGEN_LOCK,pop),bool,count) | hypoxic) & (
                air <= cfg['resume_oxygen_pct']/100.)
        emergency = contact | shaking | hypoxic

        # Hysteresis: fatigue lowers the entry level, never the waking level.
        entry = cfg['sleep_entry']-cfg['sleep_fatigue_bias']*np.minimum(1.,load)
        young = age < round(cfg['min_sleep_seconds']*hz)
        stay = sleeping & ~emergency & (young | (drive >= cfg['sleep_wake']))
        enter = ~sleeping & ~emergency & ~locked & ready & (drive > entry)
        asleep = stay | enter

        cooldown = round(cfg['resleep_seconds']*hz)
        for i in np.flatnonzero(sleeping & ~asleep).tolist():
            o = pop[i]
            reason = (OXYGEN if hypoxic[i] else CONTACT if contact[i] else
                      VIBRATION if shaking[i] else VOLUNTARY)
            self.end(w,o,reason,tick)
            if reason != VOLUNTARY:
                o.wake_until = tick+cooldown
        for i in np.flatnonzero(enter).tolist():
            pop[i].sleep_tick = tick

        cover = signals[:,w.cover_input] if w.shelter else np.zeros(count)
        night = w.daylight.light < .5
        row = self.hours[w.daylight.minutes//60]
        row[0] += count
        sleeping_count = int(asleep.sum())
        row[1] += sleeping_count
        if w.survey:
            diag=w.survey.diag
            diag.total[diag.phase+'_sleep_ticks']+=sleeping_count
        row[2] += int(np.count_nonzero(asleep & (cover>.25)))
        for o,resting,lock in zip(pop,asleep.tolist(),locked.tolist()):
            o.sleeping = resting
            o.oxygen_lock = lock
            if night:
                o.nights += 1
                o.night_rest += resting
            else:
                o.days += 1
                o.day_rest += resting
        actions[:2,asleep] = 0.
        if w.web:
            actions[2,asleep] = 0.

        # Exhaustion from the load carried into this tick.
        span = cfg['exhaustion_full']-cfg['exhaustion_onset']
        tired = np.clip((load-cfg['exhaustion_onset'])/span,0.,1.)**cfg['exhaustion_exponent']
        self.motor = 1.-tired*(cfg['exhaustion_speed_pct']/100.)
        self.turning = 1.-tired*(cfg['exhaustion_turn_pct']/100.)
        self.move = 1.+tired*(cfg['exhaustion_move_pct']/100.)
        # Extra oxygen demand is set separately from extra energy cost.
        self.air = np.where(asleep,0.,
                            (cfg['exhaustion_oxygen_pct']-cfg['exhaustion_basal_pct'])/100.*tired)
        resting_cost = cfg['sleep_basal_pct']/100.*(1.-cfg['shelter_energy_pct']/100.*cover)
        self.cover, self.asleep = cover, asleep
        return np.where(asleep,resting_cost,1.+cfg['exhaustion_basal_pct']/100.*tired)

    def exert(self,w,turn,thrust,dt):
        """Fatigue from the movement actually commanded this tick."""
        pop = w.organisms
        cfg = w.sleep_rules
        load = np.fromiter(map(FATIGUE,pop),float,len(pop))
        effort = np.clip(thrust+cfg['turn_exertion']*np.abs(turn),0.,1.)
        low, normal, high = cfg['rest_fatigue_rate'], cfg['normal_effort'], cfg['max_fatigue_rate']
        rate = np.where(effort<=normal, low+(1.-low)*effort/normal,
                        1.+(high-1.)*(effort-normal)/(1.-normal))
        recovery = w._physiology.recovery*(1.+cfg['shelter_recovery_pct']/100.*self.cover)
        load = load+np.where(self.asleep,-dt/cfg['recovery_seconds']*recovery,
                             dt/cfg['fatigue_seconds']*rate)
        for o,value in zip(pop,np.clip(load,0.,cfg['fatigue_limit']).tolist()):
            o.fatigue = value

    def sample(self,w):
        pop = w.organisms
        self.rows.append(((w.history.tick-self.start)//w.ticks_per_second,
                          sum(o.sleeping for o in pop),len(pop),100*w.daylight.light))

    def snapshot(self,pop):
        return dict(start=self.start,hours=self.hours,rows=self.rows,
                    reasons=self.reasons,bouts=self.bouts,bout_seconds=self.bout_seconds,
                    states=[(o.sleeping,o.fatigue,o.wake_until,o.sleep_tick,o.oxygen_lock,o.contacts,
                             o.days,o.day_rest,o.nights,o.night_rest) for o in pop])

    def restore(self,w,data):
        self.start = data['start']
        self.hours = data['hours']
        self.rows = list(map(tuple,data['rows']))
        self.reasons = data['reasons']
        self.bouts = data['bouts']
        self.bout_seconds = data['bout_seconds']
        if (len(self.hours)!=24 or any(len(r)!=3 for r in self.hours)
                or not 0<=self.start<=w.history.tick or not self.rows
                or len(self.rows)!=1+(w.history.tick-self.start)//(5*w.ticks_per_second)
                or len(self.reasons)!=len(REASONS) or len(self.bouts)!=len(BOUT_EDGES)+1
                or not 0<=self.bout_seconds<np.inf):
            raise ValueError('Invalid activity history')
        for o,state in zip(w.organisms,data['states'],strict=True):
            (o.sleeping,o.fatigue,o.wake_until,o.sleep_tick,o.oxygen_lock,contacts,
             o.days,o.day_rest,o.nights,o.night_rest) = state
            o.contacts = tuple(contacts)
            if not (0<=o.fatigue<np.inf and o.wake_until>=0 and 0<=o.sleep_tick<=w.history.tick
                    and len(o.contacts)==CONTACTS and type(o.oxygen_lock) is bool
                    and 0<=o.day_rest<=o.days and 0<=o.night_rest<=o.nights):
                raise ValueError('Invalid sleep state')
