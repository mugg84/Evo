"""Short-term sensory traces. No hidden-state feedback or learned weights."""
import numpy as np


class Memory:
    # Each sighting stores strength, forward, left, all in the old observer frame.
    # Three foods, carrion, neighbour, then terrain depth, thermal signal and cover.
    WIDTH = 18
    HALF_LIFE = 2.

    def __init__(self, world):
        self.decay = 2. ** (-1. / (self.HALF_LIFE * world.ticks_per_second))
        self.ids = [o.uid for o in world.organisms]
        self.data = np.zeros((len(self.ids),self.WIDTH))

    def align(self, pop):
        ids = [o.uid for o in pop]
        if ids == self.ids:
            return
        data = np.zeros((len(ids),self.WIDTH))
        if ids[:len(self.ids)]==self.ids:
            data[:len(self.ids)]=self.data
        else:
            previous=dict(zip(self.ids,range(len(self.ids))))
            indices=np.array([previous.get(i,-1) for i in ids],np.intp)
            mask=indices>=0
            data[mask]=self.data[indices[mask]]
        self.data=data
        self.ids = ids

    def write_inputs(self,w,signals,selected):
        start = w.memory_input
        values = self.data if selected is None else self.data[self.ids.index(selected.uid)]
        signals[:,start:start+self.WIDTH] = values

    def remember(self,w,signals,awake=None):
        # Called once after deciding, never by the inspector.
        self.data *= self.decay
        if awake is None:
            awake = np.fromiter((not o.sleeping for o in w.organisms),bool,len(w.organisms))
        def sight(slot,seen,offset):
            rows = np.flatnonzero(awake & seen)
            self.data[rows,slot] = 1.
            self.data[rows,slot+1:slot+3] = signals[rows,offset:offset+2]
        for j,k in enumerate((0,4,7) if w.diet else (0,)):
            sight(3*j,(signals[:,k]!=0)|(signals[:,k+1]!=0)|(signals[:,k+2]>0),k)
        if w.web:
            k = w.light_input-3
            sight(9,signals[:,k]>0,k+1)
        if w.interactions:
            k = w.neighbour_start
            sight(12,signals[:,k]>0,k+1)
        rate = awake*(1.-self.decay)
        if w.terrain:
            self.data[:,15] += rate*signals[:,w.neighbour_start-3]
        if w.climate:
            self.data[:,16] += rate*signals[:,w.thermal_input]
        if w.shelter:
            self.data[:,17] += rate*signals[:,w.cover_input]
        self.data[np.abs(self.data)<1e-8] = 0.

    def snapshot(self):
        return dict(ids=self.ids,values=self.data.tolist())

    def restore(self,w,state):
        ids = [o.uid for o in w.organisms]
        if state['ids']!=ids or len(state['values'])!=len(ids):
            raise ValueError('Memory does not match living organisms')
        data = np.asarray(state['values'],dtype=float) if ids else np.zeros((0,self.WIDTH))
        if data.shape!=(len(ids),self.WIDTH) or not np.isfinite(data).all():
            raise ValueError('Invalid sensory memory')
        self.ids,self.data = ids,data
