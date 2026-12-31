"""Directional sight, independent of physical contact and motor decisions."""
import numpy as np

SECTORS = 7
CHANNELS = ('Algae', 'Fruit', 'Fungi', 'Carrion', 'Creature', 'Size', 'Motion')
WIDTH = SECTORS * len(CHANNELS)
DEFAULTS = dict(sector_vision=1, small_food_pct=75., motion_pct=25.,
                food_cover_pct=35., recognition_seconds=1., pain_input=1, touch_input=1,
                night_gene=1, initial_night_pct=10., night_upkeep=.08)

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
            if key in ('sector_vision','pain_input','touch_input','night_gene') and value not in (0,1):
                raise ValueError('Invalid switch '+key)
        self.pain = bool(cfg['pain_input'])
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
        for items,rows,cols in frame.sightings:
            for i,j in zip(rows.tolist(),cols.tolist()):
                if awake[i]:
                    item=items[j]
                    # Holding the object until pruning prevents id reuse.
                    self.seen[w.organisms[i].uid,id(item)]=(item,tick)

    def age(self,w,o,item):
        entry=self.seen.get((o.uid,id(item)))
        if entry is None or o.sleeping:
            return -1
        age=w.history.tick-entry[1]
        return age if age<=self.window(w) else -1

    def snapshot(self,w):
        items=w.food+(w.web.remains if w.web else [])
        index={id(item):i for i,item in enumerate(items)}
        cutoff=w.history.tick-self.window(w)
        return sorted((uid,index[key],tick) for (uid,key),(_,tick) in self.seen.items()
                      if tick>=cutoff and key in index and uid in w.lineage.living)

    def restore(self,w,records):
        items=w.food+(w.web.remains if w.web else [])
        for uid,i,tick in records:
            if (uid not in w.lineage.living or not 0<=i<len(items) or
                    not 0<=w.history.tick-tick<=self.window(w)):
                raise ValueError("Invalid food recognition record")
            self.seen[uid,id(items[i])]=(items[i],tick)
