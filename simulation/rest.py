"""Periodic shelter fields and voluntary rest. No preferred activity phase."""
import numpy as np
from simulation.landscape import noise


DEFAULTS = dict(sleep_pct=25., sleep_basal_pct=45., debt_cost_pct=35., pressure_cost_pct=35.,
                debt_slow_pct=20., sleeping_damage_pct=100., wake_seconds=1.)

def sleep_rules(brain):
    values = {k:brain.get(k,v) for k,v in DEFAULTS.items()}
    for key, upper in zip(DEFAULTS,(95,100,500,500,95,500,60)):
        if not 0 <= values[key] <= upper:
            raise ValueError(f"Invalid {key}")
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
        rows,cols = self.strength.shape
        return (np.asarray(y*self.sy,dtype=np.intp)%rows,
                np.asarray(x*self.sx,dtype=np.intp)%cols)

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
        return roll >= .75*level*np.minimum(1.,distance/12.)


class Rest:
    def __init__(self,tick):
        self.start = tick
        # Per hour, total organism ticks, sleeping ticks, sleeping under cover.
        self.hours = [[0,0,0] for _ in range(24)]
        self.rows = []

    def decide(self,w,actions,signals,dt):
        pop = w.organisms
        tick = w.history.tick
        cfg = w.sleep_rules
        pressure = signals[:,w.rest_input]
        load_now = np.fromiter((o.fatigue for o in pop),float,len(pop))
        allowed = np.fromiter((tick>o.wake_until for o in pop),bool,len(pop))
        # Fatigue encourages rest, but a neutral output never forces sleep.
        threshold = .20-.16*pressure
        asleep = (actions[-1]>threshold) & allowed
        cover = signals[:,w.cover_input] if w.shelter else np.zeros(len(pop))
        night = w.daylight.light < .5
        row = self.hours[w.daylight.minutes//60]
        row[0] += len(pop)
        sleeping_count=int(asleep.sum())
        row[1] += sleeping_count
        if w.survey:
            diag=w.survey.diag
            diag.total[diag.phase+'_sleep_ticks']+=sleeping_count
        row[2] += int(np.count_nonzero(asleep & (cover>.25)))
        # One baseline waking interval builds one unit. No midnight reset.
        fraction = cfg['sleep_pct']/100.
        step = dt*w.ticks_per_second/w.daylight.period
        if fraction:
            fatigue = np.maximum(0.,load_now+np.where(asleep,
                -step*w._physiology.recovery/fraction,step/(1.-fraction)))
        else:
            fatigue = np.zeros(len(pop))
        # Performance penalties saturate after a further waking interval.
        # Debt continues to accrue, so a short nap cannot clear prolonged deprivation.
        penalty = np.clip(load_now-1.,0.,1.)**2
        self.motor = 1.-penalty*(cfg['debt_slow_pct']/100.)
        for o,resting,load in zip(pop,asleep.tolist(),fatigue.tolist()):
            o.sleeping = resting
            o.fatigue = load
            if night:
                o.nights += 1
                o.night_rest += resting
            else:
                o.days += 1
                o.day_rest += resting
        actions[:2,asleep] = 0.
        if w.web:
            actions[2,asleep] = 0.
        return np.where(asleep,cfg['sleep_basal_pct']/100.,
                        1.+cfg['pressure_cost_pct']/100.*pressure**2+cfg['debt_cost_pct']/100.*penalty)

    def sample(self,w):
        pop = w.organisms
        self.rows.append(((w.history.tick-self.start)//w.ticks_per_second,
                          sum(o.sleeping for o in pop),len(pop),100*w.daylight.light))

    def snapshot(self,pop):
        return dict(start=self.start,hours=self.hours,rows=self.rows,
                    states=[(o.sleeping,o.fatigue,o.wake_until,o.days,o.day_rest,o.nights,o.night_rest) for o in pop])

    def restore(self,w,data):
        self.start = data['start']
        self.hours = data['hours']
        self.rows = list(map(tuple,data['rows']))
        if (len(self.hours)!=24 or any(len(r)!=3 for r in self.hours)
                or not 0<=self.start<=w.history.tick or not self.rows
                or len(self.rows)!=1+(w.history.tick-self.start)//(5*w.ticks_per_second)):
            raise ValueError('Invalid activity history')
        for o,state in zip(w.organisms,data['states'],strict=True):
            o.sleeping,o.fatigue,o.wake_until,o.days,o.day_rest,o.nights,o.night_rest = state
            if not (0<=o.fatigue<np.inf and o.wake_until>=0 and 0<=o.day_rest<=o.days and 0<=o.night_rest<=o.nights):
                raise ValueError('Invalid sleep state')
