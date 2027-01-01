# GPU migration reference

What a GPU rebuild must reproduce or deliberately change. Based on Evolution 1.0-dev as of Session 5C. No GPU code exists in this
repository. Read with [ARCHITECTURE.md](ARCHITECTURE.md) (tick order, state) and [MECHANICS.md](MECHANICS.md) (formulas).

A separate prototype keeps its own specification (`EvoGPU`, outside this repository). It describes the older
17.3 simulator: 106 brain inputs, sleep debt, old mating rules. Use the documents here as the behaviour reference.

## 1. Order-dependent operations

Results depend on list order or on earlier items in the same loop. A parallel version needs a defined rule for each.

| Operation | Where | Dependence |
|---|---|---|
| Plant feeding | `World._feed` | Items are awarded one by one, last list index first. Energy is capped after each meal; ties draw from the position stream. An item is consumed even at full energy |
| Pairing | `Mating.pairs` | Greedy, random order, nearest free compatible candidate; a chosen partner is removed |
| Birth | `Mating.birth` | Runs between pairings. Appends uid, lineage record and brain; draws from several streams in pair order |
| New neuron ids | `Structure.mutate` | Global counter |
| Strikes | `FoodWeb.resolve` | One random draw per paid strike, in observer order. All decided before wounds (order-free damage), kill credit = `max((damage, attacker row))` |
| Carcass bites | `FoodWeb.resolve` | Sorted by (distance, creature, carcass). One bite per creature; each bite reduces the carcass for the next |
| Contact separation | `neighbours.separate` | Offsets accumulate over pairs, then one capped move per creature. Order-free except floating-point summation |
| Contacts memory | `Rest.new_contacts` | Keeps the 8 lowest uids |
| Food regeneration | `World._regenerate` | Per-type limits drop draws in sequence; fractional credit carries over |
| Carcass and food lists | append order | Used as the tie break in sensing |
| Archive pages | `Archive.add` | Death order |

Tie rules in sensing: nearest creature, item or carcass at equal distance goes to the lowest list index; vibration
to the lowest index among the strongest. Scent pulses are searched newest block first and a later block must score
strictly higher; within one block the earlier pulse wins.

## 2. State read before it is written

A double-buffered or fused kernel must keep these.

1. All sensing uses positions, velocities, sleep flags and energy from the start of the tick.
2. Sensory memory inputs hold traces from previous ticks; memory updates after the decision.
3. Mate scent inputs come from the last 4 Hz search; steering rechecks source validity every tick.
4. Sleep is decided before movement; zeroed outputs must not steer, strike or add fatigue.
5. Scent cost is charged before metabolism; metabolism before predation; predation before movement.
6. `willingness` is set before the sleep decision; pairing excludes sleepers separately.
7. Contact separation uses offsets and distances measured **before** movement and applies them **after** it.
8. Feeding uses new positions with food positions and sightings collected during sensing.
9. Strike targets and bite candidates are collected during sensing and resolved after metabolism.
10. Deaths are removed after movement; births happen after feeding; newborns act from the next tick.

## 3. Variable-size and dynamic structures

| Structure | CPU form | Bound |
|---|---|---|
| Creatures, food, carcasses | Python lists | Creatures and carcasses unbounded; food at most `max(initial_count, max_count)` until a live setting raises it |
| Brain width | per-creature matrices, bucketed by width | 4-24 by default, setting allows 1-512 |
| Brain input count | depends on features | 116 with everything on; can grow mid-run |
| Scent pulses | list | emitters x `scent_lifetime_s` x 3.75 per second (30 Hz) |
| Recognition | dict `(uid, item object)` | unbounded; entries expire after 1 s. Needs stable item ids |
| Carcass bite list, strike targets | per tick | |
| Lineage | list plus compressed pages | grows for the whole run |
| Survey groups | dicts | observation only |

Food and carcasses have **no identity numbers**: recognition relies on object identity and saves on list index.
A pooled GPU layout needs explicit ids with generation counters, or a recycled slot would inherit recognition.

## 4. Random streams

NumPy `default_rng` (PCG64) per subsystem, so that one system's draws do not shift another's. Exact replication on
a GPU is not practical; keep streams independent and compare statistically.

| Stream (save key) | Seed | Draws |
|---|---|---|
| `positions` | `seed` | founder poses, food positions, feeding ties |
| `evolution` | `[seed, 2]` | pairing order, crossover, weight mutation, trait parent choice, child heading |
| `food` | `[seed, 3]` | food type |
| `genes` / `shape` / `appendages` / `metabolism` | `[seed, 4]`, `[seed, 1301]`, `[seed, 1302]`, `[seed, 16801]` | body genes |
| `diet` | `[seed, 5]` | digestion |
| `mobility`, `respiration`, `climate` | `[seed, 72]`, `[seed, 73]`, `[seed, 75]` | swim, aquatic, thermal traits |
| `predation` | `[seed, 103]` | attack/armour/meat inheritance **and** strike hit rolls |
| `structure` | `[seed, 1203]` | add/remove neurons |
| `recurrence` | `[seed, 1202]` | feedback mutation |
| `night`, `smell` | `[seed, 17001]`, `[seed, 17201]` | those genes |

Founder weights and one-off block initialisation use further seeded generators (`world.py`, `add_inputs` callers).
Terrain uses `terrain.seed` with `[.., 71]` elevation, `[.., 76]` climate, `[.., 117]` shelter. Concealment uses no
stream: a fixed integer hash of observer uid, target uid and simulated second (`Shelter.detected`).

## 5. Precision

- State is float64. Code comments note places where operation order or scalar rounding is kept to preserve
  trajectories (thermal square, energy deductions, movement trigonometry).
- The mate scent search is already float32.
- Thresholds with small allowances: compatibility `+1e-12`, view cone `-1e-10`, search radius padding
  `1e-12 x world size`, energy below `1e-10` is zero.
- Compatibility is computed two ways that must agree: `genetic_gap` (pairs) and a matrix product (scent).
- A float32 port will diverge from the CPU after a short time. Validate with the controlled mechanics tests in
  `audit_scripts/` and population statistics, not bit comparison.

## 6. Coupled systems to port together

| Group | Why |
|---|---|
| Landscape, mobility, climate, shelter | Static grids; one cell lookup per creature serves them all. Sampled positions can lie outside the world: floor, then wrap |
| Neighbour sensing, contact, vibration, vision, strike targets | One broad phase and one pair list |
| Food and carcass sensing, smell, recognition, feeding | Feeding depends on what was sensed |
| Metabolism, respiration, exhaustion, shelter | One energy rate drives oxygen demand |
| Mating scent, eligibility, sleep, injury | Emitter set changes within a tick |
| Brain evaluation, feature inputs, memory | Input layout is computed, not constant |

Static during a run (safe to upload once): terrain grids, per-creature inherited arrays except on birth, death or
live setting changes, brain weights except at birth and feature upgrades.

## 7. CPU reference points

- `EVOLUTION_NUMPY=1` runs without native kernels; results are identical to the native path where tested.
- `audit_scripts/session1_tests.py`, `session2_tests.py`, `session3b_tests.py`, `session3c_tests.py`,
  `session4a_tests.py` set up states and check single mechanics. They are the most direct per-rule oracle.
- `audit_scripts/session4b_checks.py` checks per-tick invariants across feature combinations.
- Measured CPU tick times at 300 creatures are in HANDOVER.md, Session 5C (`audit_scripts/session5c_bench.py`). Reporting
  and report analysis are CPU-side observation and need no GPU equivalent.
- The identity checks against older commits in the `session3b/3c/4a` scripts differ since the Session 5C shelter fix.

## 8. Decisions to make before porting

1. Replacement rules for greedy pairing and sequential feeding and biting.
2. Scent as a bounded pulse pool or a grid.
3. Fixed maximum brain width and neighbour-contact count.
4. Population, carcass and food pool sizes, and what happens when full.
5. Which floating-point differences are acceptable, and the statistical tests that judge them.
6. Whether runtime feature upgrades (hotkeys that widen brains) are needed at all.
7. Whether quirks listed in MECHANICS.md section 14 are reproduced or fixed.
