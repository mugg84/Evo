"""Nearest visible neighbour and soft contact on the periodic world."""
import numpy as np
from simulation import accelerator, redesign

INPUTS = 6


def separate(world, a, b, dx, dy, distance, size):
    # Accumulate both sides before moving anyone. Mass scales with body area.
    overlap = 4.0 * (size[a] + size[b]) - distance
    hits = (a < b) & (overlap > 0)
    if not hits.any():
        return
    first, second = a[hits], b[hits]
    length = distance[hits]
    angle = np.arctan2(dy[hits], dx[hits])
    # Offspring begin at their parent's centre. Use their heading at exact ties.
    for index in np.flatnonzero(length == 0):
        angle[index] = world.organisms[second[index]].heading
    shift = overlap[hits] * min(.5, 9.0 / world.ticks_per_second)
    mass_a, mass_b = size[first]**2, size[second]**2
    share = mass_b / (mass_a + mass_b)
    offsets = np.zeros((len(size), 2))
    vector = np.column_stack((shift*np.cos(angle), shift*np.sin(angle)))
    np.add.at(offsets, first, -vector * share[:, None])
    np.add.at(offsets, second, vector * (1.-share[:, None]))
    moved = np.unique(np.concatenate((first, second)))
    sx, sy = offsets[moved].T
    scale = np.maximum(1., np.hypot(sx, sy)/(2.*size[moved]))
    pop = world.organisms
    for i, dx, dy in zip(moved.tolist(), (sx/scale).tolist(), (sy/scale).tolist()):
        o = pop[i]
        o.x, o.y = world.wrap(o.x + dx, o.y + dy)


def vibration(world, signals, observers, rows, cols, px, py, vx, vy, wet, limits, cosine, sine):
    """Strongest moving neighbour before visual culling. Ties use population order."""
    src = observers[rows]
    keep = np.flatnonzero((src != cols) & (wet[src] == wet[cols]) & (limits[rows] > 0))
    r, c, src = rows[keep], cols[keep], src[keep]
    dx, dy = px[c]-px[src], py[c]-py[src]
    dx -= world.width*np.rint(dx/world.width)
    dy -= world.height*np.rint(dy/world.height)
    # Most candidates come from the much wider sight search. Drop them on the
    # squared distance, with a margin, before taking any square root.
    reach = limits[r]*(1.+1e-9)
    near = np.flatnonzero(dx*dx+dy*dy <= reach*reach)
    r, c, dx, dy = r[near], c[near], dx[near], dy[near]
    d = np.hypot(dx,dy)
    close = d < limits[r]
    if not close.any():
        return
    r,c,dx,dy,d = (a[close] for a in (r,c,dx,dy,d))
    speed = np.hypot(vx,vy)
    strength = np.minimum(1.,speed[c]/max(world.speed,1.))*(1.-d/limits[r])
    peak = np.zeros(len(observers))
    np.maximum.at(peak,r,strength)
    best = (strength == peak[r]) & (strength > 0)
    first = np.full(len(peak),len(world.organisms))
    np.minimum.at(first,r[best],c[best])
    win = best & (c == first[r])
    i = r[win]
    scale = peak[i]/np.maximum(d[win],1e-12)
    start = world.sense_start+2
    signals[i,start] = peak[i]
    signals[i,start+1] = scale*(dx[win]*cosine[i]+dy[win]*sine[i])
    signals[i,start+2] = scale*(dy[win]*cosine[i]-dx[win]*sine[i])


def observe(world, signals, x, y, reach, cosine, sine, selected, frame):
    """Fill six egocentric inputs. Only the tick path also records contact pairs."""
    pop = world.organisms
    if len(pop) < 2:
        return
    if selected is None:
        px, py = x, y
        observers = np.arange(len(pop))
    else:
        px = np.fromiter((o.x for o in pop), float, len(pop))
        py = np.fromiter((o.y for o in pop), float, len(pop))
        observers = np.array([next(i for i, o in enumerate(pop) if o is selected)])
    traits = getattr(frame,'traits',None)
    size = traits.size if traits else np.fromiter((o.body.genes.size if o.body else 1. for o in pop), float, len(pop))
    radius = np.maximum(reach, 4.*(size[observers] + size.max()))
    p = world.perception
    if p.vibration:
        wet = (frame.water if frame is not None else
               world.terrain.sample_elevation(px,py)<0 if world.terrain else np.zeros(len(pop),bool))
        limits = np.where(wet[observers],p.water_range,p.land_range)
        radius = np.maximum(radius,limits)
    rows, cols = world._nearby(x, y, px, py, radius)
    vx = np.array([o.vx for o in pop])
    vy = np.array([o.vy for o in pop])
    if p.vibration:
        vibration(world,signals,observers,rows,cols,px,py,vx,vy,wet,limits,cosine,sine)
    if accelerator.lib and traits and world.genetics and selected is None and len(rows)>512:
        rows,cols,dx,dy=accelerator.screen(world,rows,cols,x,y,reach,size,cosine,sine,traits.view)
    else:
        other = observers[rows] != cols
        rows, cols = rows[other], cols[other]
        dx = px[cols] - x[rows]
        dy = py[cols] - y[rows]
        dx -= world.width * np.rint(dx/world.width)
        dy -= world.height * np.rint(dy/world.height)
    distance = np.hypot(dx, dy)
    if world.perception.touch:
        contact = distance <= 4.*(size[observers[rows]] + size[cols])
        signals[rows[contact],world.sense_start+1] = 1.
    if frame is not None:
        frame.pairs = (rows, cols, dx, dy, distance, size)
    if not world.sensory_range:
        return
    forward = dx*cosine[rows] + dy*sine[rows]
    view = world.view_cos
    if world.genetics:
        view = traits.view[rows] if traits else np.array([pop[i].body.view_cos for i in observers])[rows]
    visible = (reach[rows]>0) & (distance <= reach[rows]) & (forward >= distance*view - 1e-10)
    if world.perception.vision:
        motion = np.minimum(1.,np.hypot(vx,vy)/max(world.speed,1.))[cols]
        limit = reach[rows]*np.minimum(1.,np.sqrt(size)[cols]*(1.-world.perception.motion*(1.-motion)))
        visible &= (distance<=limit)&(limit>0)
    if getattr(world,'shelter',None):
        level = (signals[:,world.cover_input] if selected is None else
                 world.shelter.strength[world.shelter.cell(px,py)])
        hidden = np.flatnonzero(visible & (level[cols]>0))
        if hidden.size:
            visible[hidden] &= world.shelter.detected(world,observers[rows[hidden]],
                                  cols[hidden],level[cols[hidden]],distance[hidden])
    indices = np.flatnonzero(visible)
    if not indices.size:
        return
    # Minima by observer and sector avoid sorting every visible pair.
    def nearest(key,count):
        best = np.full(count,np.inf)
        np.minimum.at(best,key,distance[indices])
        hits = distance[indices]==best[key]
        winners = indices[hits]
        groups = key[hits]
        if len(winners)>np.count_nonzero(best<np.inf):
            first = np.full(count,len(pop))
            np.minimum.at(first,groups,cols[winners])
            keep = cols[winners]==first[groups]
            winners,groups = winners[keep],groups[keep]
        return winners,groups
    if not (world.perception.vision and accelerator.lib):
        pick,_ = nearest(rows[indices],len(x))
    if world.perception.vision:
        r = rows[indices]
        left = dy[indices]*cosine[r]-dx[indices]*sine[r]
        sectors = world.perception.bins(forward[indices],left,view if np.isscalar(view) else view[indices])
        if accelerator.lib:
            pick,locations = accelerator.nearest(indices,rows,cols,distance,sectors,len(x))
            chosen = indices[locations]
            keys = sectors[locations]
        else:
            chosen,keys = nearest(r*7+sectors,len(x)*7)
        world.perception.animals(world,signals,chosen,keys%7,rows,cols,observers,
                                 size,distance,limit,dx,dy,vx,vy)
    r, target = rows[pick], cols[pick]
    if frame is not None and getattr(world, 'web', None):
        frame.targets = zip(r.tolist(), target.tolist(), distance[pick].tolist())
    origin = observers[r]
    start = world.neighbour_start
    signals[r, start] = 1.
    signals[r, start+1] = forward[pick]/reach[r]
    signals[r, start+2] = (dy[pick]*cosine[r] - dx[pick]*sine[r])/reach[r]
    signals[r, start+3] = (size[target]-size[origin])/(size[target]+size[origin])
    dvx = vx[target]-vx[origin]
    dvy = vy[target]-vy[origin]
    speed = max(world.speed, 1.)
    signals[r, start+4] = np.tanh((dvx*cosine[r]+dvy*sine[r])/speed)
    signals[r, start+5] = np.tanh((dvy*cosine[r]-dvx*sine[r])/speed)
    # Jaw strength and armour of that same neighbour.
    if world.extra and getattr(world, 'web', None):
        if traits:
            jaw, armour = traits.jaw_trait[target], traits.armour_trait[target]
        else:
            hunters = [world.web.records[pop[i].uid] for i in target.tolist()]
            jaw, armour = [h.attack for h in hunters], [h.armour for h in hunters]
        signals[r, world.extra_start+redesign.JAW] = jaw
        signals[r, world.extra_start+redesign.ARMOUR] = armour
