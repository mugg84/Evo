# Settings reference

Generated from the code at commit `b6cd7cc` by reading `configuration.load()`, `graphics/settings.py` (labels and
upper bounds) and `simulation/interventions.fields()` (live-editable keys, for a world with every feature on).
Sessions 5A to 5C changed no setting. Report summaries need none: every finished report gets one
([REPORTING.md](REPORTING.md)); `csv_auto` and `csv_interval` only control CSV recording.

- **Saved** is the effective value from `config.toml` at this commit, including module defaults for missing keys. "Save as default" in the app rewrites it, so it can differ on another machine.
- **Factory** is the effective value from `factory.toml` plus module defaults.
- **Live** means it can be changed in a running world; everything else needs a new world. The settings editor marks these
  blue for the current world, and hovering a field shows its explanation (`graphics/tooltips.py`).
- "—" means the key is not present in that layer. "Max" is the editor upper bound; simulation code applies the constraints listed in MECHANICS.md.

## [world]

| Key | Saved | Factory | Settings page: label | Max | Live |
|---|---|---|---|---|---|
| `width` | 1400 | 1200 | Habitat: World width | 6000 |  |
| `height` | 1000 | 800 | Habitat: World height | 6000 |  |
| `ticks_per_second` | 30 | 30 | Simulation: Ticks / second | 1000 |  |
| `random_seed` | 42 | 42 | Simulation: Random seed | 999999999 |  |

## [food]

| Key | Saved | Factory | Settings page: label | Max | Live |
|---|---|---|---|---|---|
| `meat_energy` | 1.0 | 1.0 | Food: Meat energy per unit | 1000000.0 | yes |
| `meat_processing_pct` | 0.0 | 0.0 | Food: Processing loss (%) | 100 | yes |
| `recovery_pct` | 80.0 | 80.0 | Predation: Carcass recovery (%) | 100 | yes |
| `tissue_limit` | 15.0 | 12.0 | Predation: Maximum tissue at size 1 | 1000000.0 |  |
| `tissue_growth` | 0.08 | 0.08 | Predation: Max growth / s | 1000000.0 | yes |
| `decay_base` | 0.08 | 0.08 | Predation: Base decay / s | 1000000.0 | yes |
| `decay_pct` | 1.5 | 1.5 | Predation: Extra decay (% / s) | 100 | yes |
| `mass_scaling` | 1 | 1 | Predation: Scale cap by size² | 1 |  |
| `fruit_percent` | 25.0 | 0.0 | Food: Fruit spawn (%) | 100 | yes |
| `fungi_percent` | 25.0 | 0.0 | Food: Fungi spawn (%) | 100 | yes |
| `fruit_energy` | 25.0 | 45.0 | Food: Fruit energy | 1000000.0 | yes |
| `fungi_energy` | 20.0 | 15.0 | Food: Fungi energy | 1000000.0 | yes |
| `initial_count` | 500 | 300 | Food: Initial food | 10000 |  |
| `max_count` | 300 | 500 | Food: Regeneration limit | 10000 | yes |
| `algae_max` | 0 | 0 | Food: Algae limit (0 = none) | 10000 | yes |
| `fruit_max` | 0 | 0 | Food: Fruit limit (0 = none) | 10000 | yes |
| `fungi_max` | 0 | 0 | Food: Fungi limit (0 = none) | 10000 | yes |
| `regeneration_per_second` | 25.0 | 10.0 | Food: New food per second | 1000000.0 | yes |
| `energy_per_item` | 15.0 | 30.0 | Food: Algae energy | 1000000.0 | yes |

## [organisms]

| Key | Saved | Factory | Settings page: label | Max | Live |
|---|---|---|---|---|---|
| `initial_population` | 300 | 100 | Simulation: Initial population | 5000 |  |
| `initial_energy` | 300.0 | 100.0 | Simulation: Initial energy at size 1 | 1000000.0 |  |
| `max_energy` | 300.0 | 200.0 | Simulation: Base energy cap | 1000000.0 |  |
| `max_speed` | 60.0 | 60.0 | Simulation: Base speed limit | 100000.0 |  |
| `max_turn_degrees_per_second` | 180.0 | 180.0 | Simulation: Max turn (deg/s) | 100000.0 |  |
| `basal_energy_per_second` | 0.3 | 1.0 | Simulation: Basal cost / s | 1000000.0 | yes |
| `extra_energy_per_second_at_max_speed` | 0.6 | 2.0 | Simulation: Extra at max speed / s | 1000000.0 | yes |
| `feeding_radius` | 7.0 | 5.0 | Simulation: Feeding radius | 100000.0 | yes |

## [brain]

| Key | Saved | Factory | Settings page: label | Max | Live |
|---|---|---|---|---|---|
| `sector_vision` | 1 | 1 | Perception: Seven visual sectors | 1 |  |
| `small_food_pct` | 75.0 | 75.0 | Perception: Algae sight range (%) | 100 |  |
| `motion_pct` | 25.0 | 25.0 | Perception: Still creature range loss (%) | 100 |  |
| `food_cover_pct` | 35.0 | 35.0 | Perception: Food range loss in full cover (%) | 100 |  |
| `recognition_seconds` | 1.0 | 1.0 | Perception: Remember detected food (s, 0–5) | 5 |  |
| `pain_input` | 1 | 1 | Perception: Pain from attacks | 1 |  |
| `touch_input` | 1 | 1 | Perception: Creature touch | 1 |  |
| `night_gene` | 1 | 1 | Perception: Heritable night vision | 1 |  |
| `initial_night_pct` | 5.0 | 10.0 | Perception: Initial night vision (%) | 100 |  |
| `night_upkeep` | 0.08 | 0.08 | Perception: Max night vision cost / s | 1000000.0 |  |
| `vibration` | 1 | 1 | Perception: Detect movement | 1 |  |
| `vibration_land` | 20.0 | 20.0 | Perception: Land range | 1000 |  |
| `vibration_water` | 40.0 | 40.0 | Perception: Water range | 1000 |  |
| `smell` | 1 | 1 | Perception: Food and carrion scent | 1 |  |
| `smell_land` | 45.0 | 45.0 | Perception: Max land range | 1000 |  |
| `smell_water` | 65.0 | 65.0 | Perception: Max water range | 1000 |  |
| `smell_initial_pct` | 40.0 | 40.0 | Perception: Initial sensitivity (%) | 100 |  |
| `smell_cost` | 0.08 | 0.08 | Perception: Max smell cost / s | 1000000.0 |  |
| `sleep_entry` | 0.65 | 0.65 | Sleep: Fall asleep above (0–1) | 0-1 | yes |
| `sleep_wake` | 0.55 | 0.55 | Sleep: Wake below (0–1) | 0-1 | yes |
| `sleep_fatigue_bias` | 0.08 | 0.08 | Sleep: Fatigue lowers entry by | 0-1 | yes |
| `min_sleep_seconds` | 5.0 | 5.0 | Sleep: Minimum sleep (s) | 0-600 | yes |
| `sleep_basal_pct` | 45.0 | 45.0 | Sleep: Sleeping basal rate (%) | 0-100 | yes |
| `wake_damage` | 1 | 1 | Sleep: Wake on damage | 0-1 | yes |
| `wake_contact` | 1 | 1 | Sleep: Wake on new contact | 0-1 | yes |
| `wake_vibration` | 0.3 | 0.3 | Sleep: Wake vibration (1 = off) | 0-1 | yes |
| `sleep_vibration_pct` | 50.0 | 50.0 | Sleep: Sleeping vibration sense (%) | 0-100 | yes |
| `wake_oxygen_pct` | 25.0 | 25.0 | Sleep: Wake below oxygen (%) | 0-100 | yes |
| `resume_oxygen_pct` | 35.0 | 35.0 | Sleep: Sleep again above oxygen (%) | 0-100 | yes |
| `resleep_seconds` | 2.0 | 2.0 | Sleep: Resleep cooldown (s) | 0-600 | yes |
| `sleeping_damage_pct` | 100.0 | 100.0 | Sleep: Damage while asleep (%) | 0-500 | yes |
| `fatigue_seconds` | 300.0 | 300.0 | Fatigue: Seconds to full fatigue | 1-100000 | yes |
| `recovery_seconds` | 35.0 | 35.0 | Fatigue: Seconds to recover | 1-100000 | yes |
| `rest_fatigue_rate` | 0.25 | 0.25 | Fatigue: Standing still rate (×) | 0-10 | yes |
| `normal_effort` | 0.5 | 0.5 | Fatigue: Normal effort (1×) | 0.01-0.99 | yes |
| `max_fatigue_rate` | 2.0 | 2.0 | Fatigue: Maximum effort rate (×) | 0-10 | yes |
| `turn_exertion` | 0.25 | 0.25 | Fatigue: Turning effort share | 0-1 | yes |
| `strike_fatigue_seconds` | 0.6 | 0.6 | Fatigue: Fatigue per strike (s) | 0-100 | yes |
| `fatigue_limit` | 2.0 | 2.0 | Fatigue: Fatigue limit | 0.1-10 | yes |
| `exhaustion_onset` | 0.5 | 0.5 | Fatigue: Starts at fatigue | 0-10 | yes |
| `exhaustion_full` | 1.5 | 1.5 | Fatigue: Full at fatigue | 0-10 | yes |
| `exhaustion_exponent` | 2.0 | 2.0 | Fatigue: Curve exponent | 0.1-10 | yes |
| `exhaustion_speed_pct` | 15.0 | 15.0 | Fatigue: Max speed loss (%) | 0-95 | yes |
| `exhaustion_turn_pct` | 15.0 | 15.0 | Fatigue: Max turning loss (%) | 0-95 | yes |
| `exhaustion_basal_pct` | 15.0 | 15.0 | Fatigue: Max extra basal cost (+%) | 0-500 | yes |
| `exhaustion_oxygen_pct` | 15.0 | 15.0 | Fatigue: Max extra oxygen demand (+%) | 0-500 | yes |
| `exhaustion_move_pct` | 0.0 | 0.0 | Fatigue: Max extra movement cost (+%) | 0-500 | yes |
| `shelter_recovery_pct` | 50.0 | 50.0 | Sleep: Faster recovery (+%) | 0-500 | yes |
| `shelter_energy_pct` | 20.0 | 20.0 | Sleep: Lower sleeping cost (%) | 0-100 | yes |
| `sleep_concealment_pct` | 0.0 | 0.0 | Sleep: Extra concealment (%) | 0-100 | yes |
| `sensory_memory` | 1 | 1 | Brain: Sensory memory | 1 |  |
| `recurrence` | 1 | 1 | Brain: Recurrent memory | 1 |  |
| `predation` | 1 | 1 | Predation: Predation | 1 |  |
| `sleep` | 1 | 1 | Sleep: Sleep | 1 |  |
| `shelter` | 1 | 1 | Sleep: Shelter | 1 |  |
| `interactions` | 1 | 1 | Brain: Interactions | 1 |  |
| `min_neurons` | 4 | 4 | Brain: Minimum neurons | 512 |  |
| `max_neurons` | 24 | 24 | Brain: Maximum neurons | 512 |  |
| `add_neuron_pct` | 2.0 | 2.0 | Brain: Add / birth (%) | 100 |  |
| `remove_neuron_pct` | 2.0 | 2.0 | Brain: Remove / birth (%) | 100 |  |
| `neuron_cost` | 0.0025 | 0.0025 | Brain: Cost / neuron / s | 1000000.0 |  |
| `sensory_range` | 110.0 | 100.0 | Brain: Sensory range | 100000.0 |  |
| `field_of_vision_degrees` | 180.0 | 180.0 | Brain: Field of view (deg) | 360 |  |
| `hidden_neurons` | 18 | 8 | Brain: Starting neurons | 512 |  |

## [evolution]

| Key | Saved | Factory | Settings page: label | Max | Live |
|---|---|---|---|---|---|
| `csv_auto` | 1 | 0 | Simulation: Start CSV automatically | 1 |  |
| `csv_interval` | 30 | 30 | Simulation: CSV interval (simulated s) | 86400 |  |
| `confirmation_generations` | 3 | 3 | Simulation: Generations to confirm | 1000 |  |
| `minimum_mating_age_s` | 200.0 | 12.0 | Mating: Minimum mating age (s) | 100000 | yes |
| `mate_distance` | 12.0 | 12.0 | Mating: Mating distance | 100000 | yes |
| `cooldown_seconds` | 30.0 | 12.0 | Mating: Parent cooldown (s) | 100000 | yes |
| `unique_neuron_pct` | 50.0 | 50.0 | Brain: Inherit unique neuron (%) | 100 |  |
| `scent_rate` | 2.0 | 1.0 | Mating: Scent units per second | 10000 | yes |
| `scent_cost` | 0.04 | 0.04 | Mating: Energy per scent unit | 10000 | yes |
| `scent_diffusion` | 2000.0 | 1800.0 | Mating: Diffusion (units²/s) | 1000000 |  |
| `scent_half_life` | 2.0 | 1.0 | Mating: Half-life (s) | 10 |  |
| `scent_sensitivity` | 200.0 | 100.0 | Mating: Detection sensitivity | 100000 |  |
| `scent_range` | 300.0 | 200.0 | Mating: Detection range | 100000 |  |
| `instinct_pct` | 50.0 | 50.0 | Mating: Automatic mate steering (%) | 100 | yes |
| `willingness_pct` | 40.0 | 40.0 | Mating: Minimum willingness (%) | 100 | yes |
| `max_genetic_gap_pct` | 25.0 | 25.0 | Mating: Maximum genetic difference (%) | 100 |  |
| `scent_lifetime_s` | 2.0 | 2.0 | Mating: Pulse lifetime (s) | 60 | yes |
| `scent_compatibility` | 1 | 1 | Mating: Hide incompatible mate scent | 1 | yes |
| `instinct_energy_low_pct` | 25.0 | 25.0 | Mating: Energy: off below (% capacity) | 100 | yes |
| `instinct_energy_full_pct` | 45.0 | 45.0 | Mating: Energy: full above (% capacity) | 100 | yes |
| `instinct_oxygen_low_pct` | 25.0 | 25.0 | Mating: Oxygen: off below (%) | 100 | yes |
| `instinct_oxygen_full_pct` | 50.0 | 50.0 | Mating: Oxygen: full above (%) | 100 | yes |
| `instinct_fatigue_start` | 1.5 | 1.5 | Mating: Fatigue: fading above | 10 | yes |
| `instinct_fatigue_stop` | 2.0 | 2.0 | Mating: Fatigue: off at | 10 | yes |
| `instinct_injury_stop` | 0.5 | 0.5 | Mating: Injury: off at recent damage | 100 | yes |
| `injury_half_life_s` | 5.0 | 5.0 | Mating: Injury memory half-life (s) | 3600 | yes |
| `reproduction_energy_threshold` | 120.0 | 160.0 | Mating: Birth energy threshold at size 1 | 1000000.0 | yes |
| `offspring_energy_fraction` | 0.5 | 0.5 | Mating: Offspring share of mean energy (0–1) | 1 | yes |
| `mutation_probability_per_weight` | 0.05 | 0.05 | Brain: Mutation probability per weight (0–1) | 1 |  |
| `mutation_strength` | 0.1 | 0.1 | Brain: Weight change (SD) | 100 |  |

## [display]

| Key | Saved | Factory | Settings page: label | Max | Live |
|---|---|---|---|---|---|
| `max_fps` | 60 | 60 | not in Settings |  |  |
| `simulation_speed` | 1.0 | 1.0 | Simulation: Starting speed (×) | 40 |  |

## [genetics]

| Key | Saved | Factory | Settings page: label | Max | Live |
|---|---|---|---|---|---|
| `shape_enabled` | 1 | 1 | Body: Body shape | 1 |  |
| `shape_exponent` | 0.2 | 0.2 | Body: Speed and turn exponent | 1 |  |
| `agility_power` | 1.0 | 1.0 | Trade-offs: Agility exponent | 1 |  |
| `agility_upkeep` | 0.1 | 0.0 | Trade-offs: Agility upkeep at 1 / s | 1000000.0 | yes |
| `size_turn_power` | 1.0 | 1.0 | Trade-offs: Size penalty exponent | 3 |  |
| `muscle_turn_power` | 0.0 | 0.0 | Trade-offs: Muscle boost exponent | 1 |  |
| `size_basal_power` | 1.5 | 1.5 | Trade-offs: Size basal exponent | 3 |  |
| `muscle_effort_power` | 2.0 | 2.0 | Trade-offs: Muscle effort exponent | 4 |  |
| `water_shape_extra` | 0.0 | 0.0 | Trade-offs: Extra water shape exponent | 1 |  |
| `evasion_pct` | 32.0 | 32.0 | Predation: Evasion weight (%) | 200 | yes |
| `strike_delay` | 0.6 | 0.6 | Predation: Strike cooldown (s) | 60 | yes |
| `strike_range` | 1.0 | 1.0 | Predation: Strike range (×) | 10 | yes |
| `heal_rate` | 0.006 | 0.006 | Predation: Healing (health / s) | 1 | yes |
| `appendages` | 1 | 1 | Body: Tails & fins | 1 |  |
| `tail_boost_pct` | 40.0 | 25.0 | Body: Max tail boost (%) | 100 |  |
| `tail_cost_pct` | 20.0 | 40.0 | Body: Tail effort cost (%) | 100 |  |
| `fin_turn_pct` | 60.0 | 40.0 | Body: Water turn gain (%) | 100 |  |
| `fin_drag_pct` | 3.0 | 10.0 | Body: Fin drag (%) | 100 |  |
| `fin_upkeep` | 0.02 | 0.04 | Body: Fin upkeep / s | 1000000.0 |  |
| `fin_saving_pct` | 40.0 | 25.0 | Body: Fin swim cost saving (%) | 75 |  |
| `metabolism_enabled` | 1 | 1 | Body: Heritable metabolism | 1 |  |
| `metabolic_speed_exponent` | 0.5 | 0.5 | Body: Speed and effort exponent | 1 |  |
| `recovery_exponent` | 0.5 | 0.5 | Body: Recovery exponent | 1 |  |
| `initial_armour_pct` | 18.0 | 18.0 | Predation: Initial armour (%) | 100 |  |
| `armour_strength` | 2.0 | 2.0 | Predation: Protection strength | 100 | yes |
| `armour_upkeep` | 0.15 | 0.15 | Predation: Max upkeep / s | 1000000.0 | yes |
| `initial_attack_pct` | 24.0 | 24.0 | Predation: Initial attack (%) | 100 |  |
| `initial_meat_pct` | 30.0 | 30.0 | Food: Initial efficiency (%) | 100 |  |
| `jaw_damage` | 2.0 | 2.0 | Predation: Damage multiplier | 1000000.0 | yes |
| `jaw_upkeep` | 0.12 | 0.12 | Predation: Max jaw cost / s | 1000000.0 | yes |
| `meat_upkeep` | 0.12 | 0.12 | Food: Max upkeep / s | 1000000.0 | yes |
| `strike_base` | 0.6 | 0.6 | Predation: Base strike cost | 1000000.0 | yes |
| `strike_extra` | 1.6 | 1.6 | Predation: Max extra / strike | 1000000.0 | yes |
| `enabled` | 1 | 1 | Body: Body genes | 1 |  |
| `minimum` | 0.5 | 0.5 | Body: Minimum gene value | 1 |  |
| `maximum` | 2.0 | 2.0 | Body: Maximum gene value | 3 |  |
| `variation_pct` | 10.0 | 10.0 | Body: Initial spread (%) | 100 |  |
| `mutation_pct` | 10.0 | 10.0 | Body: Gene mutation (%) | 100 |  |
| `strength_pct` | 5.0 | 5.0 | Body: Gene change (SD, %) | 100 |  |
| `sense_share_pct` | 11.0 | 15.0 | Simulation: Sensory share (%) | 100 | yes |
| `turn_cost` | 0.05 | 0.2 | Simulation: Turning cost / s | 1000000.0 | yes |

## [diet]

| Key | Saved | Factory | Settings page: label | Max | Live |
|---|---|---|---|---|---|
| `enabled` | 1 | 1 | Food: Digestion | 1 |  |
| `algae_pct` | 80.0 | 80.0 | Food: Algae efficiency (%) | 100 |  |
| `fruit_pct` | 80.0 | 80.0 | Food: Fruit efficiency (%) | 100 |  |
| `fungi_pct` | 80.0 | 80.0 | Food: Fungi efficiency (%) | 100 |  |
| `spread_pct` | 10.0 | 10.0 | Food: Initial spread (percentage points) | 100 |  |
| `mutation_pct` | 10.0 | 10.0 | Food: Diet mutation (%) | 100 |  |
| `strength_pct` | 5.0 | 5.0 | Food: Mutation strength (percentage points) | 100 |  |
| `upkeep` | 0.18 | 0.18 | Food: Cost / type at 100% / s | 1000000.0 | yes |

## [terrain]

| Key | Saved | Factory | Settings page: label | Max | Live |
|---|---|---|---|---|---|
| `enabled` | 1 | 1 | Habitat: Terrain | 1 |  |
| `seed` | 42 | 42 | Habitat: Map seed | 999999999 |  |
| `water_pct` | 45.0 | 45 | Habitat: Water cover (%) | 100 |  |
| `feature_size` | 250.0 | 250 | Habitat: Terrain feature size | 6000 |  |
| `algae_bias_pct` | 90.0 | 90 | Habitat: Algae in water (%) | 100 |  |
| `fruit_bias_pct` | 90.0 | 90 | Habitat: Fruit on land (%) | 100 |  |
| `fungi_bias_pct` | 90.0 | 90 | Habitat: Fungi on damp land (%) | 100 |  |
| `fungi_moisture_range` | 0.0 | 0 | Habitat: Moisture range (0 = off) | 200 |  |
| `movement` | 1 | 1 | Habitat: Terrain movement | 1 |  |
| `respiration` | 1 | 1 | Habitat: Respiration | 1 |  |
| `temperature` | 1 | 1 | Habitat: Temperature | 1 |  |
| `respiratory_swing_pct` | 17.0 | 15.0 | Habitat: Respiratory basal swing (±%) | 50 | yes |
| `day_night` | 1 | 1 | Climate: Day / night | 1 |  |
| `day_seconds` | 600 | 600 | Climate: Day length (s) | 1000000 |  |
| `night_vision_pct` | 10.0 | 55.0 | Climate: Night sight range (%) | 100 | yes |
| `land_swing` | 5.0 | 4.0 | Climate: Daily land (±°C) | 30 | yes |
| `water_swing` | 1.5 | 1.5 | Climate: Daily water (±°C) | 30 | yes |
| `seasons` | 1 | 0 | Climate: Seasons | 1 |  |
| `season_days` | 10 | 10 | Climate: Days per season | 10000 |  |
| `daylight_swing` | 3.0 | 3.0 | Climate: Daylight shift (±h) | 4 | yes |
| `annual_land` | 8.0 | 8.0 | Climate: Seasonal land (±°C) | 30 | yes |
| `annual_water` | 3.0 | 3.0 | Climate: Seasonal water (±°C) | 30 | yes |
| `seasonal_food_pct` | 30.0 | 30.0 | Climate: Food supply (±%) | 100 | yes |
