"""Between-tick edits. Preserve all evolving state and random streams."""
from copy import copy
import math
from simulation import settings_log
from simulation.daylight import Daylight
from simulation.food import FoodSupply
from simulation.genetics import Genetics, validate as validate_genetics
from simulation.senses import Perception
from simulation.structure import validate as validate_structure
from simulation.mating import Mating
from simulation.predation import ArmourRules, MouthRules, rules
from simulation.rest import sleep_rules, DEFAULTS as SLEEP
from simulation.world import Physiology

# Attributes each rule object derives from settings. Everything else on it (random
# streams, neuron identities, pulses, feature switches) is the world's evolving state.
MATING_RULES = ('minimum_mating_age_s maturity_ticks cooldown_seconds cooldown mate_distance '
    'willingness_pct instinct_pct scent_rate scent_cost scent_lifetime_s scent_compatibility '
    'instinct_energy_low_pct instinct_energy_full_pct instinct_oxygen_low_pct instinct_oxygen_full_pct '
    'instinct_fatigue_start instinct_fatigue_stop instinct_injury_stop injury_half_life_s '
    'scent_diffusion scent_half_life scent_range scent_sensitivity unique_neuron_pct').split()
PERCEPTION_RULES = 'land_range water_range smell_land smell_water smell_cost cost scale motion cover seconds'.split()
GENETIC_RULES = ('speed_power recovery_power tail_boost tail_cost fin_turn fin_drag fin_saving fin_upkeep '
    'exponent chance strength sense_share turn_cost').split()


def fields(w):
    keys=set()
    def allow(section,names):
        keys.update((section,name) for name in names.split())
    allow('food','max_count algae_max fruit_max fungi_max regeneration_per_second fruit_percent fungi_percent energy_per_item fruit_energy fungi_energy')
    allow('organisms','basal_energy_per_second extra_energy_per_second_at_max_speed feeding_radius '
          'max_speed max_turn_degrees_per_second')
    allow('evolution','minimum_mating_age_s mate_distance cooldown_seconds willingness_pct reproduction_energy_threshold offspring_energy_fraction instinct_pct scent_rate scent_cost '
          'scent_lifetime_s scent_compatibility instinct_energy_low_pct instinct_energy_full_pct '
          'instinct_oxygen_low_pct instinct_oxygen_full_pct instinct_fatigue_start instinct_fatigue_stop '
          'instinct_injury_stop injury_half_life_s scent_diffusion scent_half_life scent_range scent_sensitivity '
          'mutation_probability_per_weight mutation_strength unique_neuron_pct csv_interval')
    allow('brain','sensory_range field_of_vision_degrees add_neuron_pct remove_neuron_pct neuron_cost')
    p=w.perception
    if p.vibration and w.interactions:
        allow('brain','vibration_land vibration_water')
    if p.smell:
        allow('brain','smell_land smell_water smell_cost')
    if p.vision:
        allow('brain','small_food_pct motion_pct')
        if w.shelter:
            allow('brain','food_cover_pct')
    if w.memory:
        allow('brain','recognition_seconds')
    if w.rest:
        allow('brain',' '.join(SLEEP))
    if w.daylight:
        allow('terrain','night_vision_pct day_seconds')
        if w.night_enabled:
            allow('brain','night_upkeep')
        if w.climate:
            allow('terrain','land_swing water_swing')
        if w.daylight.season_start is not None:
            allow('terrain','daylight_swing seasonal_food_pct season_days')
            if w.climate:
                allow('terrain','annual_land annual_water')
    if w.respiration:
        allow('terrain','respiratory_swing_pct')
    g=w.genetics
    if g:
        allow('genetics','agility_upkeep turn_cost sense_share_pct agility_power size_turn_power '
              'muscle_turn_power size_basal_power muscle_effort_power mutation_pct strength_pct')
        if g.shape_enabled:
            allow('genetics','shape_exponent')
        if g.metabolic:
            allow('genetics','metabolic_speed_exponent recovery_exponent')
        if g.appendages:
            allow('genetics','tail_boost_pct tail_cost_pct fin_drag_pct fin_upkeep')
        if w.mobility:
            allow('genetics','water_shape_extra')
            if g.appendages:
                allow('genetics','fin_turn_pct fin_saving_pct')
    if w.diet:
        allow('diet','upkeep mutation_pct strength_pct')
    if w.web:
        allow('food','meat_energy meat_processing_pct recovery_pct tissue_growth decay_base decay_pct tissue_limit')
        if g:
            allow('food','mass_scaling')
        allow('genetics','armour_strength armour_upkeep jaw_damage jaw_upkeep meat_upkeep strike_base strike_extra evasion_pct strike_delay strike_range heal_rate')
    return keys


def apply(w,config):
    """The editor validates numeric bounds first. Stage derived objects before committing."""
    survey=w.survey
    old_config=survey.config
    changes={(s,k) for s in old_config for k in old_config[s] if config[s][k]!=old_config[s][k]}
    if not changes:
        raise ValueError('Change at least one live value first.')
    if not changes <= fields(w):
        raise ValueError('A changed setting requires a new simulation.')
    food,org,evo,g,terrain,brain=(config[k] for k in ('food','organisms','evolution','genetics','terrain','brain'))
    validate_structure(brain)
    supply=FoodSupply(food,config['world']['random_seed'])
    supply.rng=w.supply.rng
    mating=copy(w.mating)
    checked=Mating(evo,w.history.hz)
    for attr in MATING_RULES:
        setattr(mating,attr,getattr(checked,attr))
    if ('evolution','minimum_mating_age_s') in changes:
        young={o.uid for o in w.organisms if mating.immature(o,w.history.tick)}
        mating.puffs=[p for p in mating.puffs if p[1] not in young]
    perception=copy(w.perception)
    checked=Perception(brain)
    for attr in PERCEPTION_RULES:
        setattr(perception,attr,getattr(checked,attr))
    structure=copy(w.structure)
    structure.add,structure.remove=brain['add_neuron_pct']/100,brain['remove_neuron_pct']/100
    structure.cost=brain['neuron_cost']
    angle=brain['field_of_vision_degrees']
    updates=dict(supply=supply,food_rate=food['regeneration_per_second'],max_food=food['max_count'],
                 sleep_rules=sleep_rules(brain),meat_energy=food['meat_energy'],
                 meat_processing=food['meat_processing_pct']/100,carcass=rules(food),
                 mouth=MouthRules.read(g),armour=ArmourRules.read(g),evasion=g['evasion_pct']/100,
                 strike_delay=g['strike_delay'],strike_range=g['strike_range'],
                 heal_rate=g['heal_rate'],basal_rate=org['basal_energy_per_second'],
                 movement_rate=org['extra_energy_per_second_at_max_speed'],feeding_radius=org['feeding_radius'],
                 speed=org['max_speed'],max_turn=math.radians(org['max_turn_degrees_per_second']),
                 sensory_range=brain['sensory_range'],base_angle=angle,view_cos=math.cos(math.radians(angle/2)),
                 perception=perception,structure=structure,
                 mutation_probability=evo['mutation_probability_per_weight'],
                 mutation_strength=evo['mutation_strength'],
                 respiratory_swing=terrain['respiratory_swing_pct']/100,mating=mating,
                 offspring_fraction=evo['offspring_energy_fraction'],
                 reproduction_threshold=evo['reproduction_energy_threshold'])
    if w.daylight:
        old=w.daylight
        sun=Daylight(terrain,w.history.hz,old.start)
        if old.season_start is not None:
            sun.enable_seasons(terrain,old.season_start)
        sun.keep_phase(old,w.history.tick)
        updates['daylight']=sun
    if w.diet:
        diet=copy(w.diet)
        diet.upkeep,diet.chance,diet.strength=(config['diet']['upkeep'],config['diet']['mutation_pct']/100,
                                               config['diet']['strength_pct']/100)
        updates['diet']=diet
    if w.genetics:
        # Switches, gene limits and random streams stay as the running world has them.
        trade={**w.genetics.trade,**g}
        validate_genetics(trade)
        checked=Genetics(trade,config['world']['random_seed'])
        genetics=copy(w.genetics)
        for attr in GENETIC_RULES:
            setattr(genetics,attr,getattr(checked,attr))
        genetics.trade=trade
        updates['genetics']=genetics
    staged=copy(w)
    vars(staged).update(updates)
    staged.organisms=[copy(o) for o in w.organisms]
    if w.genetics:
        for o in staged.organisms:
            o.body=genetics.express(o.body.genes,staged)
    physiology=updates['_physiology']=Physiology(staged)
    # Write a clean pre-intervention boundary without duplicate timestamps.
    if survey.path and survey.next_write-survey.delay!=w.history.tick:
        survey.sample(w)
        survey.export(w)
    if w.genetics:
        # Update in place: climate, movement and respiration hold this same object.
        vars(w.genetics).update(vars(updates.pop('genetics')))
    vars(w).update(updates)
    physiology.features=Physiology.signature(w)
    for o,new in zip(w.organisms,staged.organisms):
        o.body=new.body
    settings_log.record(w,settings_log.flatten(old_config),settings_log.flatten(config))
    survey.config=config
    survey.delay=max(1,int(config['evolution']['csv_interval']))*w.history.hz
    if survey.path:
        if ('evolution','csv_interval') in changes:
            survey.next_write=w.history.tick+survey.delay
        survey.log_change(w)
    return len(changes)
