"""Audit diagnostics (read-only): 240 s runs, natural vs constant food. .venv\\Scripts\\python.exe audit_scripts\\exp2.py"""
import json, math, tempfile, time
from concurrent.futures import ProcessPoolExecutor
from common import *
from exp import WORLDS, build

# A: natural supply, long run.  B: food held at constant count (removes supply limit)
ARMS=[('nat',a) for a in ('day','night','night_nosmell','night_nosight','night_brainfood0','night_straight')]+\
     [('const',a) for a in ('day','night','night_nosmell','night_nosight','night_brainfood0','night_straight','night_instinct0','night_gene0','night_gene0_nosmell')]

def run(job):
    name,(mode,arm),seconds=job
    w=build(name)
    night=not arm.startswith('day'); sun=w.daylight; orig=sun.update
    def update(t):
        orig(t); sun.light=0. if night else 1.; sun.visibility=sun.floor if night else 1.
    sun.update=update
    if 'nosmell' in arm: w.perception.smell_land=w.perception.smell_water=0.
    if 'nosight' in arm: w.perception.scale=np.zeros(4)
    if 'gene0' in arm:
        w.inherit_night=lambda a,b:0.   # harness override; newborns also 0
        for o in w.organisms: o.night_trait=0.
        w._physiology=None
    if arm in ('night_instinct0','night_straight'): w.mating.instinct_pct=0.
    if arm in ('night_brainfood0','night_straight'):
        inner=w._decisions
        def decisions(s,*,advance=False):
            if arm=='night_straight':
                a=inner(s,advance=advance); a[:,0]=0.; return a
            s=s.copy(); s[:,[0,1,2,4,5,6,7,8,9]]=0
            v=w.vision_start; s[:,v:v+49].reshape(len(s),7,7)[:,:,:4]=0
            s[:,w.sense_start+5:w.sense_start+11]=0
            s[:,w.light_input-3:w.light_input]=0; s[:,w.memory_input:w.memory_input+12]=0
            return inner(s,advance=advance)
        w._decisions=decisions
    if mode=='const': w.max_food=150; w.food_rate=1e6; w.food=w.food[:150]
    ov=[0,0]; st=w.mating.steer
    def steer(world,turn,thrust,energy,dt):
        t0=turn.copy(); h0=thrust.copy(); st(world,turn,thrust,energy,dt)
        aw=np.array([not o.sleeping for o in world.organisms])
        ov[0]+=int(aw.sum()); ov[1]+=int((aw&((turn!=t0)|(thrust!=h0))).sum())
    w.mating.steer=steer
    spawned0=None; t=w.survey.diag.total; before=dict(t); eaten0=sum(w.history.eaten.values()); meat0=w.web.meals
    speed=[0.,0]; rows=[]
    for i in range(seconds*30):
        if not w.organisms: break
        w.step()
        if i%30==0:
            aw=[o for o in w.organisms if not o.sleeping]
            speed[0]+=sum(math.hypot(o.vx,o.vy) for o in aw); speed[1]+=len(aw)
    d=lambda k: sum(t[p+'_'+k]-before.get(p+'_'+k,0) for p in ('day','night'))
    awake=d('animal_ticks')-d('sleep_ticks')
    mouth=[o.body.reach for o in w.organisms]
    g=np.array([o.night_trait for o in w.organisms]); 
    reach=np.array([o.body.range for o in w.organisms])*(w.daylight.floor+(1-w.daylight.floor)*g)
    smell=np.array([o.smell_trait for o in w.organisms])*w.perception.smell_land
    return dict(world=name,arm=mode+':'+arm,items=(sum(w.history.eaten.values())-eaten0)/(awake/1800),
                meat=(w.web.meals-meat0)/(awake/1800),override=ov[1]/max(ov[0],1),speed=speed[0]/max(speed[1],1),
                pop=len(w.organisms),sight_lt_mouth=float(np.mean(reach*.75<mouth)),smell_lt_mouth=float(np.mean(smell<mouth)))

if __name__=='__main__':
    t=time.time()
    jobs=[(n,a,240) for n in WORLDS for a in ARMS]
    with ProcessPoolExecutor(8) as ex: res=list(ex.map(run,jobs))
    json.dump(res,open(os.path.join(tempfile.gettempdir(),'night_exp2.json'),'w'))
    for a in ARMS:
        a=a[0]+':'+a[1]; mode=a.split(':')[0]
        base={x['world']:x['items'] for x in res if x['arm']==mode+':night'}
        r=[x for x in res if x['arm']==a]; rel=[x['items']/base[x['world']] for x in r]
        print(f"{a:28} rel={np.mean(rel):.3f} [{min(rel):.2f}-{max(rel):.2f}] "+' '.join(f"{k}={np.mean([x[k] for x in r]):.3f}" for k in ('items','meat','override','speed','pop','sight_lt_mouth','smell_lt_mouth')))
    for a in ('const:day','const:night','const:night_straight'):
        print(a,{x['world']:round(x['items'],2) for x in res if x['arm']==a})
    print('wall',time.time()-t)
