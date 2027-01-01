"""Automatic pair formation and local, source-aware chemical signals."""
import math
import numpy as np
from simulation import redesign
from simulation.brain import Brain
from simulation.organism import Organism
from simulation.thermal import ThermalTraits

DEFAULTS = dict(minimum_mating_age_s=12., mate_distance=12., cooldown_seconds=12., unique_neuron_pct=50.,
                scent_rate=1., scent_cost=.04, scent_diffusion=1800.,
                scent_half_life=1., scent_sensitivity=100., scent_range=200.,
                instinct_pct=90., willingness_pct=40., max_genetic_gap_pct=25.)


def add_decision(brain, rng, column):
    # Small independent weights leave the existing motor and sleep outputs intact.
    weights = rng.normal(0., .25/math.sqrt(len(brain.ids)), len(brain.ids)+1)
    brain.output = np.insert(brain.output,column,weights,axis=1)


def eligible(w,o):
    threshold = o.body.threshold if o.body else w.reproduction_threshold
    return (not o.sleeping and not w.mating.immature(o,w.history.tick) and o.energy >= threshold and o.energy > 0
            and o.oxygen > 0 and o.ready_tick <= w.history.tick)


def inherited_traits(w,o):
    """Express inherited traits on unit scales, excluding transient state."""
    values=[]
    if o.body:
        span=w.genetics.high-w.genetics.low
        if span:
            values.extend((v-w.genetics.low)/span for v in o.body.genes[:5])
        if w.genetics.shape_enabled:
            values.append((o.body.genes.aspect-w.genetics.low)/span if span else 0.)
        if w.genetics.appendages:
            values.extend(o.body.genes[6:8])
        if w.genetics.metabolic and span:
            values.append((o.body.genes.metabolism-w.genetics.low)/span)
    if w.perception.smell and w.genetics:
        values.append(o.smell_trait)
    if w.night_enabled:
        values.append(o.night_trait)
    if o.digestion is not None:
        values.extend(o.digestion)
    if w.mobility:
        values.append(o.swim)
    if w.respiration:
        values.append(o.aquatic)
    if w.climate:
        values.extend(((o.thermal.optimum+10)/50,(o.thermal.tolerance-1)/14))
    if w.web:
        h=w.web.records[o.uid]
        values.extend((h.attack,h.armour,h.meat))
    return values


def genetic_gap(w,a,b):
    first,second=inherited_traits(w,a),inherited_traits(w,b)
    if not first:
        return 0.
    return min(100.,100.*math.dist(first,second)/math.sqrt(len(first)))


def cross(a,b,structure,chance,rng):
    # A neuron and both sides of its connections travel together.
    sources = {}
    for brain in (a,b):
        for i,k in enumerate(brain.ids):
            sources.setdefault(k,[]).append((brain,i))
    shared = [k for k,v in sources.items() if len(v)==2]
    unique = [k for k,v in sources.items() if len(v)==1]
    rng.shuffle(unique)
    n = min(structure.high-len(shared),max(structure.low-len(shared),
                                          int(rng.binomial(len(unique),chance))))
    child = Brain.__new__(Brain)
    child.ids = tuple(sorted(shared+unique[:n]))
    neurons = [sources[k][int(rng.integers(len(sources[k])))] for k in child.ids]
    child.hidden = np.column_stack([p.hidden[:,i] for p,i in neurons])
    bias = np.where(rng.random(a.output.shape[1]) < .5,a.output[-1],b.output[-1])
    child.output = np.vstack([p.output[i] for p,i in neurons]+[bias])
    if a.feedback is not None:
        child.feedback = np.array([p.feedback[i] for p,i in neurons])
        child.state = np.zeros(len(neurons))
    return child


class Mating:
    def __init__(self,evo,hz):
        for key,default in DEFAULTS.items():
            value = evo.get(key,default)
            if not math.isfinite(value) or value<0 or (key.endswith('_pct') and value>100):
                raise ValueError('Invalid mating setting '+key)
            setattr(self,key,value)
        if not self.mate_distance or not 0 < self.scent_half_life <= 10:
            raise ValueError('Positive mating distance and scent half-life required.')
        self.period = max(1,round(hz/4))
        if self.minimum_mating_age_s > 100000:
            raise ValueError('Minimum mating age exceeds 100000 seconds')
        self.maturity_ticks = math.ceil(self.minimum_mating_age_s*hz)
        self.cooldown = math.ceil(self.cooldown_seconds*hz)
        self.puffs = []
        self.table = None  # (tick, puffs as an array), shared with sense_mates.
        self.bearing = {}
        self.births = 0
        self.blocked = 0
        self.last_check = {}

    def immature(self,o,tick):
        # Founders are born at tick zero and mature like all later generations.
        return tick-o.born_tick < self.maturity_ticks

    def willing(self,o):
        return o.willingness is not None and o.willingness >= self.willingness_pct/100

    def snapshot(self,pop):
        return dict(births=self.births, blocked=self.blocked,
                    checks=[self.last_check.get(o.uid) for o in pop], decisions=[o.willingness for o in pop], ready=[o.ready_tick for o in pop],
                    puffs=self.puffs,bearing=list(self.bearing.items()))

    def restore(self,data,pop):
        self.births=data['births']
        self.blocked=data.get('blocked',0)
        if 'checks' in data:
            self.last_check={o.uid:row for o,row in zip(pop,data['checks'],strict=True) if row is not None}
        if 'decisions' in data:
            for o,value in zip(pop,data['decisions'],strict=True):
                if value is not None and not 0 <= value <= 1:
                    raise ValueError('Invalid mating decision')
                o.willingness=value
        self.puffs=data['puffs']
        self.bearing=dict(data['bearing'])
        for o,t in zip(pop,data['ready'],strict=True):
            o.ready_tick=t

    def sample(self,w,ready):
        # Each emission is a spreading Gaussian pulse. Retire after six half-lives.
        tick,hz=w.history.tick,w.ticks_per_second
        self.bearing.clear()
        self.puffs=[p for p in self.puffs if tick-p[0] < 6*self.scent_half_life*hz]
        if self.scent_rate:
            self.puffs.extend((tick,o.uid,o.x,o.y) for o in ready)
        if not ready or not self.puffs or not self.scent_range or not self.scent_sensitivity:
            return
        x,y=np.array([(o.x,o.y) for o in ready]).T
        uid=np.array([o.uid for o in ready])
        # Samples arrive in time order. Look at fresh pulses first. Even
        # at distance zero, older pulses cannot exceed their decayed peak.
        from bisect import bisect_left
        table=np.asarray(self.puffs,dtype=float)
        self.table=(tick,table)
        times,owner,px,py = table.T
        initial=max(1.,self.mate_distance)**2
        age=(tick-times)/hz
        variance=initial+2*self.scent_diffusion*age
        amplitude=self.scent_rate*self.period/hz*self.scent_sensitivity*initial/variance
        decay=np.exp2(-age/self.scent_half_life)
        best=np.zeros(len(ready))
        chosen=np.full(len(ready),-1)
        end=len(times)
        span=self.period
        while end:
            active=np.flatnonzero(best<=amplitude[end-1]*decay[end-1])
            if not active.size:
                break
            start=bisect_left(times,tick-span+1,0,end)
            span*=4
            if start==end:
                continue
            batch=max(1,150000//(end-start))
            for base in range(0,len(active),batch):
                group=active[base:base+batch]
                i,j=w._nearby(x[group],y[group],px[start:end],py[start:end],
                              np.full(len(group),self.scent_range))
                if not i.size:
                    continue
                i=group[i]
                j+=start
                dx=(px[j]-x[i]+w.width/2)%w.width-w.width/2
                dy=(py[j]-y[i]+w.height/2)%w.height-w.height/2
                dist=dx*dx+dy*dy
                strength=amplitude[j]*np.exp(-dist/(2*variance[j]))*decay[j]
                valid=(owner[j]!=uid[i]) & (dist<=self.scent_range**2) & (strength>=.001)
                previous=best.copy()
                np.maximum.at(best,i[valid],strength[valid])
                k=np.flatnonzero(valid & (strength==best[i]))
                if k.size:
                    # Preserve the old stable candidate order for exact ties.
                    if np.any(previous[i[k]]==best[i[k]]) or np.any(np.diff(i[k])==0):
                        return self._tie_sample(w,ready)
                    chosen[i[k]]=j[k]
            end=start
        i=np.flatnonzero(chosen>=0)
        j=chosen[i]
        dx=(px[j]-x[i]+w.width/2)%w.width-w.width/2
        dy=(py[j]-y[i]+w.height/2)%w.height-w.height/2
        self.bearing={int(uid[a]):math.atan2(b,d) for a,b,d in zip(i,dy,dx)}

    def _tie_sample(self,w,ready):
        # Resolve floating-point ties with the original full search order.
        tick,hz=w.history.tick,w.ticks_per_second
        x,y=np.array([(o.x,o.y) for o in ready]).T
        uid=np.array([o.uid for o in ready])
        times,owner,px,py=np.array(self.puffs).T
        # Bound temporary pair arrays even in dense clusters.
        batch=max(1,150000//len(px))
        for start in range(0,len(x),batch):
            xs,ys=x[start:start+batch],y[start:start+batch]
            i,j=w._nearby(xs,ys,px,py,np.full(len(xs),self.scent_range))
            if not len(i):
                continue
            i+=start
            dx=(px[j]-x[i]+w.width/2)%w.width-w.width/2
            dy=(py[j]-y[i]+w.height/2)%w.height-w.height/2
            dist=dx*dx+dy*dy
            age=(tick-times[j])/hz
            initial=max(1.,self.mate_distance)**2
            var=initial+2*self.scent_diffusion*age
            strength=(self.scent_rate*self.period/hz*self.scent_sensitivity*initial/var
                      *np.exp(-dist/(2*var))*np.exp2(-age/self.scent_half_life))
            good=(owner[j]!=uid[i]) & (dist<=self.scent_range**2) & (strength>=.001)
            # Follow the strongest local plume, never the owner's current position.
            k=np.flatnonzero(good)
            if len(k):
                k=k[np.lexsort((-strength[k],i[k]))]
                for m in k[np.r_[True,np.diff(i[k])!=0]]:
                    self.bearing[int(uid[i[m]])]=math.atan2(dy[m],dx[m])

    def sense_mates(self,w):
        """Brain input only; hardcoded steering keeps its own search in sample().

        Every awake creature finds the strongest plume left by another creature
        that is eligible and willing now. Draws no random numbers.
        """
        pop=w.organisms
        for o in pop:
            o.mate_scent=(0.,0.,0.)
        peak=self.scent_rate*self.period/w.ticks_per_second*self.scent_sensitivity
        if not self.puffs or not self.scent_range or peak<=redesign.SCENT_FLOOR:
            return
        sources=[o.uid for o in pop if self.willing(o) and eligible(w,o)]
        receivers=[o for o in pop if not o.sleeping]
        if not sources or not receivers:
            return
        tick,hz=w.history.tick,w.ticks_per_second
        # sample() has usually just converted this same list; reuse its array.
        table=self.table
        if table is None or table[0]!=tick:
            table=(tick,np.asarray(self.puffs,dtype=float))
        rows=table[1]
        rows=rows[np.isin(rows[:,1].astype(np.int64),np.array(sources,np.int64))]
        if not len(rows):
            return
        times,owner,px,py=rows.T
        initial=max(1.,self.mate_distance)**2
        age=(tick-times)/hz
        variance=initial+2*self.scent_diffusion*age
        # Compare logarithms of strength over the detection floor. This avoids an
        # exponential per pair. Single precision is ample for one brain input.
        span_log=math.log(peak/redesign.SCENT_FLOOR)
        top=(span_log+np.log(initial/variance)
             -age*(math.log(2.)/self.scent_half_life)).astype(np.float32)
        fall=(.5/variance).astype(np.float32)
        owner=owner.astype(np.int32)
        px,py=px.astype(np.float32),py.astype(np.float32)
        x,y=np.array([(o.x,o.y) for o in receivers],np.float32).T
        uid=np.array([o.uid for o in receivers],np.int32)
        width,height=np.float32(w.width),np.float32(w.height)
        reach=np.float32(self.scent_range**2)
        best=np.zeros(len(receivers),np.float32)  # Zero is the detection floor.
        pick=np.full(len(receivers),-1)
        # Newest first; a receiver stops once no older pulse could be stronger.
        end,span=len(rows),64
        while end:
            active=np.flatnonzero(best<top[end-1])
            if not active.size:
                break
            start=max(0,end-span)
            span=min(2*span,512)
            # Wrapped distance. Signs are only needed for the winners, below.
            dx=np.abs(px[start:end]-x[active,None])
            np.minimum(dx,width-dx,out=dx)
            dy=np.abs(py[start:end]-y[active,None])
            np.minimum(dy,height-dy,out=dy)
            dx*=dx
            dy*=dy
            dx+=dy
            hidden=dx>reach
            hidden|=owner[start:end]==uid[active,None]
            dx*=fall[start:end]
            score=np.subtract(top[start:end],dx,out=dx)
            score[hidden]=0.
            k=score.argmax(axis=1)
            value=score[np.arange(active.size),k]
            better=value>best[active]
            i=active[better]
            best[i]=value[better]
            pick[i]=start+k[better]
            end=start
        found=np.flatnonzero(pick>=0)
        dx=px[pick[found]]-x[found]
        dy=py[pick[found]]-y[found]
        dx-=width*np.rint(dx/width)
        dy-=height*np.rint(dy/height)
        length=np.maximum(np.hypot(dx,dy),1e-12)
        level=np.minimum(1.,best[found]/span_log)
        for i,v,ux,uy in zip(found.tolist(),level.tolist(),(dx/length).tolist(),
                             (dy/length).tolist()):
            receivers[i].mate_scent=(v,ux,uy)

    def steer(self,w,turn,thrust,energy,dt):
        tick=w.history.tick
        adult_before=tick-self.maturity_ticks
        members=[(i,o) for i,o in enumerate(w.organisms)
                 if not o.sleeping and o.born_tick<=adult_before
                 and o.ready_tick<=tick and o.energy>0 and o.oxygen>0
                 and o.energy >= (o.body.threshold if o.body else w.reproduction_threshold)]
        if (w.history.tick-1)%self.period==0:
            self.sample(w,[o for _,o in members])
            self.sense_mates(w)
        if w.survey:
            w.survey.diag.total['scent']+=len(members)*self.scent_rate*self.scent_cost*dt
        weight=self.instinct_pct/100
        for i,o in members:
            energy[i]-=self.scent_rate*self.scent_cost*dt
            angle=self.bearing.get(o.uid)
            if angle is None or not weight:
                continue
            error=math.remainder(angle-o.heading,math.tau)
            steer=max(-1.,min(1.,3*error))
            turn[i]=(1-weight)*turn[i]+weight*steer
            thrust[i]=(1-weight)*thrust[i]+weight*max(0.,math.cos(error))

    def pairs(self,w):
        tick=w.history.tick
        adult_before=tick-self.maturity_ticks
        minimum=self.willingness_pct/100
        ready=[o for o in w.organisms if not o.sleeping and o.born_tick<=adult_before
               and o.ready_tick<=tick and o.energy>0 and o.oxygen>0
               and o.energy >= (o.body.threshold if o.body else w.reproduction_threshold)
               and o.willingness is not None and o.willingness>=minimum]
        if w.survey and w.organisms:
            counts=w.survey.diag.total
            counts[('no_willing_ticks','one_willing_ticks','multiple_willing_ticks')[min(2,len(ready))]]+=1
            before=self.blocked
            matched=False
        if len(ready)<2:
            return
        # Uniform wrapped cells are at least as wide as the mating distance.
        nx=max(1,int(w.width/self.mate_distance))
        ny=max(1,int(w.height/self.mate_distance))
        cells={}
        locations=[]
        for i,o in enumerate(ready):
            cell=(int(o.x*nx/w.width)%nx,int(o.y*ny/w.height)%ny)
            locations.append(cell)
            cells.setdefault(cell,set()).add(i)
        for index in w.evolution_rng.permutation(len(ready)):
            i=int(index)
            x,y=locations[i]
            if i not in cells[x,y]:
                continue
            cells[x,y].remove(i)
            a=ready[i]
            nearby=[]
            for col in {(x-1)%nx,x,(x+1)%nx}:
                for row in {(y-1)%ny,y,(y+1)%ny}:
                    for j in cells.get((col,row),()):
                        b=ready[j]
                        dx,dy=abs(a.x-b.x),abs(a.y-b.y)
                        d=min(dx,w.width-dx)**2+min(dy,w.height-dy)**2
                        if d<=self.mate_distance**2:
                            nearby.append((d,j))
            # Compare nearest first. Rejected candidates remain free to pair.
            for _,j in sorted(nearby):
                b=ready[j]
                gap=genetic_gap(w,a,b)
                self.last_check[a.uid]=(b.uid,gap)
                self.last_check[b.uid]=(a.uid,gap)
                if gap>self.max_genetic_gap_pct:
                    self.blocked+=1
                    continue
                cells[locations[j]].remove(j)
                matched=True
                yield a,b
                break
        if w.survey and not matched:
            counts['all_blocked_ticks' if self.blocked>before else 'no_encounter_ticks']+=1

    def birth(self,w,a,b):
        rng=w.evolution_rng
        def choose(x,y):
            return x if rng.random()<.5 else y
        body=None
        if w.genetics:
            genes=w.genetics.inherit(a.body.genes,b.body.genes)
            body=w.genetics.express(genes,w)
        brain=cross(a.brain,b.brain,w.structure,self.unique_neuron_pct/100,rng)
        brain=brain.inherit(rng,w.mutation_probability,w.mutation_strength)
        if w.recurrent_rng is not None:
            brain.mutate_feedback(w.recurrent_rng,w.mutation_probability,w.mutation_strength)
        w.structure.mutate(brain)
        # Each contributes half the configured share, scaled down at the child's cap.
        cap=body.capacity if body else w.max_energy
        share=min(.5*w.offspring_fraction,cap/(a.energy+b.energy))
        ea,eb=a.energy*share,b.energy*share
        a.energy-=ea
        b.energy-=eb
        a.ready_tick=b.ready_tick=w.history.tick+self.cooldown
        child=Organism(a.x,a.y,rng.uniform(0,math.tau),ea+eb,brain,body,born_tick=w.history.tick)
        child.smell_trait = w.inherit_smell(a,b)
        child.night_trait = w.inherit_night(a,b)
        if w.diet:
            child.digestion=w.diet.inherit(a.digestion,b.digestion)
        if w.mobility:
            child.swim=w.mobility.inherit(choose(a,b))
        if w.respiration:
            w.respiration.inherit(choose(a,b),child)
            child.oxygen=(a.oxygen+b.oxygen)/2
        if w.climate:
            child.thermal=w.climate.inherit(ThermalTraits(*(choose(x,y) for x,y in zip(a.thermal,b.thermal))))
        w.lineage.add(child,bool(w.mobility),a.uid,b.uid)
        record=w.lineage.records[child.uid]
        if w.respiration:
            record.aquatic=child.aquatic
        record.thermal=child.thermal
        if w.web:
            w.web.inherit(w,a,child,b)
        self.births+=1
        return child
