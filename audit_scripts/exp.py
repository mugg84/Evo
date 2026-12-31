"""Audit diagnostics (read-only). Run with the project .venv: .venv\\Scripts\\python.exe audit_scripts\\exp.py 60"""
import json, math, sys, tempfile, time
from concurrent.futures import ProcessPoolExecutor
from common import *
import configuration
from simulation.world import World
from simulation.memory import Memory
from simulation import senses

WORLDS={'fresh':None}
for p in saves():
    for key in ('14-12-37','14-36-24','17-10-45','17-54-19'):
        if key in p: WORLDS[key]=p
ARMS=['day','night','night_nosmell','night_nosight','night_blind','day_brainfood0','night_brainfood0',
      'night_instinct0','night_straight','night_gateoff','day_supply3','night_supply3','night_mouthhalf']

def build(name):
    if WORLDS[name]: return load(WORLDS[name])[0]
    cfg=configuration.load(); cfg['evolution']['csv_auto']=0
    w=create_world(cfg); w.survey=Survey(w,cfg); w.survey.finish_recording=lambda x:None
    for _ in range(30*30): w.step()
    return w

def run(job):
    name,arm,seconds=job
    w=build(name)
    night=not arm.startswith('day')
    sun=w.daylight; original=sun.update
    def update(t):
        original(t); sun.light=0. if night else 1.; sun.visibility=sun.floor if night else 1.
    sun.update=update
    if arm in ('night_nosmell','night_blind'): w.perception.smell_land=w.perception.smell_water=0.
    if arm in ('night_nosight','night_blind'): w.perception.scale=np.zeros(4)
    if arm in ('night_instinct0','night_straight'): w.mating.instinct_pct=0.
    if arm.endswith('brainfood0') or arm=='night_straight':
        inner=w._decisions
        def decisions(s,*,advance=False):
            if arm=='night_straight':
                a=inner(s,advance=advance); a[:,0]=0.; return a
            s=s.copy()
            diet=[0,1,2,4,5,6,7,8,9]; s[:,diet]=0
            v=w.vision_start; s[:,v:v+49].reshape(len(s),7,7)[:,:,:4]=0
            k=w.sense_start+5; s[:,k:k+6]=0
            c=w.light_input-3; s[:,c:c+3]=0
            m=w.memory_input; s[:,m:m+12]=0
            return inner(s,advance=advance)
        w._decisions=decisions
    gate=[0,0]; rec=w.recognition; age=rec.age
    def counted(world,o,item):
        a=0 if arm=='night_gateoff' else age(world,o,item)
        gate[0]+=1; gate[1]+=a<0
        return a
    rec.age=counted
    if arm=='night_gateoff': rec.count_meal=lambda *a:None
    if arm.endswith('supply3'): w.food_rate*=3; w.max_food*=3
    if arm=='night_mouthhalf':
        w.feeding_radius*=.5
        for o in w.organisms: o.body=o.body._replace(reach=o.body.reach*.5)
        w._physiology=None
    t=w.survey.diag.total; before=dict(t); eaten=sum(w.history.eaten.values()); meat=w.web.meals
    ticks=0; standing=0; pop=0
    for _ in range(seconds*30):
        if not w.organisms: break
        w.step(); ticks+=1; standing+=len(w.food); pop+=len(w.organisms)
    d=lambda k: sum(t[p+'_'+k]-before.get(p+'_'+k,0) for p in ('day','night'))
    awake=d('animal_ticks')-d('sleep_ticks'); mins=awake/1800
    return dict(world=name,arm=arm,items_per_min=(sum(w.history.eaten.values())-eaten)/mins,
                meat_per_min=(w.web.meals-meat)/mins, total_items_s=(sum(w.history.eaten.values())-eaten)/(ticks/30),
                sleep=d('sleep_ticks')/d('animal_ticks'), seen=d('food_seen_awake_ticks')/awake,
                gate_reject=gate[1]/max(gate[0],1), standing=standing/ticks, pop=pop/ticks, secs=ticks/30)

if __name__=='__main__':
    t=time.time()
    jobs=[(n,a,int(sys.argv[1])) for n in WORLDS for a in ARMS]
    with ProcessPoolExecutor(8) as ex: res=list(ex.map(run,jobs))
    json.dump(res,open(os.path.join(tempfile.gettempdir(),'night_exp1.json'),'w'))
    for a in ARMS:
        r=[x for x in res if x['arm']==a]; base={x['world']:x['items_per_min'] for x in res if x['arm']=='night'}
        print(f"{a:18} rel_to_night={np.mean([x['items_per_min']/base[x['world']] for x in r]):.3f} "+
              ' '.join(f"{k}={np.mean([x[k] for x in r]):.3f}" for k in ('items_per_min','meat_per_min','total_items_s','sleep','seen','gate_reject','standing','pop')))
    for n in WORLDS:
        print(n,' '.join(f"{x['arm']}={x['items_per_min']:.2f}" for x in res if x['world']==n))
    print('wall',time.time()-t)
