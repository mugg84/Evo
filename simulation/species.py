"""Observational birth cohorts. No simulation RNG or control inputs."""
import presets
from simulation import report_metrics
from simulation.habitat_report import Habitat, MIN_SECONDS, FIELDS as HABITAT_FIELDS
from simulation.selection import Selection
from simulation.diagnostics import Diagnostics, FIELDS, CAUSES
from collections import Counter, defaultdict, deque
import csv
from datetime import datetime
import json
import math
from pathlib import Path
from statistics import fmean
from simulation.mating import inherited_traits, eligible
from simulation.predation import STRATEGIES, UNCLASSIFIED

COMBAT={'attack_mean_pct':'attack','armour_mean_pct':'armour','meat_digestion_mean_pct':'meat'}

ROOT = Path(__file__).resolve().parents[1] / 'reports'
DEFAULTS = dict(csv_auto=0, csv_interval=30, confirmation_generations=3)


def gap(a,b):
    return min(100., math.dist(a,b)*100/math.sqrt(len(a))) if a else 0.


def schema(w):
    return tuple(map(bool,(w.web,w.climate,w.mobility,w.respiration,w.diet,w.genetics,
                           w.genetics and w.genetics.appendages,w.genetics and w.genetics.shape_enabled)))


class Survey:
    def __init__(self,w,config,state=None):
        self.config=config
        self.previous_settings=None
        self.habitat=Habitat(w,(state or {}).get("habitat"))
        self.diag=Diagnostics(w,(state or {}).get("diagnostics"))
        self.selection=Selection(w,(state or {}).get("selection"))
        opts={**DEFAULTS,**config['evolution']}
        self.delay=max(1,int(opts['csv_interval']))*w.history.hz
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
        self.path=None
        self.last_csv=None
        self.error=''
        # Rebuild current rows on load without inserting an extra historical point.
        previous=list(self.history)
        self.sample(w)
        if previous:
            self.history=deque(previous,maxlen=360)
        if opts['csv_auto']:
            self.toggle(w)

    def snapshot(self):
        return dict(habitat=self.habitat.snapshot(),diagnostics=self.diag.snapshot(),selection=self.selection.snapshot(),groups=self.groups,members=self.members,events=list(self.events),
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
        if self.path:
            g=self.groups[i]
            self.write([dict(record=kind,seconds=t,group=i,alive=g['n'],
                             births=g['births'],deaths=g['deaths'],mixed_births=g['mixed'],**{k:g.get(k,0) for k in CAUSES})])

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
        due=self.path and t>=self.next_write
        final=not self.groups
        if due or final or (self.groups and t%(5*w.history.hz)==0):
            self.sample(w)
            if final:
                self.finish_recording(w)
            elif due:
                self.export(w)

    def finish_recording(self,w):
        """Close a live series or create a final snapshot if recording was off."""
        if self.path:
            if self.next_write-self.delay != w.history.tick:
                self.export(w)
        else:
            self.toggle(w)
        self.path=None
        return self.last_csv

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

    def toggle(self,w):
        self.sample(w)
        if self.path:
            if w.history.tick!=self.next_write-self.delay:
                self.export(w)
            self.path=None
            return
        self.last_csv=None
        self.error=''
        self.path=ROOT/datetime.now().strftime('Evolution-%Y%m%d-%H%M%S-%f.csv')
        self.filename=self.path.name
        self.export(w,True)

    def export(self,w,first=False):
        if not self.path:
            return
        h=w.history
        sun,web=w.daylight,w.web
        ready=[o for o in w.organisms if eligible(w,o)]
        willing=sum(w.mating.willing(o) for o in ready)
        pending=sum(o.willingness is None for o in ready)
        row=dict(record='world',seconds=self.time,alive=len(w.organisms),food=len(w.food),
                 births=h.births,deaths=h.deaths,matings=w.mating.births,blocked=w.mating.blocked,
                 willing=willing,declining=len(ready)-willing-pending,pending_decision=pending,
                 sleeping=sum(o.sleeping for o in w.organisms),species=self.total,
                 candidates=len(self.rows)-self.total,mean_gap_pct=self.divergence,
                 mixed_births=self.cross,extinctions=self.extinctions,
                 **{k+'_eaten':v for k,v in h.eaten.items()})
        row.update(self.diag.report(w))
        row.update((k,round(v,4)) for k,v in list(row.items()) if k.startswith(('parent_sum_','killed_sum_')))
        row.update(self.habitat.report(w))
        row['simulation_version']=presets.VERSION
        if w.genetics and w.organisms:
            row['metabolism']=fmean(o.body.genes.metabolism for o in w.organisms)
        if w.organisms:
            if w.night_enabled:
                row['night_gene_mean_pct']=100*fmean(o.night_trait for o in w.organisms)
            if w.perception.pain and w.web:
                row['pain_mean_pct']=100*fmean(o.pain for o in w.organisms)
            if w.perception.smell:
                row['smell_gene_mean_pct']=100*fmean(o.smell_trait for o in w.organisms)
                row['food_scent_pct']=100*fmean(o.odours[0]>0 for o in w.organisms)
                row['carrion_scent_pct']=100*fmean(o.odours[3]>0 for o in w.organisms)
            if w.perception.vibration and w.interactions:
                row['vibration_detected_pct']=100*fmean(o.vibration[0]>0 for o in w.organisms)
                row['vibration_mean_pct']=100*fmean(o.vibration[0] for o in w.organisms)
            if w.perception.touch and w.interactions:
                row['touch_last_tick_pct']=100*fmean(o.touched for o in w.organisms)
        if sun:
            row.update(day=sun.day,minute=sun.minutes,light=sun.light,season=getattr(sun,'season',''),
                       land_delta_C=sun.land_delta,water_delta_C=sun.water_delta)
        if web:
            if w.organisms:
                for field in COMBAT:
                    row[field]=sum(r[field]*r['alive'] for r in self.rows)/len(w.organisms)
            row.update(strikes=web.strikes,kills=web.kills,meat_meals=web.meals,
                       own_kill_energy=web.own_energy,scavenged_energy=web.other_energy,
                       carcasses=len(web.remains))
        extra,groups,cohorts=report_metrics.collect(w,self.members)
        row.update((k,v) for k,v in extra.items() if k not in row or row[k] in (None,''))
        self.write([row]+[dict(record='group',seconds=self.time,**{**groups.get(r['group'],{}),**r}) for r in self.rows]
                   +[dict(record='cohort',seconds=self.time,**r) for r in cohorts],first)
        self.next_write=h.tick+self.delay

    def log_change(self,w):
        # A separate event permits multiple edits during the same pause.
        self.write([dict(record='settings',seconds=w.history.tick/w.history.hz,
                         simulation_version=presets.VERSION,
                         settings_json=json.dumps(self.config,separators=(',',':')))])

    def write(self,rows,first=False):
        fields=('record seconds group stage alive births deaths mixed_births generations size muscle senses vision agility aspect tail fins metabolism night_gene_mean_pct pain_mean_pct touch_last_tick_pct vibration_detected_pct vibration_mean_pct smell_gene_mean_pct food_scent_pct carrion_scent_pct diet '
                'food algae_eaten fruit_eaten fungi_eaten strikes kills meat_meals own_kill_energy scavenged_energy carcasses '
                'matings blocked willing declining pending_decision sleeping species candidates mean_gap_pct extinctions '
                'day minute light season land_delta_C water_delta_C settings_json').split()+[s.lower() for s in STRATEGIES]+FIELDS+HABITAT_FIELDS+list(COMBAT)+["simulation_version"]+report_metrics.COLUMNS
        fields=list(dict.fromkeys(fields))
        try:
            if first:
                ROOT.mkdir(exist_ok=True)
            with self.path.open('x' if first else 'a',newline='',encoding='utf-8') as f:
                out=csv.DictWriter(f,fields)
                # Check the open append handle, including writes from species events.
                fresh = f.tell() == 0
                if fresh:
                    out.writeheader()
                    self.previous_settings = None
                row = rows[0]
                if fresh or row['record'] == 'world':
                    settings = json.dumps(self.config, separators=(',',':'))
                    row['simulation_version'] = presets.VERSION
                    if fresh or settings != self.previous_settings:
                        row['settings_json'] = settings
                    # Repeat the baseline on the first world row after an event.
                    if row['record'] == 'world':
                        self.previous_settings = settings
                out.writerows(rows)
            if row['record']=='world':
                self.last_csv=self.path
            if fresh:
                try:
                    presets.save(self.config,self.path.with_suffix('.toml'))
                except FileExistsError:
                    # Preserve the original preset when a CSV is recreated.
                    pass
                except (OSError,ValueError,TypeError):
                    self.error='TOML export failed. Settings remain in the CSV.' 
        except (OSError,csv.Error,ValueError) as exc:
            self.path=None
            self.last_csv=None
            self.error=str(exc)[:65]
