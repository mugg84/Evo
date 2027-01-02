"""Offline Evolution CSV analyser. Standard library only, Python 3.9+."""
import csv
import io
import json
import math
import sys
from collections import Counter
from pathlib import Path
from statistics import median

NA = math.nan
TRAITS = ('size muscle senses vision agility aspect tail fins metabolism '
          'algae_digestion_pct fruit_digestion_pct fungi_digestion_pct night_gene_mean_pct smell_gene_mean_pct '
          'swim_mean_pct water_uptake_mean_pct thermal_optimum_C thermal_tolerance_C '
          'attack_mean_pct armour_mean_pct meat_digestion_mean_pct neurons').split()
KINDS = 'algae fruit fungi'.split()
WAKES = 'voluntary damage oxygen contact vibration death'.split()
STEER = 'eligible_ticks emitter_ticks steered_ticks instinct_weight_sum'.split()
CORRELATIONS = [('swim_time_wet','Swim trait','share of life in water'),
                ('uptake_time_wet','Water oxygen uptake','share of life in water'),
                ('attack_strike_rate','Attack trait','strikes per minute'),
                ('meat_meat_share','Meat digestion','meat share of food energy'),
                ('algae_digestion_meal_share','Algae digestion','algae share of meals'),
                ('fruit_digestion_meal_share','Fruit digestion','fruit share of meals'),
                ('fungi_digestion_meal_share','Fungi digestion','fungi share of meals'),
                ('night_gene_night_awake','Night-vision gene','share of night spent awake'),
                ('size_offspring_rate','Size (adults)','offspring per minute'),
                ('neurons_offspring_rate','Neurons (adults)','offspring per minute')]
COSTS = 'maintenance thermal neural movement digestion scent body_upkeep striking'.split()
GAINS = 'algae_gain fruit_gain fungi_gain meat_gain'.split()
CAUSES = 'killed energy_empty oxygen_empty both_empty'.split()
BANDS = 'land mixed water'.split()
def number(x):
    try:
        v=float(x)
        if math.isfinite(v): return v
    except (ValueError,TypeError):
        pass
    return NA

def fmt(x, digits=0):
    return f'{x:,.{digits}f}' if math.isfinite(x) else '—'

def pct(x,y):
    return fmt(100*x/y,2)+'%' if y>0 and math.isfinite(x) else '—'

def at(r,key):
    return r.get(key,NA)

def trait_name(key):
    return (key.replace('_gene_mean_pct',' gene %').replace('_mean_pct',' %')
            .replace('_pct',' %').replace('_C',' °C').replace('_',' '))

def flatten(config):
    return {f'{s}.{k}':v for s,d in config.items() if isinstance(d,dict) for k,v in d.items()}

def read_run(path,limit=None):
    worlds,groups,events=[],[],Counter()
    cohorts=[]
    config,changes,warnings={},[],Counter()
    baseline=None
    version='unknown'
    def close_sample():
        if not worlds: return
        r=worlds[-1]
        if not r['alive']: return
        if sum(g['alive'] for g in groups)!=r['alive'] or len({g['group'] for g in groups})!=len(groups):
            warnings['Incomplete group snapshots excluded from trait analysis']+=1
            return
        for k in TRAITS:
            if k in r: continue  # The exporter's own population mean wins.
            value=sum(g['alive']*at(g,k) for g in groups)/r['alive']
            if math.isfinite(value): r[k]=value
        r['largest']=max(g['alive'] for g in groups)
        r['complete']=1
    # A limit reads only the bytes that existed when the report was requested,
    # so a recording that is still growing cannot hand over half a snapshot.
    with path.open('rb') as raw_file:
        data=raw_file.read(-1 if limit is None else limit)
    with io.StringIO(data.decode('utf-8-sig'),newline='') as f:
        reader=csv.DictReader(f,strict=True)
        if not {'record','seconds','alive'}<=set(reader.fieldnames or []):
            raise ValueError('Expected an Evolution CSV with record, seconds and alive columns.')
        for raw in reader:
            kind=raw['record']
            if None in raw or None in raw.values():
                warnings['Malformed or unfinished rows skipped']+=1
                continue
            t=number(raw['seconds'])
            if raw.get('settings_json') and t>=0:
                try:
                    new=flatten(json.loads(raw['settings_json']))
                    if not new: raise ValueError
                    if baseline is None:
                        baseline=(t,new)
                    elif config!=new:
                        keys=sorted(k for k in set(config)|set(new) if config.get(k)!=new.get(k) or (k in config)!=(k in new))
                        changes.append((t,[(k,config.get(k,'absent'),new.get(k,'absent')) for k in keys]))
                    config=new
                except (ValueError,AttributeError):
                    warnings['Unreadable settings blocks']+=1
            if kind in ('confirmed','extinct'):
                events[kind]+=1
                continue
            if kind not in ('world','group','cohort'): continue
            n=number(raw['alive'])
            if not (t>=0 and n>=0 and n.is_integer()):
                warnings['Invalid time or population rows skipped']+=1
                continue
            if kind in ('group','cohort'):
                if worlds and worlds[-1]['seconds']==t and (n or kind=='cohort'):
                    g={k:number(v) for k,v in raw.items() if v and k not in ('record','settings_json')}
                    g.update(group=raw.get('group','?'),stage=raw.get('stage','?'),diet=raw.get('diet',''))
                    for k in TRAITS: g.setdefault(k,NA)
                    (groups if kind=='group' else cohorts).append(g)
                continue
            close_sample()
            if worlds and t<=worlds[-1]['seconds']:
                raise ValueError('World timestamps must increase. Use one continuous export at a time.')
            groups=[]
            cohorts=[]
            version=raw.get('simulation_version') or version
            r={k:number(v) for k,v in raw.items() if v and k not in ('settings_json','record')}
            r['season']=raw.get('season','')
            worlds.append(r)
    if not worlds: raise ValueError('No valid world snapshots found.')
    close_sample()
    return worlds,groups,events,config,changes,warnings,version,baseline,cohorts

def differential(chunk,trait,prefix):
    """Mean of the creatures behind an event minus the population mean, same window."""
    first,last=chunk[0],chunk[-1]
    if trait not in first or trait not in last: return NA,0
    n=at(last,prefix+'samples')-at(first,prefix+'samples')
    total=at(last,prefix+'sum_'+trait)-at(first,prefix+'sum_'+trait)
    means=[r[trait] for r in chunk if trait in r]
    if not (n>0 and math.isfinite(total) and means): return NA,0
    return total/n-sum(means)/len(means),int(n)

def thirds(rows):
    cuts=[round(i*(len(rows)-1)/3) for i in range(4)]
    return [rows[i:j+1] for i,j in zip(cuts,cuts[1:]) if j>i]

def persistent(rows):
    """Traits whose parents differed from the population the same way in every third."""
    found=[]
    parts=thirds(rows)
    if len(parts)<3: return found
    for k in TRAITS:
        whole,n=differential(rows,k,'parent_')
        sd=[r[k+'_sd'] for r in rows if k+'_sd' in r]
        if not (math.isfinite(whole) and sd and median(sd)>0): continue
        values=[differential(p,k,'parent_') for p in parts]
        if all(m>=30 and math.isfinite(v) for v,m in values) and len({v>0 for v,_ in values})==1:
            size=whole/median(sd)
            if abs(size)>=.1: found.append((abs(size),k,whole,size,n))
    return sorted(found,reverse=True)

def selection(rows,resets,table,add,section):
    if 'parent_samples' not in rows[-1] or 'parent_samples' in resets or len(rows)<2: return
    lines=[]
    parts=thirds(rows)
    for k in TRAITS:
        whole,n=differential(rows,k,'parent_')
        if not n: continue
        split=[differential(p,k,'parent_')[0] for p in parts]
        killed,m=differential(rows,k,'killed_')
        lines.append([trait_name(k),fmt(whole,4),' / '.join(fmt(v,3) for v in split),fmt(killed,4) if m else '—'])
    if not lines: return
    section('Who reproduced and who was killed')
    add(f"Parents counted once per child ({fmt(at(rows[-1],'parent_samples')-at(rows[0],'parent_samples'))} parent links). "
        f"Killed creatures {fmt(at(rows[-1],'killed_samples')-at(rows[0],'killed_samples'))}. "
        'Each value is their mean inherited trait minus the average population mean of the same window. '
        'Only adults can be parents, so survival to adulthood is included. A difference is not proof that the trait caused the outcome.')
    table(['Trait','Parents − population','By thirds of the run','Killed − population'],lines)

def behaviour_links(rows,table,add,section):
    recent=rows[len(rows)*2//3:]
    lines=[]
    for key,trait,seen in CORRELATIONS:
        vals=[r['corr_'+key] for r in recent if 'corr_'+key in r]
        if not vals: continue
        last=rows[-1]
        lines.append([trait,seen,fmt(at(last,'corr_'+key),2),fmt(median(vals),2),
                      fmt(min(vals),2)+' to '+fmt(max(vals),2),fmt(at(last,'corr_'+key+'_n'))])
    if not lines: return
    section('Inherited trait against observed behaviour')
    add('Pearson r across living creatures (30 or more, with both varying). Rates use creatures aged 60 s or more. '
        'Survivors only, and relatives are not independent, so treat small or unstable values as noise.')
    table(['Inherited','Observed','Final r','Median r, last third','Range, last third','Final n'],lines)

def populations(b,groups,cohorts,table,add,section):
    def rate(g,k,per=1):
        minutes=at(g,'observed_min')
        return per*at(g,k)/minutes if minutes>0 else NA
    def observed(name,g):
        plant,scav,hunt=(at(g,f'life_{k}_energy') for k in ('plant','scavenged','hunted'))
        energy=plant+scav+hunt
        meals=sum(at(g,f'life_{k}_meals') for k in KINDS)
        done=at(g,'completed_lives')
        return [name,fmt(at(g,'alive')),fmt(at(g,'juveniles')),fmt(at(g,'mean_age_s')),fmt(at(g,'mean_generation'),1),
                fmt(at(g,'observed_min'),1),fmt(rate(g,'life_offspring',10),2),fmt(rate(g,'life_strikes',10),2),
                fmt(rate(g,'life_kills',100),2),pct(scav+hunt,energy),
                '/'.join(fmt(100*at(g,f'life_{k}_meals')/meals) for k in KINDS) if meals>0 else '—',
                fmt(at(g,'time_wet_mean_pct'),1),fmt(at(g,'mean_reserve_pct'),1),
                fmt(at(g,'completed_offspring')/done,2)+f' (n={fmt(done)})' if done>0 else '—']
    keys=[k for k in TRAITS if any(math.isfinite(at(g,k)) for g in groups+cohorts)]
    def inherited(sets):
        table(['Trait']+[name for name,_ in sets],[[trait_name(k)]+[fmt(at(g,k),2) for _,g in sets] for k in keys])
    head=['Set','Alive','Juv','Age s','Gen','Creature-min','Offspring /10 min','Strikes /10 min','Kills /100 min',
          'Meat energy','Meals algae/fruit/fungi %','Wet %','Reserve %','Offspring per finished life']
    largest=sorted(groups,key=lambda g:-g['alive'])[:4]
    named=[(f"{g['stage']} #{g['group']}",g) for g in largest]
    if named and any('observed_min' in g for g in groups):
        section('Populations side by side')
        add('Species and candidates are groups of similar inherited traits. Rates are lifetime totals of the living members '
            'divided by their combined age, so compare sets with similar ages.')
        table(head,[observed(n,g) for n,g in named])
        if len(named)>1: inherited(named)  # One group repeats the trait table.
        if len(groups)>4:
            add(f'\n{len(groups)-4} smaller groups not shown ({fmt(sum(g["alive"] for g in groups)-sum(g["alive"] for g in largest))} creatures).')
    for prefix,title,note in [
            ('diet:','By observed diet','Labels come from what each creature has eaten, not from genes. Herbivore is under 10% meat energy, carnivore over 90%, omnivore between; unclassified means under 3 feeding events. '
             'A finished life is a death of a creature born after diet tracking began.'),
            ('habitat:','By observed habitat','Bands use the share of each life spent in water: land up to 20%, water 80% or more. This is behaviour, not the swim gene.')]:
        sets=[(g['group'].split(':',1)[1],g) for g in cohorts if g['group'].startswith(prefix)]
        if not sets: continue
        section(title)
        add(note)
        table(head,[observed(n,g) for n,g in sets])
        living=[(n,g) for n,g in sets if at(g,'alive')>0]
        if living: inherited(living)

def highlights(rows,groups,cohorts,resets,add,section):
    a,b=rows[0],rows[-1]
    found=[]  # (measured, cautious reading)
    def when(r): return f"{r['seconds']:,.0f} s"
    if b['alive']==0:
        found.append((f'The population was extinct at {when(b)}.',''))
    peak=a
    worst=(0,a,a)
    for r in rows:
        if r['alive']>peak['alive']: peak=r
        drop=(peak['alive']-r['alive'])/max(1,peak['alive'])
        if drop>worst[0]: worst=drop,peak,r
    if worst[0]>=.3:
        d,x,y=worst
        found.append((f"Population fell {d:.0%}, from {fmt(x['alive'])} at {when(x)} to {fmt(y['alive'])} at {when(y)}.",
                      'A bottleneck this size can shift traits by chance alone.'))
    shifts=[]
    for k in TRAITS:
        sd=at(a,k+'_sd')
        change=at(b,k)-at(a,k)
        if sd>0 and math.isfinite(change) and abs(change)>=sd:
            shifts.append((abs(change/sd),k,change))
    for size,k,change in sorted(shifts,reverse=True)[:5]:
        found.append((f'Mean {trait_name(k)} went {fmt(at(a,k),2)} → {fmt(at(b,k),2)} ({size:.1f} founder SDs).',
                      'Inherited change. Selection, drift and bottlenecks can all produce it.'))
    for k in TRAITS:
        first,last=at(a,k+'_sd'),at(b,k+'_sd')
        if first>0 and last>=2*first:
            found.append((f'Spread of {trait_name(k)} grew from SD {fmt(first,3)} to {fmt(last,3)}.',
                          'Check the group and habitat tables for diverging populations.'))
    if 'parent_samples' not in resets:
        for _,k,diff,size,n in persistent(rows)[:4]:
            found.append((f'Parents averaged {fmt(abs(diff),3)} {"above" if diff>0 else "below"} the population in {trait_name(k).replace(" %","")} '
                          f'in every third of the run ({size:+.2f} SD, {n:,} parent links).',
                          'Consistent with selection on this trait or on something inherited with it.'))
    deaths=at(b,'diagnostic_deaths')-at(a,'diagnostic_deaths')
    if deaths>=30 and 'diagnostic_deaths' not in resets:
        for k in CAUSES:
            share=(at(b,k)-at(a,k))/deaths
            if share>=.6:
                found.append((f'{share:.0%} of {fmt(deaths)} recorded deaths were {k.replace("_"," ")}.',''))
    if len(rows)>=7:
        recent=rows[round((len(rows)-1)*5/6)]
        if b['alive'] and 'births' not in resets and at(b,'births')==at(recent,'births'):
            found.append((f'No births since {when(recent)}.',''))
    if at(b,'strikes')-at(a,'strikes')==0 and len(rows)>1 and 'strikes' in b:
        found.append(('No strikes were recorded.','Attack output may not have evolved, or predation is off.'))
    for k in KINDS:
        vals=[r[k+'_present'] for r in rows if k+'_present' in r]
        if vals and sum(v==0 for v in vals)>=.25*len(vals):
            found.append((f'No {k} on the ground in {sum(v==0 for v in vals)/len(vals):.0%} of snapshots.',
                          'Supply or a food limit may be constraining that diet.'))
    by={g['group']:g for g in cohorts}
    land,water=by.get('habitat:land'),by.get('habitat:water')
    if land and water and min(land['alive'],water['alive'])>=10:
        apart=[k for k in TRAITS if at(b,k+'_sd')>0 and abs(at(land,k)-at(water,k))>=at(b,k+'_sd')]
        found.append((f"Final snapshot has {fmt(land['alive'])} mostly-land and {fmt(water['alive'])} mostly-water creatures; "
                      +('they differ by 1 SD or more in '+', '.join(trait_name(k) for k in apart)+'.' if apart else 'no inherited trait differs by 1 SD.'),
                      'Behavioural separation with different traits would suggest habitat specialisation.' if apart else ''))
    section('Highlights')
    if not found:
        add('No threshold was crossed. See the tables for the measurements.')
        return
    add('Each line is a measurement. Text after *Reading* is an interpretation, not a measurement.\n')
    for measured,reading in found[:12]:
        add('- '+measured+(' *Reading: '+reading+'*' if reading else ''))

def analyse(path,limit=None):
    rows,groups,events,cfg,changes,warnings,version,baseline,cohorts=read_run(path,limit)
    a,b=rows[0],rows[-1]
    counters=set(COSTS+GAINS+CAUSES+'births deaths kills matings strikes blocked mixed_births meat_meals algae_eaten fruit_eaten fungi_eaten own_kill_energy scavenged_energy no_willing_ticks one_willing_ticks multiple_willing_ticks no_encounter_ticks all_blocked_ticks offspring_transfer reserve_at_death unpaid_cost diagnostic_deaths oxygen_land oxygen_water'.split())
    counters.update(STEER+['sleep_end_'+k for k in WAKES]+
                    'strike_hits strikes_on_sleepers sleep_bout_s_sum death_age_s_sum parent_samples killed_samples'.split())
    counters.update(k for k in a if k.startswith(('day_', 'night_')) and 'gene' not in k or k.endswith(('_lives','_offspring')) and not k.startswith('life_'))
    resets={k for k in counters if any(at(y,k)<at(x,k) for x,y in zip(rows,rows[1:]))}
    if resets: warnings['Counters reset. Affected totals omitted']=len(resets)
    def clock(r):
        m,s=divmod(round(r['seconds']),60)
        return f'{m//60}:{m%60:02}:{s:02}'
    def delta(k,start=a,end=b):
        if start is end or k in resets: return NA
        v=at(end,k)-at(start,k)
        if v<0:
            warnings['Counter decreased for '+k]=1
            return NA
        return v
    def series(k,subset=rows):
        return [r[k] for r in subset if k in r and math.isfinite(r[k])]
    def fields(keys,fn=delta,digits=0):
        return ' · '.join(k.replace('_',' ')+' '+fmt(fn(k),digits) for k in keys)
    out=[f'# Evolution {version} | {path.name}',f'{clock(a)} to {clock(b)} · {len(rows):,} snapshots · simulated h:mm:ss']
    add=out.append
    def section(name): add('\n## '+name+'\n')
    def table(headers,lines):
        if not out[-1].endswith("\n"): add("")
        # No padding inside cells: it renders the same and costs tokens in every cell.
        add('|'+'|'.join(headers)+'|')
        add('|'+'-|'*len(headers))
        for line in lines: add('|'+'|'.join(line)+'|')
    lo=min(rows,key=lambda r:r['alive'])
    hi=max(rows,key=lambda r:r['alive'])
    pops=series('alive')
    add(f"\nSimulation age at last snapshot **{clock(b)}** · recorded span **{clock({'seconds':b['seconds']-a['seconds']})}**")
    if a['seconds']>0:
        add(f"\n**Partial history.** First snapshot at {a['seconds']:.9g} simulated seconds. Earlier population trends and settings changes are unknown.")
    highlights(rows,groups,cohorts,resets,add,section)
    section('Population')
    add(f"**{fmt(pops[0])} → {fmt(pops[-1])} alive** · low {fmt(lo['alive'])} at {clock(lo)} · high {fmt(hi['alive'])} at {clock(hi)} · median {fmt(median(pops),1)}")
    add('\n'+fields(['births','deaths'])+'. Counts cover the recorded interval.')
    if a['seconds']>0:
        add('\nCumulative counters at the last snapshot, including earlier activity where retained · '+fields(['births','deaths','kills','matings'],lambda k:at(b,k)))
    if len(rows)>1:
        peak=a
        worst=(0,a,a)
        for r in rows:
            if r['alive']>peak['alive']: peak=r
            drop=(peak['alive']-r['alive'])/max(1,peak['alive'])
            if drop>worst[0]: worst=drop,peak,r
        drop,x,y=worst
        if drop:
            rebound=max((r for r in rows if r['seconds']>=y['seconds']),key=lambda r:r['alive'])
            add(f"\nLargest sampled decline **{drop:.1%}**, {fmt(x['alive'])} at {clock(x)} → {fmt(y['alive'])} at {clock(y)}. Highest from that low onwards {fmt(rebound['alive'])} at {clock(rebound)}.")
        if b['alive']==0: add('\n**No survivors in the final snapshot.**')
        if abs(delta('births')-delta('deaths')-pops[-1]+pops[0])>0:
            warnings['Birth and death totals do not reconcile with population change']=1
        cuts=sorted({round(i*(len(rows)-1)/6) for i in range(7)})
        lines=[]
        for i,j in zip(cuts,cuts[1:]):
            l,r=rows[i],rows[j]
            chunk=rows[i:j+1]
            lines.append([clock(r),r.get('season') or '—',fmt(r['alive']),fmt(min(series('alive',chunk))),
                          fmt(delta('births',l,r)),fmt(delta('deaths',l,r)),fmt(delta('killed',l,r)),
                          fmt(at(r,'food')),fmt(at(r,'mean_reserve_pct'),1)])
        section('Run phases')
        table(['End','Season','Alive','Low','Births','Deaths','Killed','Food left','Reserve %'],lines)
    else: warnings['Single snapshot. Interval metrics unavailable']=1
    section('Mortality and reproduction')
    add(fields(CAUSES))
    add('\nKilled share of deaths '+pct(delta('killed'),delta('diagnostic_deaths'))+'. Both empty means oxygen and energy were depleted.')
    add('\n'+fields(['matings','mixed_births','blocked']))
    ready=[delta(k+'_willing_ticks') for k in ['no','one','multiple']]
    add('\nTicks by willing adults · '+' · '.join(f'{label} {pct(v,sum(ready))}' for label,v in zip(['none','one','two or more'],ready)))
    add('\nAmong ticks with two or more willing · no encounter '+pct(delta('no_encounter_ticks'),ready[2])+' · all blocked '+pct(delta('all_blocked_ticks'),ready[2]))
    if 'death_age_s_sum' in b:
        dead=delta('deaths')
        add('\nMean age at death over the recorded interval '+(fmt(delta('death_age_s_sum')/dead,1)+' s' if dead>0 else '—'))
    ready_ticks=delta('eligible_ticks')
    if ready_ticks>0:
        steered=delta('steered_ticks')
        add('\nMate instinct, in creature-ticks · eligible '+fmt(ready_ticks)+' · willing and emitting '+pct(delta('emitter_ticks'),ready_ticks)
            +' · of emitting, steered by a scent '+pct(steered,delta('emitter_ticks'))
            +' · mean steering weight while steered '+(fmt(delta('instinct_weight_sum')/steered,3) if steered>0 else '—'))
    add('\nFinal snapshot · '+fields('juveniles low_energy cooldown ready_now willing declining pending_decision'.split(),lambda k:at(b,k)))
    section('Food, predation and energy')
    add(fields(['algae_eaten','fruit_eaten','fungi_eaten','meat_meals']))
    add('\n'+fields(['strikes','kills'])+' · kills per strike '+pct(delta('kills'),delta('strikes')))
    if 'strike_hits' in a:
        add('\nStrikes that hit '+pct(delta('strike_hits'),delta('strikes'))+' · strikes on sleeping victims '+pct(delta('strikes_on_sleepers'),delta('strikes')))
    if 'algae_present' in b:
        lines=[]
        for k in KINDS:
            vals=series(k+'_present')
            lines.append([k,fmt(at(a,k+'_present')),fmt(median(vals)),fmt(at(b,k+'_present')),
                          pct(sum(v==0 for v in vals),len(vals)),fmt(delta(k+'_eaten'))])
        table(['Food on the ground','First','Median','Final','Snapshots at zero','Eaten'],lines)
    add('\n'+fields(['own_kill_energy','scavenged_energy'],delta,1))
    for label,keys in [('Recorded gains',GAINS),('Recorded costs',COSTS)]:
        add(f'\n{label} {fmt(sum(map(delta,keys)))} · '+fields(keys))
    add('\n'+fields(['offspring_transfer','reserve_at_death','unpaid_cost'])+'. Transfers are separate from costs.')
    hz=number(cfg.get('world.ticks_per_second'))
    if (not baseline or baseline[0]>a['seconds'] or any(k=='world.ticks_per_second' for _,items in changes for k,_,_ in items)): hz=NA
    if any(k in a for k in ('day_kills','night_kills')):
        section('Predation by light level')
        lines=[]
        for phase in ('day','night'):
            ticks=delta(phase+'_animal_ticks')
            minutes=ticks/(60*hz) if hz>0 else NA
            killed=delta(phase+'_kills')
            deaths=delta(phase+'_deaths')
            lines.append([phase,fmt(minutes,1),fmt(killed),fmt(deaths),pct(killed,deaths),
                          fmt(1000*killed/minutes,2) if minutes>0 else '—'])
        table(['Phase','Creature-min','Killed','Deaths','Killed share','Kills per 1,000 creature-min'],lines)
        add('\nExposure includes sleeping creatures. Night means light below 50%.')
    section('Sleep, perception and feeding')
    lines=[]
    for phase in ('day','night'):
        def d(k): return delta(phase+'_'+k)
        ticks,sleep=d('animal_ticks'),d('sleep_ticks')
        awake=ticks-sleep
        minutes=awake/(60*hz) if hz>0 else NA
        meals=d('food_items')+d('meat_meals')
        remembered=d('remembered_meals')
        lines.append([phase, pct(sleep,ticks),pct(d('food_seen_awake_ticks'),awake),
                      pct(d('creature_seen_awake_ticks'),awake),fmt(minutes,1),
                      fmt(meals/minutes,2) if minutes>0 else '—',
                      fmt(remembered)+' / '+fmt(meals)+' ('+pct(remembered,meals)+')'])
    if len(rows)>=7:
        recent=rows[round((len(rows)-1)*5/6)]
        for phase in ('day','night'):
            def recent_delta(k): return delta(phase+'_'+k,recent,b)
            awake=recent_delta('animal_ticks')-recent_delta('sleep_ticks')
            minutes=awake/(60*hz) if hz>0 else NA
            meals=recent_delta('food_items')+recent_delta('meat_meals')
            mem=recent_delta('remembered_meals')
            lines.append(['Recent '+phase,pct(recent_delta('sleep_ticks'),recent_delta('animal_ticks')),
                          pct(recent_delta('food_seen_awake_ticks'),awake),pct(recent_delta('creature_seen_awake_ticks'),awake),
                          fmt(minutes,1),fmt(meals/minutes,2) if minutes>0 else '—',
                          fmt(mem)+' / '+fmt(meals)+' ('+pct(mem,meals)+')'])
        add('Recent rows cover the final phase from '+clock(recent)+'.')
    table(['Phase','Asleep' ,'Food or carrion seen','Creature seen','Awake creature-min','Meals/min','Prior recognition / meals'],lines)
    if 'sleep_end_voluntary' in b:
        ended=[delta('sleep_end_'+k) for k in WAKES]
        total=sum(ended)
        if total>0:
            add('\nWhy '+fmt(total)+' sleep bouts ended · '+' · '.join(f'{k} {pct(v,total)}' for k,v in zip(WAKES,ended))
                +' · mean bout '+fmt(delta('sleep_bout_s_sum')/total,1)+' s')
    add('\nSightings use awake time. Meals include carcass bites. Prior recognition means the item was detected earlier and was neither seen nor smelled this tick.')
    if 'day_vision_only_meals' in a:
        section('Detection of the item eaten')
        sources=[]
        probes=[]
        windows=[('Day','day_',a),('Night','night_',a)]
        if len(rows)>=7:
            windows.extend([('Recent day','day_',recent),('Recent night','night_',recent)])
        for label,prefix,start in windows:
            def count(name): return delta(prefix+name,start,b)
            total=count('food_items')+count('meat_meals')
            values=[count(k) for k in ('vision_only_meals','smell_only_meals','both_senses_meals','remembered_meals')]
            if math.isfinite(total) and sum(values)!=total:
                warnings['Meal breakdown incomplete or inconsistent for '+label]=1
            sources.append([label,fmt(total)]+[fmt(x)+' ('+pct(x,total)+')' if total>0 and math.isfinite(x) else '—' for x in values])
            n=count('memory_samples')
            probes.append([label,fmt(n)]+[fmt(count('memory_'+key+'_sum')/n,5) if n>0 else '—' for key in ('turn','thrust')])
        table(['Phase','Meals','Sight only','Smell only','Both','Prior only'],sources)
        add('\nEach meal appears once. Current detection takes precedence over previous recognition. Detection alone cannot establish what guided the approach.')
        section('Sensory memory influence')
        table(['Phase','Awake samples','Mean absolute turn change','Mean absolute thrust change'],probes)
        add('\nOnce per simulated second, awake brains are compared with and without the 18 sensory memory inputs, keeping recurrent state fixed. Raw turn ranges from −1 to 1 and thrust from 0 to 1. Changes precede instinctive steering and do not measure meals caused by memory.')
    add('\nMedian snapshot percentages · '+fields(['food_scent_pct','vibration_detected_pct','touch_last_tick_pct'],lambda k:median(series(k) or [NA]),2))
    section('Habitat')
    lines=[]
    for k,label,flag in [('swim','Swimming','motion_active'),('water_uptake','Water uptake','respiration_active'),('time_wet','Lifetime in water','terrain_active')]:
        if at(b,flag)==0: continue
        lines.append([label]+[fmt(at(b,k+'_'+band)) for band in BANDS]+[fmt(at(b,k+'_mean_pct'),2)])
    if lines: table(['Final sample','Land ≤20%','Mixed','Water ≥80%','Mean %'],lines)
    add('\nCurrent location · '+fields(['dry_now','wet_now','newborn_unobserved'],lambda k:at(b,k)))
    add('\nDeaths involving oxygen depletion · '+fields(['oxygen_land','oxygen_water']))
    if at(b,'motion_active')==1:
        add('\nOffspring per completed life by swimming trait · '+' · '.join(k+' '+(fmt(delta(k+'_offspring')/delta(k+'_lives'),2) if delta(k+'_lives')>0 else '—') for k in BANDS))
    section('Species and traits')
    add(f"Recorded confirmations {events['confirmed']} · extinctions {events['extinct']} · final species {fmt(at(b,'species'))} · candidates {fmt(at(b,'candidates'))}")
    if b.get('complete'):
        add('\nLargest final groups · '+' · '.join(f"{g['stage']} #{g['group']} ({fmt(g['alive'])} alive, {g['diet'] or 'diet unavailable'})" for g in sorted(groups,key=lambda g:-g['alive'])[:4]))
    lines=[]
    for k in TRAITS:
        vals=series(k)
        if not vals: continue
        final=[at(g,k) for g in groups if math.isfinite(at(g,k))] if b.get('complete') else []
        spread=fmt(min(final),3)+' to '+fmt(max(final),3) if final else '—'
        lines.append([trait_name(k),fmt(at(a,k),3),fmt(min(vals),3),fmt(max(vals),3),fmt(at(b,k),3),
                      fmt(at(a,k+'_sd'),3),fmt(at(b,k+'_sd'),3),spread])
    if lines:
        add('\nInherited values. Means cover all living creatures; SD is the spread between individuals.')
        table(['Trait','First','Low','High','Final','First SD','Final SD','Final group means'],lines)
    selection(rows,resets,table,add,section)
    behaviour_links(rows,table,add,section)
    if b.get('complete'):
        populations(b,groups,cohorts,table,add,section)
    section('First recorded settings')
    if baseline:
        t,initial=baseline
        add(f"All {len(initial)} exported settings at {t:.10g} simulated seconds. Changes below apply in order.\n")
        by_section={}
        for name,value in sorted(initial.items()):
            group,key=name.split('.',1)
            by_section.setdefault(group,[]).append(f"{key}={value}")
        for group,items in by_section.items():
            add('- **'+group+'** '+', '.join(items))
        if t>a['seconds']:
            warnings['Configuration missing at first world snapshot']=1
        section('Settings changes')
        if changes:
            add('Times indicate the first observation of each change. Intermediate edits between snapshots may be absent.\n')
            table(['Simulated seconds','Setting','Previous','New'],
                  [[f'{t:.10g}',k,str(old),str(new)] for t,items in changes for k,old,new in items])
        else:
            add('No later changes recorded in this CSV.')
    else:
        add('No readable settings included. Configuration unknown.')
    section('Data checks')
    add('A dash means missing data or no valid denominator. Zero can also reflect a disabled feature. Extremes come from saved snapshots.')
    for msg,n in list(warnings.items())[:8]: add(f'- {msg} ({n})')
    return '\n'.join(out)+'\n'

def automatic(source,dest,limit):
    """The game's own call: one CSV, one named summary, published only when complete."""
    try:
        report=analyse(Path(source),int(limit))
        temp=Path(dest+'.tmp')
        temp.write_text(report,encoding='utf-8')
        temp.replace(dest)
    except Exception as exc:
        print(f'{type(exc).__name__}: {exc}',file=sys.stderr)
        return 1
    return 0

def main():
    args=sys.argv[1:]
    if args[:1]==['--auto']:
        return automatic(*args[1:])
    if not args:
        from tkinter import Tk, filedialog
        root=Tk()
        root.withdraw()
        reports=Path(__file__).resolve().parents[2]/'reports'
        args=filedialog.askopenfilenames(title='Choose Evolution reports',filetypes=[('Evolution CSV','*.csv')],
                                         initialdir=str(reports) if reports.is_dir() else None)
        root.destroy()
    failed=False
    for name in args:
        path=Path(name)
        try:
            if path.suffix.lower()!='.csv': raise ValueError('Choose a CSV file.')
            report=analyse(path)
            for i in range(10000):
                dest=path.with_name(path.stem+'-summary'+(f'-{i}' if i else '')+'.md')
                try:
                    with dest.open('x',encoding='utf-8') as f: f.write(report)
                    break
                except FileExistsError: continue
            else: raise ValueError('No unused report name available.')
            print('Saved',dest)
        except (ValueError,OSError,csv.Error) as exc:
            print('Cannot analyse',path,exc)
            failed=True
    return int(failed)

if __name__=='__main__':
    sys.exit(main())
