# Audit

## A1. Night feeding is almost unchanged despite reduced perception (2026-12-31)

No simulation code was modified. No fix has been implemented.

### Conclusion

No bug that lets creatures eat without detecting food was found. Night feeding holds up for two reasons:

1. **Total intake is set by food production, not perception.** Food does not decay and regenerates up to a cap. While the stock stays below the cap, food eaten = food spawned minus the change in stock. Worse senses change the standing stock more than the meal rate.
2. **Perception never becomes short enough to matter at contact.** Even the night sight range is longer than the mouth radius for typical founders, and smell ignores light and covers 360°.

Brain steering on food adds little, and forward thrust does not depend on sensing, so creatures keep sweeping up food at night.

When food is held constant (not supply-limited), perception does matter in some populations (see E2).

### Active execution path

`main.py:8-16` → `graphics/experiment.py` (`ExperimentWindow`) → `graphics/renderer.py:535,540,552` (`world.step()`) → `simulation/`. `graphics/simulation/` is not imported.

Tick order (`simulation/world.py:952-988`): clock → carcass decay → `_advance` (sense, decide, rest, record recognition, memory, mate steering, move, predation) → `_feed` → births → `_regenerate`.

| Stage | Location | Night-relevant behaviour |
|---|---|---|
| Night reach | `world.py:344-348`, `647-650`; `daylight.py:73,85` | `reach = range × (floor + (1-floor) × night_trait)`; floor is `config.toml:167` (10%) |
| Food sight | `senses.py:61-74`; `world.py:726-736` | Limited by night reach, FOV, food size (`small_food_pct`) and cover |
| Smell | `world.py:696-699,716-717`; `senses.py:144-168` | Not scaled by light; no FOV or cover test; same land/water medium only; nearest source only |
| Carcasses | `predation.py:220-255` | Same sight and smell rules |
| Neighbours, vibration | `neighbours.py:34-61,98-129` | Sight uses night reach; touch and vibration ignore light |
| Recognition | `world.py:739-740,831`; `senses.py:90-133,168` | Items seen or smelled are remembered for `recognition_seconds` (1 s) |
| Sensory memory | `world.py:832-833`; `memory.py:36-60` | 2 s half-life traces fed to the brain; does not itself grant recognition |
| Brain | `world.py:817`; `brain.py:44-52`; `structure.py:103-117` | Thrust is `(tanh+1)/2`, so zero drive gives half speed |
| Rest | `world.py:826-828`; `rest.py:59-104` | Sleepers do not move or eat |
| Mate steering | `world.py:835`; `mating.py:225-245` | Blends 90% scent bearing into turn and thrust for mate-ready adults |
| Movement | `world.py:856-864,918-927` | No sensory input beyond the brain outputs |
| Eating | `world.py:567-622` | Within mouth reach, edible, awake, and recognised (`592-593`) |
| Carrion bites | `predation.py:233-235,333-341` | Within mouth reach and recognised |
| Regeneration | `world.py:990-1010` | Fixed rate (with seasonal factor) up to `max_count` |

Sense ranges at founder values (`config.toml:36,50,52,57`): mouth radius about 7; night sight about 16 (about 12 for algae) at night gene 5%; smell 18 on land, 26 in water.

### Evidence from existing reports

`audit_scripts/report_day_night.py`, plant items per awake creature-minute, night ÷ day, by thirds of each long run:

| Report (`reports/Evolution-20261231-…`) | First | Middle | Last | Night sightings (share of awake ticks) | Night gene (mean %) |
|---|---|---|---|---|---|
| `150947` | 0.94 | 0.99 | 0.97 | 13% → 60% | 13 → 52 |
| `171200` | 0.85 | 1.01 | 1.01 | 11% → 22% | 8 → 44 |
| `180959` | 0.88 | 1.02 | 0.97 | 13% → 34% | 11 → 34 |

The night gene evolves upward, so the night reduction shrinks during a run. In `180959`, night meals were about 83% detected by both senses; prior-recognition-only meals were 0.3%.

### Controlled experiments

Method: load a save (or a fresh `config.toml` world after 30 s warm-up), clamp light and visibility to full day or full night, change one mechanism by runtime override, and compare arms from the same starting state. Five worlds: fresh and saves `14-12-37`, `14-36-24`, `17-10-45`, `17-54-19`. Values are items per awake creature-minute relative to the night arm, mean of five worlds. One run per world and arm; random streams diverge after the first differing event.

**E1: natural food supply, 60 s (`audit_scripts/exp.py 60`)**

| Arm | Relative | Note |
|---|---|---|
| Day | 1.09 | Total items/s across the population: day 17.7, night 17.4 |
| Night, no smell | 1.04 | |
| Night, no food sight | 0.92 | Standing food 220 vs 165 |
| Night, neither sense | 0.01 | 99.9% of contacts rejected by the recognition check |
| Night, recognition check off | 0.99 | The check normally rejects 0.3% of contacts |
| Night, food inputs to brain zeroed | 0.94 | Day equivalent: 0.92 of night |
| Night, mate steering off | 1.04 | |
| Night, turn forced to 0, no mate steering | 1.19 | Straight lines do at least as well on average |
| Night, mouth radius halved | 0.76 | |
| Night, food supply ×3 | 2.71 | Total items/s ×2.85 |

**E2: 240 s, natural supply vs food held at 150 items (`audit_scripts/exp2.py`)**

| Arm | Natural supply | Constant food (range across worlds) |
|---|---|---|
| Day | 1.12 | 1.14 (0.90-1.44) |
| Night | 1.00 | 1.00 |
| No smell | 0.99 | 0.98 (0.94-1.02) |
| No food sight | 0.95 | 0.69 (0.32-1.04) |
| Food inputs to brain zeroed | 0.95 | 0.72 (0.29-1.07) |
| Night gene forced to 0 | not run | 0.68 (0.36-1.05) |
| Night gene 0 and no smell | not run | 0.64 (0.33-0.99) |
| Turn forced to 0, no mate steering | 1.26 | 1.03 (0.36-2.10) |
| Mate steering off | not run | 1.02 (0.97-1.07) |

Caveats for constant food: population sizes diverge widely between arms (mean final 117-295), so density effects are mixed in; the spread between worlds is large.

Mate steering changed the outputs on about 4% of awake creature-ticks, day and night.

Rough geometric estimate (not an experiment): at about 54 px/s, a 14 px mouth swath and 160 items on 1400×1000, blind sweeping would meet about 5 items per minute, against about 7 observed in E1.

### Classification

**Confirmed bugs**
- None found that explain night feeding.

**Potential design flaws (need a decision, not necessarily defects)**
1. Food supply is the binding limit, so the dashboard's "meals / min" cannot show perception quality (`world.py:990-1010`, `graphics/statistics.py:347-358`).
2. Smell is unaffected by darkness, omnidirectional and longer than night sight, so it substitutes for sight at feeding distance (`world.py:696-699`, `senses.py:144-168`).
3. Night sight at the 10% floor still exceeds the mouth radius for most creatures. With the gene forced to 0, about 21% had small-food sight shorter than the mouth.
4. "Food or carrion seen" counts sight only, so it suggests far less night detection than creatures have (`world.py:889-893`).
5. Sensory-memory directions are stored in the old observer frame and not updated for turning or movement (`memory.py:6-7,41-44`). This is documented in the code; its effect was not measured, and it has little bearing on night feeding.

**Legitimate emergent behaviour**
- Night-vision gene rising from about 5% to 30-60%. Upkeep is small (`0.08 × trait²`, `world.py:854-855`). Which pressure drives it was not tested.
- Passive sweeping as a viable strategy when food is abundant relative to mouth size and speed.

**Ruled out as main causes (for these populations)**
- Eating undetected food: the recognition check works (E1, neither sense).
- Mate-seeking instinct overriding food seeking: about 4% of awake ticks, 2-4% effect.
- Sensory memory or the 1 s recognition window: 0.3% of meals, and removing the check changes nothing.

**Unresolved hypotheses**
- Perception may decide *which* creature gets the food (selection) even when total intake is fixed. Not tested.
- Why straight-line movement beats evolved steering in some populations but not others (fresh founders: 5.25 vs 2.72 in E1). Possibly weak or harmful food-steering weights.
- Founder weights on the sensory-memory inputs start at zero (`world.py:382-392`); how much brains use them is unmeasured.
- Why meat meal rates move between sensory arms; too noisy to interpret.

### Proposed follow-up experiments
1. Repeat E2 with 5+ random seeds per world and population size held fixed (no births or deaths), to isolate per-creature search efficiency.
2. Sweep `regeneration_per_second` (5, 10, 25, 75) with day/night clamps to find where perception starts to affect intake.
3. Competition test: in one world, give half the creatures night gene 0 and half 1, and compare meals per awake minute between the halves.
4. Long evolution runs with `night_gene=0`, to see whether the night ÷ day ratio stays below 1.
5. Sweep smell range (0, 20, 45) against night floor (1, 10, 55%) under constant food.

### Reproducing
Run from the repository root with the project environment (`.venv\Scripts\python.exe audit_scripts\exp.py 60`). NumPy 1.x, which the project does not support (`pyproject.toml` requires 2.x), crashes the native kernel because its default integers are 32-bit on Windows.

The scripts only read saves and reports. Saves made before 17.3 do not load.

## A2. Do better senses help an individual competing for the same food? (2026-12-31)

No simulation code was modified. No fix has been implemented.

### Conclusion

**Yes, clearly, for night vision in the evolved, food-limited world.** Total consumption stayed pinned to regeneration (eaten ÷ spawned 0.99-1.00), but at night the night-gene-100% clones took **75.5%** of plant meals, and every seed gave almost the same result. In daylight the same gene is pure cost. So flat population intake (A1) does not mean perception is irrelevant: it moves food between individuals.

**Night vision helps much less with fresh genomes**, where food was abundant. There the extra intake roughly pays for the upkeep and no more.

**Smell gives at most a small advantage**, mostly close to the measurement noise.

This answers A1's unresolved question "does perception decide which creature gets the food?" for `17-54-19`: yes at night.

### Design

`audit_scripts/compete.py` (`.venv\Scripts\python.exe audit_scripts\compete.py`; 180 runs of 240 s, about 12 minutes).

- Half of the population is sampled and each creature is cloned into an A/B pair: same genome, brain weights and state, memory, energy, oxygen, heading, fatigue and predation record. An assertion checks this before every run. Population size equals the original (300 fresh, 226 saved).
- Only the tested trait differs: night gene 0 (A) vs 1 (B); smell trait 0 (A) vs inherited, mean 0.36-0.40 (B); or nothing (A/A noise control).
- Start positions are assigned at random, and every run is repeated with each pair's two positions exchanged.
- Five seeds. Each seed value below is the mean of the two exchanged runs. Intervals are 95% t intervals across seeds, not adjusted for the many comparisons.
- Light is clamped to full day or full night. Sensory upkeep is charged as normal.
- Disabled: births, predatory strikes, death. Also disabled: mate steering and its scent cost, because without births most adults would stay mate-ready and be steered 90% of the time.
- A creature that would have died is kept at energy 0.05 or oxygen 0.01; unpaid cost and time at zero are logged.

Worlds: `17-54-19` (saved, mean night gene 0.54); `fresh` (`config.toml`, seed varies, terrain fixed); and a supplementary `fresh-lean` (food cut to 40 at the start).

**`fresh-lean` did not achieve its purpose.** Founders eat more slowly than food regenerates, so stock climbed back to the cap (mean about 290 of 300). Neither fresh variant tests competition under regeneration limits; only `17-54-19` does (mean stock 43-72 of 300).

### Night gene 100% (B) vs 0% (A)

Per creature over 240 s. Energy is in model units. "Net" is food value eaten (before the capacity cap) minus all expenditure.

| World, light | Meals / awake min, A → B | B share of plant meals | Food energy, B−A | Net energy, B−A | Upkeep, B−A |
|---|---|---|---|---|---|
| `17-54-19`, night | 3.58 → 11.46 (+7.88 ±0.11) | 75.5% | +529 ±9 | **+525 ±7** | +19.2 |
| `17-54-19`, day | 7.46 → 7.35 (−0.11 ±0.24) | 49.6% | −6 ±16 | −24 ±16 | +19.2 |
| `fresh`, night | 2.57 → 3.19 (+0.62 ±0.33) | 52.7% | +14 ±11 | +8 ±13 | +19.2 |
| `fresh`, day | 3.23 → 3.25 (+0.02 ±0.23) | 50.2% | +1 ±11 | −19 ±10 | +19.2 |
| `fresh-lean`, night | 2.41 → 3.00 (+0.59 ±0.14) | 52.8% | +13 ±7 | +8 ±6 | +19.2 |
| `fresh-lean`, day | 3.02 → 3.06 (+0.04 ±0.19) | 50.4% | +3 ±9 | −17 ±8 | +19.2 |

`17-54-19` at night, further detail:

| Measure | A (gene 0) | B (gene 100%) |
|---|---|---|
| Energy actually absorbed | 236 | 632 |
| Movement expenditure | 148 | 136 |
| Total expenditure | 499 | 503 |
| Awake | 99.3% | 95.6% |
| Creatures that ever hit zero energy | 97% | 9% |
| Seconds at zero energy (of 240) | 87 | 1.2 |
| Unpaid energy cost | 55 | 1.0 |
| Time near full reserve | 0% | 11% |

B ate more than its clone in every pair on average across seeds. In the fresh worlds B won only 52-58% of pairs on meals.

In fresh worlds at night, B also slept more (awake 70% vs 78%) and moved less (movement −7), so meals per awake minute (+25%) overstates the gain in meals per creature (+11%).

### Smell on (B) vs off (A)

| World, light | Meals / awake min, B−A | B share of plant meals | Net energy, B−A | Upkeep, B−A |
|---|---|---|---|---|
| `17-54-19`, night | +0.12 ±0.18 | 50.4% | +4 ±15 | +3.3 |
| `17-54-19`, day | +0.33 ±0.09 | 51.1% | +16 ±8 | +3.3 |
| `fresh`, night | +0.12 ±0.13 | 51.0% | +2 ±5 | +3.1 |
| `fresh`, day | +0.04 ±0.13 | 50.5% | −1 ±4 | +3.1 |
| `fresh-lean`, night | +0.10 ±0.09 | 50.8% | +1 ±4 | +3.1 |
| `fresh-lean`, day | +0.06 ±0.20 | 50.6% | −1 ±9 | +3.1 |

Food energy gains from smell roughly equal its upkeep, except possibly in `17-54-19` by day.

### Depletion

Oxygen never reached zero in any run. Energy depletion was rare in the fresh worlds (2-5% of creatures, under 1 s on average) and common in `17-54-19` (about 37-45% of creatures, 12-18 s, in the day and A/A cells).

### Noise floor (A/A control)

Identical clones gave B−A between −0.16 and +0.04 meals per awake minute. In `17-54-19` both A/A cells leaned slightly against B (about −0.14, net −9 to −11), with intervals that just reach or exclude zero. The two cells share seeds and layouts, so they are not independent. Treat differences below about ±0.2 meals per awake minute, or ±15 energy, as not established. The night-gene result in `17-54-19` is about 40 times this floor; the smell results are at it.

### Limitations

- The food-limited result rests on **one saved population**. Seeds change which creatures are cloned, where they start and the random streams, not the evolutionary history.
- Food scarcity and evolved brains differ together between `17-54-19` and fresh, so this cannot say which produces the large effect.
- Gene 0 vs 100% is an extreme contrast. The saved brains evolved around 0.54. It says nothing about the shape of the benefit in between; upkeep grows with the square of the gene.
- No death: starving A clones kept competing, which real creatures would not. Differences after first depletion are not what a live run would show.
- No predation or mate seeking, both of which may reward or punish sight.
- Meals count plant items; carrion (only from carcasses already in the save) appears in energy.
- 240 s under one clamped light level, not a full day and night.

### Recommendations (for review; nothing implemented)

1. Do not treat flat population intake as a sensory defect. Night vision already gives a strong competitive advantage when food is scarce.
2. Decide whether darkness should also lower *total* feeding. If so, that is a food supply or geometry question, not a sensing fix.
3. Consider showing meals by night-gene and smell-gene band in the statistics, since population meals per minute hides this effect.
4. Next experiments: (a) repeat on `14-36-24` and `17-10-45`; (b) lower `regeneration_per_second` until fresh worlds are food-limited, to separate scarcity from brain evolution; (c) night gene 0/25/50/75/100% for the cost-benefit curve; (d) re-enable predation.
5. Review whether smell's cost and benefit are intended to be this close to neutral.

## A3. Do evolved steering and sensory memory beat simpler movement? (2026-12-31)

Save `17-54-19` only (226 creatures). No simulation code was modified. No fix has been implemented.

### Conclusion

- **Evolved steering gives a large advantage at every food density:** 4.2 times straight-line intake at 50 items, 3.0 times at 150 and 2.0 times at 450.
- **The brains make heavy use of sensory memory, and it helps:** disabling it lowers intake by 23% at 150 items.
- **Remembered directions go stale quickly**, yet rotating and translating them into the current frame **lowers** intake by 5%. The saved weights work with the representation they evolved on.

### Method

`audit_scripts/steering.py` (`--check`, then `steering`, then `memory`). 45 steering runs plus 10 memory runs, 240 s each, about 5 minutes in total.

- Food held at 50, 150 or 450 items (cap overridden, refilled every tick). The saved stock was 42 of 300.
- Full daylight. Five seeds (food placement and random streams). Arms with the same seed and stock start from an identical state.
- Disabled: births, death, predatory strikes, mate steering and its scent cost.
- **Depleted creatures** stay alive at effectively zero energy (`1e-300`), keep moving and can still eat. No energy is added: a small amount is lent only for the duration of the upkeep step and taken back (asserted every tick). Unpaid cost, events and time at zero are logged. Oxygen is floored at `1e-9`.
- Movement arms change only the turn output. Thrust, rest decisions and movement physics stay as evolved; mean speed was within 5% across arms.
  - *Straight:* turn = 0.
  - *Random:* turn drawn from ±0.8 and held for 1 s, matching the population's mean turn size of about 0.4.
- Memory arms: *existing*; *off* (all 18 memory inputs zero); *corrected* (the five directional traces re-expressed in the current position and heading; strengths and the three running averages unchanged). `--check` verifies the frame correction for a stationary target. The existing-memory arm is the neural steering arm at 150.

### Experiment 1: steering (mean of five seeds; per creature over 240 s)

| Stock | Arm | Meals / awake min | Food energy (gross) | Absorbed | Net (gross − costs) | Distance | Movement cost | Meals / 1000 distance | Ever at zero energy |
|---|---|---|---|---|---|---|---|---|---|
| 50 | neural | 8.32 | 563 | 535 | +60 | 16151 | 144 | 2.02 | 28% |
| 50 | straight | 1.98 | 135 | 135 | −359 | 16483 | 147 | 0.47 | 100% |
| 50 | random | 1.81 | 123 | 123 | −379 | 16311 | 146 | 0.44 | 100% |
| 150 | neural | 17.42 | 1161 | 648 | +666 | 15405 | 138 | 4.37 | 1% |
| 150 | straight | 5.76 | 387 | 386 | −102 | 16233 | 145 | 1.39 | 69% |
| 150 | random | 5.27 | 352 | 351 | −145 | 16100 | 144 | 1.27 | 78% |
| 450 | neural | 33.18 | 2161 | 652 | +1669 | 15064 | 135 | 8.31 | 0% |
| 450 | straight | 16.31 | 1064 | 628 | +590 | 14978 | 134 | 4.13 | 1% |
| 450 | random | 14.98 | 964 | 623 | +487 | 14720 | 131 | 3.80 | 3% |

- Every intake difference from neural had the same sign in all five seeds. Seed-to-seed standard deviation of meals per awake minute was at most 0.24.
- "Gross" counts the value of all food eaten; "absorbed" is what fitted into reserves. At 450, reserves are full 63% of the time for neural steering, so absorbed energy barely differs even though food removed differs twofold.
- Total expenditure differed by under 4%, so the advantage comes from intake.
- Creatures reached zero oxygen for 2-11 s on average in all arms. In a live run that is fatal.

### Experiment 2: sensory memory

**Saved weights.** Memory inputs are connected with weights comparable to live senses (RMS 0.235-0.248, against 0.29-0.31 for sight sectors and smell, 0.56 for direct food inputs). Under 2% are exactly zero, although founders start at zero. Their input values are larger than the live food senses (RMS 0.43 against 0.10-0.29).

**Output change with recurrent state fixed** (sampled once a second in the neural arm at 150; about 52,000 creature-samples per run):

| Inputs zeroed | Mean change in turn | Share changing turn by >0.1 | by >0.5 | Mean change in thrust |
|---|---|---|---|---|
| Sensory memory | 0.360 | 83% | 27% | 0.037 |
| Food sight | 0.329 | 72% | 26% | 0.030 |
| Smell | 0.014 | 5% | 0% | 0.002 |

Mean turn size without ablation was 0.40. Memory is far above the negligible threshold set beforehand (mean change < 0.05 and fewer than 5% of samples changing by > 0.1), so the behavioural comparison was run.

**Representation** (`memory.py:36-45`). A sighting stores strength 1 plus forward and left offsets, divided by sight range, in the observer's frame at that moment. All three decay with a 2 s half-life. Turning and movement are never applied, which the module header states (`memory.py:6-7`).

**Staleness** at 150 items (angle between the stored bearing and the true bearing of the remembered point; moving neighbours are treated as stationary):

| Trace age | Share of traces | Median bearing error | Error > 90° |
|---|---|---|---|
| 0-0.5 s | 28% | 31° | 14% |
| 0.5-1 s | 16% | 88° | 48% |
| 1-2 s | 20% | 113° | 65% |
| 2-4 s | 20% | 119° | 68% |
| 4-9 s | 15% | 110° | 62% |

Weighted by trace strength, the mean error is 76° (88° at 50 items, 62° at 450). Traces include items since eaten.

**Behaviour** at 150 items:

| Memory | Meals / awake min | Difference (95% interval) | Meals / 1000 distance | Net | Time near full reserve |
|---|---|---|---|---|---|
| Existing | 17.42 | | 4.37 | +666 | 34% |
| Off | 13.45 | −3.97 ±0.05 | 3.34 | +383 | 19% |
| Corrected | 16.48 | −0.94 ±0.24 | 4.09 | +597 | 31% |

Removing memory also removes an input the weights were tuned around, so the 23% loss is the dependence of these brains, not the value memory would have to a population evolved without it. The same applies to the corrected arm: it does not show that correct directions are worse in principle.

### Relation to earlier findings

A1 reported that brain food inputs add little and that straight lines can do as well. That concerned **total intake under natural regeneration**, which is capped by supply. With the stock held constant, this population's steering is decisive. A1's founder result (straight beats evolved steering) is not tested here.

### Classification

**Confirmed bugs**
- None found.

**Potential design flaws**
- Memory directions are not updated for turning or movement, so most traces older than 0.5 s point the wrong way. It is documented behaviour; whether it is intended to matter this much needs a decision.

**Legitimate emergent behaviour**
- Food-directed steering that doubles to quadruples intake.
- Reliance on raw memory traces as they are represented.

**Unresolved hypotheses**
- What the brains use stale traces for (for example as a record of recent turning, or a "food was near" signal carried by strength). Not tested.
- Whether a population evolved with corrected memory would beat one evolved with raw memory.
- Whether the steering advantage also appears as an individual advantage in mixed competition; each arm here applied one strategy to everyone.

### Limitations

- **One evolved population.** Seeds vary food and random streams, not evolutionary history. The very small spread between seeds is not evidence of generality.
- **No death or reproduction**, so density is fixed. Depleted creatures keep competing and moving, which real ones would not; the straight and random arms spend much of each run depleted.
- No predation or mate seeking, daylight only, one 240 s window.
- Constant food removes supply limitation and depletion of local patches is immediately refilled at random places.
- Random steering is one definition among many.
- Ablation sizes show how much outputs depend on inputs, not whether the change is helpful.

### Recommendations (for review; nothing implemented)

1. Do not replace or simplify neural steering; it carries a large advantage.
2. Do not "fix" memory directions in existing saves. It would reduce this population's intake and change behaviour of saved worlds.
3. If corrected memory is wanted as a design change, make it opt-in for new worlds and compare populations evolved from founders under each representation.
4. Next experiments: repeat on `14-36-24` and `17-10-45`; zero memory strength, forward/left and averages separately to see what is used; a mixed-competition test of memory on and off.


## A4. Are creature-to-creature interactions driven by senses and evolved behaviour? (2026-12-31)

No simulation code was modified. No fix has been implemented.

### Conclusion

- **Evolved brains use creature senses to steer away from neighbours, not towards them.** Disabling those senses makes creatures run into each other more.
- **No pursuit was found.** Attacks happen when a neighbour that is already in front comes within reach. The target is chosen by code (nearest visible neighbour); the brain only decides whether the attack urge is on.
- **Avoidance is real but indiscriminate.** It protects against predation (in the active-predation save), but the response is the same for smaller, larger, weak-jawed and strong-jawed neighbours.
- **Mate approach is almost entirely the hardcoded scent instinct.** It overrides the brain, ignores willingness, and often follows trails of creatures that cannot currently mate.

### Implementation (code inspection)

| Stage | Location | Behaviour |
|---|---|---|
| Sight of creatures | `neighbours.py:105-166`, `senses.py:76-83` | Nearest visible neighbour (position, relative size, relative velocity) and nearest per 7 sectors (proximity, size, radial speed). Limited by night reach, FOV, target size, motion and cover |
| Vibration | `neighbours.py:34-61` | Strongest moving neighbour, same medium, 360°, range 20 land / 40 water |
| Touch | `neighbours.py:98-100` | One bit, no direction |
| Pain | `predation.py:322-323`, `world.py:802-804` | Scalar after being hit |
| Memory | `memory.py:50-52` | Neighbour trace (A3 limitations apply) |
| Smell | `senses.py:144-168` | Food and carrion only. **Creatures do not smell each other in the brain** |
| Mate scent | `mating.py:134-245` | Feeds hardcoded steering only; not a brain input |
| Attack target | `neighbours.py:154-155`, `predation.py:295-304` | Hardcoded: nearest visible neighbour, contact distance + 2. Neural: urge > 0.12 |
| Mate steering | `mating.py:225-245` | Every awake, mature, fed, off-cooldown adult: 90% of turn and thrust point at the strongest scent puff. Willingness is not checked |
| Mating | `mating.py:247-301` | Automatic when two willing, eligible, compatible creatures are within 12; no perception needed |

No input describes another creature's attack, armour, willingness or relatedness. A threat can only be judged by size and movement.

### Method

`audit_scripts/interact.py` (`--check`, no argument, then `--report`) and `audit_scripts/interact_brains.py` (static probe, no simulation).

- Saves `17-54-19` (226 creatures) and `13-32-45` (233). `13-32-45` was added because `17-54-19` has almost no predation: no kills in the last recorded minutes (mean attack trait 9%), confirmed by 0 predation deaths in all 5 baseline runs.
- `13-32-45` has different settings: maturity age and mating cooldown are 12 s (200 s and 30 s in `17-54-19`).
- Full daylight, natural food, mortality, predation, reproduction and all costs on. 240 s, 5 seeds (random streams). Arms with the same save and seed start from the same state.
- Arms: **base**; **blind** (a random half of creatures has all creature inputs to the brain zeroed: neighbour, creature sight sectors, touch, vibration, neighbour memory; pain kept); **no instinct** (scent steering weight 0; scent cost kept).
- The blind half is compared with the sighted half *in the same run*. The base arm records the same split without applying it (A/A control).
- Same-state probe: on every tick the brain is also evaluated with creature inputs zeroed, from the same recurrent state. "Toward" = turn difference × sign of the neighbour's side.
- Budget: 34 of 35 runs (30 × 240 s plus 4 × 5 s integrity checks). The checks showed instrumented and uninstrumented runs end in identical states.

Rates are per awake creature-minute unless stated. Intervals are 95% t intervals over 5 seeds, not adjusted for the many comparisons.

### Detection and approach

Blind half against sighted half, blind arm:

| Measure | `17-54-19` sighted → blind | `13-32-45` sighted → blind |
|---|---|---|
| Contact onsets / min | 19.10 → 21.85 (+2.75 ±0.32) | 15.61 → 23.09 (+7.48 ±0.39) |
| In contact within 2 s of first sighting | 12.5% → 14.6% | 7.6% → 13.1% |
| Plant meals / min | 7.92 → 7.35 (−0.57 ±0.20) | 7.96 → 8.68 (+0.72 ±0.30) |

A/A control (base arm): contact differences −0.08 ±0.43 and −0.38 ±0.55; reach differences within ±0.4 points.

Same-state probe (base arm):

| Measure | `17-54-19` | `13-32-45` |
|---|---|---|
| Mean turn toward neighbour from creature inputs | −0.067 ±0.003 | −0.309 ±0.010 |
| RMS of that turn change | 0.53 | 0.69 |
| Smaller / similar / larger neighbour | −0.070 / −0.067 / −0.065 | −0.305 / −0.309 / −0.314 |
| Thrust change | −0.024 | −0.010 |

Static probe (each brain, synthetic same-size neighbour): 2% of brains in `17-54-19` and 0% in `13-32-45` turn towards it by more than 0.1; 18% and 93% turn away by more than 0.1. In `13-32-45`, the 64 creatures with a kill and the 45 with attack ≥ 50% turn away too (means −0.26 and −0.27).

**Deliberate or accidental encounters?** Most contacts were preceded by a sighting within 1 s, but blind creatures show a similar share (83% against 85% sighted in `17-54-19`, 73% against 69% in `13-32-45`) and have *more* contacts. Seeing the other first is a by-product of forward movement, not evidence of navigation. Without the mate instinct, encounters are accidental and partly prevented by steering away.

### Hunting and avoidance (`13-32-45`)

| Blind arm, per minute | Sighted | Blind | Difference |
|---|---|---|---|
| Strikes made | 5.54 | 7.64 | +2.09 ±0.50 |
| Kills made | 0.76 | 1.11 | +0.34 ±0.17 |
| Times struck | 5.31 | 7.94 | +2.63 ±0.42 |
| Predation deaths | 0.70 | 1.20 | +0.50 ±0.09 |
| Strikes per contact-and-ready tick | 0.216 | 0.160 | −0.055 ±0.026 |

A/A control: strikes −0.09 ±0.29, deaths −0.03 ±0.02.

- **Disabling creature senses does not reduce hunting.** Blind creatures strike and kill more, because they collide more and the target is chosen by code. They are less likely to strike on any one contact tick.
- **Avoidance works:** sighted creatures die to predation 42% less often than blind ones in the same world.
- **The attack urge barely depends on sensing.** With a sighted neighbour the urge is on 39.9% of ticks in contact and 39.2% apart; without creature inputs 37.7% and 41.3%. In `17-54-19` creature inputs *suppress* the urge (3.7% against 7.2%).
- **No size selectivity:** strikes on >10% larger and >10% smaller targets are about equal (18.5% and 19.4%).
- **No pursuit:** with the urge on, the chance of contact after a first sighting is about the same as with it off (7.2% against 6.8%).

### Mating and pheromones

| | `17-54-19` base → no instinct | `13-32-45` base → no instinct |
|---|---|---|
| Births in 240 s | 168 → 141 | 705 → 427 |
| Births per eligible creature-minute | 5.30 → 1.36 | 8.98 → 1.45 |
| Eligible adults (share of creature ticks) | 3.6% → 12.3% | 8.9% → 34.7% |
| Contact onsets / min | 17.56 → 17.01 | 14.32 → 9.90 |
| Predation deaths | 0 → 0 | 584 → 303 |

- **Success depends mainly on the instinct.** Without it each eligible creature breeds 4-6 times less often. Total births fall less, because creatures stay eligible until they meet by chance.
- **It overrides the brain.** While steered, the mean turn change is 0.71 (outputs span −1 to 1), and 51-54% of neural turns larger than 0.1 are reversed.
- **It is the only approach behaviour found.** After a first sighting, steered creatures make contact more often than average (15.6% against 11.9%; 19.8% against 6.9%). With the steering weight at 0 the corresponding creatures are at the average (11.2% against 11.7%; 4.9% against 5.1%).
- **Willingness is ignored but rarely matters:** 4-6% of followed trails involve an unwilling follower or target. About 95% of eligible creatures are willing. Genetic incompatibility blocked almost nothing.
- **Stale trails:** 55% (`17-54-19`) and 49% (`13-32-45`) of followed trails belong to a creature that cannot currently mate (asleep, cooling down or underfed; in `13-32-45`, 7 of the 49 points are dead owners). Puffs last up to 12 s.
- **Interference with survival:** in `13-32-45`, eligible creatures with the steering weight at 0 receive 19% of strikes while making up 35% of creature ticks; steered creatures receive 9% of strikes for 9% of ticks. This suggests the instinct cancels the protection from avoidance, but the groups differ in composition (not a controlled test). Removing the instinct also lowers contacts and predation deaths, mixed with the effect of fewer newborns appearing next to their parents.
- **Feeding:** no interference was measurable; population intake is capped by food supply (A1).

### Classification

**Confirmed implementation bugs**
- None found.

**Hardcoded behaviour that bypasses neural decisions** (code inspection, effects measured)
- 90% mate-scent steering of turn and thrust.
- Attack target and strike range.
- Automatic mating on contact.

**Meaningful evolved behaviour** (experimental)
- Steering away from neighbours, which reduces collisions in both populations and predation deaths in `13-32-45`.
- Fewer attacks in `17-54-19`, where the attack trait has evolved down and creature inputs suppress the urge.

**Potential design flaws** (need a decision)
1. Brains cannot perceive mate scent, willingness, attack or armour, so neither mate choice nor threat recognition can evolve.
2. Hunting needs no pursuit: nearest-neighbour targeting plus frequent contacts is enough.
3. Mate steering ignores whether the trail's owner can still mate.
4. Mate steering has no exception for danger, pain or anything else.

**Unresolved hypotheses**
- Why pursuit does not evolve: it may cost more in being hit than it gains, or the mate instinct and crowding already supply enough targets.
- Whether avoidance evolved mainly against predators or against crowding and competition for food. `17-54-19` avoids weakly despite having no current predation.
- Whether the instinct raises each creature's predation risk (suggested, not controlled).

### Limitations

- Two saved populations, with different settings; seeds vary random streams, not evolutionary history. Nothing here shows what other or longer-evolved populations would do.
- Runs diverge after the first differing event, and births and deaths change population composition. Arm-level comparisons (instinct on/off) mix these effects; the within-run half split is the stronger evidence.
- Newborns are split at random and do not inherit their parent's condition, so evolution during a run is not tested.
- Zeroing inputs shifts brains away from the inputs they evolved with. The blind half shows what these brains depend on, not what a population evolved without the sense would do.
- Visual "first sighting" uses only the nearest visible neighbour; detection by sector cells or vibration alone is not counted as an event.
- Contact onsets count each re-entry into contact range, including jitter from the separation push.
- Full daylight only.

### Proposed follow-ups (not run)

1. Vary only the steering weight (0, 30, 60, 90%) and hold births fixed, to isolate the instinct's effect on predation risk.
2. Steer only toward eligible, willing targets, to measure the cost of stale trails.
3. Long evolution runs with mate scent (and target jaw strength) as brain inputs, to see whether approach and discrimination evolve.
4. Repeat the half split on `17-10-45` and `long test`.
5. Disable each creature sense separately to see which carries avoidance.

## A5. Why do aquatic and terrestrial specialists rarely emerge? (2026-12-31)

No simulation code was modified. No fix has been implemented.

### Conclusion

- **Respiration selects strongly for generalists.** Missing the middle costs death by suffocation; the reward for matching a medium is a few percent of energy.
- **The terrain is fine-grained compared with how fast creatures move.** The median water cell is 32 units from land and the median land cell 44 from water; creatures cover about 70 units per second. A full specialist has 12-20 s of air in the wrong medium, and creatures change medium about 7 times per minute.
- **Creatures do not choose a habitat.** Brains use the oxygen input to ease off, but do not leave the medium that is draining them.
- **Swimming specialisation partly defeats itself.** Moving slowly in a medium makes a creature stay there longer.
- **No implementation defect was found.** The oxygen update reproduces exactly from the documented formula.

### Active rules (code inspection)

| Rule | Location |
|---|---|
| Extraction `e` = `aquatic` in water, `1 - aquatic` on land | `world.py:851` |
| Demand = `0.52 + 0.74 r/(1+r)`; oxygen change = `(2e - demand) dt / 12`, clipped to 0-1 | `respiration.py:13-16`, `world.py:896-900` |
| `r` = basal (incl. turning, temperature, rest multiplier, neural, smell, night, fins) + digestion + thrust × movement cost | `world.py:850-897` |
| Genetic basal cost × `1 + swing (1 - 2e)`; swing 0.17 in this save | `respiration.py:8-10`, `world.py:852` |
| Land slope raises movement cost up to +60%; fins lower it in water | `mobility.py:17`, `world.py:875-876` |
| Speed × `1 + 0.8 (swim - 0.5)` in water, `1 - 0.8 (swim - 0.5)` on land; water also drags up to 25%. No upkeep, no effect on cost per second | `mobility.py:19-20,39`, `world.py:865` |
| Brain inputs about habitat: oxygen level, water depth here, slope and depth ahead, temperature mismatch. Not its own `aquatic` or `swim` | `world.py:659-688` |

### 1. Oxygen budget (analytic; `habitat_phys.py`, `habitat_validate.py`)

A creature does not lose oxygen only if `e >= demand / 2`. So one trait value works in **both** media only inside `demand/2 ... 1 - demand/2`:

| Rate `r` | Demand | Trait window for both media | Seconds from full to empty at e = 0 / 0.2 / 0.4 |
|---|---|---|---|
| 0.4 | 0.73 | 0.37-0.63 | 16 / 36 / never |
| 1.0 | 0.89 | 0.45-0.55 | 14 / 25 / 133 |
| 1.85 | 1.00 | 0.50 only | 12 / 20 / 60 |
| 2.5 | 1.05 | none | 11 / 19 / 48 |

- Saved creatures run at a median `r` of 1.5-1.95 (five saves), so the window is narrow or closed.
- In `17-54-19`, median awake thrust is 1.00 (95% of creatures above 0.9). Mean oxygen rate is 2.2 on land and 1.7 in water.
- An exact generalist (0.5) therefore drains slowly on land at full effort and recovers very slowly in water. Filling from empty takes 109 s at e = 0.5 and 11 s at e = 1 (at `r` = 1).
- **Standing still does not always help.** With thrust 0, 5-24% of saved bodies still lose oxygen on land and 1-14% in water (five saves), because basal costs alone put demand above their extraction.
- **Specialist reward:** in `17-54-19`, forcing every body to `aquatic` 1 gives 1.26 energy/s in water against 1.35 at 0.5 (-6%), and 1.60 against 1.51 on land (+6%). Faster refilling is wasted once the reserve is full. At 0.6 or higher every body drains on land; at 0.4 or lower every body drains in water (half thrust).

**A3's 2-11 s at zero oxygen.** Replaying three A3 runs (neural, stock 150, mortality off): 68-76% of zero-oxygen time was on land (3.0-4.4% of land time against 1.4-2.3% of water time), and 83-89% of it was in the medium where that creature extracts less than 0.5. It comes from full-effort movement, land slope costs and traits slightly off 0.5.

### 2. Recorded history in the saves (`habitat_static.py`, no simulation)

Seven older saves no longer load (sleep state format), so six saves were used.

- Mean `aquatic` stayed between 0.48 and 0.53 in every birth cohort of every save, up to 397 generations. Standard deviation ended at 0.03-0.05.
- `17-54-19`, completed lives:

| Distance of `aquatic` from 0.5 | Lives | Mean life (s) | Offspring | Died of hypoxia |
|---|---|---|---|---|
| < 0.05 | 12594 | 349 | 2.04 | 8.8% |
| 0.05-0.10 | 1607 | 256 | 1.57 | 25.1% |
| 0.10-0.20 | 253 | 206 | 1.18 | 45.1% |

  `14-36-24`, `17-10-45` and `long test` show the same gradient.
- Mean `swim` drifted down (towards land speed) in some saves: 0.50 → 0.25 (`17-10-45`), 0.51 → 0.28 (`long test`), 0.49 → 0.42 (`17-54-19`); it stayed near 0.5 in `14-36-24`.
- No save ever recorded a life with `swim` of 0.8 or more, and no living creature has `swim` and `aquatic` both at a land or water extreme.

### 3. Behaviour (`habitat.py behaviour`, 15 runs)

`17-54-19`, 240 s, 5 seeds, full daylight, natural food, mortality, predation, reproduction and mate steering on. In the blind arms a random half has the input hidden from the brain only; physiology is unchanged. The base arm records the same split without blinding (A/A). 95% t intervals over seeds, not adjusted for multiple comparisons.

| Measure (A = sighted half, B = blinded half) | Base A / B | Oxygen hidden A / B | Terrain hidden A / B |
|---|---|---|---|
| Hypoxia deaths per land-minute | 0.058 / 0.044 | 0.049 / 0.076 | 0.053 / 0.052 |
| Hypoxia deaths per water-minute | 0.027 / 0.021 | 0.026 / 0.034 | 0.027 / 0.015 |
| Thrust on land, oxygen < 0.25 | 0.91 / 0.89 | 0.90 / 0.98 | 0.90 / 0.89 |
| Medium changes per minute | 7.2 / 7.3 | 7.2 / 7.1 | 7.1 / 6.9 |
| Time in water | 49% / 50% | 49% / 50% | 49% / 49% |
| Share of meals in water | 51% / 51% | 51% / 51% | 53% / 49% |

- **Oxygen is used, to slow down.** Sighted creatures cut thrust on land as oxygen falls. Hiding it raised land hypoxia deaths by 0.028 ± 0.016 per land-minute (A/A difference -0.014 ± 0.009).
- **Fixed-state probe:** changing the oxygen input from 1.0 to 0.15 changes turn by 0.28 on average, lowers thrust by more than 0.1 in 16% of creature-samples, raises it in none, and raises the sleep output.
- **No habitat escape.** With oxygen below 0.25 on land, creatures left the medium 6.8 times per minute against 7.1 when full. After oxygen fell below 0.3, 57-64% died and only 3-8% climbed back above 0.6 in the run (the rest were still in between at the end).
- **Terrain inputs matter little.** Hiding them lowered the water share of meals by about 4 points and did not change land hypoxia.
- **Inherited traits and actual use differ.** Over 900 creature records of at least 60 s: correlation of time in water with `aquatic` +0.17, with `swim` -0.15; only 0.6% spent more than 90% of the time in one medium.
- Hypoxia was roughly a fifth of deaths; starvation most of the rest.

The base-arm A/A halves differ in some measures by more than their intervals (net energy, land hypoxia), so intervals understate the noise. Treat the oxygen result as solid in direction (thrust mechanism plus deaths), not in exact size.

### 4. Trait overrides (`habitat.py traits`, 15 runs)

75 creatures cloned three times each; only one trait differs. Random saved positions, full oxygen at the start, natural food, mortality on; births and mate steering off. 240 s, 5 seeds.

| Trait | Alive (min per creature, of 4) | Plant meals per creature | Meals per alive-minute | Time in water | Hypoxia deaths per minute in the bad medium |
|---|---|---|---|---|---|
| `aquatic` 0 | 0.90 | 10.5 | 11.6 | 43% | 2.37 (water) |
| `aquatic` 0.5 | 3.57 | 63.6 | 17.8 | 49% | 0 |
| `aquatic` 1 | 0.96 | 11.4 | 11.8 | 57% | 2.20 (land) |
| `aquatic` 0.4 | 2.73 | 26.7 | 9.8 | 50% | 0.26 (water) |
| `aquatic` 0.5 | 3.18 | 33.9 | 10.6 | 50% | 0 |
| `aquatic` 0.6 | 2.73 | 26.6 | 9.7 | 51% | 0.24 (land) |
| `swim` 0 | 3.13 | 29.3 | 9.4 | **63%** | 0.002 land, 0.008 water |
| `swim` 0.5 | 3.34 | 36.2 | 10.8 | 47% | 0.023 land, 0.003 water |
| `swim` 1 | 2.47 | 22.1 | 8.9 | **30%** | 0.042 land, 0.000 water |

Meals per creature differ from the 0.5 group by 52-53 (`aquatic` 0/1), 7 (0.4/0.6), 7 (`swim` 0) and 14 (`swim` 1); all intervals exclude zero. Compare rows only within a block: density differs between the three experiments.

- **Respiratory extremes are not viable**: 97-99% die, whichever medium they start in. Even ±0.1 costs about 0.45 minutes of life and 21% of meals.
- **Time in water barely responds to `aquatic`** (and the difference at the extremes may be survivorship).
- **Time in water follows speed.** `swim` 0 is slow in water and spends 63% of its time there; `swim` 1 is slow on land and spends 70% on land. Creatures do not steer towards where they move well.
- **Generalist swim did best here.** `swim` 1 was clearly worst. `swim` 0 was close to 0.5 but still behind, although saved populations sit at 0.25-0.42, so the optimum probably lies between.

**Data caveat:** the script's "spent" and "net energy" figures include the reserve removed at death (`predation.py:366-376`), so they are not reported for these arms. Use the analytic energy figures above. Cost per distance follows from the speed rule: at `swim` 1 it is 1.67× on land and 0.71× in water relative to 0.5 (before drag), and the reverse at `swim` 0.

### Food and terrain

Algae (50% of spawns) is placed in water, fruit and fungi on land, 90% habitat-biased. Land items are worth more (mixed mean 22.5 against 15), so about 60% of spawned energy is on land. Meals split about 50/50 and time in water (49%) is close to the water area (45%): no sign that creatures choose habitat by food. Food distribution was not varied experimentally.

### Cause ranking

| Candidate | Verdict |
|---|---|
| Implementation defect | **Not found** |
| Weak or asymmetric genetic trade-offs | **Main cause (respiration).** Lethal penalty, reward of a few percent. Swim is symmetric with no upkeep and gives weak net selection |
| Environment and resources | **Main cause (terrain scale).** Patches are crossed within seconds. The role of food distribution is untested |
| Insufficient neural adaptation | **Contributing.** No habitat-keeping behaviour, so a specialist cannot stay home |
| Legitimate advantage of generalism | **Yes, under the current rules.** It is the adaptive outcome, not a failure to evolve |

**Unresolved hypotheses**
- Specialisation may need trait and habitat-keeping behaviour to evolve together, with less fit intermediates. Overrides here are acute: the brains evolved around `aquatic` 0.5.
- The downward `swim` drift may be a way to spend less time on land, where breathing is harder (supported by the clone arm's low-oxygen episodes: 0.019, 0.031, 0.064 per minute for `swim` 0, 0.5, 1) or a response to richer land food. Not separated.
- Larger water and land regions might let shore-avoiding behaviour and specialists evolve. Not tested.

### Limitations

- Behaviour and overrides use one saved population; seeds vary random streams, not history.
- 240 s under full daylight; night, seasons and daily temperature change were not tested.
- Clones are moved to random positions and do not reproduce.
- Seven older saves could not be loaded.

### Design options (need a decision; none tested or implemented)

Only if stronger specialisation is wanted. Each changes balance and should be opt-in so existing saves behave as before.
1. Larger, more separated land and water regions (terrain setting for new worlds).
2. A softer penalty in the wrong medium, or a larger oxygen reserve.
3. A larger reward for matching (speed or feeding, not only basal cost).
4. Let brains perceive their own extraction or whether oxygen is rising.

### Proposed follow-ups (not run)

1. Long evolution in new worlds with large water and land regions, 5 seeds, against the current terrain.
2. Start populations at `aquatic` 0.2 and 0.8 in such worlds and see whether shore avoidance evolves.
3. `swim` 0.25 against 0.4 and 0.5 clones, to locate the optimum.
4. Food placement swapped or unbiased, to test its effect on the `swim` drift.

### Run budget and reproducing

35 of 35 runs: 2 identity checks (5 s; instrumented and plain runs ended identically), 15 behaviour, 15 trait, 3 A3 replays. Single-tick formula checks are not counted.

    .venv\Scripts\python.exe audit_scripts\habitat_static.py
    .venv\Scripts\python.exe audit_scripts\habitat_phys.py
    .venv\Scripts\python.exe audit_scripts\habitat_validate.py
    .venv\Scripts\python.exe audit_scripts\habitat.py check | behaviour | traits
    .venv\Scripts\python.exe audit_scripts\habitat_a3.py

## A6. Is sleeping adaptive, and have shelter seeking and sleep timing evolved? (2026-12-31)

No simulation code was modified. No fix has been implemented.

### Conclusion

- **"Sleep" is mostly a one-tick flicker, not rest.** Median bout 0.03 s (one tick); 89-97% of bouts are under 0.5 s; almost none exceed 10 s. Creatures start sleeping 6-28 times a minute.
- **Evolution has suppressed it.** Saved brains sleep in 0.4-7% of same-state probes (up to 13% when fully tired), against 41% for random weights on the same inputs. Saved history falls from 12-22% asleep in the earliest window to 1-11% in the latest.
- **It is at best weakly adaptive.** Where it is most common (`long test`, 12%), removing it gave slightly more offspring and twice the suffocation deaths.
- **Most creatures die before fatigue matters.** Median completed life is 55-286 s; one waking allowance is 420-450 s.
- **Shelter seeking has not evolved.** Time in cover equals the cover share of the map, tired or not.
- **Sleep timing has not evolved in any consistent direction.** The 2x day/night difference did not recur in fresh runs from a saved state.
- **No confirmed bug.** Missing hysteresis is the main design weakness.

### Mechanics (code inspection; settings per save)

| Rule | Location |
|---|---|
| Asleep if sleep output > `0.20 - 0.16 × min(1, fatigue)`; re-decided every tick, no hysteresis or minimum bout | `rest.py:72-75` |
| Fatigue +1 per waking allowance (`(1 - sleep_pct) × day` = 420-450 s); recovers 1 in `sleep_pct × day / metabolism^0.5` = 150-180 s of sleep | `rest.py:88-94` |
| Fatigue does not depend on movement, activity or food; metabolism changes recovery only. Newborns start at 0 | `rest.py:88-94`, `world.py:98` |
| Asleep: no turning, thrust, attack, eating, mating or mate steering; basal and thermal cost × 0.45-0.5 | `rest.py:101-104`, `world.py:591,848-864`, `mating.py:229,251` |
| Awake: basal × `1 + pressure_cost × min(1,f)^2 + debt_cost × clip(f-1,0,1)^2` (each 0.35-0.45) | `rest.py:103-104` |
| Debt: speed and turning fall by up to 20-30% between fatigue 1 and 2. No damage or death from deprivation | `rest.py:95-97` |
| Waking is by output falling below threshold, or forced for 1 s by damage | `rest.py:70`, `predation.py:324-326` |
| Sleepers lose evasion (hit chance 1.00 against 0.71-0.76 awake); damage multiplier 100% | `predation.py:312-317` |
| Cover hides creatures (up to 75%, less at short range) and food (35% shorter sight). No effect on sleep or physiology | `rest.py:39-45`, `neighbours.py:116-122`, `senses.py:63-65` |

Brain inputs relevant to sleep: energy, light, fatigue (capped at 1), cover here and ahead (no left/right), oxygen, senses of creatures and food. There is no clock. Sleeping and waking are neural decisions; the fatigue threshold, forced waking and everything sleep does are hardcoded. Being awake with low thrust is a separate form of rest: it saves movement cost but builds fatigue and allows eating.

### 1. Saves (`sleep_static.py`, no simulation)

| Save | Asleep day / night, all history | Living fatigue median / share >1 | Median life (s) | Lives longer than one allowance |
|---|---|---|---|---|
| `13-32-45` | 5.6% / 4.9% | 0.09 / 0% | 55 | 0.3% |
| `14-12-37` | 20.8% / 16.0% | 0.37 / 13% | 220 | 20% |
| `14-36-24` | 4.3% / 2.9% | 0.49 / 20% | 235 | 22% |
| `17-10-45` | 8.7% / 4.6% | 0.34 / 4% | 249 | 16% |
| `17-54-19` | 4.3% / 3.6% | 0.47 / 12% | 286 | 30% |
| `long test` | 8.9% / 5.1% | 0.36 / 9% | 251 | 17% |

6-58% of living creatures older than 60 s had never slept, depending on the save.

### 2. Physiology (`sleep_probe.py physio`, one forced tick per state)

| Save | State | Energy/s, fatigue 0 → 2 | O2 rate r, fatigue 0 → 2 | Share losing oxygen |
|---|---|---|---|---|
| `17-54-19` | awake | 1.92 → 2.41 | 1.88 → 2.43 | 48% → 78% |
| `17-54-19` | asleep | 0.95 | 0.85 | 3% |
| `17-10-45` | awake | 2.16 → 2.93 | 1.81 → 2.56 | 44% → 86% |
| `17-10-45` | asleep | 1.23 | 0.84 | 0% |
| `13-32-45` | awake | 2.44 → 2.86 | 2.05 → 2.49 | 58% → 70% |
| `13-32-45` | asleep | 1.18 | 0.74 | 4% |

- Sleep saves about 0.9-1.3 energy/s and refills oxygen. It also gives up eating: in `17-54-19` a waking second absorbs about 2.1 energy, so a second asleep is about 1 energy worse than a second awake.
- Full deprivation (fatigue 2) adds 0.4-0.8 energy/s and slows movement. Few creatures live long enough to reach it.

### 3. Neural probes (`sleep_probe.py brains`, six saves)

- **Fatigue:** raising the input from 0 to 1 changes the share asleep by -1 to +2 points through the network; the hardcoded threshold adds 0.5-12 points.
- **Light, energy, cover:** effects are small (mostly under 7% of creatures change state) and differ in sign between saves. For example, cover here raises the sleep output in `13-32-45` and `long test` and lowers it in `17-54-19`.
- **Oxygen:** the most consistent input. Low oxygen raises the sleep output in all six saves (+0.02 to +0.19).
- **Threats:** a creature ahead never wakes sleepers reliably (0-0.9% of creatures wake), and in `long test` raises the sleep output.
- The random-weight control keeps the saved creatures and inputs but redraws weights without recurrence; it is not a simulation of real founders.

### 4. Behaviour (`sleep_run.py`, 30 runs of 600 s = one day/night cycle, 5 seeds, natural light and food)

Groups are random halves (or thirds) of one population, sharing food. 95% t intervals over seeds, not adjusted for multiple comparisons.

| Measure (base runs) | `17-54-19` | `13-32-45` | `long test` |
|---|---|---|---|
| Asleep, day / night | 0.9% / 0.9% | 2.9% / 4.5% | 11.8% / 12.3% |
| Bouts under 0.5 s | 97% | 92% | 89% |
| Time with fatigue >1 | 14% | 0% | 11% |
| Predation deaths per creature-minute | 0.00 | 0.65 | 0.16 |

| `long test` arm | Difference from the group behaving normally |
|---|---|
| Sleep disabled | offspring/min +0.015 ±0.013; suffocation/min +0.017 ±0.012 (0.017 → 0.035); meals/min +0.82 ±0.40; total deaths and predation unchanged |
| Fatigue input hidden | nothing outside its interval, including time asleep (-0.4 ±2.6 points) |
| Forced 90 s nap at midday, against never sleeping | offspring/min -0.045 ±0.028; suffocation -0.022 ±0.003; deaths -0.037 ±0.037 |
| Forced 90 s nap at midnight, against never sleeping | offspring/min -0.021 ±0.028; suffocation -0.014 ±0.020; deaths -0.025 ±0.004 |
| Midnight against midday nap | offspring/min +0.023 ±0.012; other measures within their intervals |

- A consolidated nap tends to trade offspring for fewer deaths. The never-sleeping group in that arm is also denied its own one-tick sleep.
- A midnight nap cost fewer offspring than a midday nap. It is one comparison among many, so treat it as a lead. Brains did not show a matching preference.

### 5. Day against night

- Saves show day/night ratios of 1.15-1.9 over their histories (2-2.6 in some windows of `17-10-45` and `long test`).
- One-day runs from saved states gave ratios of 0.6-1.0. Four-day repeats on `long test` (`sleep_daynight.py`, 3 runs of 2400 s) gave 0.77-1.56 per day with no consistent sign.
- Probes on the same states show the light input shifting sleep by 1-3 points, in a direction that depends on the state and save.
- Night meals per minute are close to day meals (A1), so there is little food reason to prefer either.
- **Cause of the historical asymmetry: unresolved.** It is not a fixed response to light in the current brains. Food availability and predation were not varied as causes.

### 6. Shelter and predation

- **No navigation to cover.** Awake time in cover is 24-26% against 24.6% of the map. Tired creatures enter cover no more often (34 against 36 entries/min in `13-32-45`, 16 against 19 in `long test`).
- **Where sleep starts:** in cover 43% of onsets in `13-32-45` (30% three seconds earlier), 34% in `long test` (28%), 16% in `17-54-19` (23%). This follows each save's cover response of the sleep output; with flickering bouts it is not evidence of deliberate approach.
- **Cover works at the sensing level:** with cover removed, in-reach targets standing in cover rise from 168 to 270 (`shelter_probe.py`, -38% with cover).
- **It showed no realised protection:** hits per creature-minute were about equal in cover and open (`13-32-45` 3.71 against 3.68; `long test` 1.27 against 1.21). Why is unresolved; positions are not randomised.
- **Sleeping was not riskier overall:**

| Kills per 1,000 creature-min (hits) | Awake open | Awake cover | Asleep open | Asleep cover |
|---|---|---|---|---|
| `13-32-45` | 656 (3681) | 658 (3707) | 508 (3427) | 504 (2943) |
| `long test` | 173 (1214) | 154 (1272) | 70 (950) | 99 (1108) |

  This is an association, and asleep states are mostly single ticks. The controlled arm agrees: disabling sleep left predation deaths unchanged (-0.009 ±0.015/min).
- **Threats do not wake creatures.** Only damage does (0.1-0.2% of bouts end that way).

### Classification

| Kind | Finding |
|---|---|
| Confirmed implementation bugs | None |
| Hardcoded | Fatigue threshold, effects of sleep, debt penalties, damage wake-up, cover detection |
| Evolved | Suppression of sleep; a modest sleep response to low oxygen |
| Weak selection | Fatigue (lives too short); sleep timing; cover use |
| Design weaknesses | No hysteresis or minimum bout, so "sleep" is a duty-cycle brake; no directional cover input; deprivation is never harmful enough to matter within a typical life |
| Unresolved | Historical day/night difference; why cover gives no realised protection; what drives the flicker (recurrence or input feedback) |

### Limitations

- Behavioural arms use mainly `long test`; one evolutionary history each. Overrides are acute, and brains did not evolve under them.
- Groups share food, so meals in one group affect the other.
- 600 s is one day; seeds vary random streams from one starting moment.
- "Spent energy" for awake creatures in predation saves is net of meat eaten in the same step, so compare energy costs using section 2.
- Kills asleep are few in `long test` (58).

### Recommendations (for review; nothing implemented)

1. Decide whether sleep should be a sustained state. If so, add separate fall-asleep and wake thresholds or a minimum bout, as an opt-in rule so saved worlds behave as before.
2. Make deprivation matter within a typical life (shorter waking allowance, or a stronger early penalty) before expecting sleep or shelter behaviour to evolve.
3. Give cover a benefit to sleepers (for example recovery speed) and a left/right cover input if shelter seeking is wanted.
4. Next experiments: evolve from founders with a minimum bout; randomised placement in and out of cover to measure protection; food and predation switched off to locate the day/night difference.

### Run budget and reproducing

35 of 35 runs: 2 identity checks (5 s; instrumented and plain runs ended identically), 30 behaviour runs, 3 four-day runs. Single-tick and sensing-only probes are not counted. `sleep_run.py` stores its raw results in the system temp directory.

    .venv\Scripts\python.exe audit_scripts\sleep_static.py
    .venv\Scripts\python.exe audit_scripts\sleep_probe.py brains | physio
    .venv\Scripts\python.exe audit_scripts\shelter_static.py
    .venv\Scripts\python.exe audit_scripts\shelter_probe.py
    .venv\Scripts\python.exe audit_scripts\sleep_run.py check | run | report
    .venv\Scripts\python.exe audit_scripts\sleep_daynight.py

## Consolidated summary, A1-A6 (2026-12-31)

No production code was changed in any audit. **No confirmed implementation bug was found** in the areas examined.

### Working mechanisms
- Food can only be eaten when detected (A1); perception moves food between individuals when food is scarce, strongly for night vision (A2).
- Evolved steering gives 2.0-4.2 times straight-line or random intake, and brains rely on sensory memory (A3).
- Creature senses are used to avoid neighbours, which reduces predation deaths where predation is active (A4).
- The oxygen rules reproduce exactly from their formula, and brains slow down when oxygen is low (A5).
- Sleep lowers energy use and restores oxygen; cover reduces what can be seen and targeted (A6).

### Implementation bugs
- None confirmed.

### Architectural and design limitations
- Population intake is capped by food regeneration, so "meals per minute" hides perception quality (A1, A2).
- Sensory memory directions are not rotated with the creature (A3); existing brains depend on the current form.
- Mate scent, willingness, attack and armour are not brain inputs; attack target and mate steering are hardcoded (A4).
- Matching a medium pays a few percent, missing the middle kills; terrain patches are crossed in seconds (A5).
- Sleep has no hysteresis, fatigue rarely matters within a lifetime, and cover has no directional input (A6).

### Meaningful emergent behaviour
- Food-directed steering and use of memory traces (A3).
- Rising night-vision gene (A1, A2).
- Avoiding neighbours; lower attack urge in one save (A4).
- Holding respiration near generalist and slowing on low oxygen (A5).
- Suppressing sleep (A6).

Not found: pursuit, habitat seeking, shelter seeking, consistent sleep timing.

### Recommended improvements, by priority (need decisions; none implemented)
Any change should be opt-in so saved worlds and CPU performance are preserved.
1. **State the intent** for darkness, specialisation and sleep. Most findings are design choices, not defects.
2. **Sleep as a sustained state** (hysteresis or minimum bout) with deprivation that matters within a life (A6).
3. **Give brains the information to choose:** mate scent and threat traits, directional cover, own respiratory trait or oxygen trend (A4-A6).
4. **Make mate steering conditional:** eligible trail owners only, and yield to danger (A4).
5. **Terrain and respiration trade-off**, if specialists are wanted (A5).
6. **Better statistics:** intake by sense-gene band, sleep bout length, predation exposure by state (A2, A6).
7. Leave memory directions unchanged in existing saves (A3).

### Unresolved questions
- Whether scarcity or evolved brains produce the large night-vision advantage (A2).
- Why pursuit does not evolve, and whether mate steering raises predation risk (A4).
- Whether specialists would evolve in coarser terrain (A5).
- The cause of the historical day/night sleep difference and of the missing cover protection (A6).
- "Excessive predation and armour saturation" (listed in HANDOVER open issues) was not part of A1-A6.

### Experimental limitations
- Few evolved histories (mostly `17-54-19`, `13-32-45`, `long test`); seeds vary random streams, not evolution.
- Acute overrides and input ablations show what current brains depend on, not what would evolve.
- Short windows (60-600 s, some 2400 s); no long evolution experiments.
- Six older saves cannot be loaded (sleep state format).
