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

