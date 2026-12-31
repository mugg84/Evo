import csv,sys,glob,json,os
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
csv.field_size_limit(10**9)
R=ROOT+"/reports"
def f(r,k):
    try: return float(r.get(k) or 0)
    except: return 0.
for p in sorted(glob.glob(R+"/*.csv")):
    rows=[r for r in csv.DictReader(open(p,encoding='utf-8',newline='')) if r['record']=='world']
    if len(rows)<3: print(os.path.basename(p),'rows',len(rows)); continue
    a,z=rows[0],rows[-1]
    print('\n==',os.path.basename(p),'rows',len(rows),'t',a['seconds'],'->',z['seconds'])
    # split in thirds
    n=len(rows)
    for lo,hi in [(0,n//3),(n//3,2*n//3),(2*n//3,n-1)]:
        x,y=rows[lo],rows[hi]; out={}
        for ph in ('day','night'):
            d=lambda k:f(y,ph+'_'+k)-f(x,ph+'_'+k)
            aw=d('animal_ticks')-d('sleep_ticks')
            if aw<=0: continue
            meals=d('food_items')+d('meat_meals')
            out[ph]=dict(food_per_awake_min=round(d('food_items')/aw*1800,3),
              sleep=round(d('sleep_ticks')/d('animal_ticks'),3),
              seen=round(d('food_seen_awake_ticks')/aw,3),
              vis=round(d('vision_only_meals')/max(meals,1),3),smell=round(d('smell_only_meals')/max(meals,1),3),
              both=round(d('both_senses_meals')/max(meals,1),3),mem=round(d('remembered_meals')/max(meals,1),3))
        seg=rows[lo:hi+1]
        m=lambda k:round(sum(f(r,k) for r in seg)/len(seg),1)
        print(' t',x['seconds'],y['seconds'],'alive',m('alive'),'food',m('food'),'night_gene',m('night_gene_mean_pct'),'smell_gene',m('smell_gene_mean_pct'))
        for k,v in out.items(): print('   ',k,v)
