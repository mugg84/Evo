"""Count habitat use independently from inherited locomotion and oxygen uptake."""
from collections import Counter

BANDS=('land','mixed','water')
MIN_SECONDS=30  # Less observation than this says nothing about habitat use.
TRAITS=('swim','water_uptake','time_wet')
BINS=tuple(f'{i*10}_{(i+1)*10}' for i in range(10))
COUNTS=('lives','offspring','parent_links','wet_ticks','observed_ticks','only_land','only_water')
FIELDS=['habitat_start_s','terrain_active','motion_active','respiration_active',
        'living_only_water','living_only_land','wet_now','dry_now','wet_living_ticks','living_ticks','oxygen_land','oxygen_water',
        'cross_land_water','matched_traits','opposed_traits','newborn_unobserved']
FIELDS += [f'{t}_{k}' for t in TRAITS for k in (*BINS,*BANDS,'mean_pct')]
FIELDS += [f'{b}_{k}' for b in BANDS for k in COUNTS]
FIELDS += ['pair_'+a+'_'+b for i,a in enumerate(BANDS) for b in BANDS[i:]]


def band(x):
    return 'land' if x<=.2 else 'water' if x>=.8 else 'mixed'


def age(w,life):
    return w.history.tick-max(life.born,w.lineage.start)


class Habitat:
    def __init__(self,w,state=None):
        self.start=state['start'] if state else w.history.tick
        self.counts=Counter(state['counts'] if state else {})

    def snapshot(self):
        return dict(start=self.start,counts=dict(self.counts))

    def birth(self,w,life):
        if not w.mobility:
            return
        a,b=sorted(band(w.lineage.living[i].swim) for i in (life.parent,life.second_parent))
        self.counts['pair_'+a+'_'+b]+=1
        self.counts[a+'_parent_links']+=1
        self.counts[b+'_parent_links']+=1
        if a=='land' and b=='water':
            self.counts['cross_land_water']+=1

    def death(self,w,o,cause,wet):
        c=self.counts
        if cause in ('oxygen_empty','both_empty'):
            c['oxygen_water' if wet else 'oxygen_land']+=1
        if not w.mobility:
            return
        life=w.lineage.records[o.uid]
        k=band(o.swim)+'_'
        n=age(w,life)
        c[k+'lives']+=1
        c[k+'offspring']+=len(life.children)
        c[k+'wet_ticks']+=life.wet
        c[k+'observed_ticks']+=n
        c[k+'only_water']+=int(n>0 and life.wet==n)
        c[k+'only_land']+=int(n>0 and life.wet==0)

    def report(self,w):
        data=dict.fromkeys(FIELDS,0)
        data.update(self.counts)
        data.update(habitat_start_s=self.start/w.history.hz,terrain_active=int(bool(w.terrain)),
                    motion_active=int(bool(w.mobility)),respiration_active=int(bool(w.respiration)))
        values={t:[] for t in TRAITS}
        for o in w.organisms:
            if w.mobility:
                values['swim'].append(o.swim)
            if w.respiration:
                values['water_uptake'].append(o.aquatic)
            if w.mobility and w.respiration:
                a,b=band(o.swim),band(o.aquatic)
                if a==b and a!='mixed':
                    data['matched_traits']+=1
                if {a,b}=={'land','water'}:
                    data['opposed_traits']+=1
            if w.terrain:
                data['wet_now' if w.terrain.in_water(o.x,o.y) else 'dry_now']+=1
                life=w.lineage.records[o.uid]
                n=age(w,life)
                data['wet_living_ticks']+=life.wet
                data['living_ticks']+=n
                if n>=MIN_SECONDS*w.history.hz:
                    data['living_only_water']+=int(life.wet==n)
                    data['living_only_land']+=int(life.wet==0)
                    values['time_wet'].append(life.wet/n)
                else:
                    data['newborn_unobserved']+=1
        for key,vals in values.items():
            data[key+'_mean_pct']=100*sum(vals)/len(vals) if vals else None
            for v in vals:
                data[key+'_'+BINS[min(9,int(v*10))]]+=1
                data[key+'_'+band(v)]+=1
        return data
