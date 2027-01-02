"""Extra CSV report columns. Reads state only: no RNG, decisions or stored references.

Trait sums for parents and killed creatures are O(1) per event. Everything else
runs only when a CSV snapshot is written.
"""
from collections import defaultdict
import numpy as np
from simulation.diet import KINDS, INDEX
from simulation.habitat_report import band, MIN_SECONDS
from simulation.predation import STRATEGIES
from simulation.rest import REASONS

# Column -> (feature test, value). Inherited values only.
TRAITS={}
def _trait(name,active,value):
    TRAITS[name]=(active,value)

for _gene in ('size','muscle','senses','vision','agility','aspect','tail','fins','metabolism'):
    _trait(_gene,lambda w:bool(w.genetics),lambda w,o,g=_gene:getattr(o.body.genes,g))
for _kind in KINDS:
    _trait(_kind+'_digestion_pct',lambda w:bool(w.diet),lambda w,o,i=INDEX[_kind]:100*o.digestion[i])
_trait('night_gene_mean_pct',lambda w:bool(w.night_enabled),lambda w,o:100*o.night_trait)
_trait('smell_gene_mean_pct',lambda w:bool(w.perception.smell),lambda w,o:100*o.smell_trait)
_trait('swim_mean_pct',lambda w:bool(w.mobility),lambda w,o:100*o.swim)
_trait('water_uptake_mean_pct',lambda w:bool(w.respiration),lambda w,o:100*o.aquatic)
_trait('thermal_optimum_C',lambda w:bool(w.climate),lambda w,o:o.thermal.optimum)
_trait('thermal_tolerance_C',lambda w:bool(w.climate),lambda w,o:o.thermal.tolerance)
for _name,_attr in (('attack_mean_pct','attack'),('armour_mean_pct','armour'),('meat_digestion_mean_pct','meat')):
    _trait(_name,lambda w:bool(w.web),lambda w,o,a=_attr:100*getattr(w.web.records[o.uid],a))
_trait('neurons',lambda w:True,lambda w,o:len(o.brain.ids))

# Cumulative sums kept with the other diagnostic counters.
EVENT_FIELDS=['parent_samples','killed_samples','strike_hits','strikes_on_sleepers',
              *(p+name for p in ('parent_sum_','killed_sum_') for name in TRAITS)]

LIFE_FIELDS=('observed_min','life_offspring','life_strikes','life_kills','life_plant_energy',
             'life_scavenged_energy','life_hunted_energy',*('life_'+k+'_meals' for k in KINDS))
STATE_FIELDS=('mean_age_s','mean_generation','max_generation','juveniles','sleeping','wet_now',
              'mean_reserve_pct','mean_health_pct','mean_oxygen_pct','mean_fatigue')

# Inherited trait against observed behaviour, across living creatures.
CORRELATIONS=(('swim_time_wet','swim_mean_pct','time_wet',0),
              ('uptake_time_wet','water_uptake_mean_pct','time_wet',0),
              ('attack_strike_rate','attack_mean_pct','strike_rate',60),
              ('meat_meat_share','meat_digestion_mean_pct','meat_share',60),
              *((k+'_digestion_meal_share',k+'_digestion_pct',k+'_share',60) for k in KINDS),
              ('night_gene_night_awake','night_gene_mean_pct','night_awake',60),
              ('size_offspring_rate','size','offspring_rate','adult'),
              ('neurons_offspring_rate','neurons','offspring_rate','adult'))
MIN_SAMPLE=30

WORLD_FIELDS=[*(k+'_present' for k in KINDS),'carcass_energy','death_age_s_sum','sleep_bout_s_sum',
              *('sleep_end_'+r for r in REASONS),*(n+'_sd' for n in TRAITS),
              *(x for name,*_ in CORRELATIONS for x in ('corr_'+name,'corr_'+name+'_n'))]
COLUMNS=[*TRAITS,'time_wet_mean_pct','completed_lives','completed_offspring',
         *STATE_FIELDS,*LIFE_FIELDS,*WORLD_FIELDS]


def add_traits(w,total,prefix,o):
    total[prefix+'samples']+=1
    for name,(active,value) in TRAITS.items():
        if active(w):
            total[prefix+'sum_'+name]+=float(value(w,o))


def observe(w,o):
    """Transient state and lifetime behaviour of one living creature."""
    life=w.lineage.records[o.uid]
    tick=w.history.tick
    age=(tick-o.born_tick)/w.ticks_per_second
    watched=tick-max(life.born,w.lineage.start)
    d=dict(age=age,generation=life.generation,
           juvenile=w.mating.immature(o,tick),sleeping=o.sleeping,
           reserve=100*o.energy/(o.body.capacity if o.body else w.max_energy),
           fatigue=o.fatigue if w.rest else None,
           oxygen=100*o.oxygen if w.respiration else None,
           wet=w.terrain.in_water(o.x,o.y) if w.terrain else None,
           time_wet=life.wet/watched if w.terrain and watched>=MIN_SECONDS*w.ticks_per_second else None,
           offspring=len(life.children),meals=life.meals,
           night_awake=1-o.night_rest/o.nights if w.rest and o.nights else None,
           health=None,strikes=0,kills=0,plant=0.,scavenged=0.,hunted=0.)
    if w.web:
        h=w.web.records[o.uid]
        d.update(health=100*h.health,strikes=h.strikes,kills=h.kills,
                 plant=h.nonmeat,scavenged=h.carrion,hunted=h.hunted)
    minutes=age/60
    eaten=d['plant']+d['scavenged']+d['hunted']
    meals=sum(life.meals)
    d.update(strike_rate=d['strikes']/minutes if w.web and minutes else None,
             offspring_rate=d['offspring']/minutes if minutes else None,
             meat_share=(d['scavenged']+d['hunted'])/eaten if eaten>0 else None,
             **{k+'_share':life.meals[INDEX[k]]/meals if meals else None for k in KINDS})
    return d


def _mean(values):
    values=[v for v in values if v is not None]
    return float(np.mean(values)) if values else None


def summarise(w,animals,seen,traits):
    """One report row for any set of living creatures (species, diet, habitat)."""
    obs=[seen[o.uid] for o in animals]
    row={name:_mean(values[o.uid] for o in animals) for name,values in traits.items()}
    row.update(alive=len(animals),
               mean_age_s=_mean(d['age'] for d in obs),
               mean_generation=_mean(d['generation'] for d in obs),
               max_generation=max(d['generation'] for d in obs),
               juveniles=sum(d['juvenile'] for d in obs),
               sleeping=sum(d['sleeping'] for d in obs),
               wet_now=sum(bool(d['wet']) for d in obs) if w.terrain else None,
               mean_reserve_pct=_mean(d['reserve'] for d in obs),
               mean_health_pct=_mean(d['health'] for d in obs),
               mean_oxygen_pct=_mean(d['oxygen'] for d in obs),
               mean_fatigue=_mean(d['fatigue'] for d in obs),
               time_wet_mean_pct=None if not w.terrain else
                   (None if (x:=_mean(d['time_wet'] for d in obs)) is None else 100*x),
               observed_min=sum(d['age'] for d in obs)/60,
               life_offspring=sum(d['offspring'] for d in obs),
               **{'life_'+k+'_meals':sum(d['meals'][INDEX[k]] for d in obs) for k in KINDS})
    if w.web:
        row.update({'life_'+key:sum(d[key] for d in obs) for key in ('strikes','kills')},
                   **{f'life_{key}_energy':sum(d[key] for d in obs) for key in ('plant','scavenged','hunted')})
    return row


def paired(seen,values,behaviour,rule):
    """(trait, behaviour) of the living who have been observed enough to compare."""
    return [(values[uid],d[behaviour]) for uid,d in seen.items()
            if d[behaviour] is not None
            and (not d['juvenile'] if rule=='adult' else d['age']>=rule)]


def correlations(seen,traits):
    row={}
    for name,trait,behaviour,rule in CORRELATIONS:
        values=traits.get(trait)
        if values is None:
            continue
        pairs=paired(seen,values,behaviour,rule)
        if len(pairs)<MIN_SAMPLE:
            continue
        x,y=np.array(pairs,float).T
        if x.std()>1e-9 and y.std()>1e-9:
            row['corr_'+name]=float(np.corrcoef(x,y)[0,1])
            row['corr_'+name+'_n']=len(pairs)
    return row


def _short(row):
    """Four decimals are ample for analysis and keep the file small."""
    return {k:round(float(v),4) if isinstance(v,float) else v for k,v in row.items()}


def collect(w,members):
    """Return (world row additions, {group id: additions}, cohort rows)."""
    pop=w.organisms
    world={k+'_present':0 for k in KINDS}
    for item in w.food:
        world[item.kind+'_present']+=1
    world['death_age_s_sum']=w.history.life_ticks/w.history.hz
    if w.web:
        world['carcass_energy']=sum(c.energy for c in w.web.remains)
    if w.rest:
        world.update({'sleep_end_'+r:n for r,n in zip(REASONS,w.rest.reasons)},
                     sleep_bout_s_sum=w.rest.bout_seconds)
    if not pop:
        return _short(world),{},[]
    traits={name:{o.uid:value(w,o) for o in pop} for name,(active,value) in TRAITS.items() if active(w)}
    seen={o.uid:observe(w,o) for o in pop}
    overall=summarise(w,pop,seen,traits)
    # Population totals that already have their own columns are left alone.
    for key in ('alive','juveniles','sleeping','wet_now'):
        overall.pop(key)
    world.update(overall)
    for name,values in traits.items():
        world[name+'_sd']=float(np.std(list(values.values())))
    world.update(correlations(seen,traits))
    groups=defaultdict(list)
    cohorts=defaultdict(list)
    for o in pop:
        groups[members[o.uid][0]].append(o)
        if w.web:
            cohorts['diet:'+STRATEGIES[w.web.records[o.uid].strategy()]].append(o)
        if w.terrain:
            share=seen[o.uid]['time_wet']
            cohorts['habitat:'+('unobserved' if share is None else band(share))].append(o)
    rows=[]
    for name,animals in sorted(cohorts.items()):
        row=dict(group=name,**summarise(w,animals,seen,traits))
        kind,label=name.split(':')
        if kind=='diet':
            done=w.web.completed[STRATEGIES.index(label)]
            row.update(completed_lives=done[0],completed_offspring=done[1])
        rows.append(row)
    # A diet with no living members still has completed lives to report.
    if w.web:
        for label,done in zip(STRATEGIES,w.web.completed):
            if done[0] and 'diet:'+label not in cohorts:
                rows.append(dict(group='diet:'+label,alive=0,completed_lives=done[0],completed_offspring=done[1]))
    return (_short(world),{i:_short(summarise(w,a,seen,traits)) for i,a in groups.items()},
            [_short(r) for r in rows])
