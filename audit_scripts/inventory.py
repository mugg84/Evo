from common import *
for p in saves():
    try: w,c=load(p)
    except Exception as e: print(os.path.basename(p),'FAIL',e); continue
    o=w.organisms
    m=lambda f:round(float(np.mean([f(x) for x in o])),3)
    print(f"{os.path.basename(p)[:30]:30} n={len(o)} food={len(w.food)}/{w.max_food} rate={w.food_rate} floor={w.daylight.floor if w.daylight else None} night={m(lambda x:x.night_trait)} smell={m(lambda x:x.smell_trait)} instinct={w.mating.instinct_pct} WxH={w.width}x{w.height}")
print(accelerator.status)
