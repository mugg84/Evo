"""Between-tick edits. Preserve all evolving state and random streams."""
from copy import copy
from simulation.daylight import Daylight
from simulation.food import FoodSupply
from simulation.mating import Mating
from simulation.predation import ArmourRules, MouthRules, rules
from simulation.rest import sleep_rules, DEFAULTS as SLEEP
from simulation.world import Physiology


def fields(w):
    keys=set()
    def allow(section,names):
        keys.update((section,name) for name in names.split())
    allow('food','max_count algae_max fruit_max fungi_max regeneration_per_second fruit_percent fungi_percent energy_per_item fruit_energy fungi_energy')
    allow('organisms','basal_energy_per_second extra_energy_per_second_at_max_speed feeding_radius')
    allow('evolution','minimum_mating_age_s mate_distance cooldown_seconds willingness_pct reproduction_energy_threshold offspring_energy_fraction instinct_pct scent_rate scent_cost '
          'scent_lifetime_s scent_compatibility instinct_energy_low_pct instinct_energy_full_pct '
          'instinct_oxygen_low_pct instinct_oxygen_full_pct instinct_fatigue_start instinct_fatigue_stop '
          'instinct_injury_stop injury_half_life_s')
    if w.rest:
        allow('brain',' '.join(SLEEP))
    if w.daylight:
        allow('terrain','night_vision_pct')
        if w.climate:
            allow('terrain','land_swing water_swing')
        if w.daylight.season_start is not None:
            allow('terrain','daylight_swing seasonal_food_pct')
            if w.climate:
                allow('terrain','annual_land annual_water')
    if w.respiration:
        allow('terrain','respiratory_swing_pct')
    if w.genetics:
        allow('genetics','agility_upkeep turn_cost sense_share_pct')
    if w.diet:
        allow('diet','upkeep')
    if w.web:
        allow('food','meat_energy meat_processing_pct recovery_pct tissue_growth decay_base decay_pct')
        allow('genetics','armour_strength armour_upkeep jaw_damage jaw_upkeep meat_upkeep strike_base strike_extra evasion_pct strike_delay strike_range heal_rate')
    return keys


def apply(w,config):
    """The editor validates numeric bounds first. Stage derived objects before committing."""
    survey=w.survey
    old=survey.config
    changes={(s,k) for s in old for k in old[s] if config[s][k]!=old[s][k]}
    if not changes:
        raise ValueError('Change at least one live value first.')
    if not changes <= fields(w):
        raise ValueError('A changed setting requires a new simulation.')
    food,org,evo,g,terrain=(config[k] for k in ('food','organisms','evolution','genetics','terrain'))
    supply=FoodSupply(food,config['world']['random_seed'])
    supply.rng=w.supply.rng
    mating=copy(w.mating)
    checked=Mating(evo,w.history.hz)
    for attr in ('minimum_mating_age_s','maturity_ticks','cooldown_seconds','cooldown',
                 'mate_distance','willingness_pct','instinct_pct','scent_rate','scent_cost',
                 'scent_lifetime_s','scent_compatibility','instinct_energy_low_pct','instinct_energy_full_pct',
                 'instinct_oxygen_low_pct','instinct_oxygen_full_pct','instinct_fatigue_start',
                 'instinct_fatigue_stop','instinct_injury_stop','injury_half_life_s'):
        setattr(mating,attr,getattr(checked,attr))
    if ('evolution','minimum_mating_age_s') in changes:
        young={o.uid for o in w.organisms if mating.immature(o,w.history.tick)}
        mating.puffs=[p for p in mating.puffs if p[1] not in young]
    updates=dict(supply=supply,food_rate=food['regeneration_per_second'],max_food=food['max_count'],
                 sleep_rules=sleep_rules(config['brain']),meat_energy=food['meat_energy'],
                 meat_processing=food['meat_processing_pct']/100,carcass=rules(food),
                 mouth=MouthRules.read(g),armour=ArmourRules.read(g),evasion=g['evasion_pct']/100,
                 strike_delay=g['strike_delay'],strike_range=g['strike_range'],
                 heal_rate=g['heal_rate'],basal_rate=org['basal_energy_per_second'],
                 movement_rate=org['extra_energy_per_second_at_max_speed'],feeding_radius=org['feeding_radius'],
                 respiratory_swing=terrain['respiratory_swing_pct']/100,mating=mating,
                 offspring_fraction=evo['offspring_energy_fraction'],
                 reproduction_threshold=evo['reproduction_energy_threshold'])
    if w.daylight:
        sun=Daylight(terrain,w.history.hz,w.daylight.start)
        if w.daylight.season_start is not None:
            sun.enable_seasons(terrain,w.daylight.season_start)
        sun.update(w.history.tick)
        updates['daylight']=sun
    if w.diet:
        diet=copy(w.diet)
        diet.upkeep=config['diet']['upkeep']
        updates['diet']=diet
    if w.genetics:
        genetics=copy(w.genetics)
        genetics.trade={**genetics.trade,**g}
        genetics.turn_cost=g['turn_cost']
        genetics.sense_share=g['sense_share_pct']/100
        updates['genetics']=genetics
    staged=copy(w)
    vars(staged).update(updates)
    staged.organisms=[copy(o) for o in w.organisms]
    if w.genetics:
        for o in staged.organisms:
            o.body=genetics.express(o.body.genes,staged)
    updates['_physiology']=Physiology(staged)
    # Write a clean pre-intervention boundary without duplicate timestamps.
    if survey.path and survey.next_write-survey.delay!=w.history.tick:
        survey.sample(w)
        survey.export(w)
    vars(w).update(updates)
    for o,new in zip(w.organisms,staged.organisms):
        o.body=new.body
    survey.config=config
    if survey.path:
        survey.log_change(w)
    return len(changes)
