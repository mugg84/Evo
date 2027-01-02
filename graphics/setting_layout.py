"""Where every setting appears. A field is (section, key, label, numeric type, upper bound).

Bounds are in configuration units. Keys in SCALED are stored as fractions and shown as %.
"""
from collections import namedtuple

# columns is None for a list of fields, otherwise rows are (caption, cells).
Group = namedtuple('Group', 'title advanced columns rows')
# One cell covering several columns.
Span = namedtuple('Span', 'width field')

SCALED = {("evolution", "offspring_energy_fraction"), ("evolution", "mutation_probability_per_weight"),
          ("brain", "sleep_entry"), ("brain", "sleep_wake"), ("brain", "sleep_fatigue_bias"),
          ("brain", "normal_effort"), ("brain", "turn_exertion"), ("brain", "wake_vibration"),
          ("genetics", "heal_rate")}


def basic(title, *fields):
    return Group(title, False, None, fields)


def more(title, *fields):
    return Group(title, True, None, fields)


def table(title, advanced, columns, *rows):
    return Group(title, advanced, columns, rows)


def on(section, key, label):
    return section, key, label, int, 1


def num(section, key, label, upper=1000000.0):
    return section, key, label, float, upper


def whole(section, key, label, upper):
    return section, key, label, int, upper


def pct(section, key, label, upper=100):
    return section, key, label, float, upper


CATEGORIES = [
    ("World", [
        basic("Size & map",
              whole("world", "width", "World width (units)", 6000),
              whole("world", "height", "World height (units)", 6000),
              on("terrain", "enabled", "Terrain"),
              whole("terrain", "seed", "Map seed", 999999999),
              pct("terrain", "water_pct", "Water cover (%)")),
        more("Map detail",
             num("terrain", "feature_size", "Terrain feature size (units)", 6000),
             on("terrain", "movement", "Terrain movement")),
    ]),
    ("Population & energy", [
        basic("Population",
              whole("organisms", "initial_population", "Initial population", 5000),
              num("organisms", "initial_energy", "Starting energy at size 1"),
              num("organisms", "max_energy", "Energy capacity at size 1")),
        basic("Energy costs",
              num("organisms", "basal_energy_per_second", "Basal cost (energy/s)"),
              num("organisms", "extra_energy_per_second_at_max_speed", "Full thrust cost (energy/s)")),
        more("Movement & reach",
             num("organisms", "max_speed", "Base speed limit (units/s)", 100000.0),
             num("organisms", "max_turn_degrees_per_second", "Maximum turn rate (deg/s)", 100000.0),
             num("organisms", "feeding_radius", "Feeding radius (units)", 100000.0)),
        more("Sensing & turning costs",
             pct("genetics", "sense_share_pct", "Sensory share of basal cost (%)"),
             num("genetics", "turn_cost", "Turning cost (energy/s)")),
    ]),
    ("Food & diet", [
        basic("Supply",
              whole("food", "initial_count", "Starting food (items)", 10000),
              whole("food", "max_count", "Regrowth limit (items)", 10000),
              num("food", "regeneration_per_second", "Regrowth (items/s)"),
              on("diet", "enabled", "Digestion genes")),
        table("Foods", False, ("Algae", "Fruit", "Fungi", "Meat"),
              ("Energy per item (meat: per unit)", (
                  num("food", "energy_per_item", "Algae energy per item"),
                  num("food", "fruit_energy", "Fruit energy per item"),
                  num("food", "fungi_energy", "Fungi energy per item"),
                  num("food", "meat_energy", "Meat energy per unit"))),
              ("Share of new food (%)", (
                  "remainder",
                  pct("food", "fruit_percent", "Fruit share of new food (%)"),
                  pct("food", "fungi_percent", "Fungi share of new food (%)"),
                  None)),
              ("Founder digestion (%)", (
                  pct("diet", "algae_pct", "Founder algae digestion (%)"),
                  pct("diet", "fruit_pct", "Founder fruit digestion (%)"),
                  pct("diet", "fungi_pct", "Founder fungi digestion (%)"),
                  pct("genetics", "initial_meat_pct", "Founder meat digestion (%)")))),
        table("Food details", True, ("Algae", "Fruit", "Fungi", "Meat"),
              ("Own limit (items, 0 = none)", (
                  whole("food", "algae_max", "Algae limit (items, 0 = none)", 10000),
                  whole("food", "fruit_max", "Fruit limit (items, 0 = none)", 10000),
                  whole("food", "fungi_max", "Fungi limit (items, 0 = none)", 10000),
                  None)),
              ("In preferred habitat (%)", (
                  pct("terrain", "algae_bias_pct", "Algae placed in water (%)"),
                  pct("terrain", "fruit_bias_pct", "Fruit placed on higher land (%)"),
                  pct("terrain", "fungi_bias_pct", "Fungi placed on damp land (%)"),
                  None)),
              ("Digestion upkeep at 100% (energy/s)", (
                  Span(3, num("diet", "upkeep", "Plant and fungus digestion upkeep (energy/s each)")),
                  num("genetics", "meat_upkeep", "Meat digestion upkeep (energy/s)"))),
              ("Processing loss (%)", (
                  None, None, None,
                  pct("food", "meat_processing_pct", "Meat processing loss (%)")))),
        more("Fungi habitat",
             num("terrain", "fungi_moisture_range", "Fungi moisture range (units, 0 = off)", 200)),
        more("Digestion genetics",
             pct("diet", "spread_pct", "Founder digestion spread (% points)"),
             pct("diet", "mutation_pct", "Digestion mutation chance (%)"),
             pct("diet", "strength_pct", "Digestion mutation size (% points)")),
    ]),
    ("Predation", [
        basic("Predation", on("brain", "predation", "Predation")),
        table("Attack & armour", False, ("Jaws", "Armour"),
              ("Founder trait (%)", (
                  pct("genetics", "initial_attack_pct", "Founder jaw attack (%)"),
                  pct("genetics", "initial_armour_pct", "Founder armour (%)"))),
              ("Strength (×)", (
                  num("genetics", "jaw_damage", "Jaw damage multiplier (×)"),
                  num("genetics", "armour_strength", "Armour protection strength (×)", 100))),
              ("Upkeep at 100% (energy/s)", (
                  num("genetics", "jaw_upkeep", "Jaw upkeep (energy/s)"),
                  num("genetics", "armour_upkeep", "Armour upkeep (energy/s)")))),
        more("Strikes & healing",
             num("genetics", "strike_base", "Base strike cost (energy)"),
             num("genetics", "strike_extra", "Extra strike cost at 100% attack (energy)"),
             pct("genetics", "evasion_pct", "Evasion weight (%)", 200),
             num("genetics", "strike_delay", "Strike cooldown (s)", 60),
             num("genetics", "strike_range", "Strike range (×)", 10),
             num("genetics", "heal_rate", "Healing (% of full health/s)", 1)),
        more("Tissue & carcasses",
             num("food", "tissue_limit", "Maximum tissue at size 1 (energy)"),
             on("food", "mass_scaling", "Scale tissue limit by size²"),
             num("food", "tissue_growth", "Tissue growth limit (energy/s)"),
             pct("food", "recovery_pct", "Carcass recovery (%)"),
             num("food", "decay_base", "Carcass base decay (energy/s)"),
             pct("food", "decay_pct", "Carcass extra decay (%/s)")),
    ]),
    ("Body & genetics", [
        basic("Body genes",
              on("genetics", "enabled", "Body genes"),
              pct("genetics", "variation_pct", "Founder gene spread (%)"),
              pct("genetics", "mutation_pct", "Gene mutation chance (%)"),
              pct("genetics", "strength_pct", "Gene mutation size (SD, %)"),
              on("genetics", "shape_enabled", "Body shape"),
              on("genetics", "appendages", "Tails & fins"),
              on("genetics", "metabolism_enabled", "Heritable metabolism")),
        more("Gene limits",
             num("genetics", "minimum", "Minimum gene value (×)", 1),
             num("genetics", "maximum", "Maximum gene value (×)", 3)),
        more("Shape & metabolism",
             num("genetics", "shape_exponent", "Shape speed and turn exponent", 1),
             num("genetics", "water_shape_extra", "Extra water shape exponent", 1),
             num("genetics", "metabolic_speed_exponent", "Metabolism speed exponent", 1),
             num("genetics", "recovery_exponent", "Metabolism recovery exponent", 1)),
        more("Tail & fin effects",
             pct("genetics", "tail_boost_pct", "Full tail speed gain (%)"),
             pct("genetics", "tail_cost_pct", "Full tail effort cost (%)"),
             pct("genetics", "fin_turn_pct", "Full fin water turn gain (%)"),
             pct("genetics", "fin_saving_pct", "Full fin swim cost saving (%)", 75),
             pct("genetics", "fin_drag_pct", "Full fin drag (%)"),
             num("genetics", "fin_upkeep", "Full fin upkeep (energy/s)")),
        more("Agility, size & muscle trade-offs",
             num("genetics", "agility_power", "Agility turning exponent", 1),
             num("genetics", "agility_upkeep", "Agility upkeep at 1 (energy/s)"),
             num("genetics", "size_turn_power", "Size turning penalty exponent", 3),
             num("genetics", "size_basal_power", "Size basal cost exponent", 3),
             num("genetics", "muscle_turn_power", "Muscle turning boost exponent", 1),
             num("genetics", "muscle_effort_power", "Muscle movement cost exponent", 4)),
    ]),
    ("Brain & senses", [
        basic("Brain & sight",
              num("brain", "sensory_range", "Sight range (units)", 100000.0),
              num("brain", "field_of_vision_degrees", "Field of view (deg)", 360),
              whole("brain", "hidden_neurons", "Starting neurons", 512),
              num("evolution", "mutation_probability_per_weight", "Weight mutation chance (%)", 1),
              num("evolution", "mutation_strength", "Weight mutation size (SD)", 100)),
        more("Brain structure & inheritance",
             whole("brain", "min_neurons", "Minimum neurons", 512),
             whole("brain", "max_neurons", "Maximum neurons", 512),
             pct("brain", "add_neuron_pct", "Add neuron chance per birth (%)"),
             pct("brain", "remove_neuron_pct", "Remove neuron chance per birth (%)"),
             num("brain", "neuron_cost", "Cost per neuron (energy/s)"),
             pct("evolution", "unique_neuron_pct", "Inherit a unique neuron (%)")),
        more("Memory",
             on("brain", "sensory_memory", "Sensory memory"),
             on("brain", "recurrence", "Recurrent memory"),
             num("brain", "recognition_seconds", "Remember detected food (s)", 5)),
        more("Vision & contact",
             on("brain", "sector_vision", "Seven visual sectors"),
             pct("brain", "small_food_pct", "Algae sight range (% of sight)"),
             pct("brain", "food_cover_pct", "Food range loss in full cover (%)"),
             pct("brain", "motion_pct", "Still creature range loss (%)"),
             on("brain", "interactions", "Creature interactions"),
             on("brain", "touch_input", "Creature touch"),
             on("brain", "pain_input", "Pain from attacks")),
        table("Smell & vibration", True, ("Smell", "Vibration"),
              ("Sense enabled", (
                  on("brain", "smell", "Food and carrion smell"),
                  on("brain", "vibration", "Feel movement"))),
              ("Range on land (units)", (
                  num("brain", "smell_land", "Smell range on land (units)", 1000),
                  num("brain", "vibration_land", "Vibration range on land (units)", 1000))),
              ("Range in water (units)", (
                  num("brain", "smell_water", "Smell range in water (units)", 1000),
                  num("brain", "vibration_water", "Vibration range in water (units)", 1000))),
              ("Founder sensitivity (%)", (
                  pct("brain", "smell_initial_pct", "Founder smell sensitivity (%)"), None)),
              ("Cost at 100% (energy/s)", (
                  num("brain", "smell_cost", "Smell cost (energy/s)"), None))),
        more("Night vision",
             on("brain", "night_gene", "Heritable night vision"),
             pct("brain", "initial_night_pct", "Founder night vision (%)"),
             num("brain", "night_upkeep", "Night vision cost at 100% (energy/s)")),
    ]),
    ("Reproduction", [
        basic("Birth",
              num("evolution", "reproduction_energy_threshold", "Birth energy threshold at size 1"),
              num("evolution", "offspring_energy_fraction", "Offspring share of parents' mean energy (%)", 1),
              num("evolution", "minimum_mating_age_s", "Minimum mating age (s)", 100000),
              num("evolution", "cooldown_seconds", "Parent cooldown (s)", 100000),
              num("evolution", "mate_distance", "Mating distance (units)", 100000),
              pct("evolution", "instinct_pct", "Automatic mate steering (%)")),
        more("Willingness & compatibility",
             pct("evolution", "willingness_pct", "Minimum willingness (%)"),
             pct("evolution", "max_genetic_gap_pct", "Maximum genetic difference (%)"),
             on("evolution", "scent_compatibility", "Hide incompatible mate scent")),
        more("Mate scent",
             num("evolution", "scent_rate", "Scent release (units/s)", 10000),
             num("evolution", "scent_cost", "Energy per scent unit", 10000),
             num("evolution", "scent_diffusion", "Scent diffusion (units²/s)"),
             num("evolution", "scent_half_life", "Scent half-life (s)", 10),
             num("evolution", "scent_range", "Scent detection range (units)", 100000),
             num("evolution", "scent_sensitivity", "Scent detection sensitivity (×)", 100000),
             num("evolution", "scent_lifetime_s", "Scent pulse lifetime (s)", 60)),
        table("Mate steering limits", True, ("Energy (%)", "Oxygen (%)", "Fatigue", "Injury"),
              ("Steering off at", (
                  pct("evolution", "instinct_energy_low_pct", "Steering off below energy (% of capacity)"),
                  pct("evolution", "instinct_oxygen_low_pct", "Steering off below oxygen (%)"),
                  num("evolution", "instinct_fatigue_stop", "Steering off at fatigue", 10),
                  num("evolution", "instinct_injury_stop", "Steering off at recent damage", 100))),
              ("Full strength boundary", (
                  pct("evolution", "instinct_energy_full_pct", "Full steering above energy (% of capacity)"),
                  pct("evolution", "instinct_oxygen_full_pct", "Full steering above oxygen (%)"),
                  num("evolution", "instinct_fatigue_start", "Steering fades above fatigue", 10),
                  None)),
              ("Memory half-life (s)", (
                  None, None, None,
                  num("evolution", "injury_half_life_s", "Injury memory half-life (s)", 3600)))),
    ]),
    ("Sleep & shelter", [
        basic("Sleep & shelter",
              on("brain", "sleep", "Sleep"),
              on("brain", "shelter", "Shelter"),
              num("brain", "sleep_entry", "Fall asleep above (% output)", 1),
              num("brain", "sleep_wake", "Wake below (% output)", 1),
              num("brain", "fatigue_seconds", "Activity to reach fatigue 1 (s)", 100000),
              num("brain", "recovery_seconds", "Sleep to recover fatigue 1 (s)", 100000)),
        more("Sleep levels",
             num("brain", "sleep_fatigue_bias", "Fatigue lowers sleep entry by (%)", 1),
             num("brain", "min_sleep_seconds", "Minimum sleep (s)", 600),
             pct("brain", "sleep_basal_pct", "Sleeping basal cost (% of awake)")),
        more("Waking",
             on("brain", "wake_damage", "Wake on damage"),
             on("brain", "wake_contact", "Wake on new contact"),
             num("brain", "wake_vibration", "Vibration that wakes (%, 100 = never)", 1),
             pct("brain", "sleep_vibration_pct", "Vibration felt while asleep (%)"),
             pct("brain", "wake_oxygen_pct", "Wake below oxygen (%)"),
             pct("brain", "resume_oxygen_pct", "Sleep again above oxygen (%)"),
             num("brain", "resleep_seconds", "Resleep cooldown (s)", 600),
             pct("brain", "sleeping_damage_pct", "Damage while asleep (%)", 500)),
        more("Shelter effects",
             pct("brain", "shelter_recovery_pct", "Faster recovery in cover (+%)", 500),
             pct("brain", "shelter_energy_pct", "Lower sleeping cost in cover (%)"),
             pct("brain", "sleep_concealment_pct", "Extra sleeper concealment (%)")),
        more("Fatigue",
             num("brain", "rest_fatigue_rate", "Standing still fatigue rate (×)", 10),
             num("brain", "normal_effort", "Normal effort (%)", 0.99),
             num("brain", "max_fatigue_rate", "Full effort fatigue rate (×)", 10),
             num("brain", "turn_exertion", "Turning share of effort (%)", 1),
             num("brain", "strike_fatigue_seconds", "Fatigue per strike (s)", 100),
             num("brain", "fatigue_limit", "Fatigue limit", 10)),
        more("Exhaustion",
             num("brain", "exhaustion_onset", "Penalties start at fatigue", 10),
             num("brain", "exhaustion_full", "Penalties full at fatigue", 10),
             num("brain", "exhaustion_exponent", "Penalty curve exponent", 10)),
        table("Exhaustion penalties", True, ("Speed −", "Turning −", "Basal +", "Oxygen +", "Movement +"),
              ("Loss or extra when full (%)", (
                  pct("brain", "exhaustion_speed_pct", "Exhausted speed loss (%)", 95),
                  pct("brain", "exhaustion_turn_pct", "Exhausted turning loss (%)", 95),
                  pct("brain", "exhaustion_basal_pct", "Exhausted extra basal cost (%)", 500),
                  pct("brain", "exhaustion_oxygen_pct", "Exhausted extra oxygen demand (%)", 500),
                  pct("brain", "exhaustion_move_pct", "Exhausted extra movement cost (%)", 500)))),
    ]),
    ("Climate", [
        basic("Cycles",
              on("terrain", "day_night", "Day / night"),
              whole("terrain", "day_seconds", "Day length (s)", 1000000),
              on("terrain", "seasons", "Seasons"),
              whole("terrain", "season_days", "Days per season", 10000),
              on("terrain", "temperature", "Temperature")),
        table("Temperature swing (±°C)", False, ("Land", "Water"),
              ("Daily", (
                  num("terrain", "land_swing", "Daily land swing (±°C)", 30),
                  num("terrain", "water_swing", "Daily water swing (±°C)", 30))),
              ("Seasonal", (
                  num("terrain", "annual_land", "Seasonal land swing (±°C)", 30),
                  num("terrain", "annual_water", "Seasonal water swing (±°C)", 30)))),
        more("Light & food through the year",
             pct("terrain", "night_vision_pct", "Night sight range (% of day)"),
             num("terrain", "daylight_swing", "Daylight shift (±h)", 4),
             pct("terrain", "seasonal_food_pct", "Seasonal food supply (±%)")),
    ]),
    ("Respiration", [
        basic("Respiration",
              on("terrain", "respiration", "Respiration"),
              pct("terrain", "respiratory_swing_pct", "Basal cost swing with breathing fit (±%)", 50)),
    ]),
    ("Simulation", [
        basic("Run",
              whole("world", "random_seed", "Random seed", 999999999),
              num("display", "simulation_speed", "Starting speed (×)", 40)),
        more("Timing", whole("world", "ticks_per_second", "Ticks per simulated second", 1000)),
    ]),
    ("Reports", [
        basic("CSV recording",
              on("evolution", "csv_auto", "Start CSV automatically"),
              whole("evolution", "csv_interval", "CSV interval (simulated s)", 86400)),
        more("Species detection",
             whole("evolution", "confirmation_generations", "Generations to confirm a species", 1000)),
    ]),
]


def cells(group):
    """(row caption, column caption, field) for each field of a group, in screen order."""
    if group.columns is None:
        yield from (('', '', field) for field in group.rows)
        return
    for caption, row in group.rows:
        column = 0
        for cell in row:
            span = cell.width if isinstance(cell, Span) else 1
            if cell is not None and not isinstance(cell, str):
                names = ' '.join(group.columns[column:column+span])
                yield caption, names, cell.field if isinstance(cell, Span) else cell
            column += span
