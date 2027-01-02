# Mechanics: biology, environment, senses and brain

Describes **implemented behaviour** at commit `b6cd7cc`. Intended behaviour and open questions are kept apart in
section 14. Numbers are the saved defaults in `config.toml`; factory values and every other setting are in
[SETTINGS.md](SETTINGS.md). Tick order is in [ARCHITECTURE.md](ARCHITECTURE.md).

## 1. Units and conventions

| Quantity | Unit |
|---|---|
| Time | simulated seconds; `dt = 1 / ticks_per_second` (30 Hz). All rates below are per simulated second |
| Distance | world units. World 1400 x 1000, wraps in both directions; distances are the shortest wrapped ones |
| Angle | radians internally, degrees in settings. Heading 0 points to +x, positive turns are counter-clockwise (left) |
| Energy | model units |
| Oxygen | fraction of the reserve, 0-1. The reserve is 12 seconds of reference demand |
| Health | 0-1 |
| Temperature | degrees Celsius (simulated) |
| Fatigue | 1 = `fatigue_seconds` of normal activity; 0 to `fatigue_limit` |

"Body radius" is not a stored value. Contact between two creatures is `distance <= 4 x (size_a + size_b)`.

## 2. Genes, traits and inheritance

Reproduction is sexual: every child has two parents (section 7). Founders are drawn at world creation and are
born at tick 0.

### Body genes (multipliers, neutral 1; limits `minimum` 0.5 to `maximum` 2)

`size`, `muscle`, `senses`, `vision`, `agility`, `aspect`, `metabolism`; `tail` and `fins` are fractions 0-1 (neutral 0).

- Founders: uniform in `1 +/- variation_pct` (10%); tail and fins uniform in `0.5 +/- variation/2`.
- Inheritance, per gene: parent A's or parent B's value (50/50). With probability `mutation_pct` (10%) it mutates:
  multiplied by `1 + N(0, strength_pct)` (5%) and clipped to the limits; tail and fins add `N(0, strength)`, clipped to 0-1.

### Expression (`Genetics.express`, fixed for life unless a live setting changes)

    capacity   = max_energy x size^2                                   (300)
    threshold  = reproduction_energy_threshold x size^2                (120)
    mouth      = feeding_radius x size                                 (7)
    speed      = max_speed x muscle x aspect^0.2 x metabolism^0.5      (60)
    turn       = max_turn x agility^1 x muscle^0 / size^1 / aspect^0.2 (180 deg/s)
    range      = sensory_range x senses                                (110)
    view angle = min(360, field_of_vision x vision)                    (180 deg)
    coverage   = view angle / field_of_vision
    upkeep     = size^1.5 x (1 - share + share x senses^2 x coverage)  share = sense_share_pct (11%)
    basal      = basal_energy x upkeep x metabolism + agility_upkeep x agility^2     (0.3 + 0.1)
    movement   = movement_energy x muscle^2 x metabolism^0.5           (0.6)
    turning    = turn_cost x agility^2                                 (0.05)

Founders' initial energy is `initial_energy x size^2`. With genetics off every creature has the base values.

### Other inherited traits (0-1 unless stated)

| Trait | Founders | Child |
|---|---|---|
| Digestion `algae`, `fruit`, `fungi` | 80% +/- 10 points, each independent | one parent per trait; 10% add `N(0, 0.05)` |
| `night_trait` | 5% +/- variation/2 | one parent; mutation chance and size as body genes, additive |
| `smell_trait` | 40% +/- variation/2 | same rule |
| `swim` | 0.5 +/- variation/2 | one parent; additive mutation |
| `aquatic` (oxygen uptake share) | 0.5 +/- variation/2 | one parent; additive mutation |
| `thermal.optimum` (-10 to 40 C) | 20 +/- 20 x variation | one parent; chance adds `N(0, 20 x strength)` |
| `thermal.tolerance` (1 to 15 C) | 6 +/- 5 x variation | one parent; chance adds `N(0, 10 x strength)` |
| `attack`, `armour`, `meat` | 24%, 18%, 30%, identical for all | one parent; chance adds `N(0, strength)` |

The brain is inherited separately (section 13). There is no gene for lifespan and no ageing.

Digestion upkeep is `diet.upkeep x (algae^2 + fruit^2 + fungi^2)` = 0.18 x sum. A food with efficiency 0 cannot be eaten.

## 3. Energy, metabolism and movement

The brain gives `turn` in [-1, 1] and `thrust` in [0, 1] (after mate steering, and zero while asleep).

    extraction = aquatic if in water else 1 - aquatic
    basal      = body.basal x (1 + swing x (1 - 2 x extraction))      swing = respiratory_swing_pct (17%)
    basal     += |turn| x turning
    thermal    = body.basal x (0.08 x (tolerance/6)^2 + min(1.5, (max(0, |T - optimum| - tolerance)/14)^2))
    basal     += thermal
    core       = basal
    basal     *= maintenance        awake: 1 + exhaustion_basal;  asleep: sleep_basal (45%) x (1 - 20% x cover)
    basal     += neuron_cost x neurons                                 (0.0025 x 18)
    basal     += smell_cost x smell_trait^2                            (0.08)
    basal     += night_upkeep x night_trait^2                          (0.08, with day/night on)

    speed      = body.speed x thrust x drag(cell) x (1 + 0.8 x (swim - 0.5) x (+1 water, -1 land))
    movement   = body.movement x cost(cell)
    with tails and fins:
        speed     x= (1 + tail_boost x tail x thrust) x (1 - fin_drag x fins)
        movement  x= (1 + tail_cost x tail x thrust) x (1 - fin_saving x fins [in water])
        turning rate x= 1 + fin_turn x fins x thrust [in water]
        basal     += fin_upkeep x fins
    with water_shape_extra > 0: in water speed x= aspect^extra and turn rate /= aspect^extra
    speed      x= motor (exhaustion);  turn rate x= turning (exhaustion)

    energy    -= (digestion_upkeep + basal + thrust x movement x move) x dt

Energy below 1e-10 becomes 0. Movement cost is proportional to commanded thrust, not to distance covered. Velocity
is set directly from the command each tick: there is no inertia. Position: `heading += turn x turn_rate x dt`, then
`speed x dt` along the new heading, wrapped.

**Contact.** Overlapping creatures are pushed apart along the line between them by `overlap x min(0.5, 9/hz)`,
shared by body area (the smaller one moves more), capped at `2 x size` per creature per tick.

**Death** happens when energy or oxygen reaches 0, or health reaches 0.

## 4. Respiration

    demand = 0.52 + 0.74 x r / (1 + r)
    oxygen += (2 x extraction - demand) x dt / 12           clipped to 0..1

`r` is the energy rate: `basal + digestion_upkeep + thrust x movement` plus `core x (exhaustion_oxygen -
exhaustion_basal) x tired` while awake. A creature at `aquatic` 0.5 extracts 0.5 in both media and gains oxygen while
`demand < 1`, that is for any finite `r` below about 1.85; a creature fully adapted to the other medium extracts 0.

`oxygen_trend` = `clip(20 x change per second, -1, 1)`.

## 5. Food, feeding and digestion

**Types.** Algae (15 energy), fruit (25), fungi (20). A new item is fruit with probability 25%, fungi 25%, else algae.

**Supply.** 500 items at creation. Each tick, while fewer than `max_count` (300) items exist, credit accrues at
`regeneration_per_second` (25/s); whole items are spawned, up to the free space, and credit is cleared when the
space fills. `max_count` does not trim the initial 500. A per-type limit (`algae_max` etc., 0 = none) applies to
regeneration only: a draw for a full type is discarded.

**Placement** (terrain on): with probability `<type>_bias_pct` (90%) the item is placed by a habitat weight,
otherwise uniformly. Weights over terrain cells, with `z` = elevation and `land = clip(0.5 + 3z, 0, 1)`:

| Type | Weight |
|---|---|
| Algae | `1 - land` |
| Fruit | `land x exp(-0.5 x (z - 0.85)^2)` |
| Fungi | `land x exp(-8 x (z - 0.18)^2)`, or with `fungi_moisture_range` R > 0: `land x exp(-distance to water / R)`, distance capped at 4R |

**Feeding is automatic.** There is no eat output. An item is eaten by the nearest creature that:
has it within `mouth` radius, can digest its type, is awake, and has sensed it (sight or smell) this tick or, with
sensory memory on, within `recognition_seconds` (1 s). Ties are random. One creature can eat several items in a
tick. The item is consumed even if the creature is full.

    gain = food energy x digestion efficiency        energy = min(capacity, energy + gain)

Food does not decay or move.

## 6. Carcasses and meat

Created only with predation on, at every death from any cause:

    value = recovery_pct (80%) x (tissue + max(0, remaining energy))          kept if above 0.01

Decay per second: `decay_base (0.08) + decay_pct (1.5%) x energy`. Removed at 0.01 or less.

A creature bites at most one carcass per tick, if it is awake, alive, has `meat > 0`, has recognised the carcass
(as for food) and it is within `mouth` radius. Nearest pairs go first.

    efficiency = meat x meat_energy x (1 - meat_processing_pct)
    bite       = min(carcass energy, (capacity - energy) / efficiency)
    energy    += bite x efficiency

There is no bite size limit: one bite can empty a carcass.

**Tissue** is stored body mass: each second up to `tissue_growth` (0.08) x recovery units are converted from energy
one for one, limited to 1% of current energy per tick, up to `tissue_limit` (15) x size^2.
`recovery = metabolism^0.5`.

**Diet class** (display, lifetime): meat share of feeding energy. Herbivore under 10%, omnivore 10 to 90%, carnivore
over 90%; unclassified under 3 meals. A meal is one plant or fungus item that raised energy, or one carcass per eater
(later bites of it add energy only). Scavenging, eating own kills and attacking are measured separately.

## 7. Reproduction and mating

**Eligible:** awake, age >= `minimum_mating_age_s` (200), cooldown over, energy >= threshold (120 x size^2),
oxygen > 0. **Willing:** mate output mapped to 0-1 is at least `willingness_pct` (40%). The decision is the brain's.

**Pairing** is automatic for eligible and willing creatures. In random order, each takes the nearest free candidate
within `mate_distance` (12) that is genetically compatible. No sight, facing or medium requirement.

**Compatibility:** `100 x distance(trait vectors) / sqrt(K) <= max_genetic_gap_pct` (25). The vector holds all
inherited traits scaled to about 0-1 (`mating.inherited_traits`, K = 21 with everything on). Brain weights are not included.

**Birth**

    share   = min(0.5 x offspring_energy_fraction, child capacity / (Ea + Eb))
    child   = share x (Ea + Eb);   each parent pays share x own energy       (25% each at 0.5)

The child appears at the position of the parent picked first, with a random heading, health 1, fatigue 0 and
oxygen equal to the mean of both parents. Both parents get a `cooldown_seconds` (30) cooldown and their scent
pulses are removed. There is no limit on population size.

### Mate scent

Every `round(hz/4)` ticks (8 ticks at 30 Hz), each eligible and willing creature leaves a pulse where it is. It
pays `scent_rate x scent_cost` = 0.08 energy/s. Pulses older than `scent_lifetime_s` (2) are dropped; they do not move.

    peak     = scent_rate x period_seconds x scent_sensitivity
    var      = max(1, mate_distance)^2 + 2 x scent_diffusion x age
    strength = peak x max(1, mate_distance)^2 / var x 0.5^(age/half_life) x exp(-d^2 / (2 var))
    input    = ln(strength / 0.001) / ln(peak / 0.001), clipped to 0..1

Every awake creature takes the strongest pulse within `scent_range` (300) whose owner is another creature that is
eligible and willing now and, with `scent_compatibility` on, compatible. It provides brain inputs 106-108.

### Automatic steering (a built-in assist, not evolved)

For eligible and willing creatures with a scent whose source still qualifies:

    k = s x E x O x F x I                       s = instinct_pct / 100 (0.5)
    E = clip((energy/capacity - 0.25) / (0.45 - 0.25), 0, 1)
    O = clip((oxygen - 0.25) / (0.50 - 0.25), 0, 1)
    F = clip((2.0 - fatigue) / (2.0 - 1.5), 0, 1)
    I = clip(1 - hurt / 0.5, 0, 1)
    turn'   = (1-k) x turn   + k x clip(3 x bearing error, -1, 1)
    thrust' = (1-k) x thrust + k x max(0, cos(bearing error))

`hurt` halves every `injury_half_life_s` (5) and grows by health lost.

## 8. Combat and predation

With predation on, each creature has `attack`, `armour` and `meat`, and an attack output.

**Target** is hardcoded: the nearest creature seen this tick (section 12). **Urge** is the brain's: a strike happens
if the raw attack output exceeds 0.12, the cooldown (`strike_delay`, 0.6 s) is over, and

    distance <= strike_range (1) x (4 x (attacker size + victim size) + 2)

A strike costs `strike_base + attack x strike_extra` (0.6 + 1.6 x attack) and adds `strike_fatigue_seconds` of fatigue.

    evade  = evasion_pct (32%) x victim agility          (0 if the victim sleeps)
    hit with probability  attacker agility / (attacker agility + evade)
    damage = jaw_damage (2.0) x attack x muscle x size / (victim size x (1 + armour_strength (2) x armour))
    a sleeping victim takes sleeping_damage_pct (100%)

All strikes of a tick are decided before any wound is applied, so two creatures can kill each other. The kill is
credited to the largest hit. There is no friendly or kin protection.

**Upkeep per second:** `jaw_upkeep x attack^2 + armour_upkeep x armour^2 + meat_upkeep x meat^2`
(0.12, 0.15, 0.12). Armour has no movement penalty.

**Healing:** up to `heal_rate` (0.006) x recovery health per second, costing 20 energy per health.

## 9. Terrain, habitats, temperature and seasons

**Elevation.** Layered value noise on a grid of 2 x 2 unit cells, thresholded so `water_pct` (45%) is below 0, then
divided by its standard deviation. `feature_size` (250) sets the size of land and water areas. The map has its own
seed (`terrain.seed`), separate from `world.random_seed`. Negative elevation is water; `depth = -elevation`.

**Movement effects.** `drag = 1 - 0.25 x min(depth, 1)`. Land cost `1 + 0.6 x slope / (0.045 + slope)`; water cost 1.

**Moisture** exists only as the optional fungi placement rule above. It does not affect creatures and is not a
field that changes over time.

**Temperature.** A fixed map, -10 to 40 C:

    anomaly = -10 cos(2 pi x latitude) + 4 tanh(noise)
    land    = 22 + anomaly - 5 x max(z, 0)
    water   = 20 + 0.55 x anomaly - 1.5 x depth

plus a daily and seasonal offset.

**Day.** 600 s (`day_seconds`), starting at 09:00. Without seasons, `light = smoothstep(clip(0.5 + sin(2 pi (phase +
1/8)), 0, 1))`. Land temperature swings +/- 5 C, water +/- 1.5 C, warmest at 15:00.

**Seasons.** Spring, summer, autumn, winter, each `season_days` (10) days; ramped in over the first day. With
`warmth = sin(angle)`, `bloom = cos(angle)` over the year:

- day length `12 + 3 x warmth` hours, with four-hour twilights
- temperature adds 8 x warmth (land), 3 x warmth (water)
- regeneration factors: algae `1 + 0.3 bloom`, fruit `1 + 0.3 warmth`, fungi `1 - 0.3 bloom`

**Darkness** only shortens sight: `visibility = base + (1 - base) x night_trait`, with
`base = night_vision_pct + (1 - night_vision_pct) x light` (10% in full darkness). Sight range is `range x visibility`.
Smell, vibration, touch and mate scent do not depend on light.

## 10. Shelter

A fixed cover field, 0-1, from its own noise (seeded from `terrain.seed`). Called vegetation, rocks
(elevation above 0.75) or kelp (water) for display.

- Hides creatures from sight: a sighting fails if a hash of (observer, target, simulated second) is below
  `0.75 x cover x min(1, distance/12)`. With `sleep_concealment_pct` > 0, sleepers get up to 1.0 instead of 0.75.
- Shortens food sight: `limit x= 1 - food_cover_pct (35%) x cover`.
- While asleep: maintenance x `(1 - 20% x cover)`, recovery x `(1 + 50% x cover)`.

It does not reduce damage, block movement or change temperature.

Every lookup (`Shelter.cell`) floors the position and then wraps it, as the terrain lookup does, so look-ahead and side
samples past any edge or corner read the opposite side of the world.

## 11. Sleep and fatigue

**Sleep is chosen by the brain** (sleep output mapped to 0-1), with these rules:

| Rule | Default |
|---|---|
| Fall asleep if output > `sleep_entry - sleep_fatigue_bias x min(1, fatigue)` | 0.65 - 0.08 x load |
| Stay asleep for `min_sleep_seconds`, then while output >= `sleep_wake` | 5 s, 0.55 |
| Emergency wake (ignores the minimum): wound; oxygen below 25%; new contact; felt vibration above 0.30 | |
| No sleep for `resleep_seconds` after a forced wake | 2 s |
| After low oxygen, no sleep until oxygen exceeds `resume_oxygen_pct` | 35% |

Contact identities are remembered for up to 8 neighbours (lowest ids); only a new one wakes. Sleepers feel
vibration at 50%.

While asleep: turn, thrust and attack are zero; no feeding, bites, eating memory updates, mating or scent; senses
and the brain keep running, and neural upkeep is still paid.

**Fatigue**

    effort = clip(thrust + 0.25 x |turn|, 0, 1)
    rate   = 0.25 + 0.75 x effort/0.5                 if effort <= 0.5
             1 + (2 - 1) x (effort - 0.5)/0.5          otherwise
    awake:  fatigue += dt / 300 x rate
    asleep: fatigue -= dt / 35 x metabolism^0.5 x (1 + 0.5 x cover)          kept within 0..2

**Exhaustion** `tired = clip((fatigue - 0.5)/(1.5 - 0.5), 0, 1)^2`: up to -15% speed, -15% turning, +15% maintenance,
+15% oxygen demand, +0% movement cost (all x `tired`).

There is no preferred sleeping time. Light is a brain input.

## 12. Senses

"Forward" and "left" are in the creature's frame. "Range" is `body.range x visibility`. An input is 0 when nothing
is detected or its feature is off. Indices are for the default configuration (116 inputs).

| Index | Input | Range | Calculation |
|---|---|---|---|
| 0-2 | algae forward, left, proximity | | nearest seen item: offset / range, and 1 - distance / range |
| 3 | energy | 0..1 | energy / capacity |
| 4-6, 7-9 | fruit, fungi | | as algae |
| 10 | water depth here | 0..1 | tanh(depth) |
| 11 | rise ahead | -1..1 | tanh(elevation at half range ahead - here) |
| 12 | water depth ahead | 0..1 | tanh(depth ahead) |
| 13-18 | neighbour: seen, forward, left, size contrast, relative velocity forward, left | | nearest seen creature |
| 19-21 | carcass: seen, forward, left | | nearest seen carcass |
| 22 | light | 0..1 | day clock |
| 23 | thermal | -1..1 | tanh((local temperature - optimum) / 10) |
| 24-25 | cover here, ahead | 0..1 | ahead = half range |
| 26 | fatigue | 0..1 | min(1, fatigue / fatigue_limit) |
| 27-44 | sensory memory | -1..1 | below |
| 45 | pain | 0..1 | damage taken, halving every 0.5 s |
| 46 | touch | 0/1 | any creature in contact, in any direction |
| 47-49 | vibration strength, forward, left | | strongest moving creature in the same medium within 20 (land) or 40 (water) |
| 50-52 | food scent strength, forward, left | | nearest item in the same medium within smell range |
| 53-55 | carcass scent | | same rule |
| 56-104 | vision sectors, 7 sectors x 7 channels | | below |
| 105 | oxygen | 0..1 | |
| 106-108 | mate scent strength, forward, left | | section 7 |
| 109, 110 | neighbour `attack`, `armour` | 0..1 | same neighbour as 13-18 |
| 111, 112 | cover left, right | 0..1 | at heading +/- 45 degrees, half range |
| 113 | oxygen trend | -1..1 | section 4 |
| 114, 115 | own `aquatic`, `swim` | 0..1 | |

**Vision.** A target is seen if within its range limit and within half the view angle of the heading. Limits:
creatures `range x min(1, sqrt(size) x (1 - 25% x (1 - motion)))`, so still and small ones are harder to see;
algae 75%, fruit 100%, fungi 87.5%, carcasses 100% of range, reduced by cover. Walls or terrain do not block sight.

**Sectors.** The view angle is split into 7 equal sectors. **Input order runs from right (sector 0, indices 56-62)
to left (sector 6, 98-104).** The inspector reverses it to display left to right. Channels: algae, fruit, fungi,
carcass, creature (`1 - 0.99 x distance/limit`, the closest), size contrast and radial motion of the closest creature.

**Smell** range: `smell_trait x 45` (land) or `x 65` (water), all directions, independent of light and cover.
Strength `1 - distance/range`. Vibration strength `min(1, speed/max_speed) x (1 - distance/range)`.

**Nearest-item ties** go to the earlier item in the list.

**Sensory memory** (18 values, half-life 2 s, awake creatures only, used by the brain one tick later):
algae, fruit, fungi, carcass, neighbour as (strength, forward, left), set to the current value while seen and
decaying otherwise, in the frame of the creature at the time of the sighting (not rotated as it turns); then
running averages of water depth, thermal signal and cover.

**Food recognition** is separate from brain memory: the simulation records which items a creature has sensed and
only lets it eat those (section 5).

## 13. Brain

One fixed-topology network per creature, no learning during life.

    drive  = inputs x W_hidden + bias  (+ feedback x previous hidden, per neuron)
    hidden = tanh(drive)
    output = tanh(hidden x W_output + bias)

| Output | Meaning | Use |
|---|---|---|
| 0 turn | -1..1 | turning rate |
| 1 thrust | mapped to 0..1 | speed |
| 2 attack | -1..1 | strike if > 0.12 |
| 3 mate | mapped to 0..1 | willingness |
| 4 sleep | mapped to 0..1 | sleep |

(Attack and sleep outputs exist only with those features; the order is kept.)

**Size.** 18 hidden neurons at start, 4 to 24. Upkeep 0.0025 per neuron per second.

**Memory forms.** (1) Sensory memory inputs; (2) one recurrent self-connection per neuron (`feedback`), its state
reset for newborns.

**Founder weights.** Hidden N(0, 0.5), output N(0, 1/sqrt(n)), with smaller or zero values for blocks added by
features. At the default setup: sensory memory weights and recurrent feedback start at 0, and the attack output
starts at exactly 0, so founders never strike until mutation changes it.

**Inheritance at birth**

1. Crossover by neuron identity: neurons present in both parents are kept, each copied from one parent with all its
   weights and feedback. Of the others, `Binomial(count, unique_neuron_pct = 50%)` are kept, within 4-24.
   Each output bias comes from either parent.
2. Each weight and bias mutates with probability 0.05 by `N(0, 0.10)`; feedback likewise.
3. At most one structural change: 2% add a neuron (random incoming weights, zero outgoing), 2% remove one.

## 14. Implemented versus intended

### Hardcoded, not evolved

Feeding and bites; mate pairing; mate steering (50%); which creature a strike targets; contact separation; food
recognition rule; sleep emergencies. Brains control turn, thrust, attack urge, willingness and sleep.

### Not present

Ageing or lifespan limit, learning during life, eat output, kin recognition, obstacles, dynamic moisture or
weather (rain effects exist only in the graphics demo), population cap.

### Intent not established

Nothing in the repository states what these should do, so they are recorded as behaviour only:

- whether darkness should reduce feeding (it hardly does; AUDIT.md A1)
- whether aquatic and terrestrial specialists should emerge (they rarely do; A5)
- whether sleep should be adaptive (not shown; A6, and Session 2 fatigue often reaches its cap)
- the level of predation (80-94% of late deaths in Session 3A; `jaw_damage` was left to the player)

### Observed in experiments, not guaranteed by the rules

No evolved pursuit, shelter seeking or neural mate seeking has been demonstrated. Use of the Session 1 inputs has
not been demonstrated. Armour was favoured at every level tested in Session 3A. The compatibility limit blocked
no sampled pair in Session 3A.

### Small quirks in the code (left unchanged)

- The initial food count (500) is above the regeneration cap (300) in the saved defaults, so nothing regenerates
  until more than 200 items have been eaten.
