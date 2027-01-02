# Settings reference

Generated from `configuration.load()`, `graphics/setting_layout.py` (places, labels, upper bounds) and
`simulation/interventions.fields()` (live-editable keys, for a world with every feature on).

- **Default** is the factory value: `factory.toml` plus module defaults. "Save as default" writes the
  git-ignored `personal_defaults.toml`, which is used at launch instead and may differ.
- **Live**: `yes` changes existing creatures or conditions in a running world; `offspring` can also be changed
  in a running world but acts only on later births; blank needs a new world. A live key stays locked while its
  feature is off in that world. Each applied change is recorded in the save (time, key, old and new value).
- "Max" is the editor upper bound in the units shown on screen. A dagger (†) marks a fraction: the file stores
  0–1 and the editor shows %. Simulation code applies the constraints listed in MECHANICS.md.

## [world]

| Key | Default | Editor place: label | Max | Live |
|---|---|---|---|---|
| `width` | 1400 | World › Size & map: World width (units) | 6000 |  |
| `height` | 1000 | World › Size & map: World height (units) | 6000 |  |
| `ticks_per_second` | 30 | Simulation › Timing (advanced): Ticks per simulated second | 1000 |  |
| `random_seed` | 42 | Simulation › Run: Random seed | 999999999 |  |

## [food]

| Key | Default | Editor place: label | Max | Live |
|---|---|---|---|---|
| `meat_energy` | 1.0 | Food & diet › Foods: Meat energy per unit | 1000000 | yes |
| `meat_processing_pct` | 0.0 | Food & diet › Food details (advanced): Meat processing loss (%) | 100 | yes |
| `recovery_pct` | 80.0 | Predation › Tissue & carcasses (advanced): Carcass recovery (%) | 100 | yes |
| `tissue_limit` | 15.0 | Predation › Tissue & carcasses (advanced): Maximum tissue at size 1 (energy) | 1000000 | yes |
| `tissue_growth` | 0.08 | Predation › Tissue & carcasses (advanced): Tissue growth limit (energy/s) | 1000000 | yes |
| `decay_base` | 0.08 | Predation › Tissue & carcasses (advanced): Carcass base decay (energy/s) | 1000000 | yes |
| `decay_pct` | 1.5 | Predation › Tissue & carcasses (advanced): Carcass extra decay (%/s) | 100 | yes |
| `mass_scaling` | 1 | Predation › Tissue & carcasses (advanced): Scale tissue limit by size² | 1 | yes |
| `fruit_percent` | 25.0 | Food & diet › Foods: Fruit share of new food (%) | 100 | yes |
| `fungi_percent` | 25.0 | Food & diet › Foods: Fungi share of new food (%) | 100 | yes |
| `fruit_energy` | 25.0 | Food & diet › Foods: Fruit energy per item | 1000000 | yes |
| `fungi_energy` | 20.0 | Food & diet › Foods: Fungi energy per item | 1000000 | yes |
| `initial_count` | 500 | Food & diet › Supply: Starting food (items) | 10000 |  |
| `max_count` | 300 | Food & diet › Supply: Regrowth limit (items) | 10000 | yes |
| `algae_max` | 0 | Food & diet › Food details (advanced): Algae limit (items, 0 = none) | 10000 | yes |
| `fruit_max` | 0 | Food & diet › Food details (advanced): Fruit limit (items, 0 = none) | 10000 | yes |
| `fungi_max` | 0 | Food & diet › Food details (advanced): Fungi limit (items, 0 = none) | 10000 | yes |
| `regeneration_per_second` | 25.0 | Food & diet › Supply: Regrowth (items/s) | 1000000 | yes |
| `energy_per_item` | 15.0 | Food & diet › Foods: Algae energy per item | 1000000 | yes |

## [organisms]

| Key | Default | Editor place: label | Max | Live |
|---|---|---|---|---|
| `initial_population` | 300 | Population & energy › Population: Initial population | 5000 |  |
| `initial_energy` | 300.0 | Population & energy › Population: Starting energy at size 1 | 1000000 |  |
| `max_energy` | 300.0 | Population & energy › Population: Energy capacity at size 1 | 1000000 |  |
| `max_speed` | 60.0 | Population & energy › Movement & reach (advanced): Base speed limit (units/s) | 100000 | yes |
| `max_turn_degrees_per_second` | 180.0 | Population & energy › Movement & reach (advanced): Maximum turn rate (deg/s) | 100000 | yes |
| `basal_energy_per_second` | 0.3 | Population & energy › Energy costs: Basal cost (energy/s) | 1000000 | yes |
| `extra_energy_per_second_at_max_speed` | 0.6 | Population & energy › Energy costs: Full thrust cost (energy/s) | 1000000 | yes |
| `feeding_radius` | 7.0 | Population & energy › Movement & reach (advanced): Feeding radius (units) | 100000 | yes |

## [brain]

| Key | Default | Editor place: label | Max | Live |
|---|---|---|---|---|
| `sleep_entry` | 0.65 † | Sleep & shelter › Sleep & shelter: Fall asleep above (% output) | 100 | yes |
| `sleep_wake` | 0.55 † | Sleep & shelter › Sleep & shelter: Wake below (% output) | 100 | yes |
| `sleep_fatigue_bias` | 0.08 † | Sleep & shelter › Sleep levels (advanced): Fatigue lowers sleep entry by (%) | 100 | yes |
| `min_sleep_seconds` | 5.0 | Sleep & shelter › Sleep levels (advanced): Minimum sleep (s) | 600 | yes |
| `sleep_basal_pct` | 45.0 | Sleep & shelter › Sleep levels (advanced): Sleeping basal cost (% of awake) | 100 | yes |
| `wake_damage` | 1 | Sleep & shelter › Waking (advanced): Wake on damage | 1 | yes |
| `wake_contact` | 1 | Sleep & shelter › Waking (advanced): Wake on new contact | 1 | yes |
| `wake_vibration` | 0.3 † | Sleep & shelter › Waking (advanced): Vibration that wakes (%, 100 = never) | 100 | yes |
| `sleep_vibration_pct` | 50.0 | Sleep & shelter › Waking (advanced): Vibration felt while asleep (%) | 100 | yes |
| `wake_oxygen_pct` | 25.0 | Sleep & shelter › Waking (advanced): Wake below oxygen (%) | 100 | yes |
| `resume_oxygen_pct` | 35.0 | Sleep & shelter › Waking (advanced): Sleep again above oxygen (%) | 100 | yes |
| `resleep_seconds` | 2.0 | Sleep & shelter › Waking (advanced): Resleep cooldown (s) | 600 | yes |
| `sleeping_damage_pct` | 100.0 | Sleep & shelter › Waking (advanced): Damage while asleep (%) | 500 | yes |
| `fatigue_seconds` | 300.0 | Sleep & shelter › Sleep & shelter: Activity to reach fatigue 1 (s) | 100000 | yes |
| `recovery_seconds` | 35.0 | Sleep & shelter › Sleep & shelter: Sleep to recover fatigue 1 (s) | 100000 | yes |
| `rest_fatigue_rate` | 0.25 | Sleep & shelter › Fatigue (advanced): Standing still fatigue rate (×) | 10 | yes |
| `normal_effort` | 0.5 † | Sleep & shelter › Fatigue (advanced): Normal effort (%) | 99 | yes |
| `max_fatigue_rate` | 2.0 | Sleep & shelter › Fatigue (advanced): Full effort fatigue rate (×) | 10 | yes |
| `turn_exertion` | 0.25 † | Sleep & shelter › Fatigue (advanced): Turning share of effort (%) | 100 | yes |
| `strike_fatigue_seconds` | 0.6 | Sleep & shelter › Fatigue (advanced): Fatigue per strike (s) | 100 | yes |
| `fatigue_limit` | 2.0 | Sleep & shelter › Fatigue (advanced): Fatigue limit | 10 | yes |
| `exhaustion_onset` | 0.5 | Sleep & shelter › Exhaustion (advanced): Penalties start at fatigue | 10 | yes |
| `exhaustion_full` | 1.5 | Sleep & shelter › Exhaustion (advanced): Penalties full at fatigue | 10 | yes |
| `exhaustion_exponent` | 2.0 | Sleep & shelter › Exhaustion (advanced): Penalty curve exponent | 10 | yes |
| `exhaustion_speed_pct` | 15.0 | Sleep & shelter › Exhaustion penalties (advanced): Exhausted speed loss (%) | 95 | yes |
| `exhaustion_turn_pct` | 15.0 | Sleep & shelter › Exhaustion penalties (advanced): Exhausted turning loss (%) | 95 | yes |
| `exhaustion_basal_pct` | 15.0 | Sleep & shelter › Exhaustion penalties (advanced): Exhausted extra basal cost (%) | 500 | yes |
| `exhaustion_oxygen_pct` | 15.0 | Sleep & shelter › Exhaustion penalties (advanced): Exhausted extra oxygen demand (%) | 500 | yes |
| `exhaustion_move_pct` | 0.0 | Sleep & shelter › Exhaustion penalties (advanced): Exhausted extra movement cost (%) | 500 | yes |
| `shelter_recovery_pct` | 50.0 | Sleep & shelter › Shelter effects (advanced): Faster recovery in cover (+%) | 500 | yes |
| `shelter_energy_pct` | 20.0 | Sleep & shelter › Shelter effects (advanced): Lower sleeping cost in cover (%) | 100 | yes |
| `sleep_concealment_pct` | 0.0 | Sleep & shelter › Shelter effects (advanced): Extra sleeper concealment (%) | 100 | yes |
| `vibration` | 1 | Brain & senses › Smell & vibration (advanced): Feel movement | 1 |  |
| `vibration_land` | 20.0 | Brain & senses › Smell & vibration (advanced): Vibration range on land (units) | 1000 | yes |
| `vibration_water` | 40.0 | Brain & senses › Smell & vibration (advanced): Vibration range in water (units) | 1000 | yes |
| `smell` | 1 | Brain & senses › Smell & vibration (advanced): Food and carrion smell | 1 |  |
| `smell_land` | 45.0 | Brain & senses › Smell & vibration (advanced): Smell range on land (units) | 1000 | yes |
| `smell_water` | 65.0 | Brain & senses › Smell & vibration (advanced): Smell range in water (units) | 1000 | yes |
| `smell_initial_pct` | 40.0 | Brain & senses › Smell & vibration (advanced): Founder smell sensitivity (%) | 100 |  |
| `smell_cost` | 0.08 | Brain & senses › Smell & vibration (advanced): Smell cost (energy/s) | 1000000 | yes |
| `pain_input` | 1 | Brain & senses › Vision & contact (advanced): Pain from attacks | 1 |  |
| `touch_input` | 1 | Brain & senses › Vision & contact (advanced): Creature touch | 1 |  |
| `night_gene` | 1 | Brain & senses › Night vision (advanced): Heritable night vision | 1 |  |
| `initial_night_pct` | 5.0 | Brain & senses › Night vision (advanced): Founder night vision (%) | 100 |  |
| `night_upkeep` | 0.08 | Brain & senses › Night vision (advanced): Night vision cost at 100% (energy/s) | 1000000 | yes |
| `sector_vision` | 1 | Brain & senses › Vision & contact (advanced): Seven visual sectors | 1 |  |
| `small_food_pct` | 75.0 | Brain & senses › Vision & contact (advanced): Algae sight range (% of sight) | 100 | yes |
| `food_cover_pct` | 35.0 | Brain & senses › Vision & contact (advanced): Food range loss in full cover (%) | 100 | yes |
| `motion_pct` | 25.0 | Brain & senses › Vision & contact (advanced): Still creature range loss (%) | 100 | yes |
| `recognition_seconds` | 1.0 | Brain & senses › Memory (advanced): Remember detected food (s) | 5 | yes |
| `sensory_memory` | 1 | Brain & senses › Memory (advanced): Sensory memory | 1 |  |
| `recurrence` | 1 | Brain & senses › Memory (advanced): Recurrent memory | 1 |  |
| `predation` | 1 | Predation › Predation: Predation | 1 |  |
| `sleep` | 1 | Sleep & shelter › Sleep & shelter: Sleep | 1 |  |
| `shelter` | 1 | Sleep & shelter › Sleep & shelter: Shelter | 1 |  |
| `interactions` | 1 | Brain & senses › Vision & contact (advanced): Creature interactions | 1 |  |
| `min_neurons` | 4 | Brain & senses › Brain structure & inheritance (advanced): Minimum neurons | 512 |  |
| `max_neurons` | 24 | Brain & senses › Brain structure & inheritance (advanced): Maximum neurons | 512 |  |
| `add_neuron_pct` | 2.0 | Brain & senses › Brain structure & inheritance (advanced): Add neuron chance per birth (%) | 100 | offspring |
| `remove_neuron_pct` | 2.0 | Brain & senses › Brain structure & inheritance (advanced): Remove neuron chance per birth (%) | 100 | offspring |
| `neuron_cost` | 0.0025 | Brain & senses › Brain structure & inheritance (advanced): Cost per neuron (energy/s) | 1000000 | yes |
| `sensory_range` | 110.0 | Brain & senses › Brain & sight: Sight range (units) | 100000 | yes |
| `field_of_vision_degrees` | 180.0 | Brain & senses › Brain & sight: Field of view (deg) | 360 | yes |
| `hidden_neurons` | 18 | Brain & senses › Brain & sight: Starting neurons | 512 |  |

## [evolution]

| Key | Default | Editor place: label | Max | Live |
|---|---|---|---|---|
| `minimum_mating_age_s` | 200.0 | Reproduction › Birth: Minimum mating age (s) | 100000 | yes |
| `csv_auto` | 1 | Reports › CSV recording: Start CSV automatically | 1 |  |
| `csv_interval` | 30 | Reports › CSV recording: CSV interval (simulated s) | 86400 | yes |
| `confirmation_generations` | 3 | Reports › Species detection (advanced): Generations to confirm a species | 1000 |  |
| `unique_neuron_pct` | 50.0 | Brain & senses › Brain structure & inheritance (advanced): Inherit a unique neuron (%) | 100 | offspring |
| `willingness_pct` | 40.0 | Reproduction › Willingness & compatibility (advanced): Minimum willingness (%) | 100 | yes |
| `mate_distance` | 12.0 | Reproduction › Birth: Mating distance (units) | 100000 | yes |
| `cooldown_seconds` | 30.0 | Reproduction › Birth: Parent cooldown (s) | 100000 | yes |
| `max_genetic_gap_pct` | 25.0 | Reproduction › Willingness & compatibility (advanced): Maximum genetic difference (%) | 100 |  |
| `scent_rate` | 2.0 | Reproduction › Mate scent (advanced): Scent release (units/s) | 10000 | yes |
| `scent_cost` | 0.04 | Reproduction › Mate scent (advanced): Energy per scent unit | 10000 | yes |
| `scent_diffusion` | 2000.0 | Reproduction › Mate scent (advanced): Scent diffusion (units²/s) | 1000000 | yes |
| `scent_half_life` | 2.0 | Reproduction › Mate scent (advanced): Scent half-life (s) | 10 | yes |
| `scent_range` | 300.0 | Reproduction › Mate scent (advanced): Scent detection range (units) | 100000 | yes |
| `scent_sensitivity` | 200.0 | Reproduction › Mate scent (advanced): Scent detection sensitivity (×) | 100000 | yes |
| `instinct_pct` | 50.0 | Reproduction › Birth: Automatic mate steering (%) | 100 | yes |
| `scent_lifetime_s` | 2.0 | Reproduction › Mate scent (advanced): Scent pulse lifetime (s) | 60 | yes |
| `scent_compatibility` | 1 | Reproduction › Willingness & compatibility (advanced): Hide incompatible mate scent | 1 | yes |
| `instinct_energy_low_pct` | 25.0 | Reproduction › Mate steering limits (advanced): Steering off below energy (% of capacity) | 100 | yes |
| `instinct_energy_full_pct` | 45.0 | Reproduction › Mate steering limits (advanced): Full steering above energy (% of capacity) | 100 | yes |
| `instinct_oxygen_low_pct` | 25.0 | Reproduction › Mate steering limits (advanced): Steering off below oxygen (%) | 100 | yes |
| `instinct_oxygen_full_pct` | 50.0 | Reproduction › Mate steering limits (advanced): Full steering above oxygen (%) | 100 | yes |
| `instinct_fatigue_start` | 1.5 | Reproduction › Mate steering limits (advanced): Steering fades above fatigue | 10 | yes |
| `instinct_fatigue_stop` | 2.0 | Reproduction › Mate steering limits (advanced): Steering off at fatigue | 10 | yes |
| `instinct_injury_stop` | 0.5 | Reproduction › Mate steering limits (advanced): Steering off at recent damage | 100 | yes |
| `injury_half_life_s` | 5.0 | Reproduction › Mate steering limits (advanced): Injury memory half-life (s) | 3600 | yes |
| `reproduction_energy_threshold` | 120.0 | Reproduction › Birth: Birth energy threshold at size 1 | 1000000 | yes |
| `offspring_energy_fraction` | 0.5 † | Reproduction › Birth: Offspring share of parents' mean energy (%) | 100 | offspring |
| `mutation_probability_per_weight` | 0.05 † | Brain & senses › Brain & sight: Weight mutation chance (%) | 100 | offspring |
| `mutation_strength` | 0.1 | Brain & senses › Brain & sight: Weight mutation size (SD) | 100 | offspring |

## [display]

| Key | Default | Editor place: label | Max | Live |
|---|---|---|---|---|
| `max_fps` | 60 | not in the editor |  |  |
| `simulation_speed` | 1.0 | Simulation › Run: Starting speed (×) | 40 |  |

## [genetics]

| Key | Default | Editor place: label | Max | Live |
|---|---|---|---|---|
| `evasion_pct` | 32.0 | Predation › Strikes & healing (advanced): Evasion weight (%) | 200 | yes |
| `strike_delay` | 0.6 | Predation › Strikes & healing (advanced): Strike cooldown (s) | 60 | yes |
| `strike_range` | 1.0 | Predation › Strikes & healing (advanced): Strike range (×) | 10 | yes |
| `heal_rate` | 0.006 † | Predation › Strikes & healing (advanced): Healing (% of full health/s) | 100 | yes |
| `agility_power` | 1.0 | Body & genetics › Agility, size & muscle trade-offs (advanced): Agility turning exponent | 1 | yes |
| `size_turn_power` | 1.0 | Body & genetics › Agility, size & muscle trade-offs (advanced): Size turning penalty exponent | 3 | yes |
| `muscle_turn_power` | 0.0 | Body & genetics › Agility, size & muscle trade-offs (advanced): Muscle turning boost exponent | 1 | yes |
| `water_shape_extra` | 0.0 | Body & genetics › Shape & metabolism (advanced): Extra water shape exponent | 1 | yes |
| `agility_upkeep` | 0.1 | Body & genetics › Agility, size & muscle trade-offs (advanced): Agility upkeep at 1 (energy/s) | 1000000 | yes |
| `size_basal_power` | 1.5 | Body & genetics › Agility, size & muscle trade-offs (advanced): Size basal cost exponent | 3 | yes |
| `muscle_effort_power` | 2.0 | Body & genetics › Agility, size & muscle trade-offs (advanced): Muscle movement cost exponent | 4 | yes |
| `fin_saving_pct` | 40.0 | Body & genetics › Tail & fin effects (advanced): Full fin swim cost saving (%) | 75 | yes |
| `metabolism_enabled` | 1 | Body & genetics › Body genes: Heritable metabolism | 1 |  |
| `metabolic_speed_exponent` | 0.5 | Body & genetics › Shape & metabolism (advanced): Metabolism speed exponent | 1 | yes |
| `recovery_exponent` | 0.5 | Body & genetics › Shape & metabolism (advanced): Metabolism recovery exponent | 1 | yes |
| `shape_enabled` | 1 | Body & genetics › Body genes: Body shape | 1 |  |
| `shape_exponent` | 0.2 | Body & genetics › Shape & metabolism (advanced): Shape speed and turn exponent | 1 | yes |
| `initial_armour_pct` | 18.0 | Predation › Attack & armour: Founder armour (%) | 100 |  |
| `armour_strength` | 2.0 | Predation › Attack & armour: Armour protection strength (×) | 100 | yes |
| `armour_upkeep` | 0.15 | Predation › Attack & armour: Armour upkeep (energy/s) | 1000000 | yes |
| `appendages` | 1 | Body & genetics › Body genes: Tails & fins | 1 |  |
| `tail_boost_pct` | 40.0 | Body & genetics › Tail & fin effects (advanced): Full tail speed gain (%) | 100 | yes |
| `tail_cost_pct` | 20.0 | Body & genetics › Tail & fin effects (advanced): Full tail effort cost (%) | 100 | yes |
| `fin_turn_pct` | 60.0 | Body & genetics › Tail & fin effects (advanced): Full fin water turn gain (%) | 100 | yes |
| `fin_drag_pct` | 3.0 | Body & genetics › Tail & fin effects (advanced): Full fin drag (%) | 100 | yes |
| `fin_upkeep` | 0.02 | Body & genetics › Tail & fin effects (advanced): Full fin upkeep (energy/s) | 1000000 | yes |
| `initial_attack_pct` | 24.0 | Predation › Attack & armour: Founder jaw attack (%) | 100 |  |
| `initial_meat_pct` | 30.0 | Food & diet › Foods: Founder meat digestion (%) | 100 |  |
| `jaw_damage` | 2.0 | Predation › Attack & armour: Jaw damage multiplier (×) | 1000000 | yes |
| `strike_base` | 0.6 | Predation › Strikes & healing (advanced): Base strike cost (energy) | 1000000 | yes |
| `strike_extra` | 1.6 | Predation › Strikes & healing (advanced): Extra strike cost at 100% attack (energy) | 1000000 | yes |
| `jaw_upkeep` | 0.12 | Predation › Attack & armour: Jaw upkeep (energy/s) | 1000000 | yes |
| `meat_upkeep` | 0.12 | Food & diet › Food details (advanced): Meat digestion upkeep (energy/s) | 1000000 | yes |
| `enabled` | 1 | Body & genetics › Body genes: Body genes | 1 |  |
| `variation_pct` | 10.0 | Body & genetics › Body genes: Founder gene spread (%) | 100 |  |
| `mutation_pct` | 10.0 | Body & genetics › Body genes: Gene mutation chance (%) | 100 | offspring |
| `strength_pct` | 5.0 | Body & genetics › Body genes: Gene mutation size (SD, %) | 100 | offspring |
| `minimum` | 0.5 | Body & genetics › Gene limits (advanced): Minimum gene value (×) | 1 |  |
| `maximum` | 2.0 | Body & genetics › Gene limits (advanced): Maximum gene value (×) | 3 |  |
| `sense_share_pct` | 11.0 | Population & energy › Sensing & turning costs (advanced): Sensory share of basal cost (%) | 100 | yes |
| `turn_cost` | 0.05 | Population & energy › Sensing & turning costs (advanced): Turning cost (energy/s) | 1000000 | yes |

## [diet]

| Key | Default | Editor place: label | Max | Live |
|---|---|---|---|---|
| `enabled` | 1 | Food & diet › Supply: Digestion genes | 1 |  |
| `algae_pct` | 80.0 | Food & diet › Foods: Founder algae digestion (%) | 100 |  |
| `fruit_pct` | 80.0 | Food & diet › Foods: Founder fruit digestion (%) | 100 |  |
| `fungi_pct` | 80.0 | Food & diet › Foods: Founder fungi digestion (%) | 100 |  |
| `spread_pct` | 10.0 | Food & diet › Digestion genetics (advanced): Founder digestion spread (% points) | 100 |  |
| `mutation_pct` | 10.0 | Food & diet › Digestion genetics (advanced): Digestion mutation chance (%) | 100 | offspring |
| `strength_pct` | 5.0 | Food & diet › Digestion genetics (advanced): Digestion mutation size (% points) | 100 | offspring |
| `upkeep` | 0.18 | Food & diet › Food details (advanced): Plant and fungus digestion upkeep (energy/s each) | 1000000 | yes |

## [terrain]

| Key | Default | Editor place: label | Max | Live |
|---|---|---|---|---|
| `respiratory_swing_pct` | 17.0 | Respiration › Respiration: Basal cost swing with breathing fit (±%) | 50 | yes |
| `enabled` | 1 | World › Size & map: Terrain | 1 |  |
| `seed` | 42 | World › Size & map: Map seed | 999999999 |  |
| `water_pct` | 45.0 | World › Size & map: Water cover (%) | 100 |  |
| `feature_size` | 250.0 | World › Map detail (advanced): Terrain feature size (units) | 6000 |  |
| `algae_bias_pct` | 90.0 | Food & diet › Food details (advanced): Algae placed in water (%) | 100 |  |
| `fruit_bias_pct` | 90.0 | Food & diet › Food details (advanced): Fruit placed on higher land (%) | 100 |  |
| `fungi_bias_pct` | 90.0 | Food & diet › Food details (advanced): Fungi placed on damp land (%) | 100 |  |
| `fungi_moisture_range` | 0.0 | Food & diet › Fungi habitat (advanced): Fungi moisture range (units, 0 = off) | 200 |  |
| `movement` | 1 | World › Map detail (advanced): Terrain movement | 1 |  |
| `respiration` | 1 | Respiration › Respiration: Respiration | 1 |  |
| `temperature` | 1 | Climate › Cycles: Temperature | 1 |  |
| `day_night` | 1 | Climate › Cycles: Day / night | 1 |  |
| `day_seconds` | 600 | Climate › Cycles: Day length (s) | 1000000 | yes |
| `night_vision_pct` | 10.0 | Climate › Light & food through the year (advanced): Night sight range (% of day) | 100 | yes |
| `land_swing` | 5.0 | Climate › Temperature swing (±°C): Daily land swing (±°C) | 30 | yes |
| `water_swing` | 1.5 | Climate › Temperature swing (±°C): Daily water swing (±°C) | 30 | yes |
| `seasons` | 1 | Climate › Cycles: Seasons | 1 |  |
| `season_days` | 10 | Climate › Cycles: Days per season | 10000 | yes |
| `daylight_swing` | 3.0 | Climate › Light & food through the year (advanced): Daylight shift (±h) | 4 | yes |
| `annual_land` | 8.0 | Climate › Temperature swing (±°C): Seasonal land swing (±°C) | 30 | yes |
| `annual_water` | 3.0 | Climate › Temperature swing (±°C): Seasonal water swing (±°C) | 30 | yes |
| `seasonal_food_pct` | 30.0 | Climate › Light & food through the year (advanced): Seasonal food supply (±%) | 100 | yes |
