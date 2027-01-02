# Architecture

Describes Evolution 1.0-dev on `redesign-v2` as of Session 5C (save version 38). Companion documents:

- [MECHANICS.md](MECHANICS.md): biology, environment, senses and brain, with formulas
- [GPU_REFERENCE.md](GPU_REFERENCE.md): order dependence, random streams and other points for a GPU rebuild
- [SETTINGS.md](SETTINGS.md): every setting with its shipped values
- [REPORTING.md](REPORTING.md): Reports & Experiments: files, recorded history, event thresholds
- `HANDOVER.md`: decisions, test results and open issues. `AUDIT.md`: audits of the pre-redesign code

Where this document and the code disagree, the code is right.

## 1. Project structure

Python 3.12, NumPy 2, Arcade 3.3.3 (`pyproject.toml`, `uv.lock`). `Setup.cmd` builds `.venv`, `Run.cmd` starts `main.py`.

### Entry points and top-level files

| File | Responsibility |
|---|---|
| `main.py` | `create_world(config)`, starts the window, installs crash logging |
| `configuration.py` | Loads `personal_defaults.toml` if present, otherwise `factory.toml`, over module defaults; "Save as default" |
| `factory.toml` / `personal_defaults.toml` | Shipped factory defaults (never written) / the user's complete configuration (git-ignored) |
| `presets.py` | Named presets (`presets/`) and exports (`exports/`); import from TOML or an old CSV report's `settings_json` |
| `version.py` | The version identifier (`1.0-dev`) |
| `crashlog.py` | Unhandled errors and native faults to `crash.log` |
| `profile_evolution.py` | Headless timing of a saved world (`Profile Evolution.bat`) |
| `demo_phase2.py` | Standalone graphics demo. Not part of the application |

### `simulation/` (no Arcade dependency)

| Module | Responsibility |
|---|---|
| `world.py` | `World`: construction, feature activation, tick loop, sensing assembly, metabolism, movement, feeding, regeneration. `Physiology`: per-population arrays of inherited values. `TickData` |
| `organism.py` | `Organism` record (state of one creature) |
| `brain.py` | `Brain`: one two-layer network per creature, mutation |
| `structure.py` | Neuron add/remove mutation; `BrainGroups` batched evaluation |
| `genetics.py` | Body genes, founders, inheritance, expression into a `Body` |
| `diet.py` | Three food digestion efficiencies |
| `senses.py` | `Perception` (vision sectors, ranges), `Recognition` (food seen recently), smell |
| `neighbours.py` | Creature sensing (touch, vibration, vision, nearest neighbour) and soft contact |
| `redesign.py` | Names and constants of the last 10 brain inputs |
| `memory.py` | 18-value decaying sensory memory |
| `mating.py` | Eligibility, pheromone pulses, mate scent, steering, pairing, birth |
| `predation.py` | Attack, armour, meat digestion, health, strikes, carcasses, feeding on them |
| `rest.py` | Sleep, fatigue, waking, shelter fields, concealment |
| `food.py` | Food items, type selection |
| `landscape.py` | Elevation map, water, food habitat placement |
| `mobility.py` | Terrain drag, slope cost, swimming |
| `respiration.py` | Oxygen reserve |
| `thermal.py` | Temperature map and thermal traits |
| `daylight.py` | Day and season clock |
| `accelerator.py`, `kernels.c` | Native kernels and their loader |
| `lineage.py`, `archive.py` | Family records; compressed pages for the dead |
| `history.py` | 5-second population history |
| `species.py` | `Survey`: species grouping; `timeline.py` keeps the bounded history that reports use |
| `diagnostics.py`, `habitat_report.py`, `report_metrics.py` | Counters and columns for reports ([REPORTING.md](REPORTING.md)). Observation only |
| `interventions.py` | Live setting changes between ticks |
| `checkpoint.py` | Save and load |

### `graphics/`

| Module | Responsibility |
|---|---|
| `experiment.py` | Window subclass: extinction handling, live edits, experiments, F3 Reports and F4 sound with their sidebar buttons |
| `reports_panel.py` | Reports & Experiments screen; the reports themselves are in `reporting/` ([REPORTING.md](REPORTING.md)) |
| `renderer.py` | Main window: tick scheduling, drawing, sidebar, keys, camera |
| `screen.py` | Fits the window above the taskbar |
| `help.py` | F1 controls guide |
| `tooltips.py` | Hover text for every setting |
| `visuals.py` | Sprites, theme, camera controller, motion animation |
| `landscape.py` | Terrain, shelter and heat map images |
| `settings.py` | Settings editor: draft, locking, validation, actions |
| `setting_layout.py` | Categories, basic and advanced groups, comparison tables; every editable parameter |
| `setting_view.py` | Settings screen: search, filters, scrolling, drawing; remembers open sections in `ui_state.json` |
| `saves.py` | Load browser, save naming, hourly autosave |
| `inspector.py`, `statistics.py` | Creature inspector, charts |
| `batch.py` | Many flat shapes in one draw call |
| `background_music.py` | Music keys F10-F12 |

**Controls.** The F1 guide (`graphics/help.py`) is the full list. Arrows move the camera; Shift + Up / Down change speed.
Every shortcut ignores Ctrl, Alt and Windows combinations; Shift counts only for Shift + Up / Down and Shift + Tab.
While a save name or a setting is being typed, only F1, the music keys and (in Settings) F9 still act.

Unused by the application: `graphics/presets.py`, `graphics/simulation/` (old copy of the simulation),
`graphics/terrain.py` and `graphics/weather.py` (used only by `demo_phase2.py`), `graphics/renderer.py.music-backup`.

## 2. Entities and state

### Creature (`Organism`, slotted dataclass)

| Group | Fields |
|---|---|
| Pose | `x`, `y`, `heading` (radians), `vx`, `vy` |
| Life | `uid` (from 1, never reused), `born_tick`, `energy`, `ready_tick` (mating cooldown end) |
| Brain | `brain` |
| Inherited | `body` (`Body`, holds `Genes`), `digestion`, `swim`, `aquatic`, `thermal`, `night_trait`, `smell_trait` |
| Physiology | `oxygen`, `oxygen_trend`, `pain`, `hurt`, `fatigue`, `sleeping`, `sleep_tick`, `wake_until`, `oxygen_lock` |
| Sensed last | `touched`, `vibration` (3), `odours` (6), `contacts` (8 identities), `mate_scent` (strength, unit x, unit y, source uid) |
| Decision | `willingness` (None until the first decision) |
| Statistics | `days`, `day_rest`, `nights`, `night_rest` |

Held outside the record:

| Where | Per-creature state |
|---|---|
| `World.web.records[uid]` (`Hunter`) | `attack`, `armour`, `meat`, `health`, `tissue`, `ready` (strike cooldown), `killer`, counts and energy totals |
| `World.memory.data` row | 18 memory values, aligned to `organisms` by uid |
| `World.lineage.records[uid]` (`Life`) | parents, birth and death ticks, genes, wet ticks, meals, `hypoxia`, `thermal`, children, generation |
| `World.mating.last_check[uid]` | last compatibility check (display) |
| `World.recognition.seen` | `(uid, item) -> (item, tick, sight/smell mask)` |
| `Brain.feedback`, `Brain.state` | recurrent weight and last hidden activation per neuron |

`Brain`: `ids` (inherited neuron identities, sorted), `hidden` `(inputs+1, n)`, `output` `(n+1, outputs)`.
The last row of each matrix is the bias.

### Other entities

| Entity | State |
|---|---|
| Food (`Food`, a 2-list) | `x`, `y`, `kind` (`algae`, `fruit`, `fungi`). No identity number; object identity and list position are used |
| Carcass (`Remains`) | `x`, `y`, `energy`, `killer` uid (0 = not killed) |
| Scent pulse (`Mating.puffs`) | `(tick, owner uid, x, y)`, fixed in place |
| `Landscape` | `elevation` grid (2 world units per cell), habitat CDFs |
| `Shelter` | `strength` (0-1) and `kind` grids |
| `Climate` | `temperature` grid |
| `Mobility` | `cost`, `drag`, `water`, `preference` grids |

`World.organisms` order matters (section 3). Deaths remove rows without reordering; newborns are appended.
`World._physiology` caches inherited values as arrays and `World._brain_cache` packs brain weights by hidden width.
Both are rebuilt or synced when membership or features change.

## 3. Tick order

`World.step()` advances one fixed tick, `dt = 1 / ticks_per_second`. It does nothing when no creature is alive.

1. `history.tick += 1`.
2. Daylight and season clock update.
3. Carcass decay; remove those at 0.01 energy or less.
4. Diagnostics tick begin.
5. `_advance(dt)`:
   1. Build or sync the `Physiology` arrays.
   2. **Sense** all creatures from the state at the start of the tick (`_sense`), writing inputs in this order:
      energy, light, terrain and oxygen, thermal, shelter, redesign block (mate scent from the last search,
      side cover, oxygen trend, own traits), fatigue, memory (previous ticks), neighbours (vibration, touch,
      vision, nearest neighbour), sleepers' vibration damping, pain, carcasses (bite candidates, smell, vision),
      food (smell, vision, nearest item per kind).
   3. Copy sensed touch, vibration and odours onto creatures.
   4. **Decide**: all brains on the same input matrix; recurrent state advances. (Once a second, with reports on,
      a second pass with memory zeroed measures its effect without advancing state.)
   5. Set `willingness` from the mate output.
   6. **Sleep** decision (`Rest.decide`): update contacts, wake or enter sleep, zero turn, thrust and attack of
      sleepers, compute fatigue penalties.
   7. Record food sightings of awake creatures; update sensory memory of awake creatures.
   8. **Mate steering** (`Mating.steer`): every `round(hz/4)` ticks expire pulses, emit one per eligible and willing
      creature and run the scent search; every tick charge the scent cost and blend steering into turn and thrust.
   9. Fatigue gain or recovery from the resulting turn and thrust (`Rest.exert`).
   10. Compute energy cost, movement factors and oxygen change (arrays; nothing applied yet).
   11. Decay `pain` and `hurt`.
   12. **Predation** (`FoodWeb.resolve`): tissue growth, healing and upkeep; all strikes, then all wounds; bites on
       carcasses; deaths from energy, oxygen or health become carcasses.
   13. **Move and apply**, creature by creature in list order: heading, velocity, position (wrapped), energy,
       oxygen. Creatures with energy or oxygen at zero are recorded as dead (lineage, history, survey).
   14. Soft contact separation, using the offsets measured at sensing time.
   15. Remove the dead from `organisms`.
6. **Feeding** on plant food, at the new positions.
7. **Mating**: pairs are formed one at a time and each birth happens immediately; children are appended after
   the loop, so a newborn does not act until the next tick.
8. Align memory rows.
9. **Food regeneration**.
10. Every 5 simulated seconds: sleep, history, predation and diet samples.
11. Survey update (reports).

Consequences worth knowing:

- A creature struck dead still moves in step 13; its carcass is at the position before the move.
- A carcass created this tick can be bitten from the next tick.
- Food regenerated this tick is first sensed next tick.
- Brain inputs 106-108 are up to one search period old; steering checks every tick that the source still qualifies.
- `oxygen_trend` read by the brain comes from the previous tick.

### Frame scheduling (`EvolutionWindow.on_update`)

Ticks owed = `frame time x hz x speed`, run as whole ticks with a 50 ms budget per frame. Ticks beyond the budget
are dropped, not queued, so high speeds run slower than requested rather than falling behind. Rendering, camera and
inspector never advance simulation state or draw simulation random numbers.

## 4. Dependencies between systems

### Feature switches

Terrain is required for movement effects, respiration, temperature, shelter and habitat placement. Enabling
shelter or predation also enables interactions. Enabling sleep also enables daylight. Seasons require daylight
(enabled with them). Genetics off gives every creature the base body; night vision then stays off.

Features can be enabled in a running world with hotkeys (K memory, N recurrence, I interactions, P predation,
B shelter, Z sleep, D day cycle, S seasons, T temperature, O respiration, M movement, L tails and fins,
G body shape; paused only). Each inserts inputs or outputs into every brain; there is no way to disable them again.

### Brain input layout

The index of each block is computed from the enabled features, so inputs must be addressed through the `World`
properties (`light_input`, `sense_start`, `vision_start`, `extra_start` and so on), never by constant. Order:
food and energy, terrain, neighbour, carcass, light, thermal, cover, fatigue, memory, senses, vision, oxygen,
redesign block. Indices for the default configuration are in MECHANICS.md.

### Who reads and writes shared state

| State | Written by | Read by |
|---|---|---|
| `energy` | metabolism, scent cost, strikes, healing and growth, bites, feeding, birth | senses, eligibility, instinct override, predation, death |
| `oxygen` | metabolism | senses, sleep (emergency), instinct override, eligibility, death |
| `fatigue` | exertion, recovery, strikes | senses, sleep threshold, exhaustion penalties, instinct override |
| `sleeping` | sleep decision, wounds, death | movement, feeding, eligibility, scent perception, vibration, strike evasion and damage |
| `health`, `tissue` | predation | bites (health > 0), carcass value, death |
| `pain` / `hurt` | wounds, decay | brain input / instinct override |
| `willingness` | brain output | eligibility to emit, steer and pair |
| positions, `vx`, `vy` | movement, separation | all sensing; velocity is read by vibration and vision motion |
| `Mating.puffs` | emission, expiry, births | scent search |
| food list | regeneration, feeding | sensing, feeding |
| carcass list | decay, predation | sensing, bites |

## 5. Native kernels

`simulation/kernels.c`, loaded by `accelerator.py` from `kernels166.dll` (Windows) or `kernels166.so` on x64 when
`EVOLUTION_NUMPY` is not set. Otherwise the NumPy code paths run. Both gave bit-identical states over 900 ticks in
two configurations (Session 4B). The build command is not recorded in the repository.

| Kernel | Used by | Does |
|---|---|---|
| `nearby` | `World._nearby` when pairs >= 256 | Candidate (observer, target) pairs inside each observer's wrapped square, rows grouped by observer. Uses sorted x and y bands |
| `screen` | `neighbours.observe`, genetics on, more than 512 candidate pairs | Drops self pairs and pairs that are neither in contact nor possibly visible; returns wrapped offsets |
| `nearest` | `neighbours.observe` with sector vision | Nearest visible creature per observer and per sector; ties to the lower index |
| `food` | `world._sense` with sector vision | Food vision channels (maximum per sector and kind) and nearest item per kind |

Everything else, including the mate scent search, is NumPy or Python. No kernel allocates memory or draws random numbers.

## 6. Save format (version 38)

Saves are `saves/*.evo`: a ZIP archive, written to a temporary file and renamed, never overwriting an existing name.

| Member | Content |
|---|---|
| `brains.f64` (stored) | For each creature in list order: `hidden` then `output`, little-endian float64, row-major |
| `state.json` (deflate) | Everything else except dead relatives |
| `lives/N` | Dead lineage records in pages of 128: `uint32` ids, then zlib JSON |

`state.json` keys: `version` (save format, 38), `app_version` (informational, not checked on load), `config`, `speed`, `day_start`, `season_start`, `shelter`, `rest` (history and
per-creature sleep state), `memory`, `recurrence` (per creature `uid`, feedback, state), `survey`, `mating`
(births, blocked, checks, willingness, ready ticks, scent pulses), `next_neuron_id`, `predation` (hunter records,
carcasses, totals, trends), `lineage`, `rng` (state of every stream), `recognition`, `food_credit`, `food`,
`organisms`, `history`.

Each `organisms` row has 24 fields: `x, y, heading, energy, born_tick, genes, digestion, (hidden), (output), swim,
oxygen, aquatic, vx, vy, night_trait, pain, touched, vibration, smell_trait, odours, oxygen_trend, mate_scent,
hurt, brain.ids`. The two matrix slots are null in the file.

Not stored, and regenerated from `config`: terrain, shelter, temperature and mobility grids, habitat CDFs,
`Physiology` and brain caches. Loading therefore depends on the generation code and NumPy's generators being unchanged.

### Compatibility

- Only version 38 loads. Any other version is rejected with "Start a new world". No backward compatibility is
  intended on this branch. Migration code for versions 14-21 remains in `checkpoint._restore` but cannot be reached.
- Settings presets are a separate format. A preset imports only if its keys match the current settings, apart from
  a few that are filled in (recording options, minimum mating age, respiratory swing, fin saving, metabolism and sense
  keys). Presets exported before Session 4A are rejected with "Settings keys differ from this build".
- The version identifier is `version.VERSION`, now `1.0-dev`: a development build of Evolution 1.0. The final release
  drops `-dev`, on explicit approval only. It appears in the window title, saves (`app_version`), preset headers, reports
  (`simulation_version`), Markdown summaries, the PNG report and the CPU profile. `pyproject.toml` and `uv.lock` use the
  equivalent `1.0.0.dev0`. The save format number (38) is separate.
