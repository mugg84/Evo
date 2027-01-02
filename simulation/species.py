"""Observational birth cohorts. No simulation RNG or control inputs."""
from simulation import report_metrics
from simulation.habitat_report import Habitat, MIN_SECONDS, FIELDS as HABITAT_FIELDS
from simulation.selection import Selection
from simulation.diagnostics import Diagnostics, FIELDS, CAUSES
from simulation.timeline import Timeline
from collections import Counter, defaultdict, deque
import math
from statistics import fmean
from simulation.mating import inherited_traits
from simulation.predation import STRATEGIES, UNCLASSIFIED

COMBAT={'attack_mean_pct':'attack','armour_mean_pct':'armour','meat_digestion_mean_pct':'meat'}

DEFAULTS = dict(confirmation_generations=3)


def gap(a,b):
    return min(100., math.dist(a,b)*100/math.sqrt(len(a))) if a else 0.


def schema(w):
    return tuple(map(bool,(w.web,w.climate,w.mobility,w.respiration,w.diet,w.genetics,
                           w.genetics and w.genetics.appendages,w.genetics and w.genetics.shape_enabled)))


class Survey:
    def __init__(self,w,config,state=None,timeline=None):
        self.config=config
        self.habitat=Habitat(w,(state or {}).get("habitat"))
        self.diag=Diagnostics(w,(state or {}).get("diagnostics"))
        self.selection=Selection(w,(state or {}).get("selection"))
        opts={**DEFAULTS,**config['evolution']}
        self.required=max(1,int(opts['confirmation_generations']))
        self.radius=w.mating.max_genetic_gap_pct/2
        self.groups={}
        self.members={}
        self.serial=self.cross=self.extinctions=0
        self.events=deque(maxlen=32)
        self.history=deque(maxlen=360)
        self.start=w.history.tick
        self.features=schema(w)
        if state and tuple(state['features'])==self.features:
            self.groups={int(i):g for i,g in state['groups'].items()}
            self.members={int(i):tuple(m) for i,m in state['members'].items()}
            self.events.extend(state['events'])
            self.history.extend(state['history'])
            self.start,self.serial,self.cross,self.extinctions=state['counts']
        else:
            for o in w.organisms:
                self.join(w,o,False)
        # Rebuild current rows on load without inserting an extra historical point.
        previous=list(self.history)
        self.sample(w)
        if previous:
            self.history=deque(previous,maxlen=360)
        # A restart within one world (a changed trait set) keeps the world's history.
        if timeline:
            self.timeline=timeline
            timeline.restarts.append(w.history.tick)
        else:
            self.timeline=Timeline((state or {}).get('timeline'))
        if not self.timeline.samples:
            self.timeline.add(w,self)

    def snapshot(self):
        return dict(timeline=self.timeline.snapshot(),habitat=self.habitat.snapshot(),diagnostics=self.diag.snapshot(),selection=self.selection.snapshot(),groups=self.groups,members=self.members,events=list(self.events),
                    history=list(self.history),features=self.features,
                    counts=[self.start,self.serial,self.cross,self.extinctions])

    def join(self,w,o,birth=True):
        v=inherited_traits(w,o)
        # A fixed reference prevents single-link chains joining distant populations.
        distance,i=min(((gap(v,g['ref']),k) for k,g in self.groups.items()),
                       default=(101,None))
        if distance>self.radius:
            self.serial+=1
            i=self.serial
            self.groups[i]=dict(ref=v,n=0,births=0,deaths=0,mixed=0,depth=0)
        g=self.groups[i]
        g['n']+=1
        depth=0
        if birth:
            life=w.lineage.records[o.uid]
            self.habitat.birth(w,life)
            parents=[self.members[x] for x in (life.parent,life.second_parent)]
            for x in (life.parent,life.second_parent):
                report_metrics.add_traits(w,self.diag.total,'parent_',w.lineage.living[x])
                self.selection.event(w,'parent',w.lineage.living[x])
            g['births']+=1
            if parents[0][0]!=parents[1][0]:
                self.cross+=1
                g['mixed']+=1
            if all(k==i for k,_ in parents):
                depth=1+max(d for _,d in parents)
            if g['depth']<self.required<=depth:
                self.event(w,i,'confirmed')
            g['depth']=max(g['depth'],depth)
        self.members[o.uid]=(i,depth)

    def leave(self,w,o,wet):
        i,_=self.members.pop(o.uid)
        g=self.groups[i]
        g['n']-=1
        g['deaths']+=1
        cause=self.diag.death(w,o)
        if cause=='killed':
            report_metrics.add_traits(w,self.diag.total,'killed_',o)
            self.selection.event(w,'killed',o)
        self.habitat.death(w,o,cause,wet)
        g[cause]=g.get(cause,0)+1
        if not g['n']:
            if g['depth']>=self.required:
                self.extinctions+=1
                self.event(w,i,'extinct')
            del self.groups[i]

    def event(self,w,i,kind):
        t=w.history.tick/w.history.hz
        self.events.append((t,i,kind))
        self.timeline.species_event(t,i,kind)

    def identify(self,w,o):
        i=self.members[o.uid][0]
        if self.features!=schema(w):
            return 'Updating',0.
        g=self.groups[i]
        return ('S' if g['depth']>=self.required else 'C')+str(i),100-gap(inherited_traits(w,o),g['ref'])

    def tick(self,w):
        t=w.history.tick
        self.diag.sample(w)
        if self.groups and t%(5*w.history.hz)==0:
            self.selection.refresh(w)
        if not self.groups or t%(5*w.history.hz)==0:
            self.sample(w)
        self.timeline.tick(w,self)

    def sample(self,w):
        bins=defaultdict(list)
        for o in w.organisms:
            bins[self.members[o.uid][0]].append(o)
        self.rows=[]
        self.picks={}
        centers=[]
        for i,animals in sorted(bins.items(),key=lambda kv:(-len(kv[1]),kv[0])):
            g=self.groups[i]
            self.picks[i]=animals[0].uid
            centers.append([fmean(col) for col in zip(*(inherited_traits(w,o) for o in animals))])
            row=dict(group=i,stage='Species' if g['depth']>=self.required else 'Candidate',
                     alive=g['n'],births=g['births'],deaths=g['deaths'],mixed_births=g['mixed'],
                     generations=g['depth'],**{k:g.get(k,0) for k in CAUSES})
            if w.web:
                for field,attr in COMBAT.items():
                    row[field]=100*fmean(getattr(w.web.records[o.uid],attr) for o in animals)
            if w.mobility:
                row['swim_mean_pct']=100*fmean(o.swim for o in animals)
            if w.respiration:
                row['water_uptake_mean_pct']=100*fmean(o.aquatic for o in animals)
            if w.terrain:
                lives=[w.lineage.records[o.uid] for o in animals]
                shares=[life.wet/(w.history.tick-max(life.born,w.lineage.start)) for life in lives
                        if w.history.tick-max(life.born,w.lineage.start)>=MIN_SECONDS*w.history.hz]
                row['time_wet_mean_pct']=100*fmean(shares) if shares else None
            if w.genetics:
                for key in animals[0].body.genes._fields:
                    row[key]=fmean(getattr(o.body.genes,key) for o in animals)
            if w.perception.smell:
                row['smell_gene_mean_pct']=100*fmean(o.smell_trait for o in animals)
            if w.night_enabled:
                row['night_gene_mean_pct']=100*fmean(o.night_trait for o in animals)
            if w.web:
                diets=Counter(w.web.records[o.uid].strategy() for o in animals)
                known=[k for k in range(UNCLASSIFIED) if diets[k]]
                row['diet']=STRATEGIES[max(known,key=diets.__getitem__) if known else UNCLASSIFIED]
                for k,name in enumerate(STRATEGIES):
                    row[name.lower()]=diets[k]
            self.rows.append(row)
        # Limit pairwise work in highly fragmented runs. Uniform deterministic stride.
        stride=max(1,math.ceil(len(centers)/128))
        sample=centers[::stride]
        self.divergence=fmean(gap(a,b) for k,a in enumerate(sample) for b in sample[:k]) if len(sample)>1 else None
        self.total=sum(r['stage']=='Species' for r in self.rows)
        self.time=w.history.tick/w.history.hz
        point=(self.time,len(w.organisms),self.total,len(bins)-self.total,
               {str(r['group']):r['alive'] for r in self.rows[:12]})
        if self.history and self.history[-1][0]==self.time:
            self.history.pop()
        self.history.append(point)
