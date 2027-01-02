"""Directional sight, independent of physical contact and motor decisions."""
from itertools import repeat

import numpy as np

SECTORS = 7
CHANNELS = ('Algae', 'Fruit', 'Fungi', 'Carrion', 'Creature', 'Size', 'Motion')
WIDTH = SECTORS * len(CHANNELS)
DEFAULTS = dict(sector_vision=1, small_food_pct=75., motion_pct=25.,
                food_cover_pct=35., recognition_seconds=1., pain_input=1, touch_input=1,
                night_gene=1, initial_night_pct=10., night_upkeep=.08,
                vibration=1, vibration_land=20., vibration_water=40.,
                smell=1, smell_land=45., smell_water=65., smell_initial_pct=40., smell_cost=.08)

def settings(values):
    clean = {**DEFAULTS, **values}
    for key in ("neural_feeding","mouth_cost","mouth_threshold_pct","feeding_loss_pct"):
        clean.pop(key,None)
    return clean


class Perception:
    def __init__(self, brain):
        cfg = {**DEFAULTS, **brain}
        for key in DEFAULTS:
            value = cfg[key]
            if not np.isfinite(value) or value < 0 or (key.endswith('_pct') and value > 100):
                raise ValueError('Invalid setting '+key)
            if key in ('sector_vision','pain_input','touch_input','night_gene','vibration','smell') and value not in (0,1):
                raise ValueError('Invalid switch '+key)
        self.pain = bool(cfg['pain_input'])
        self.smell = bool(cfg['smell'])
        self.smell_land = cfg['smell_land']
        self.smell_water = cfg['smell_water']
        self.smell_initial = cfg['smell_initial_pct']/100.
        self.smell_cost = cfg['smell_cost']
        if max(self.smell_land,self.smell_water)>1000:
            raise ValueError("Maximum smell range is 1000.")
        self.vibration = bool(cfg['vibration'])
        self.land_range = cfg['vibration_land']
        self.water_range = cfg['vibration_water']
        if max(self.land_range,self.water_range)>1000:
            raise ValueError("Vibration ranges must be between 0 and 1000.")
        self.touch = bool(cfg['touch_input'])
        self.night = bool(cfg['night_gene'])
        self.initial = cfg['initial_night_pct']/100.
        self.cost = cfg['night_upkeep']
        self.vision = bool(cfg['sector_vision'])
        small = cfg['small_food_pct']/100
        self.scale = np.array([small, 1., (1.+small)/2, 1.])
        self.motion = cfg['motion_pct']/100
        self.cover = cfg['food_cover_pct']/100
        self.seconds = cfg['recognition_seconds']
        if self.seconds > 5:
            raise ValueError("Food recognition memory must be between 0 and 5 seconds.")

    @staticmethod
    def bins(forward, left, view):
        half = np.maximum(1e-10, np.arccos(np.clip(view,-1,1)))
        angle = np.where((forward==0)&(left==0),0.,np.arctan2(left,forward))
        return np.clip(((angle/half+1)*(SECTORS/2)).astype(int),0,SECTORS-1)

    def food(self,w,signals,r,j,fx,fy,reach,d,f,left,view,kind,reduce=False):
        limit = reach[r]*self.scale[kind]
        if w.shelter and self.cover:
            level = w.shelter.strength[w.shelter.cell(fx,fy)]
            limit = limit*(1-self.cover*level[j])
        visible = (limit>0)&(d<=limit)&(f>=view*d-1e-10)
        if reduce:
            return visible,limit
        k = np.flatnonzero(visible)
        if k.size:
            sector = self.bins(f[k],left[k],view if np.isscalar(view) else view[k])
            slot = w.vision_start+sector*7+np.asarray(kind if np.isscalar(kind) else kind[k])
            np.maximum.at(signals,(r[k],slot),1.-.99*d[k]/limit[k])
        return visible if np.isscalar(kind) else (visible,limit)

    def animals(self,w,signals,pick,sectors,rows,cols,observers,size,d,limit,dx,dy,vx,vy):
        r,t = rows[pick],cols[pick]
        a = observers[r]
        slot = w.vision_start+sectors*7+4
        signals[r,slot] = 1.-.99*d[pick]/limit[pick]
        signals[r,slot+1] = (size[t]-size[a])/(size[t]+size[a])
        radial = ((vx[t]-vx[a])*dx[pick]+(vy[t]-vy[a])*dy[pick])/np.maximum(d[pick],1e-10)
        signals[r,slot+2] = np.tanh(radial/max(w.speed,1.))


SIGHT, SCENT = 1, 2
MEAL_KEYS = (None, 'vision_only_meals', 'smell_only_meals', 'both_senses_meals')


class Recognition:
    """Track actual items seen during awake ticks. Never grant a fresh item
    the history of a consumed one. UI inspection does not write sightings."""
    def __init__(self):
        self.seen = {}

    def window(self,w):
        return int(w.perception.seconds*w.ticks_per_second) if w.memory else 0

    def record(self,w,frame,awake):
        tick=w.history.tick
        if tick % w.ticks_per_second == 0:
            cutoff=tick-self.window(w)
            self.seen={key:entry for key,entry in self.seen.items() if entry[1]>=cutoff}
        # Runs for every creature-item pair each tick. A key is (creature, item);
        # the entry holds the object until pruning, which prevents id reuse.
        uids=[o.uid for o in w.organisms]
        seen=self.seen
        get=seen.get
        # Sight first, in bulk: every sighting of an item shares one entry.
        # Scent then adds its mark, so the order of the two senses does not matter.
        for items,rows,cols,source in sorted(frame.sightings,key=lambda batch: batch[3]):
            keep=awake[rows]
            i,j=rows[keep].tolist(),cols[keep].tolist()
            ids=list(map(id,items))
            keys=zip(map(uids.__getitem__,i),map(ids.__getitem__,j))
            if source==SIGHT:
                entries=list(zip(items,repeat(tick),repeat(source)))
                seen.update(zip(keys,map(entries.__getitem__,j)))
                continue
            for key,k in zip(keys,j):
                old=get(key)
                seen[key]=(items[k],tick,source if old is None or old[1]!=tick else source | old[2])

    def age(self,w,o,item):
        entry=self.seen.get((o.uid,id(item)))
        if entry is None or o.sleeping:
            return -1
        age=w.history.tick-entry[1]
        return age if age<=self.window(w) else -1

    def count_meal(self,w,o,item):
        # Called only for an awarded item or a positive carrion bite.
        _,tick,mask=self.seen[o.uid,id(item)]
        key='remembered_meals' if tick<w.history.tick else MEAL_KEYS[mask]
        diag=w.survey.diag
        diag.total[diag.phase+'_'+key]+=1

    def snapshot(self,w):
        items=w.food+(w.web.remains if w.web else [])
        index={id(item):i for i,item in enumerate(items)}
        cutoff=w.history.tick-self.window(w)
        return sorted((uid,index[key],tick) for (uid,key),(_,tick,_) in self.seen.items()
                      if tick>=cutoff and key in index and uid in w.lineage.living)

    def restore(self,w,records):
        items=w.food+(w.web.remains if w.web else [])
        for uid,i,tick in records:
            if (uid not in w.lineage.living or not 0<=i<len(items) or
                    not 0<=w.history.tick-tick<=self.window(w)):
                raise ValueError("Invalid food recognition record")
            self.seen[uid,id(items[i])]=(items[i],tick,0)  # Next tick uses prior recognition only.


def smell_sources(w, frame, signals, items, offset, limits, wet, rows, cols, fx, fy, d, dx, dy, c, s):
    """Nearest same-medium source. Ties use list order. Inspection never writes memory."""
    k = np.flatnonzero(d < limits[rows])
    if not k.size:
        return
    if w.terrain:
        source_wet = w.terrain.sample_elevation(fx,fy)<0
        k = k[source_wet[cols[k]] == wet[rows[k]]]
        if not k.size:
            return
    nearest = np.full(len(limits),np.inf)
    np.minimum.at(nearest,rows[k],d[k])
    k = k[d[k]==nearest[rows[k]]]
    first = np.full(len(limits),len(items))
    np.minimum.at(first,rows[k],cols[k])
    k = k[cols[k]==first[rows[k]]]
    i = rows[k]
    strength = 1.-d[k]/limits[i]
    scale = strength/np.maximum(d[k],1e-12)
    start = w.sense_start+5+offset
    signals[i,start] = strength
    signals[i,start+1] = scale*(dx[k]*c[i]+dy[k]*s[i])
    signals[i,start+2] = scale*(dy[k]*c[i]-dx[k]*s[i])
    if frame is not None:
        frame.sightings.append((items,i,cols[k],SCENT))
