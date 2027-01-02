# Handover Log

## Current Focus
- **Organism snapshots (last planned 1.0 feature): implemented, tested and committed locally, not pushed** (2027-01-02). Next: user review (section below)
- **Reporting and experiment redesign (all three stages): implemented, tested and committed locally, not pushed** (2027-01-02). Next: user review (section below). Organism snapshots: see above
- **Oxygen and navigation investigation complete: no defect found** (2027-01-02), committed locally, not pushed. Ubuntu crash fix committed separately. Next: user review
- **Window and display management: implemented, tested and committed locally, not pushed** (2027-01-02). Next: user review (section below)
- **Settings stage 4 (more live settings, cycle lengths, change history): implemented, tested and committed locally, not pushed** (2027-01-02). Next: user review (section below)
- **Statistics stage 3: implemented, tested and committed locally, not pushed** (2027-01-02). Next: user review (section below)
- **Settings stages 1-3: validated with real windows on 2027-01-02, committed, not pushed.** Next: user review (section below)
- **Session 5C (corrections, report automation, validation): implemented, tested and committed locally, not pushed or tagged** (2027-01-01). Next: extended manual playtesting by the user; no further changes until they decide on refinements. Outstanding issues: ROADMAP.md
- **Session 5B (reports and analyser): committed (`b1c8ba5`), not pushed**
- **Session 5A (interface and usability): committed (`788b573`), not pushed**
- **Session 4B (final validation and documentation of Evolution 1.0): done and committed locally, not pushed** (2027-01-01). Session 4A is committed as `b6cd7cc`, not pushed. No 1.0 tag yet.
- **Open, unresolved:** two silent benchmark child crashes (3B and 4A run 29), cause unknown.
- Sessions 1, 2, 3A, 3B (`e023165`) and 3C (`2eb35f0`) are committed on `redesign-v2`, not pushed (the 3B section below predates its commit)
- Audits A1-A6 complete (2026-12-31). The sections after Session 1 describe the audits (pre-redesign code)

## Organism snapshots (2027-01-02, committed, not pushed; awaiting review)

- **Use:** inspector > Save snapshot (living creatures). Details: docs/REPORTING.md, "Organism snapshots"
- **Code:** `reporting/organism.py` (capture, description, HTML), `graphics/portrait.py`, `graphics/snapshot_dialog.py`; `graphics/visuals.py` art functions take a `detail` factor (world artwork byte-identical)
- **No simulation, settings or save format change**
- **Checks:** `audit_scripts/snapshot_tests.py [DIR]` (112 pass; values, edge cases, files, unobserved against observed world identical incl. random streams, inspector at 1200x720 to 1900x990). Reporting, 5A, 5C and window tests pass. No benchmark (nothing runs per tick)
- **Examples:** `reports/examples/snapshots/` (ignored by Git; factory settings, 10 simulated min)
- **Limits:** no per-type plant energy or death/behaviour history is recorded per creature; portrait art rounds tail, fins, jaws, armour and senses to the world's steps; printing checked only as a page count (6 pages); not run on Ubuntu

## Reporting and experiment redesign (2027-01-02, committed, not pushed; awaiting review)

- **Use and files:** docs/REPORTING.md. F3 opens Reports & Experiments: `summary.md`, `detailed.md`, `visual_report.html`. No automatic reports, experiments or CSV
- **Commits:** `3403523` panel, experiments, history (CSV removed); `1acca46` Markdown reports and events; `5ba58d6` HTML report; then tests and docs
- **Code:** `reporting/`, `graphics/reports_panel.py`, `simulation/timeline.py` (30 s samples, at most 360, step doubles). Event thresholds: `reporting/events.py`. `graphics/report_analysis.py` and `field_report.py` removed; `tools/Evolution-CSV-Analyser/` kept for old CSVs
- **Save format 42:** older saves are refused
- **Checks:** `audit_scripts/reporting_tests.py [SHOTS]` (synthetic events, known values, experiments, panel at 1200x720 / 1280x720 / 1630x990, save/load, reported and unreported worlds identical). Settings 1-4, statistics 1-3, sessions 1, 2, 3B, 4B, 5A, 5C, window and respiration tests pass. `perf_regress.py` and statistics 1/3 against `c063b64`: simulation bit-identical. A history sample costs about 5 ms per 30 simulated s at 1150+ creatures. 3C / 4A edited but not run (known mismatches). No sustained benchmark
- **Examples:** `reports/examples/experiments/Food pulse/` (ignored by Git; 15 simulated min)
- **Not verified:** Linux folder opening; paper printing (headless Edge PDF: 10 pages, page breaks not viewed)
- **User review (2027-01-02):** redesign accepted; corrections made: population events quote recorded values and times, level changes are marked as medians, "<1%" for small non-zero shares, percentage points for differences
- **For discussion:** ending an experiment writes the chosen reports; loading a save made before the end does not reopen it; experiment saves go to its own folder

## Oxygen and navigation investigation (2027-01-02, complete)

- Conclusions: AUDIT.md, "Oxygen and navigation: consolidated assessment". **No logic or implementation defect; nothing to correct.** No mechanics changed
- All planned stages ran; no processes are running. Specialist-population and mismatched-swim experiments are not being pursued (user: balancing is out of scope)
- Open for the user if wanted: terrain look-ahead shrinks at night; longer evolution with specialists before considering any new input
- Results and 14 evolved worlds: `audit_scripts\results_respiration\` (ignored by Git). Scripts: `navigation_audit.py`, `navigation_report.py`, `respiration_audit.py`, `respiration_tests.py`
- **Ubuntu launch crash fixed** (`1f6728a`): `graphics/renderer.py` overwrote Pyglet's `self._view`. Window tests pass on Windows; the user confirmed the rename on Ubuntu

## Respiration audit (2027-01-02, committed locally; awaiting review)

- Details: AUDIT.md, "Respiration and oxygenation audit". No mechanics changed
- **No bug found.** The four inert Stage 4 settings were a test gap (no creature got low on oxygen in 15 s)
- **Design:** `aquatic` 0.5 covers demand in both media; specialising pays about 4-6% energy and can be lethal. In mixed terrain, mismatched swim/breathing outlives matched specialists
- **Deferred at the user's request** (Evolution 2.0 integration tests): sustained benchmarks and large simulation batches, including the evolution runs (1 of 15 done)
- One unexplained segfault at exit of a debug script (1 of 46 runs)
- New: `audit_scripts/respiration_tests.py` (38 checks, short), `audit_scripts/respiration_audit.py`

## Window and display management (2027-01-02, committed, not pushed; awaiting review)

- **Modes:** resizable, maximised, fullscreen with **F2** (F11 is already music volume). Minimum 1200x720, or what fits a smaller screen
- **Remembered:** mode and windowed size in Git-ignored `display_state.json` (`graphics/display.py`), written on close and on F2. Position is not kept: the window is centred. Only `main.py` passes the file, so tests neither read nor write it
- **Layout:** screens are re-arranged at native resolution, not scaled. The world keeps its proportions, centred with dark borders; a fitted view stays fitted, a zoomed one keeps zoom and centre. Clicks and drags in the borders do nothing (the wheel still zooms)
- **Also fixed:** on Windows the start-up size was divided by the display scaling although window units are pixels (`screen.units_per_pixel`)
- **No simulation, settings or save format change**
- **Checks (Windows 11, 1920x1080, 100%):** `audit_scripts/window_tests.py [SHOTS]` (432 checks; opens fullscreen windows) and 5A, 5C, 4B live/crash, settings 1-4 (`quick`), statistics 2 pass. `main.py` launched twice from a copy: fullscreen remembered and left with F2. File window opens above fullscreen
- **Not verified:** Linux (maximised is guessed from the window size there); scaling above 100%; second monitor; dragging the window border by hand; frame time at larger sizes (no benchmark)

## Settings stage 4: more live settings (2027-01-02, committed, not pushed; awaiting review)

- **Live: 141 of 198** in a world with every feature on (was 93). New: the 46 straightforward candidates (list in `settings_stage4_tests.py`, rebuilt from the code; the audit itself was chat only) plus day length and days per season. A setting of an inactive feature stays locked
- **Classes:** live (solid blue bar), future offspring (dashed violet bar, 10 settings: brain, neuron, body and digestion mutation, unique neuron, offspring share; `setting_rules.FUTURE`), new world (grey). Tooltips say which
- **Locked (57):** founders 14, features 23, map 9, clock and seed 2, other 9 (energy capacity, gene limits, neuron limits, max genetic difference, species confirmation, starting speed, auto CSV)
- **Cycle lengths:** day count, time of day, year, place in season and first-day ramp are kept (`Daylight.keep_phase`); the clock anchors may go negative. After a change, season days can turn over at an hour other than 09:00
- **Change history:** `World.settings_history` (tick, seconds, section, key, name, previous, new), from Apply live and from feature hotkeys (`simulation/settings_log.py`). Saved with the world; no screen or report yet
- **Save format 41:** older saves are refused
- **Checks:** `settings_stage4_tests.py` (each live setting applied at tick 0 equals a world created with it over 450 ticks, except the two food shares, which also choose the starting food; genes, brains, reserves, errors, cycles, save/load; `quick` skips the 2 min sweep). `perf_regress.py` against `499cc6c`: bit-identical. Settings 1-4, statistics 1-3, sessions 1, 2, 3B, 4B, 5A, 5C pass (5A, 5C expectations updated for the intended changes). Screenshots at 1200x720, 1280x720, 1630x990. 3C / 4A not run (known mismatches); no sustained benchmark
- **For discussion:** changes to speed, sight and cost rules hit all living creatures at once; a lowered tissue limit leaves stored tissue; max genetic difference stays locked because it also sets species grouping

## Statistics stage 3 (2027-01-02, committed, not pushed; awaiting review)

- **Feeding & Conflict / Last 120 s:** "any" and "mainly" (50%+ of feeding energy, 3+ meals) beside lifetime; recent diet class beside lifetime; rates. "Any" leaves out creatures watched under 60 s. Inspector Diet shows the recent class and strikes/kills
- **Trends:** swimming, oxygen uptake, temperature optimum and tolerance, night vision, smell (Traits, Over time); generation (Brain & generation)
- **Selection tab:** parents minus adults alive then, killed minus living then; under 30 events "Too few"; "No clear difference" under 0.1 trait SD or 2 standard errors. Trait against behaviour view (30+ creatures, every 5 s)
- **Code:** `simulation/recent.py`, `simulation/selection.py` (new). All sampling every 5 s or per birth/kill. CSV unchanged; its older parent/killed sums are kept
- **Save format 40:** older saves are refused
- **Checks:** `stats_stage3_tests.py BASE_DIR` and `perf_regress.py BASE_DIR` against `f25af4d`: simulation bit-identical. Suites 1, 2, 3B, 4B, 5A, 5C, settings 1-3, statistics 1-3 pass. 3C / 4A not run (known mismatches)
- **Overhead:** about 2.5 ms per 5 simulated seconds at 650 alive (0.02 ms/tick); whole-tick timings are too noisy to show it. Save +17 ms and +104 KB, load +20-25 ms at 332 alive
- **Limits:** window is 115-120 s between samples; selection and trait links are associations (relatives not independent, many traits so some chance results); selection totals are cumulative, not windowed, and restart when the trait set changes (like species tracking)

## Settings stages 1-3: combined validation (2027-01-02, committed, not pushed)

- Comparison now follows the mode: new world setup against personal defaults (else factory), an existing world against itself; a hand-picked choice is kept
- Inspected by screenshot at 1200x720, 1280x720, 1630x990 and 1900x990 (the window is not resizable; 1920x1080 screen). End-to-end run with real window messages and the real file window: all pass
- Fixed: "1 settings"; two overlapping lines in the F1 guide; the notice bar covering Settings buttons; broken-personal-file subtitle and warning text
- Pass: settings stages 1-3, 5A, 5C, 4B, statistics 1-2. 3C and 4A each fail one simulation hash against an old commit (`e023165`, `2eb35f0`); current code gives the same hashes as `5d76d83` (before the settings work), so the differences are older
- `stats_stage2_tests.py` once exited with code 127 at shutdown after all checks passed (1 of 9 runs); cause unknown
- Not verified: keyboard focus of the file window after a real mouse click (it opens on top); other display scalings; screens smaller than 1200x720; long sustained runs and benchmarks

## Settings stage 3: interface redesign (2027-01-02, committed, not pushed)

- 12 categories in a left list; basic settings plus collapsible advanced sections (closed by default, remembered in Git-ignored `ui_state.json`); wheel / PgUp / PgDn scrolling; comparison tables (foods, jaws/armour, smell/vibration, temperature swings, steering limits, exhaustion penalties)
- Search (`/`), "Modified only", "Live-editable only", compare with factory / personal / current world, per-field reset and Delete
- Fractions are shown as % (stored values unchanged). No change to mechanics, defaults, bounds or the live allow-list
- `graphics/setting_layout.py` (where each parameter appears; edit here to move or add one), `graphics/setting_view.py` (screen), `graphics/settings.py` (state, locking, validation)
- `docs/SETTINGS.md` regenerated; stale `config.toml` references corrected (AUDIT.md keeps its historical ones)
- Checks (headless, pass): `settings_stage1_tests.py`, `stage2`, `stage3` (198 parameters: one place each, writes only its own key, reachable at 1280x720 to 2560x1440); 4A `settings_and_presets`
- **Then not run** (done in the combined validation above): anything opening a window, simulation runs

## Settings stage 2: configuration management (2027-01-02, committed, not pushed)

- `factory.toml` = the former shipped `config.toml` (verified equal), never written by the app. `config.toml` removed
- Personal defaults: `personal_defaults.toml` (all values; Git-ignored), used at startup when present; if unusable, factory loads with a warning
- Named presets in `presets/`, named exports in `exports/` (both Git-ignored). Presets panel: save, load, rename, delete. Import: list of `exports/` and `reports/`, or Browse (system file window)
- Overwrite and delete need a click; every load goes through the stage 1 live-mode restrictions
- Checks: `audit_scripts/settings_stage1_tests.py`, `settings_stage2_tests.py` (headless, pass); 4A `settings_and_presets` passes; 3C defaults code updated, not run
- `docs/` still describe `config.toml` (HANDOVER is enough for now, as agreed)

## Settings stage 1 (2027-01-02, committed, not pushed)

Follows the accepted settings audit (chat only). Live allow-list, factory defaults, layout and mechanics unchanged.

- Settings opens in live mode for a running or paused world; "Edit live" removed. "New world setup" is a separate mode with "Back to live"; startup and extinction open in setup
- Locked fields: grey, padlock, reason in tooltip; blocked for click, typing, Backspace, Space, Tab, error selection and loads
- Replacing a world: confirmation by click only (Enter and double-click cannot confirm). R needs a second press (key released in between) within 4 s
- Live Import / Restore / Factory change live fields only, report skipped ones, and are rejected whole if the result is invalid
- Lower bounds match the simulation; forced switches are shown and disabled instead of applied silently; amber dot marks settings with no effect
- New: `graphics/setting_rules.py`, `audit_scripts/settings_stage1_tests.py` (headless, passes)
- **Not run:** anything opening a window (`session5a_tests.py` was updated for the new flow; only its `live_marks` ran), 3C / 4A / 4B / 5C and statistics tests, simulation runs, benchmarks
- F9 load keeps no extra confirmation (decided); HANDOVER is sufficient documentation

## Statistics stage 2 (2027-01-02, committed, not pushed; awaiting review)

- Seven tabs, some with views: Overview, Traits, Feeding & Conflict, Habitat, Behaviour, Species, Diagnostics (`graphics/statistics.py`, rewritten; no simulation code changed)
- Removed from the screen (data and CSV kept): Movement tab, duplicate trait chart, blocked checks, species "Main diet" (now lifetime plant/scavenged/kill energy shares), recent day/night panel
- Checks: `audit_scripts/stats_stage2_tests.py [SHOTS]` (every view, text overlap, clicks), stage 1, 4B, 5A, 5C pass
- **Next, not started:** stage 3 (recent behaviour, selection comparison, trends for habitat, sense, thermal traits and generation)

## Statistics stage 1 (2027-01-02, committed, not pushed; awaiting review)

Audit approved: seven tabs, three stages. Only stage 1 is done.

- **Diet:** meat share of lifetime energy (<10% herbivore, 10-90% omnivore, >90% carnivore, under 3 meals unclassified). One meal per carcass per eater; 3-meal minimum kept (98.5% of lives classified at 3 kept that class)
- **Also:** meat in meals, digestion trend and distributions; recent (60 s, 5+ deaths) and since-start age at death; founders in completed lives; lifetime in water needs 30 s; new sidebar (hints hidden under 800 px high)
- **Save format 39:** older saves are refused. CSV diet columns changed
- **Check:** `audit_scripts/stats_stage1_tests.py BASE_DIR` (`git archive 60bcca5`): simulation identical to before, ms/tick unchanged

## Statistics interface audit (2027-01-02, audit; sustained benchmark still deferred)

CPU optimisation accepted by the user. **Sustained benchmark deferred** until Evolution 2.0 is not benchmarking.

- **Found (fixed in stage 1 except tabs):** `Hunter.strategy()` labels pure carnivores "Omnivore" when neither own kills nor scavenging reaches 60%; there is no aggressor class; meat is missing from Overview food eaten, Mean traits, Distributions and sidebar digestion; completed-lives table excludes founders, habitat reproduction does not; habitat "Lifetime in water" counts one-tick newborns; labels are lifetime values and do not say so
- **Probe** (seed as configured, 600 s, one run): 70% of the living had eaten meat, meat was 0.8% of their energy, 156 of 167 "Herbivore". Bites per carcass per eater 1.005, so meat "meals" are not materially inflated in this run
- **Proposed, not approved:** tabs Overview, Traits, Feeding & conflict, Habitat, Behaviour, Species, Diagnostics; overlapping recent-behaviour diet tags plus energy dependence; Movement folded into Habitat; no strikes/kills in the sidebar

## CPU performance session 3: simulation (2027-01-02, branch `cpu-optimisation`, committed)

Rendering and audio work accepted and stopped. Behaviour unchanged: bit-identical to `9999811`.

- **Regression check:** `audit_scripts/perf_regress.py BASE_DIR` (`git archive 9999811 | tar -x -C BASE_DIR`). Six scenarios (young, breeding with recording, inspector and reload, NumPy fallback, features off, small, crowded); hashes sensory inputs every tick and the whole state every 100 ticks. About 2 minutes. An intended behaviour change needs a new baseline
- **Changes:** `Recognition.record` enters sightings in bulk; contact separation as arrays; vibration drops far pairs on squared distance and reuses velocity columns; two predation loops avoid NumPy scalar indexing
- **Function times, 725 creatures (ms/tick):** record 0.52 to 0.37, separate 0.30 to 0.14, vibration 0.59 to 0.45, resolve 0.36 to 0.32
- **Whole tick** (median of 3 alternating 300-tick runs, not a sustained benchmark): 300 young 3.23 to 3.08; 585-725 breeding 8.92 to 8.67; 725-749 8.98 to 8.66 (3-5%)
- `session1_tests.py` (41), `session2_tests.py` (115), `session3b_tests.py` (122), `session3c_tests.py` without a baseline (24) pass
- **Left alone:** per-creature state loops in `_advance` (0.34 ms together), column reads, `Mating.pairs` (0.25 ms)
- **Largest remaining:** neighbour observation 1.8 ms, brain decisions 1.1 ms, mate steering and scent 0.65 ms. Further gains likely need compiled kernels or changed float operation order; not recommended now
- Earlier estimates of 5% (recognition) and 5-10% (loops) were too high: together the changes give 3-5%
- Pending: sustained benchmark (`session5c_bench.py`) once Evolution 2.0 is not benchmarking

## CPU performance session 2: drawing (2027-01-02, branch `cpu-optimisation`)

Approved items only. No simulation code changed. The DirectSound, gapless-loop and stutter work is **dropped** (user decision: music works on Ubuntu on the same laptop; Windows overhead is the likely explanation; no demonstrated audio bug).

- `graphics/__init__.py`: pyglet `debug_gl` off. `EVOLUTION_GL_DEBUG=1` turns it on
- `graphics/batch.py` (new): sleep rings, carcasses, sidebar and inspector boxes are each drawn in one call, with arcade's own geometry
- Screenshots against the previous code, 8 views: 0-6 pixels differ (single-pixel edge rounding)
- `session5a_tests.py` and `session5c_tests.py` pass. Other suites and benchmarks not run
- Frame time, same scene (375 creatures, 190 carcasses, half asleep, RTX 3090, hidden window): 8.8 to 2.9 ms, against the previous code with the error check already off. One run each, not a benchmark
- Still costly: organism sprite updates (about 3 ms profiled), Arcade text outside the sidebar batch (solar panel, Statistics). Not worth more work now
- Next, not approved: simulation items 4 below (`Recognition.record`, per-creature loops)

## CPU performance session 1: investigation and music file fix (2027-01-02, branch `cpu-optimisation`, uncommitted)

### Music file (done)
- `graphics/background.ogg` held an embedded 1000x1000 PNG, which pyglet's FFmpeg decoder reads as video (Ubuntu). Removed with `ffmpeg -map 0:a:0 -c:a copy`; 3,120,013 to 1,635,035 bytes. Original is in `f15a002`
- Audio packets and decoded samples are identical (MD5). On Windows it loads, loops and answers the controls (volume 0, not listened to)
- FFmpeg is not installed here: a temporary copy from the `imageio-ffmpeg` package was used, in the session scratchpad. No Python code changed

### Investigation (nothing implemented; awaiting review)
Short single runs, may be disturbed by the other session. Not benchmarks.
- **Drawing:** pyglet's OpenGL error check (`debug_gl`, on by default) is about half of frame time. Hidden window, 375 creatures, RTX 3090: 10.8 ms/frame on, 3.5 ms off (all asleep: 30.9 / 6.8)
- **Simulation:** 3.2 ms/tick (300 fresh), 4.6 ms (430, all adult). Flat profile; `Recognition.record` is the largest single routine (about 12%). Memory churn 1.3-1.8 MB per tick, gen0 GC under 0.4 ms, full GC 8.7 ms: not a target
- **Music stutter (Windows):** pyglet's XAudio2 driver enters Python 100 times a second on the audio thread (unimplemented per-pass callbacks become Python stubs). Long GIL-holding calls delayed it to 36 ms (period 10 ms); plain stepping did not (max 10.7 ms). Stutter itself not reproduced
- **Loop seam:** the track is 32.8 s and restarts through the main thread (code reading; gap not measured)
- DirectSound driver loads, plays and loops here, and has no Python callbacks

### Proposed order
1. `pyglet.options['debug_gl'] = False` before arcade is imported (`main.py`)
2. Music: DirectSound on Windows; then a gapless loop if the seam is audible
3. Batch sleep rings, carcasses and sidebar rectangles (smaller gain after 1)
4. Speed up `Recognition.record`, then per-creature loops, each with a bit-identical check against `f15a002`

## Session 5C: corrections, report automation and validation (2027-01-01, committed)

### Changes
- **Shelter wrap fix** (`simulation/rest.py`): `Shelter.cell` floors before wrapping. The only behaviour change: samples just past the west or south edge now read the far side
- **Automatic summaries** (`graphics/report_analysis.py`, new; hooks in `experiment.py`): F3, extinction, stop, restart/load and close each produce `reports/NAME.md` beside `NAME.csv`, through the existing analyser in a separate below-normal-priority process. Details and error handling: `docs/REPORTING.md`
- **Analyser:** `--auto CSV SUMMARY BYTES` mode; table cells without padding. Manual use and the `.bat` unchanged
- **Version:** `version.py` = `1.0-dev`; window title, saves (`app_version`), presets, CSV, summaries, PNG report; `pyproject.toml` / `uv.lock` `1.0.0.dev0`. Save format stays 38
- Docs updated; `ROADMAP.md` new

### Decisions
- Process, not thread: analysis would otherwise hold the interpreter lock during the simulation
- Auto summary is `NAME.md` (same stem); the manual analyser still writes `NAME-summary.md`
- A replaced or closed world that never ran is not summarised (`csv_auto` records the placeholder world behind the start-up Settings)
- Closing while recording waits for the summary
- Legacy code was not removed: nothing in this work needed it. Old preset import not fixed, as instructed

### Validation
| Check | Result |
|---|---|
| `session5c_tests.py [SHOTS]` (new: shelter edges and corners, analyser, job errors, save/preset/version, window workflow, real event loop) | 61 pass |
| `session1_tests.py` / `session2_tests.py` / `session3b_tests.py` | 41 / 115 / 122 pass |
| `session4b_checks.py combined midrun native live crash presets` | 42 pass |
| `session5a_tests.py` | 228 pass |
| `session1_world.py` (600 s) / `session2_world.py` (seed 42, 1200 s) | pass; save/reload identical |
| `session3c_tests.py` (e023165) / `session4a_tests.py` (2eb35f0) / `session3b_compare.py regress` (d6efe03) | 24 of 25 / 72 of 73 / 0 of 3: **only the bit-for-bit comparisons with old code differ** |
| The same three with only the old shelter lookup restored (scratch copy) | 25 / 73 / 3 pass |
| 300 s run: recording off, on, on with 10 analyses | identical simulation state; identical CSV data with and without analyses |
| 300 s run: old shelter lookup restored against `b1c8ba5` | identical state and CSV data (except the version column) |

- The suite ran before the last edits to notice text, the never-ran guard and table padding; `session5c`, `session5a` and `session4b_checks.py live crash` were rerun after them
- Real window: F3 was delivered as a window event inside the app's event loop, not pressed on a physical keyboard
- `saves/`, `reports/`, `config.toml`, `factory.toml` are byte-identical before and after

### Performance (`session5c_bench.py`, results in `audit_scripts/results_5c/`; 227 s of the 900 s limit, no failures)
Seed 42, 300 creatures, no rendering, median of 3.

| ms per tick | 1x | 4x | 9x |
|---|---|---|---|
| Natural (4A value) | 3.08 (3.08) | 2.53 (2.50) | 2.37 (2.34) |
| All adult, scent active (4A value) | 3.97 (3.93) | 3.46 (3.43) | 3.35 (3.35) |

| Reporting, 1x natural, recording on | Before 5B (`788b573`) | Now |
|---|---|---|
| ms per tick | 3.154 | 3.174 (+0.6%) |
| One CSV snapshot | 2.6 ms | 10.8 ms (every 30 simulated s) |
| Bytes per snapshot | 1,440 | 5,055 |

| Report analysis (separate process) | |
|---|---|
| 7 KB CSV / 8.7 MB CSV, whole process | 0.10 s / 0.69 s |
| Cost on the simulation thread | 1.8 ms to start, 3 microseconds per poll |
| ms per tick while analysing the 8.7 MB CSV back to back | 3.135 against 3.070 alone (+2%) |

- Rendering and world generation were not re-measured (unchanged apart from the window title)

### Summary size (estimated at 3-4 characters per token; no tokenizer available)
- Old-format long reports: 8.2-9.8 K characters, about 2.1-3.3 K tokens (previous analyser: 8.3-9.4 K characters, same CSVs)
- Current-format 5 min run: 17.1 K characters, about 4.3-5.7 K tokens

### Findings (not changed)
- With `csv_auto` on, each launch still leaves a one-row CSV and preset for the world behind the start-up Settings (existing behaviour)
- `graphics/presets.py` (unused copy) still says `17.0`
- A CSV snapshot now takes about 11 ms on the simulation thread, a single slightly long frame every 30 simulated s
- A notice with a long file path in the error is shortened in the middle; the full text is on the console

### Still unresolved
- The two silent benchmark child crashes (3B, and 4A run 29). No new evidence
- Seed 42 decline under the 3B rules
- The full list of outstanding issues and limitations is in `ROADMAP.md`

## Session 5B: reports and analyser (2027-01-01, committed)

Observation only: same state hash as `788b573` after a 600 s run with recording on (seed 42, maturity 20 s, cooldown 10 s).

### Request
The pasted task ended mid-sentence at "3. Analyser repository organisation ... Move the analyser". Read as: move it
out of the ignored `reports/` into a tracked folder. Anything after that sentence was never received.

### Changes
- **New columns** (`simulation/report_metrics.py`, described with their value in `docs/REPORTING.md`): digestion,
  thermal and brain-size traits (missing before) with spread; `cohort` rows by observed diet and habitat; exposure
  denominators; food by type; sleep end reasons; strike hits; parent and killed trait sums; inherited-against-observed
  correlations
- `species.py`, `diagnostics.py`, `predation.py`: small hooks only. No save version change
- **Analyser moved** to `tools/Evolution-CSV-Analyser/` (now tracked; the ignored `reports/` copy is gone). Approved: this location, and keeping the diet and habitat rows.
  Adds highlights (measurement and reading kept apart), parent/killed, correlation, species, diet and habitat tables

### Validation
| Check | Result |
|---|---|
| `session1_tests.py` / `session2_tests.py` / `session3b_tests.py` (no old save) | pass |
| `session4b_checks.py combined midrun native live crash` | pass |
| Analyser: 1 h run with recording, three older CSVs (17.4, 17.5, 17.6), all features off, extinction, `.bat` launcher | run without errors |
| Save, reload, continue recording | new counters kept |

- Cost: a CSV snapshot takes about 10 ms at 300 creatures, about 7 ms of it new (default every 30 simulated s)
- **CSV files are larger**: about 7.5 KB per snapshot in a 1 h run; the previous code wrote about 2 KB per snapshot in a 10 min run
- Not run: `session3c_tests.py`, `session4a_tests.py`, `session5a_tests.py`, `session4b_checks.py presets`, benchmarks,
  a recording from the real window
- Correlations in the 1 h run were all weak; no habitat or diet specialisation is claimed

## Session 5A: interface and usability (2027-01-01, committed)

No simulation code, config or save format changed (`simulation/` is untouched).

### Changes
- **Sidebar:** F3 Report and F4 Sound on/off are buttons at its foot with a `Controls & help F1` button; the floating bar is gone. Cards are tighter and drop from the bottom of the priority list on short windows (genes, digestion, habitat bar, combat); five shortcut hints are reserved first
- **Window:** `graphics/screen.py` sizes and places the window inside the area above the taskbar, title bar included. Before, it was 7 px too tall on a 1920x1080 screen. Still not resizable
- **Keys:** arrows move the camera, Shift+Up/Down change speed (also in fast view and Statistics), C fits the world. Ctrl, Alt, Windows and unlisted Shift combinations do nothing. Typing a save name or a setting triggers no shortcut
- **F1 guide** (`graphics/help.py`): all keys and mouse controls by category; the simulation waits while it is open
- **Settings:** fields that can change in the current world are blue with a bar, in both editor modes, with a legend. Hover any row for a tooltip (`graphics/tooltips.py`, all 198 settings) that says when an edit takes effect
- Extinct state: arrows and C now work on the finished world; simulation keys stay blocked

### Validation
| Check | Result |
|---|---|
| `session5a_tests.py [SHOTS]` (new; opens windows, writes only to temp): fit, keys, buttons, help, tooltips, layout at 1920x1080, 1366x768, 1280x800, 1280x720 | pass |
| `session1_tests.py` / `session2_tests.py` / `session3b_tests.py` / `session3c_tests.py` (e023165) | 41 / 115 / pass / 25 pass |
| `session4a_tests.py` (2eb35f0; window test updated for the new keys and window size) / `session4b_checks.py` | 73 pass / pass |
| `session3b_compare.py regress` (d6efe03), `session1_world.py`, `session2_world.py` (seed 42, 1200 s) | pass |

- Screenshots of every screen were checked; saves, reports and config files are byte-identical before and after
- Screen sizes were simulated by shrinking the free desktop area on a 1920x1032 work area at 100% scaling. Display scaling above 100% is covered by arithmetic only, not on a real scaled screen
- Not done: manual play by hand, benchmarks (no simulation change)

### For Session 5B (not started)
- `reports/Evolution-CSV-Analyser` was outside git (moved to `tools/` in 5B)

## Redesign Session 4B: final validation and documentation (2027-01-01, committed)

No simulation, UI or settings code changed. Committed locally with approval; not pushed or tagged. The freeze waits for manual
gameplay and experiments.

### Documentation (new, in `docs/`)
- `ARCHITECTURE.md`: modules, entity state, exact tick order, dependencies, native kernels, save format
- `MECHANICS.md`: genes, energy, food, carcasses, mating, combat, terrain, climate, shelter, sleep, senses, brain, formulas; implemented versus intended
- `GPU_REFERENCE.md`: order dependence, read-before-write rules, dynamic structures, random streams, precision, open decisions
- `SETTINGS.md`: every setting, saved and factory values, editor bounds, live-editable (generated from the code)
- No project roadmap or earlier architecture document was found in the repository (only the separate EvoGPU reference outside it)

### Validation: all passed
| Check | Result |
|---|---|
| `session1_tests.py` / `session2_tests.py` | 41 / 115 pass |
| `session3b_tests.py` with a fresh version-36 save / `session3c_tests.py` against `e023165` | 123 / 25 pass |
| `session4a_tests.py` against `2eb35f0` (shipped defaults identical for 1800 ticks; opens a window) | 73 pass |
| `session3b_compare.py regress` against `d6efe03` (scent and steering off) | 3 scenarios bit-identical |
| `session1_world.py` (600 s) / `session2_world.py` (seed 42, 1200 s) | pass; save/reload identical |
| `session4b_checks.py` (new): invariants with save/reload over 11 feature combinations; save/reload after each of 10 mid-run hotkey upgrades | 32 pass |
| `session4b_checks.py`: preset round trip, each of 93 live settings applied one at a time, crash logging (6 cases), native against NumPy (2 configurations, 900 ticks) | 10 pass |
| Real window: run, F5, F9 load, continue, forced error in the loop | loads paused, continues; error recorded in the crash log |

Not run: `session1_compare.py` and `session2_compare.py` (their baselines predate intended behaviour changes),
`session3b_compare.py bench`, viability runs, benchmarks. `saves/` and `reports/` were not modified.

### Findings (nothing fixed; each needs a decision)
- **Older settings presets do not import.** Presets from before Session 4A (3C-era ones included) are rejected with "Settings keys differ from this build"; 14 of the files in `reports/` are affected. Presets from this build round-trip. The Session 3C note "older exported presets import with the defaults too" was wrong: an `e023165` preset is rejected by `2eb35f0` as well
- **Vision sector order:** inputs run right to left (index 56 is rightmost). The Session 1 table below says "left to right"; the inspector display is correct
- **`Shelter.cell` truncates toward zero**, so side or look-ahead samples just past the west or south edge read the near edge instead of wrapping. One cell (2 units) wide
- Version strings say `17.6`, not 1.0 (`presets.VERSION`, written to presets and CSV)
- Unreachable migration code for save versions 14-21 remains in `checkpoint._restore`; `graphics/simulation/` and `graphics/presets.py` are unused copies

### Still unresolved
- The two silent benchmark child crashes (3B, and 4A run 29). No new evidence: no child process failed unexpectedly this session
- Seed 42 decline under the 3B rules; other limitations listed under 4A and 3B

## Redesign Session 4A: landscape, food habitats, camera (implemented 2027-01-01, committed)

### Settings (new worlds only, except the food limits which are live-editable)
| Key | Default | Range in Settings | Notes |
|---|---|---|---|
| `world.width`, `world.height` | 1400 x 1000 (factory 1200 x 800) | 400-6000 | now on Settings > Habitat |
| `terrain.feature_size` | 250 | 20-6000 | size of land/water features in world units |
| `terrain.algae_bias_pct`, `fruit_bias_pct`, `fungi_bias_pct` | 90 | 0-100 | replace `bias_pct`; 0 = spawn anywhere |
| `terrain.fungi_moisture_range` | 0 | 0-200 | 0 = old elevation rule; else weight exp(-distance to water / range), floor at 4 ranges |
| `food.algae_max`, `fruit_max`, `fungi_max` | 0 | 0-10000 | 0 = none; Settings > Food |

### Behaviour
- Shipped defaults: terrain and 1800 ticks are identical to `2eb35f0`
- Factory settings maps differ from before: feature size was implicitly 200 there, now 250 (both files agree)
- Terrain cells are 2 units at every size (before, cells grew above a 2048 side)
- A food limit applies to regeneration only (initial food is not trimmed). A draw for a full type is dropped, so other types keep their rate
- Camera: furthest zoom and `C` show the whole world; closest 8x. Shift+arrows pan. Drag and wheel as before
- Window: capped to the screen, at least 1200 x 720 where it fits; 1630 x 1000 at shipped defaults
- Only creatures, food, carcasses and sleep rings near the screen are drawn
- Save version 38. Presets may now carry another world size
- Terrain image is 1 pixel per cell (not 2) when a side has more than 1024 cells

### Tests
- `audit_scripts/session4a_tests.py BASELINE_2eb35f0 [SCREENSHOT_DIR]`: 73 checks pass
- `session1_tests.py` (41), `session2_tests.py` (115), `session3b_tests.py` (122, without the optional old save), `session3c_tests.py` against `e023165` (25): pass
- Not run: `session1_world.py`, `session2_world.py` (population runs, outside the approved list), `demo_phase2.py`, heat map on large maps

### Benchmarks (`audit_scripts/session4a_bench.py`, results in `audit_scripts/results_4a/`)
Seed 42, 300 creatures, same food settings, no rendering, median of 3 passes.

| ms per tick | 1x (1400x1000) | 4x | 9x |
|---|---|---|---|
| Natural (10 s warm-up + 60 s) | 3.08 | 2.50 | 2.34 |
| All adult, scent active, no births | 3.93 | 3.43 | 3.35 |
| Spatial search, all uses (natural, 1 run, timer overhead included) | 0.215 | 0.162 | 0.155 |
| Neighbour sensing incl. its search | 0.637 | 0.451 | 0.396 |
| Scent search (scent scenario) | 0.258 | 0.238 | 0.227 |
| Terrain lookups, 6 grids x 300 random cells (microbenchmark) | 0.014 | 0.033 | 0.035 |

Food left uneaten differs with size (end of natural runs: 298 / 299 / 352), so larger maps are not identical workloads.

| Generation and memory (median of 3) | 1x | 4x | 9x |
|---|---|---|---|
| World generation (s), of which terrain | 0.14 / 0.04 | 0.42 / 0.19 | 0.83 / 0.46 |
| Terrain image (s) | 0.08 | 0.22 | 0.49 |
| Process before generation (MB) | 76 | 77 | 77 |
| Peak during world generation (MB) | 120 | 232 | 421 |
| Peak including the terrain image (MB) | 165 | 382 | 751 |
| Steady, world kept, image released (MB) | 117 | 206 | 355 |
| Terrain grids (MB) | 30 | 119 | 267 |

Rendering: paused world, 200 frames each, `on_draw` plus `ctx.finish()`, default window, 1 run per size. Median / p95 ms per frame (creatures, food drawn):

| View | 1x | 4x | 9x |
|---|---|---|---|
| Overview | 8.3 / 9.0 (300, 500) | 7.6 / 8.4 (300, 500) | 7.7 / 8.3 (300, 500) |
| Zoom 1 | 8.5 / 9.5 (300, 500) | 7.2 / 8.2 (89, 125) | 7.8 / 8.6 (45, 64) |
| Zoom 4 | 7.9 / 8.5 (39, 48) | 7.8 / 8.6 (8, 13) | 7.8 / 8.6 (2, 8) |
| Process memory, current / peak (MB) | 196 / 214 | 294 / 434 | 447 / 802 |

- Frame time barely changes with map size or the number of objects drawn
- The rendering peak includes building the large world while the starting 1x world is still held
- The first 28 runs are in `run.log`; the other 8, run later with crash capture on, in `run_resume.log` (`--resume`). All 8 passed. Run 29 (4x generation) passed this time, which does not explain its first failure

### Reliability investigation: silent child exit (2027-01-01, about 10 minutes)
**Result: not reproduced, cause unknown. The investigation did not change the application (crash logging was added afterwards, below). It is not established that the app itself cannot hit this.**

The two failures
- 4A: run 29, `--child generation 1` (4x), nonzero exit, empty stderr. Exit code and stdout were not recorded. World generation only, no ticks
- 3B: first `session3b_compare.py bench` run, within about 2 minutes, `RuntimeError` with empty stderr (confirmed from the session transcript). Exit code not recorded, case and tree unknown. Tick benchmark. The full rerun passed
- Same signature, so a shared cause is plausible but not shown

Targeted tests, all clean
| Test | Result |
|---|---|
| The exact failing 4A child, repeated | 198 / 198 exit 0 |
| 3B scenario "fresh defaults", current tree | 42 / 42 exit 0 |
| 150 worlds (1x/4x/9x, moisture on and off, 30 ticks each) in one process | no crash; 81-82 MB between worlds, peak 755 MB, no growth |
| Fuzz of `nearby`, `screen`, `nearest`, `food` with guard bytes, 60 s | 16,565 rounds, no guard byte changed |

Findings
- Generation and the terrain image make 0 native kernel calls, so a kernel call cannot explain run 29 (the DLL is still loaded)
- Read-through of `kernels.c` and `accelerator.py` found no out-of-bounds write
- A deliberate access violation from the same shell printed nothing without faulthandler and left no Application event. A native crash therefore remains possible, and an empty event log does not rule it out
- No Python crash events, resource-exhaustion events (System 2004) or WHEA hardware errors were found. Graphics driver events (nvlddmkm, LiveKernelEvent 141) exist, but none near run 29, and the failing child does no GPU work
- Free memory when checked afterwards: 8.6 GB physical, 6.9 GB commit. The state at the time of the failure is unknown
- Not ruled out: CPython 3.12.16 or NumPy native fault, external process termination, transient system or hardware fault (no memory test run)

Change made (harness only)
- `session4a_bench.py` and `session3b_compare.py` now run children with `-X faulthandler` and keep exit code, stdout and stderr (4A also writes `failure.txt`). Checked with a deliberate native crash in both. This captures evidence next time; it does not fix the crash

Follow-up (approved)
- The 8 missing benchmarks ran with the hardened harness: all passed, no new failure
- The app now has crash logging (below)
- **Both original crashes remain unresolved.** If one recurs with no traceback: enable Windows local crash dumps for `python.exe` (a system setting, admin needed)

### Application crash logging (`crashlog.py`, installed by `main.py`)
- Writes to `crash.log` beside the app (ignored by git; rotated to `crash.log.old` above 1 MB)
- Records unhandled exceptions (main and other threads), errors ignored inside native callbacks, and native faults through `faulthandler`
- Nothing runs per tick or frame. A log that cannot be opened does not stop the app
- Checked with forced failures: main, thread, native access violation, ctypes callback, and exceptions in the real window's `on_update` and key handler; rotation and unwritable path
- Limits: Windows may record a native exception that was later handled; a process killed from outside, or some fail-fast crashes, leave nothing; exceptions the app already catches are not logged; `profile_evolution.py` and `demo_phase2.py` do not use it

### Remaining limitations
- Unexplained silent child-process exit (above)
- Fungi moisture at 40 puts fungi farther from water (median 18 units) than the default elevation rule (12); 10 gives 8
- Moisture generation cost was not benchmarked
- Replacing a large running world keeps both in memory for a moment (not measured)
- At the 9x overview creatures are only a few pixels
- Temperature zones stretch with world size (unchanged rule)
- Heat map on large maps with a day cycle may stutter (expected, not measured)
- `graphics/presets.py` is an unused old copy; the app uses the root `presets.py`

## Redesign Session 3C: strike range and healing rate (approved and implemented 2027-01-01)

Configurability only; balancing is left to the player. Replaces the earlier "reduced jaw damage" 3C scope. Session 3B is committed separately as `e023165`.

### Added settings (`genetics`; Settings > Predation > Jaws & feeding; live-editable)
| Key | Default | Range | Rule |
|---|---|---|---|
| `strike_range` | 1.0 | 0-10 | strike if distance <= strike_range x (4 x (attacker size + victim size) + 2) |
| `heal_rate` | 0.006 | 0-1 | health per simulated second, x recovery gene; costs 20 energy per health |

- Range 0 means only exactly overlapping creatures can strike. The target is still the nearest **visible** neighbour, so sight limits very large ranges
- Factory settings now give `jaw_damage` 2.0 (added to `factory.toml`; before, the code fallback 2.8 applied). The fallback in `predation.MOUTH` is still 2.8
- Save version stays 37: Session 3B saves load with the two defaults. Older exported presets import with the defaults too
- No armour movement penalty or other new mechanic

### Tests
- `audit_scripts/session3c_tests.py COPY_OF_e023165`: 25 checks pass (reach boundary at 0-10x, healing and its energy cost at 10-120 Hz, bounds, live edit, save/reload, 3B save, settings page, factory reset, preset, saved defaults, 1200 ticks at defaults identical to `e023165`)
- Not run: population experiments, benchmarks, UI rendering, earlier session test scripts

### Review conclusions
- Other combat, armour, carcass and meat settings were already configurable. Attack, armour, meat digestion, size, muscle and agility are inherited traits
- Senses and outputs permit deliberate hunting, avoidance and selective striking; none has evolved
- No confirmed unresolved defects (the 3B seed 42 decline is unexplained)

## Redesign Session 3B: mating (implemented 2027-01-01, awaiting approval, not committed)

### What changed
- One scent search (`Mating.sense_mates`) serves brain inputs 106-108 and automatic steering. The separate steering search (`sample`, `_tie_sample`, `bearing`) is removed
- Only eligible AND willing creatures emit, pay `scent_rate x scent_cost` (0.08 energy/s) and are steered; only their trails are perceived
- Pulses older than `scent_lifetime_s` are dropped (replaces 6 x half-life = 12 s). Both parents' pulses are purged at birth
- Automatic steering rechecks its source every tick. Genetic compatibility filter on perception and steering. 5 s injury memory. Four survival overrides on steering only
- Brain stays 116 inputs. No change to feeding, predation rules, combat values, armour, sleep, fatigue, respiration or movement (`predation.py` gains one line that records damage)

### Formulas (code: `simulation/mating.py`)
Eligible: awake, age >= 200 s, cooldown over, energy >= 120 x size^2 and > 0, oxygen > 0. Willing: willingness >= 40%.

    k = s x E x O x F x I                     s = instinct_pct / 100
    E = clip((energy/capacity - e_low) / (e_full - e_low), 0, 1)
    O = clip((oxygen - o_low) / (o_full - o_low), 0, 1)
    F = clip((f_stop - fatigue) / (f_stop - f_start), 0, 1)
    I = clip(1 - hurt / i_stop, 0, 1)
    hurt <- hurt x 2^(-dt / h); then + health lost this tick (after the decay, as pain does)
    turn'   = (1-k) turn   + k clip(3 x bearing error, -1, 1)
    thrust' = (1-k) thrust + k max(0, cos(bearing error))

Compatible when `sum((v_a - v_b)^2) <= (max_genetic_gap_pct/100)^2 x K` (+1e-12), v = `inherited_traits` (K = 21), float64. A limit of 100% blocks nothing. `pairs()` keeps its own `genetic_gap` check, filter on or off.

### Settings (`evolution`; Settings > Mating; all live-editable)
| Key | Default | Meaning |
|---|---|---|
| `instinct_pct` | 50 (was 90) | s, 0-100 |
| `instinct_energy_low_pct` / `_full_pct` | 25 / 45 | share of capacity |
| `instinct_oxygen_low_pct` / `_full_pct` | 25 / 50 | share of reserve |
| `instinct_fatigue_start` / `_stop` | 1.5 / 2.0 | fatigue units (0-2) |
| `instinct_injury_stop` | 0.5 | recent damage that removes steering |
| `injury_half_life_s` | 5 | the "five-second memory" is a half-life |
| `scent_lifetime_s` | 2 | above 0, at most 60 |
| `scent_compatibility` | 1 | 1 = hide incompatible scent |

### State, save format, UI
- `Organism.hurt` (float); `Organism.mate_scent` is now 4 numbers (strength, unit x, unit y, source id); `Physiology.trait_matrix` (N x 21, built at birth)
- Save version 37. Version 36 and older are rejected
- Inspector (Family): scent source, applied steering weight or why it is off, the four factors, recent damage. Diagnostics tab: auto-steered count and mean weight. CSV gains `eligible_ticks`, `emitter_ticks`, `steered_ticks`, `instinct_weight_sum`

### Tests
- `session3b_tests.py`: 123 checks pass (blend at 0/50/100%, each override and combined, injury memory at 10-120 Hz, emission conditions, invalidation between searches and on real death and birth ticks, lifetime, compatibility matrix against `genetic_gap`, search against an exhaustive reference with the filter on and off, reproduction rules unchanged, tick rates, save/reload, version 36 rejected, live edits, defaults)
- `session3b_compare.py regress`: with `scent_rate` 0 and `instinct_pct` 0, identical to d6efe03 (9000 / 3000 / 1800 ticks; births, strikes, kills)
- `session1_tests.py`, `session2_tests.py`, `session1_world.py` (inheritance, mutation 5.0%, save/reload), `session2_world.py` pass unchanged
- Settings page (1600 and 1200 px), inspector and Diagnostics tab rendered; inspector values match state

### Viability: five seeds, 3000 s fresh worlds (`session3b_viability.py`, results in `audit_scripts/results_3b/`)
"Previous" is d6efe03 with its defaults (reproduces the Session 2 table exactly).

| Seed | Alive previous / new | Mean alive | Births | new at 0% / 100% alive |
|---|---|---|---|---|
| 42 | 109 / 67 | 186 / 191 | 1561 / 1439 | 102 / 98 |
| 7 | 65 / 181 | 118 / 200 | 857 / 1497 | 131 / 81 |
| 1 | 58 / 113 | 116 / 110 | 816 / 680 | 5 / 136 |
| 2 | 14 / 229 | 69 / 186 | 365 / 1230 | 24 / 211 |
| 3 | 99 / 92 | 115 / 161 | 861 / 1193 | 219 / 116 |
| All | 345 / 682 | 121 / 170 | 4460 / 6039 | 481 / 642 |

No extinctions in any arm. The pass rule (mean alive >= 80% of reference) is met overall. Five seeds with large spread: do not read the gain as a precise effect. Which mechanism causes it was not isolated.

**Seed 42 is worse, not just noisy at the end.** It was the one seed below 70% at 3000 s, and its extension to 4000 s (completed; `seed42_4000_*.json`) shows a sustained decline:

| Seed 42 | Previous | New |
|---|---|---|
| Alive at 3000 / 3500 / 4000 s | 109 / 116 / 141 | 67 / 21 / 42 |
| Births, 3000-3500 / 3500-4000 s | 231 / 274 | 63 / 47 |
| Mean alive over 4000 s | 173 | 153 (88%) |

The cause was not investigated (by instruction). One seed only; the other four were not extended. No further population runs or tuning were done.

| Mean of seeds | Previous | New (50%) | 3A prototype, gentler 50% vs current |
|---|---|---|---|
| Births per eligible creature-minute | 4.07 | 1.68 (-59%) | not measured |
| Share of creature time eligible | 3.5% | 8.4% | |
| Wait per parent, derived (2 / rate) | about 29 s | about 72 s | |
| Following share of eligible time | 89% | 65% | |
| Followed trail invalid | 61.5% | 0% | 55-57% before |
| Ticks skipped because the source just stopped qualifying | - | 3.2% | |
| Pursuits (gap <= 1 s) ending without a birth | 31% of 2483 | 62% of 6157 | |
| Applied weight while following | 0.90 | 0.29 | 0.32 |
| Damage to eligible per eligible minute | 0.38 | 0.19 (-50%) | -46% |
| Births total | 4460 | 6039 (+35%) | -12% (600 s, adult snapshots) |
| Killed / starved / suffocated share of deaths | 24 / 75 / 1.3% | 25 / 73 / 1.5% | |
| Killed while eligible, per run | 34 | 42 | |
| Mean age at death | 307 s | 338 s | |
| Median energy (share of capacity) | 0.35 | 0.36 | |
| Fatigue median / p90 | 0.39 / 1.56 | 0.45 / 1.83 | |

- Override scales while following (mean): energy 0.97, oxygen 0.99, **fatigue 0.63**, injury 0.96. Steering is zero on 30% of following ticks. Fatigue does most of the reduction, as in 3A. At `instinct_pct` 100 the applied weight is 0.58
- "Any injury reduction" is frequent (73%) but tiny on average: the memory has a long exponential tail
- Pairing per eligible minute is much slower than before; total births are higher because more creatures survive. The 3A prototype (600 s from evolved snapshots) is not the same experiment as these fresh worlds, so its births figure is not directly comparable. The old and new pursuit counts also differ in how often trails drop out
- At 0% (brains only, fresh founders) seed 1 nearly dies out (5 alive): the instinct still matters. Nothing here shows neural mate seeking evolving

### Performance (median of 5 alternating passes of 1800 ticks against d6efe03, no rendering)
| Scenario | Previous ms/tick | New (50%) | New, instinct 0 | Population previous / new / instinct 0 |
|---|---|---|---|---|
| Fresh defaults (no adults) | 3.053 | 3.067 (+0.4%) | 3.061 (+0.3%) | 300 / 300 / 300 |
| All adult, scent active, births blocked | 4.459 | 3.938 (-11.7%) | 3.445 (-22.7%) | 300 / 300 / 300 |
| Natural with births, after 240 s | 3.593 | 3.466 (-3.5%; +1.1% per creature) | 3.366 (-6.3%; +7.0% per creature) | 445 / 424 / 390 |

- No significant regression. The all-adult gain comes from one search instead of two and far fewer pulses (1739 against 11171); behaviour also differs, so it is not purely code cost
- Natural rows are not like for like: populations and behaviour diverge, and per-creature figures include fixed costs spread over fewer creatures

Component costs (`parts` and `micro`; wrapper timings include their own overhead):

| ms/tick | All adult, previous / new | Natural 240 s, previous / new |
|---|---|---|
| Whole mating steering step | 1.12 / 0.87 | 0.205 / 0.154 |
| Old separate steering search | 0.63 / removed | 0.066 / removed |
| Scent search (`sense_mates`, includes compatibility) | 0.17 / 0.26 | 0.083 / 0.076 |
| Genetic compatibility check | - / 0.054 | - / 0.014 |
| Survival override factors | - / 0.19 (220 calls) | - / 0.013 |

- On their own: compatibility 0.06-0.17 ms per search (4 searches a second; at most 0.021 ms/tick at 300 x 150); overrides 0.73 us per steered creature-tick; trait row 2 us per creature at birth

### Incomplete or missing measurements
- The first benchmark attempt failed in its first scenario (a child run exited with an error and no message). The full rerun completed; the failure's cause is unknown and was not investigated
- A longer natural-run benchmark (after 600 s) was dropped; it was not part of the agreed set
- Wait to mate: derived from the birth rate, not measured
- 3A prototype comparison: not like for like (see above)
- Seed 42 decline: cause not investigated; seeds 7, 1, 2, 3 not extended

### Deviations from the approved 3A proposal
- No rule or default differs
- UI: new "Mating instinct" group on Settings > Mating (`instinct_pct` moved there; Pheromones moved to the left column)
- Added: four CSV/diagnostic counters, and a 1e-12 rounding allowance in the compatibility limit
- Validation plan: wait to mate is derived from the birth rate, not measured; seed 42 was looked into only by extending it, with no mechanism-by-mechanism isolation

### Remaining limitations
- Seed 42 decline above is unexplained
- Brain inputs refresh 4 times a second, so they can show a source that stopped qualifying for up to about 0.27 s; automatic steering rechecks every tick
- After a source stops qualifying, no replacement trail is picked until the next search
- The compatibility filter is dormant in normal populations (3A: 0 of 25,486 pairs blocked); covered by controlled tests only
- No direct old/new comparison on the 3A evolved snapshots (old saves do not load); long-term evolution under the new rules is untested
- `audit_scripts/s3a_*.py` use the removed `mating.bearing` and run only on d6efe03

### Reproducing (results in `audit_scripts/results_3b/`)
- Baseline copy: `git archive d6efe03 | tar -x -C BASELINE_DIR`
- `session3b_viability.py compare BASELINE_DIR OUT 3000 new_0 new_100`; `session3b_compare.py regress|bench|parts BASELINE_DIR`, `micro`

## Redesign Session 3A: mating, predation and combat audit (approved 2027-01-01)

Audit and proposal only; no production code changed. Full evidence: AUDIT.md, "Session 3A". Nothing below is implemented. Sessions 3B and 3C not started.

### Approved decisions (2027-01-01)
- **3B approved as recommended:** configurable automatic mating steering at 50%; the gentler survival overrides; 2 s pheromone lifetime; only eligible and willing creatures emit and are steered, and only toward eligible, willing mates; one shared genetic compatibility filter (on); a separate 5 s recent-injury memory.
- All awake creatures keep neural mating scent perception, whatever their own eligibility.
- The brain stays at 116 inputs. No target persistence.
- **3C armour upkeep change NOT approved.** `armour_upkeep` stays 0.15.
- **3C scope:** after 3B is implemented and validated, investigate reduced `jaw_damage` at several configurable levels against the updated baseline (the new mating rules may already reduce predation deaths).
- Session 3B starts in a fresh context. Nothing is pushed to GitHub.

### Conclusions
- **Confirmed defects:** none.
- **Demonstrated imbalance:** armour. Armoured twins win at every level tested; upkeep barely restrains it. Armour rose in 4 of 5 normal runs (mean 0.18 to 0.29-0.54 by 9000 s), not when strikes did no damage.
- **Demonstrated, intent unclear:** predation causes 80-94% of late deaths; populations average 93 against 274 without damage.
- **Design weaknesses:** 55-57% of followed mate trails lead to owners who cannot mate; 90% steering ignores condition and willingness.
- **Pursuit:** none evolved. Senses permit it (scripted hunter: 22-34x the kills), but it brings no clear extra offspring and more deaths.
- **Rejected:** target persistence (no gain at natural density), extra neighbour inputs, attack cost or meat reward changes.

### Session 3B: mating (approved proposal; implemented, see the section above)

**Emission and validity**
- Eligible (unchanged): awake, age >= 200 s, cooldown over, energy >= 120 x size^2, oxygen > 0. Keep maturity 200 s, cooldown 30 s, threshold 120.
- Only eligible AND willing creatures emit and pay `scent_rate x scent_cost` (0.08 energy/s).
- One search for both uses: extend `sense_mates` (owner eligible, willing, not self, compatible) and drive steering from its result. Remove the separate search in `sample` / `_tie_sample` and `mating.bearing`.
- Pulses older than `scent_lifetime_s` are dropped (replaces 6 x half-life). Half-life stays 2 s.
- Store the owner id with the result; each tick, steer only if that owner is still in the current emitter set (covers birth, death, sleep, energy loss and willingness between 4 Hz searches). Purge both parents' pulses at birth.
- All awake creatures still receive inputs 106-108.

**Steering** (only eligible and willing receivers)

    k = s x E x O x F x I                     s = instinct_pct / 100
    E = clip((energy/capacity - e_low) / (e_full - e_low), 0, 1)
    O = clip((oxygen - o_low) / (o_full - o_low), 0, 1)
    F = clip((f_stop - fatigue) / (f_stop - f_start), 0, 1)
    I = clip(1 - hurt / i_stop, 0, 1)
    hurt <- hurt x 2^(-dt / h) + damage taken this tick
    turn'   = (1-k) turn   + k clip(3 x bearing error, -1, 1)
    thrust' = (1-k) thrust + k max(0, cos(bearing error))

Neural outputs, willingness and scent inputs are never scaled by k.

| Setting (`evolution`) | Approved default | Meaning |
|---|---|---|
| `instinct_pct` | 50 (was 90) | s |
| `instinct_energy_low_pct` / `_full_pct` | 25 / 45 | share of capacity. Eligibility already needs 40%, so this only softens 40-45% |
| `instinct_oxygen_low_pct` / `_full_pct` | 25 / 50 | share of reserve (25 = oxygen wake level) |
| `instinct_fatigue_start` / `_stop` | 1.5 / 2.0 | 1.5 = exhaustion full, 2.0 = cap |
| `instinct_injury_stop` | 0.5 | recent damage (health units) that removes instinct |
| `injury_half_life_s` | 5 | independent of the 0.5 s pain input |
| `scent_lifetime_s` | 2 | covers the full 300 range |
| `scent_compatibility` | 1 | filter scent input and steering |

- These are the "gentler" thresholds. Measured births and survival were not distinguishable from the stricter set; the stricter set cut the instinct about in half through fatigue alone.
- Expected at 50% (prototype, stricter thresholds): births about -9% (not significant), population +7%, damage to eligible creatures -54%. The gentler set measured births -12%, population +0%, damage -46%.

**Compatibility filter**
- Compatible when `sum((v_a - v_b)^2) <= (max_genetic_gap_pct/100)^2 x K`, v = `inherited_traits` (K = 21 now), float64. Same rule as `genetic_gap`; empty vector = compatible.
- `pairs()` keeps its own check, so switching the filter off affects scent and steering only.
- It blocked 0 of 25,486 sampled pairs: it is dormant in populations up to 9000 s.

**State and architecture**
- `Organism.hurt` (float). `Organism.mate_scent` grows from 3 to 4 numbers (owner id).
- `Physiology.trait_matrix` (N x K), rebuilt or synced like the other inherited columns. No per-pair allocations beyond temporary matrices.
- All rates per simulated second. Save version 37; older saves rejected.
- Settings page (Pheromones): new fields; add live-editable keys to `interventions.py`. Inspector: applied instinct weight, its four factors, recent damage; "Scent detected" reads `mate_scent`. Diagnostics: eligible, willing, steered counts and mean applied weight.
- Set `instinct_pct = 50` in both `config.toml` and `factory.toml`.

**Estimated overhead** (from the bench, not from built code): one search instead of two, and 8 pulses per emitter instead of 48, should save time in dense all-eligible populations (up to about 3 ms/tick at 300 in the synthetic worst case; much less normally). Compatibility matrix and mask about +0.1 ms/tick at 300. Per-tick owner check and damage decay negligible. Population changes will move ms/tick more than the code does.

### Session 3C: reduced jaw damage investigation (approved scope, not started)
- **Precondition:** Session 3B implemented and validated. All combat experiments use that code; the 3A combat numbers are not the baseline.
- **Experiment:** several configurable `jaw_damage` levels (current 2.0; lower levels to be chosen at the start of 3C), one parameter at a time. `jaw_damage` is already a live setting.
- **Measure:** predation mortality, population viability, reproductive success, armour selection pressure, nutritional profitability of predation.
- **Question:** does lower jaw damage reduce excessive mortality without making predation evolutionarily unviable?
- **Not approved:** `armour_upkeep` 0.15 -> 0.45. Audit evidence, for later reference: it lowered the share of 0.9-armour twins against 0.5 from 0.83 to 0.75; `armour_strength` 1 did similarly but more creatures died.
- No persistence, no new inputs, no hunting or escape rules, no classes.

### Potential unintended evolutionary incentives
- Willingness now controls emission cost and whether the instinct applies: brains may toggle it to steer freely while still being ready on contact.
- Scent marks only fed, willing adults, and every awake brain senses it, so it can serve as a prey cue.
- Fading with fatigue and injury rewards sleeping; tired creatures rely on their own steering to find mates.
- Less steering means less exposure to strikes but slower pairing.
- Lower jaw damage (3C) weakens the payoff of attacking and may also reduce selection for armour; too low and predation may stop paying at all.

### Validation plan: Session 3B
1. **Controlled mechanics:** each factor at its endpoints and midpoints; s = 0 leaves turn and thrust untouched; 100% with no override; unwilling, sleeping, cooling, underfed, immature or suffocating owners never emit or are followed, including between searches and on the birth and death tick; lifetime; compatibility equals `genetic_gap` on random pairs; filter off leaves `pairs()` unchanged; unified search equals an exhaustive one; 10/30/60/120 Hz.
2. **Regression:** with steering and emission taken out of the comparison, states match d6efe03 bit for bit; rerun `session1_tests.py`, `session2_tests.py`; feeding, memory, night vision, respiration, sleep untouched.
3. **Fresh world 600 s:** births, inheritance and mutation rates, new inputs in range.
4. **Save/load:** identical and continues identically for 30 s; version 36 rejected.
5. **UI:** render settings and inspector; values match state.
6. **Performance:** median of 5 alternating passes against d6efe03 for fresh, all-adult-scent, natural-after-240 s, and instinct 0.
7. **Viability:** five seeds, 3000 s, against Session 2 (alive 109 / 65 / 58 / 14 / 99; births 1561 / 857 / 816 / 365 / 861 for seeds 42, 7, 1, 2, 3). Pass: no extinction, mean alive >= 80% of reference; look into any seed below 70% (seed 2 is fragile either way). If it fails, isolate by switching one mechanism at a time (validity, lifetime, strength, each override, filter).
8. **Statistics:** births per eligible minute, wait to mate, applied weight and factors, invalid-trail share (should be 0), damage to eligible creatures.
- Mechanics tests show correctness only. Claims about evolved mating behaviour need longer multi-seed runs with brains compared with and without the scent inputs.

### Validation plan: Session 3C
1. **Controlled:** damage per hit matches the formula at each level, at 10-120 Hz; live setting, inspector, save/load.
2. **Regression:** at `jaw_damage` 2.0, identical to the Session 3B code.
3. **Fresh-world evolution:** five seeds per level, at least 9000 s (preferably 30,000 s): kill share of deaths, population (mean, minimum, extinctions), births per creature, armour, attack and meat trends, meat share of intake, meat per strike energy. Include the `nodamage` variant as a reference for no predation.
4. **Competition:** `s3a_combat.py` on post-3B populations for armour selection pressure and jaw payoff.
5. **Viability:** 3000 s against the 3B result, same pass rule.
- Judge "viable predation" by whether meat still returns more than its strike cost and attack does not collapse over the long runs.
- Change one parameter per comparison.

### Audit scripts (`audit_scripts/`)
`s3a_common.py`, `s3a_evolve.py`, `s3a_observe.py`, `s3a_pursuit.py`, `s3a_combat.py`, `s3a_mating.py`, `s3a_report.py`, `s3a_history.py`. Snapshots and raw results were written to the session scratchpad (temporary). The mating prototype in `s3a_mating.py` replaces `Mating.steer` and will need updating after 3B.

## Redesign Session 2: sleep, fatigue, shelter (approved with the revised defaults)

### Outstanding considerations for future evolutionary experiments
Accepted at approval; no further tuning. Long-term stability is unproven.
- **Fatigue saturation:** in most seeds the 90th percentile of fatigue reaches or nears the cap of 2 after 500 s, so roughly a tenth of creatures can be at maximum. Check in longer runs whether brains evolve to sleep it off
- **Seed 2 population:** ends at 14 of the original 300 after 3000 s (the previous code went extinct)
- **Viability criterion only partly met:** seed 2 is below 30 alive, and seeds 42 and 7 end about a third below the previous code
- **Performance overhead:** +5% to +12% per tick with sleep on, above the 2-4% estimate. No further CPU optimisation before the GPU migration

### Defaults (revised after the first viability test)
| Setting (UI tab) | Default | Stronger experimental value (first proposal) |
|---|---|---|
| Fall asleep above (Sleep) `sleep_entry` | 0.65 | 0.60 |
| Wake below (Sleep) `sleep_wake` | 0.55 | 0.45 |
| Seconds to full fatigue (Fatigue) `fatigue_seconds` | 300 | 100 |
| Max speed loss (Fatigue) `exhaustion_speed_pct` | 15% | 30% |
| Max turning loss `exhaustion_turn_pct` | 15% | 30% |
| Max extra basal expenditure `exhaustion_basal_pct` | +15% | +40% |
| Max extra oxygen demand `exhaustion_oxygen_pct` | +15% | +40% |
| Max extra movement cost `exhaustion_move_pct` | +0% | +0% |

- To run the stronger experiment, type the right-hand values into Settings (new world) or edit them live; `session2_tests.py` tests mechanics with them
- "Extra basal" multiplies awake maintenance (basal, turning, thermal). It does not touch brain or sense upkeep
- Unchanged: recovery 35 s, rates 0.25x / 1x / 2x, strike 0.6 s, cap 2, exhaustion from 0.5 to 1.5, minimum bout 5 s, cooldown 2 s, oxygen 25 / 35%, vibration 0.30 at 50% sensitivity, shelter 50% / 20% / 0%
- At the defaults: exhaustion starts after 150 s of normal activity, is full after 450 s, cap after 600 s (half those times at full effort). One strike adds 0.002
- Why revised: the first values killed fresh populations (0, 1, 0, 0, 0 alive at 1500 s, seeds 42, 7, 1, 2, 3; sleep off gave 143-204). Founders either slept about half the time and starved, or were exhausted before mating age (200 s). Speed and turning loss did most of the exhaustion damage

### Rules (code: `simulation/rest.py`)
- Sleep output is `(raw+1)/2`. Fall asleep above `sleep_entry - 0.08 x min(1, fatigue)`; wake below `sleep_wake` after at least 5 s
- Emergency wake (ignores the minimum): positive damage, oxygen below 25%, **new** contact, felt vibration above 0.30. Then 2 s cooldown. Any active condition blocks entry
- Low oxygen also locks sleep until oxygen exceeds 35%
- Contact: each creature stores the identities touched last tick (8 slots, lowest ids kept). A continuing touch never wakes again; separating and touching again is a new event
- Sleepers feel vibration at 50% (brain input too); awake creatures are judged by what they would feel asleep
- Effort `clip(thrust + 0.25|turn|, 0, 1)` after mate steering; sleep recovery x metabolism^0.5, up to 1.5x faster in cover
- Exhaustion `x = clip((f-0.5)/1.0, 0, 1)^2`, each penalty is its maximum times `x`
- Shelter while asleep: maintenance x(1 - 0.2 cover); extra concealment off
- **Changed input semantics:** input 26 is now `fatigue / fatigue_limit` (0-2 mapped to 0-1), previously `min(1, fatigue)`. 116 inputs unchanged
- Removed settings: `sleep_pct`, `debt_cost_pct`, `pressure_cost_pct`, `debt_slow_pct`, `wake_seconds`
- Organism state added: `sleep_tick`, `oxygen_lock`, `contacts`. Save version 36; older saves rejected

### Viability: five seeds, 3000 s fresh worlds (`session2_viability.py`)
"Previous" is commit 5bcefd6 with its own defaults.

| Seed | Alive previous / new | Births previous / new | Births in last 500 s |
|---|---|---|---|
| 42 | 152 / 109 | 1164 / 1561 | 313 / 188 |
| 7 | 98 / 65 | 1195 / 857 | 191 / 115 |
| 1 | 0 / 58 | 243 / 816 | 0 / 103 |
| 2 | 0 / 14 | 219 / 365 | 0 / 23 |
| 3 | 26 / 99 | 438 / 861 | 46 / 171 |

| All seeds | Previous | New |
|---|---|---|
| Births | 3259 | 4460 |
| Deaths: starved / suffocated / killed | 73.5 / 1.7 / 24.8% | 71.3 / 1.3 / 27.4% |
| Mean age at death; died before 200 s | 294 s; 38.5% | 307 s; 38.4% |
| Asleep day / night | 22.4 / 17.2% | 18.4 / 10.5% |
| Median bout; bouts under 0.5 s | 0.03 s; 75-83% | 5.00 s; 9-12% |

- New wake reasons: contact 45%, voluntary 29%, vibration 21%, damage 3%, death 2%, oxygen 0%
- Fatigue units differ between versions. Previous, per 500 s block: median 0.13-0.70, share above 1 0-37%. New: median 0.25-0.68, 90th percentile reaching the cap of 2, share above 1 about 25-35% after 500 s
- Judgement: viable (no extinctions against two before). Bar set beforehand (every seed 30+ alive and breeding; none clearly below previous) was only partly met: seed 2 ends at 14, seeds 42 and 7 end about a third lower. No further tuning

### Shelter use (`session2_world.py`, seeds 42 / 7, 1200 s)
Map in cover 24.6%. Asleep in cover 29.0 / 27.6%; awake 25.1 / 24.3%. Small difference; not evidence of evolved shelter seeking.

### Tests
- `session2_tests.py`: 115 checks pass (hysteresis, minimum, damage, oxygen, vibration, contact, accumulation and recovery at 10/30/60/120 Hz, exhaustion, oxygen independence, shelter, fatigue input, settings, shipped defaults)
- `session2_compare.py regress`: with sleep off, identical to 5bcefd6 (9000 / 3000 / 1800 ticks; births, predation, carrion)
- `session2_world.py`: save/reload identical and continues identically for 30 s; previous save format rejected; births occur
- `session1_tests.py` passes. Settings pages, inspector and Activity page were rendered and checked (before the default values changed)

### Performance (median of 5 passes, against 5bcefd6, no rendering)
| Scenario | Before / after ms/tick | Change |
|---|---|---|
| Fresh defaults | 2.985 / 3.135 | +5.0% |
| All adult, scent active, no births | 4.989 / 5.591 | +12.1% |
| Natural after 240 s (431 / 445 creatures) | 3.351 / 3.716 | +10.9% (+7.4% per creature) |
| Sleep off | 2.762 / 2.809 | +1.7% |

- The proposal estimated 2-4%. Part of the excess is behaviour: fewer creatures sleep, so more do feeding, mating and steering work (all-adult profile: 256 awake against 222)
- The contact check was optimised (was +7.8 / +16.5 / +15.4%); results identical before and after with sleep on

### Remaining limitations
- Seed 2 stays small (14 alive); fresh populations are fragile in some seeds, as before
- Many creatures reach the fatigue cap; whether brains evolve to sleep it off is untested
- Contact causes the most wake-ups; more than 8 simultaneous contacts are ignored
- Oxygen emergency never triggered in the viability runs (covered by controlled tests only)
- Contacts and vibration are sampled once per tick, so wake frequency can differ slightly between tick rates
- A1-A6 sleep scripts use removed settings and do not run on this branch
- `session2_probe.py` measured the pre-implementation rules (the basis of the proposal); on the current code sleepers' vibration readings are already reduced

## Redesign Session 1: neural inputs

### Brain inputs (default config, all features on)
"fwd/left" are in the creature's own frame. An input is 0 when nothing is detected or its feature is off.

| Index | Name | Range | Calculation |
|---|---|---|---|
| 0-2 | algae fwd, left, proximity | [-1,1], [-1,1], [0,1] | nearest visible item; offset / sight range; 1 - distance / range |
| 3 | energy | [0,1] | energy / capacity |
| 4-6 | fruit fwd, left, proximity | as algae | |
| 7-9 | fungi fwd, left, proximity | as algae | |
| 10 | water depth here | [0,1) | tanh(depth) |
| 11 | rise ahead | (-1,1) | tanh(elevation at half sight range - here) |
| 12 | water depth ahead | [0,1) | tanh(depth ahead) |
| 13-18 | neighbour visible, fwd, left, size contrast, rel. velocity fwd, left | [0,1] or [-1,1] | nearest visible neighbour |
| 19-21 | carrion visible, fwd, left | [0,1], [-1,1] | nearest visible remains |
| 22 | light | [0,1] | day clock |
| 23 | thermal | (-1,1) | tanh((local - optimum) / 10) |
| 24-25 | cover here, cover ahead | [0,1] | shelter strength; ahead = half sight range |
| 26 | sleep pressure | [0,1] | min(1, fatigue) |
| 27-44 | sensory memory (18) | [-1,1] | algae, fruit, fungi, carrion, neighbour (strength, fwd, left), depth, thermal, cover; 2 s half-life |
| 45 | pain | [0,1] | |
| 46 | touch | 0/1 | |
| 47-49 | vibration strength, fwd, left | [0,1], [-1,1] | strongest moving same-medium neighbour |
| 50-52 | food scent strength, fwd, left | [0,1], [-1,1] | nearest same-medium item |
| 53-55 | carrion scent strength, fwd, left | [0,1], [-1,1] | |
| 56-104 | vision sectors, 7 x 7 | sectors left to right: algae, fruit, fungi, carrion, creature [0,1], size, motion [-1,1] | |
| 105 | oxygen reserve | [0,1] | |
| **106** | mate_scent_strength | [0,1] | strongest plume (from another creature that is eligible and willing now): ln(s/0.001) / ln(peak/0.001) |
| **107** | mate_scent_forward | [-1,1] | strength x forward part of the direction to that plume |
| **108** | mate_scent_left | [-1,1] | strength x left part |
| **109** | neighbour_jaw | [0,1] | `attack` trait of the neighbour used by 13-18 |
| **110** | neighbour_armour | [0,1] | `armour` trait of the same neighbour |
| **111** | cover_left | [0,1] | cover at heading + 45 degrees, half sight range |
| **112** | cover_right | [0,1] | cover at heading - 45 degrees, half sight range |
| **113** | oxygen_trend | [-1,1] | clip(20 x realised oxygen change per simulated second) |
| **114** | own_aquatic | [0,1] | stored trait |
| **115** | own_swim | [0,1] | stored trait |

Inputs 0-105 keep their names, order and ranges. Code: `simulation/redesign.py` (names, offsets, constants).

### Calculation notes
- Mate scent: all awake creatures receive it, whatever their own eligibility. Computed 4 times a second (same ticks as hardcoded scent) in `Mating.sense_mates`, so it can be up to about 0.25 s old. A creature that has just woken or been born reads 0 until the next sample. `peak` = scent_rate x sample period x sensitivity (106.7 with current settings). Hardcoded emission, steering and `bearing` are untouched
- Eligible = awake, mature, off cooldown, energy at or above threshold, oxygen above 0. Willing = willingness at or above `willingness_pct`. No genetic-gap filter (approved)
- Oxygen trend: from the last completed physiology update, so it lags one tick. Full scale = 0.05 of the reserve per second. Larger changes clip (a fully specialised creature reaches about 0.09/s). Reads 0 at a full tank even in a good medium
- Threat: written where the neighbour is selected; targeting and combat unchanged
- Cover: left/right terrain sampling did not exist before; 45 degrees is a design choice

### Creature state and architecture
- `Organism`: `oxygen_trend` (float, 0 for newborns) and `mate_scent` (strength, unit x, unit y in world axes). Fixed size, suitable for a later GPU move
- `Physiology` cache: `jaw_trait`, `armour_trait`, `swim_trait`
- Genome: no new genes. The new block is appended after oxygen; `World.extra_start` and `World.oxygen_input` give the positions. Enabling respiration mid-run inserts oxygen before the block
- Starting weights: N(0, 0.18) from a separate stream (seed, 18001), so other founder weights are unchanged
- Save version 35. Older saves are rejected (no backward compatibility). `audit_scripts` from A1-A6 that load old saves do not run on this branch
- UI: inspector section "Mates, threat & self" with effect rows for the five new groups; "Brain" shows the input count

### Weight count and mutation (18 hidden neurons; rates not rebalanced)
| | Before | After |
|---|---|---|
| Inputs | 106 | 116 |
| Weights and biases in the two matrices | 2021 | 2201 (+180, +8.9%) |
| Expected mutated per birth at 5% | 101.1 | 110.1 (+9.0) |
| Including 18 recurrent feedback weights | 102.0 | 111.0 |

In general each hidden neuron adds 10 weights and 0.5 expected mutations per birth. Neuron upkeep is per neuron, so energy cost is unchanged.

### Test results
- `session1_tests.py`: all pass (layout; cover left/right; oxygen rising, falling, stable at 10/30/60/120 ticks/s; threat; mate scent eligibility, own scent, direction; scent search equals exhaustive search; own traits)
- `session1_world.py`, fresh world 600 s: 260 births, all new inputs used and in range, mutation 5.0% (new rows 5.1%), save/reload identical and continues identically for 20 s, old save rejected, features off/on mid-run correct
- `session1_compare.py regress`: with the new inputs cut out of the decision, the new code matches the pre-change code bit for bit over 1800-1890 ticks (feeding, movement, respiration, sleep, scent steering, predation: 1140 strikes, 260 kills). Births were blocked in these runs; birth code paths were not changed and are covered by the fresh-world check
- Inspector rendered in the real app window: "Inputs 116", new section and effect rows match the brain's input values

### Performance (CPU, no rendering or loading; median of 5 passes of 1800 ticks, runs alternated)
`session1_compare.py bench <copy of commit cd54374>`; native x64 kernels.

| Scenario | Before ms/tick | After ms/tick | Change | Population before / after |
|---|---|---|---|---|
| Fresh defaults (no adults yet) | 2.805 | 2.876 | +2.5% | 300 / 300 |
| All adult, scent active, births blocked (worst case for scent) | 4.648 | 4.916 | +5.8% | 300 / 300 |
| Natural run with births, after 240 s | 2.996 | 3.312 | +10.6% (+7.1% per creature) | 418 / 431 |

- The first implementation measured +7.3%, +12.6% and +9.8%. Improved by reusing the hardcoded search's plume array, a single-precision search with no exponential per pair, and one vectorised cover lookup
- New costs in the natural run: input writer 0.13 ms/tick, mate scent search 0.07 ms/tick, remainder mainly 10 more columns in the decision matrix product
- Runs diverge behaviourally once new weights act, so the natural row is not like for like
- Not done: a C kernel for the scent search and input writer (gcc is available) would need the DLL and .so rebuilt

### Known limitations
- Behaviour differs from before for the same seed (new random weights act at once); no evolution experiment has shown brains using the new inputs
- Mate scent: up to 0.25 s old; single precision; with 97% of eligible creatures willing in the measured save, the willingness filter rarely changes anything
- Oxygen trend clips for strongly specialised creatures and reads 0 at a full tank
- Side cover, threat traits and trend are not held in sensory memory
- `graphics/simulation/` is an unused older copy of the simulation code; not updated
- `graphics/background.ogg` is unmodified (same blob on main, audit and redesign-v2; only the initial commit touched it)

## Investigated
- Night-time feeding (2026-12-31): sensing, memory, brain, mate steering, movement, feeding and food supply
- Paired-clone sensory competition (2026-12-31): night vision and smell, 3 world setups, 5 seeds
- Evolved steering and sensory memory on `17-54-19` (2026-12-31)
- Creature interactions: detection, hunting/avoidance, mating (2026-12-31), saves `17-54-19` and `13-32-45`
- Habitat specialisation (2026-12-31): respiration, swimming, habitat behaviour (six loadable saves; experiments on `17-54-19`)

- Sleep, fatigue and shelter (2026-12-31): six loadable saves; experiments mainly on `long test`

## Findings
Details and evidence: AUDIT.md, sections A1-A6 and the consolidated summary at its end.
- No bug found that lets creatures eat undetected food; with both senses removed, feeding almost stops
- Population food intake is limited by regeneration, so it barely responds to perception
- Night sight plus light-independent, 360-degree smell still exceed the mouth radius
- With food held constant, perception does matter in some populations (large variation)
- Mate-seeking instinct alters about 4% of awake ticks; not a main cause of night feeding
- A2: in evolved `17-54-19` (food-limited), night-gene-100% clones take 75.5% of plant meals at night; in daylight the gene is only a cost
- A2: with fresh genomes (food abundant) night vision roughly breaks even; smell's advantage is at or near the noise floor
- A3: evolved steering gives 2.0-4.2x the intake of straight or random movement (constant food 450-50)
- A3: brains depend on sensory memory (off: -23%); stored directions go stale, yet correcting them gives -5%, so do not change it in existing saves
- A4: brains use creature senses to steer away from neighbours; no pursuit found. Creature-blind halves collide more, and in `13-32-45` die to predation 71% more often
- A4: blind creatures also strike and kill more; attack target is hardcoded (nearest visible), only the urge is neural
- A4: avoidance does not depend on neighbour size or jaws; attack/armour/willingness are not brain inputs
- A4: mate approach is the hardcoded 90% scent steering (births per eligible minute fall 74-84% without it); it ignores willingness, and 49-55% of followed trails belong to creatures that cannot currently mate
- A4: no confirmed bugs. `17-54-19` has no active predation
- A5: no defect found; specialists are rare because a wrong-medium creature suffocates in 12-20 s, matching saves only a few percent of energy, and terrain patches are crossed within seconds
- A5: brains use oxygen to slow down, not to leave the medium; `aquatic` 0 or 1 clones almost all die, and slow swimmers linger in the medium where they are slow
- A6: "sleep" is mostly a one-tick flicker (median bout 0.03 s); evolved brains suppress it (0.4-7% against 41% for random weights)
- A6: disabling sleep in `long test` gave slightly more offspring and twice the suffocation deaths; most creatures die before fatigue matters
- A6: no shelter seeking and no consistent sleep timing; the 2x day/night difference did not recur; no confirmed bugs

## Consolidated Actions (need decisions; none implemented)
1. State the intended behaviour for darkness, specialisation and sleep
2. Sustained sleep (hysteresis or minimum bout) and deprivation that matters within a life
3. Brain inputs for mate scent, threat traits, directional cover, respiratory state
4. Make mate steering respect eligibility and danger
5. Revisit terrain/respiration trade-off only if specialists are wanted
6. Add statistics that expose perception quality, sleep bouts and predation exposure
- Keep changes opt-in; do not alter memory directions for existing saves

## Modified Files
- AUDIT.md (new), HANDOVER.md
- audit_scripts/ (new, read-only diagnostics). No simulation code changed
- A2: added audit_scripts/compete.py
- A3: added audit_scripts/steering.py
- A4: added audit_scripts/interact.py, audit_scripts/interact_brains.py
- A5: added audit_scripts/habitat.py, habitat_static.py, habitat_phys.py, habitat_validate.py, habitat_a3.py
- A6: added audit_scripts/sleep_static.py, sleep_probe.py, sleep_run.py, sleep_daynight.py, shelter_static.py, shelter_probe.py

## Test Results
- Night / day plant meals per awake minute in three long reports: 0.85-1.02
- 60 s paired runs, 5 worlds: night without food sight 0.92, without smell 1.04, without both 0.01, food supply x3 2.71 (all relative to night)
- A2: 180 runs of 240 s; clone assertions passed, population constant; A/A noise about 0.2 meals per awake minute
- A3: 55 runs of 240 s; frame-correction, no-energy-created and determinism checks passed
- A4: 34 of 35 budgeted runs (30 x 240 s, 4 x 5 s checks); instrumentation left the simulation state identical
- A5: 35 of 35 runs; identity check passed; oxygen formula reproduced exactly; spent/net energy in the trait arms is contaminated by deaths and not reported

- A6: 35 of 35 runs; identity check passed

## Open Issues
- Nighttime feeding efficiency unchanged despite reduced perception (cause analysed; awaiting review)
- Instinctive steering overriding neural behaviour
- Excessive predation and armour saturation
- Sleeping behaviour anomalies (cause analysed in A6; historical day/night difference still unexplained; awaiting a design decision)
- Lack of aquatic specialisation (cause analysed in A5; awaiting a design decision)

## Unresolved Questions
- Is the large night-vision advantage caused by food scarcity, evolved brains, or both? (one saved population only)
- Why does straight-line movement beat evolved steering in fresh founders? (not so in evolved `17-54-19`, A3)
- What drives the night-vision gene up (feeding, predation or other)?
- What do brains use stale memory traces for, and would corrected memory be better if evolved with it?
- Why does pursuit not evolve, and does mate steering raise predation risk (suggested, not controlled)?
- Would larger land and water regions let specialists and shore avoidance evolve, and what drives `swim` downwards?
- What causes the historical day/night sleep difference, and why does cover give no realised protection?

## Recommended Next Steps
- Review AUDIT.md A1 and decide the intent: should darkness reduce feeding?
- Run the A2 follow-ups: more evolved saves, lower regeneration for fresh worlds, intermediate night-gene levels, predation on
- A3 follow-ups: more evolved saves, separate memory strength from direction, mixed competition with memory on/off
- Implement no fixes until approved
- A4 decisions: should brains perceive mate scent and threat traits; should steering skip ineligible trail owners or yield to danger?
- A4 follow-ups (proposed, not run): see AUDIT.md A4
- A6 decision: should sleep be sustained? See AUDIT.md A6 recommendations
- "Excessive predation and armour saturation" audited in Session 3A
- A5 decision: is generalism acceptable? If not, see AUDIT.md A5 design options and follow-ups (none implemented)
