"""Editor bounds, lock reasons and feature dependencies, keyed by (section, key)."""
from simulation.rest import RULES

# Lowest accepted value where it is not 0. These match what the simulation accepts.
LOWS = {
    **{("brain", key): rule[1] for key, rule in RULES.items() if rule[1]},
    ("world", "width"): 400, ("world", "height"): 400, ("world", "ticks_per_second"): 1,
    ("display", "simulation_speed"): .25, ("terrain", "feature_size"): 20,
    ("terrain", "season_days"): 1, ("terrain", "day_seconds"): 1, ("terrain", "night_vision_pct"): 1,
    ("evolution", "csv_interval"): 1, ("evolution", "confirmation_generations"): 1,
    ("brain", "hidden_neurons"): 1, ("brain", "min_neurons"): 1, ("brain", "max_neurons"): 1,
    ("genetics", "minimum"): .25, ("genetics", "maximum"): 1,
}
# Must be above zero, with no smallest step.
POSITIVE = {("organisms", "initial_energy"), ("evolution", "reproduction_energy_threshold"),
            ("evolution", "mate_distance"), ("evolution", "scent_half_life"),
            ("evolution", "scent_lifetime_s"), ("evolution", "injury_half_life_s"),
            ("evolution", "instinct_injury_stop")}


def _keys(section, names):
    return {(section, name) for name in names.split()}


# Why a field cannot change in an existing world.
FOUNDERS = (_keys("organisms", "initial_population initial_energy") |
            _keys("brain", "hidden_neurons initial_night_pct smell_initial_pct") |
            _keys("genetics", "variation_pct initial_armour_pct initial_attack_pct initial_meat_pct") |
            _keys("diet", "algae_pct fruit_pct fungi_pct spread_pct") | _keys("food", "initial_count"))
MAP = (_keys("world", "width height") |
       _keys("terrain", "seed water_pct feature_size algae_bias_pct fruit_bias_pct fungi_bias_pct "
                        "fungi_moisture_range"))
CLOCK = _keys("world", "random_seed ticks_per_second")
FEATURES = (_keys("genetics", "enabled shape_enabled metabolism_enabled appendages") |
            _keys("diet", "enabled") | _keys("terrain", "enabled movement respiration temperature day_night seasons") |
            _keys("brain", "interactions sensory_memory recurrence predation sleep shelter wake_damage "
                           "wake_contact vibration sector_vision pain_input touch_input night_gene smell"))
REASONS = ((FOUNDERS, "only used to create founders and starting food"),
           (MAP, "it defines the map of this world"),
           (CLOCK, "it defines the clock or random sequence of this world"),
           (FEATURES, "it changes what brains or creatures carry"))

# Keys that switch a feature on in a paused run.
HOTKEYS = {("brain", "interactions"): "I", ("brain", "predation"): "P", ("brain", "sensory_memory"): "K",
           ("brain", "recurrence"): "N", ("genetics", "appendages"): "L", ("genetics", "shape_enabled"): "G",
           ("terrain", "movement"): "M", ("terrain", "respiration"): "O", ("terrain", "temperature"): "T",
           ("terrain", "day_night"): "D", ("terrain", "seasons"): "S", ("brain", "shelter"): "B",
           ("brain", "sleep"): "Z"}


def lock_reason(key):
    return next((reason for keys, reason in REASONS if key in keys),
                "changing it during a run is not supported yet")


# Live settings that act only through later births. Creatures already alive keep their genes.
FUTURE = (_keys("brain", "add_neuron_pct remove_neuron_pct") |
          _keys("evolution", "unique_neuron_pct mutation_probability_per_weight mutation_strength "
                             "offspring_energy_fraction") |
          _keys("genetics", "mutation_pct strength_pct") | _keys("diet", "mutation_pct strength_pct"))


def _needs():
    """Switches that must all be on before a setting does anything."""
    table = {}

    def need(section, names, *switches):
        for name in names.split():
            table.setdefault((section, name), []).extend(switches)

    genes, terrain, predation = ("genetics", "enabled"), ("terrain", "enabled"), ("brain", "predation")
    sleep, shelter, contact = ("brain", "sleep"), ("brain", "shelter"), ("brain", "interactions")
    need("genetics", "variation_pct mutation_pct strength_pct minimum maximum shape_enabled "
         "metabolism_enabled appendages sense_share_pct turn_cost agility_power agility_upkeep "
         "size_turn_power muscle_turn_power water_shape_extra size_basal_power muscle_effort_power "
         "shape_exponent metabolic_speed_exponent recovery_exponent tail_boost_pct tail_cost_pct "
         "fin_turn_pct fin_saving_pct fin_drag_pct fin_upkeep", genes)
    need("genetics", "shape_exponent", ("genetics", "shape_enabled"))
    need("genetics", "metabolic_speed_exponent recovery_exponent", ("genetics", "metabolism_enabled"))
    need("genetics", "tail_boost_pct tail_cost_pct fin_turn_pct fin_saving_pct fin_drag_pct fin_upkeep",
         ("genetics", "appendages"))
    need("genetics", "fin_turn_pct fin_saving_pct water_shape_extra", terrain, ("terrain", "movement"))
    need("terrain", "seed water_pct feature_size algae_bias_pct fruit_bias_pct fungi_bias_pct "
         "fungi_moisture_range movement respiration temperature respiratory_swing_pct land_swing "
         "water_swing annual_land annual_water", terrain)
    need("terrain", "respiratory_swing_pct", ("terrain", "respiration"))
    need("terrain", "land_swing water_swing annual_land annual_water", ("terrain", "temperature"))
    need("terrain", "day_seconds night_vision_pct land_swing water_swing", ("terrain", "day_night"))
    need("terrain", "season_days daylight_swing annual_land annual_water seasonal_food_pct",
         ("terrain", "seasons"))
    need("brain", "sleep_entry sleep_wake sleep_fatigue_bias min_sleep_seconds sleep_basal_pct "
         "wake_damage wake_contact wake_vibration sleep_vibration_pct wake_oxygen_pct resume_oxygen_pct "
         "resleep_seconds sleeping_damage_pct fatigue_seconds recovery_seconds rest_fatigue_rate "
         "normal_effort max_fatigue_rate turn_exertion strike_fatigue_seconds fatigue_limit "
         "exhaustion_onset exhaustion_full exhaustion_exponent exhaustion_speed_pct exhaustion_turn_pct "
         "exhaustion_basal_pct exhaustion_oxygen_pct exhaustion_move_pct shelter_recovery_pct "
         "shelter_energy_pct sleep_concealment_pct", sleep)
    need("brain", "shelter_recovery_pct shelter_energy_pct sleep_concealment_pct", shelter)
    need("brain", "wake_damage sleeping_damage_pct strike_fatigue_seconds", predation)
    need("brain", "wake_contact", contact, ("brain", "touch_input"))
    need("brain", "wake_vibration sleep_vibration_pct", contact, ("brain", "vibration"))
    need("brain", "wake_oxygen_pct resume_oxygen_pct", terrain, ("terrain", "respiration"))
    need("genetics", "initial_armour_pct armour_strength armour_upkeep initial_attack_pct jaw_damage "
         "strike_base strike_extra jaw_upkeep evasion_pct strike_delay strike_range heal_rate "
         "initial_meat_pct meat_upkeep", predation)
    need("food", "meat_energy meat_processing_pct tissue_limit mass_scaling tissue_growth recovery_pct "
         "decay_base decay_pct", predation)
    need("food", "mass_scaling", genes)
    need("diet", "algae_pct fruit_pct fungi_pct upkeep spread_pct mutation_pct strength_pct",
         ("diet", "enabled"))
    need("brain", "pain_input", predation)
    need("brain", "touch_input vibration motion_pct", contact)
    need("brain", "vibration_land vibration_water", contact, ("brain", "vibration"))
    need("brain", "night_gene initial_night_pct night_upkeep", genes, ("terrain", "day_night"))
    need("brain", "initial_night_pct night_upkeep", ("brain", "night_gene"))
    need("brain", "smell_land smell_water smell_initial_pct smell_cost", ("brain", "smell"))
    need("brain", "small_food_pct food_cover_pct", ("brain", "sector_vision"))
    need("brain", "food_cover_pct", shelter)
    need("brain", "recognition_seconds", ("brain", "sensory_memory"))
    return table


NEEDS = _needs()
# Fatigue thresholds above the fatigue limit are accepted but never reached.
BELOW_FATIGUE_LIMIT = (_keys("brain", "exhaustion_onset exhaustion_full") |
                       _keys("evolution", "instinct_fatigue_start instinct_fatigue_stop"))
