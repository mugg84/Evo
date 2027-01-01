"""Observations only. No decisions, RNG draws or stored creature references."""
from collections import Counter, deque
from simulation.report_metrics import EVENT_FIELDS

CAUSES = ('killed', 'energy_empty', 'oxygen_empty', 'both_empty')
COSTS = ('maintenance', 'thermal', 'neural', 'movement', 'digestion',
         'scent', 'body_upkeep', 'striking')
GAINS = ('algae_gain', 'fruit_gain', 'fungi_gain', 'meat_gain')
PHASES = ('day', 'night')
PHASE_KEYS = ('animal_ticks','sleep_ticks','food_items','meat_meals','deaths','kills',
              'vision_only_meals','smell_only_meals','both_senses_meals','remembered_meals',
              'memory_samples','memory_turn_sum','memory_thrust_sum','food_seen_awake_ticks','creature_seen_awake_ticks')
FIELDS = ['diagnostic_start_s','reserve','mean_reserve_pct','low_energy','cooldown',
          'juveniles','ready_now','scent_now','diagnostic_births','diagnostic_deaths',
          'no_willing_ticks','one_willing_ticks','multiple_willing_ticks',
          'no_encounter_ticks','all_blocked_ticks','reserve_at_death','unpaid_cost',
          'offspring_transfer','eligible_ticks','emitter_ticks','steered_ticks','instinct_weight_sum',
          *CAUSES,*COSTS,*GAINS,*EVENT_FIELDS,
          *(p+'_'+k for p in PHASES for k in PHASE_KEYS)]


class Diagnostics:
    def __init__(self,w,state=None):
        state=state or {}
        self.start=state.get('start',w.history.tick)
        self.total=Counter(state.get('total',{}))
        self.samples=deque(state.get('samples',()),maxlen=61)
        self.end=state.get("end")
        self.phase='day'
        self.air_and_energy=set()
        if not self.samples:
            self.samples.append((self.start,{}))

    def snapshot(self):
        return dict(start=self.start,end=self.end,total=dict(self.total),samples=list(self.samples))

    def begin(self,w):
        self.phase='night' if w.daylight and w.daylight.light<.5 else 'day'
        self.total[self.phase+'_animal_ticks']+=len(w.organisms)
        self.air_and_energy.clear()

    def memory_probe(self, differences):
        prefix=self.phase+'_memory_'
        self.total[prefix+'samples']+=len(differences)
        turn,thrust=differences.sum(axis=0)
        self.total[prefix+'turn_sum']+=float(turn)
        self.total[prefix+'thrust_sum']+=float(thrust)

    def costs(self,w,traits,thermal,maintenance,basal,motion,dt):
        t=self.total
        brain=float(traits.neural.sum())
        climate=float((thermal*maintenance).sum()) if w.climate else 0.
        t['thermal']+=climate*dt
        t['neural']+=brain*dt
        t['maintenance']+=(float(basal.sum())-brain-climate)*dt
        t['movement']+=float(motion.sum())*dt
        if w.diet:
            t['digestion']+=float(traits.digestion.sum())*dt

    def death(self,w,o):
        if w.web and w.web.records[o.uid].killer:
            cause='killed'
            self.total[self.phase+'_kills']+=1
        elif o.oxygen<=0:
            cause='both_empty' if o.uid in self.air_and_energy or (not w.web and o.energy<=0) else 'oxygen_empty'
        else:
            cause='energy_empty'
        self.total[cause]+=1
        self.total['diagnostic_deaths']+=1
        self.total[self.phase+'_deaths']+=1
        return cause

    def sample(self,w):
        tick=w.history.tick
        if self.end is not None:
            return
        if not w.organisms:
            self.end=tick
        if (tick-self.start)%w.history.hz==0:
            self.samples.append((tick,dict(self.total)))

    def recent(self,w):
        # Include the partial second since the last snapshot.
        now=self.end or w.history.tick
        target=now-60*w.history.hz
        tick,old=next(((t,s) for t,s in self.samples if t>=target),self.samples[-1])
        return (now-tick)/w.history.hz,Counter(self.total)-Counter(old)

    def report(self,w):
        pop=w.organisms
        result=dict.fromkeys(FIELDS,0)
        result.update(self.total)
        result['diagnostic_start_s']=self.start/w.history.hz
        result['reserve']=sum(o.energy for o in pop)
        result['mean_reserve_pct']=100*sum(o.energy/(o.body.capacity if o.body else w.max_energy)
                                           for o in pop)/len(pop) if pop else None
        for o in pop:
            if w.mating.immature(o,w.history.tick):
                result['juveniles']+=1
                continue
            if o.sleeping:
                continue
            if o.energy<(o.body.threshold if o.body else w.reproduction_threshold):
                result['low_energy']+=1
            elif o.ready_tick>w.history.tick:
                result['cooldown']+=1
            else:
                result['ready_now']+=1
                result['scent_now']+=int(o.mate_scent[0]>0)
        return result
