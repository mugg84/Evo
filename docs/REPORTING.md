# Reports and experiments

**F3** (or the Reports button) opens *Reports & Experiments*. The simulation waits while it is open. Nothing is
written unless you ask: no automatic reports, no automatic experiments, no CSV.

Reporting only reads the world. It draws no random numbers and changes no decision.

## Reports

| Choice | File | For |
|---|---|---|
| Quick Markdown summary | `summary.md` | Uploading to an AI or reading in a minute (about 5,000 characters in a 15 min run) |
| Detailed Markdown report | `detailed.md` | Configuration, history, distributions, genetics, selection, cohorts, energy, behaviour, limitations |
| Visual HTML report | `visual_report.html` | One offline file with graphs, ten sections, no scripts; print to PDF from the browser |

The chosen types are remembered in `report_state.json`.

**Where they go** (all Git-ignored). Writing again replaces the files; **Keep named copy** writes a separate copy
under `snapshots/<name>/`.

- With an experiment: `experiments/<name>/`
- Without: `reports/Run <date> <time> seed <n> <id>/`, one folder per world

## Organism snapshots

Click a creature, then **Save snapshot** in the inspector: one self-contained HTML profile of it at that moment
(portrait, traits against the living population, condition, diet, habitat, combat, sleep, lineage, brain and senses,
and a rule-based description). Living creatures only. The creature is captured when you click; the dialog then takes
an optional custom name and file name (default `organism-<id>_t<h-mm-ss>`). The simulation waits while it is open.

Files go to `snapshots/` in the experiment folder, or in the world's `reports/Run .../` folder, and are never
overwritten.

- "Higher than N%" counts the other creatures alive at that moment. It says nothing about fitness
- Energy is recorded for plants and fungi together, not for each; item counts are per type
- The description makes trait comparisons only with 10 or more others, habitat claims after 30 s and warns under 60 s
- The portrait is the world artwork at higher resolution, first animation frame

## Experiments

Optional. Create one before starting a simulation or during one, with an optional description and hypothesis.

```
experiments/<name>/
  experiment.json        identity, starting point, starting population and ecology
  initial_settings.toml  settings when it started
  changes.json           settings changed since
  saves/                 saves made while it runs (F5 and hourly)
  summary.md  detailed.md  visual_report.html
```

An identical name gets ` (2)`. **End experiment** writes the chosen reports one last time and detaches it; the
simulation carries on. Loading a save made before the end does not reopen it. A report covers the experiment's
period only; selection, day/night and sleep totals count from when tracking began, and say so.

## What is recorded

| Data | Step | Kept |
|---|---|---|
| Population, food, birth and death rates (`History`) | 5 s | All, as before |
| Timeline samples: deaths by cause, energy, food types, diets, habitat, trait means and SD | 30 s, doubling | At most 360 samples (`simulation/timeline.py`) |
| Species confirmed or extinct | Event | Latest 400 |
| Settings changes | Event | All |

All of it is in the save, so a loaded world reports its earlier history. Samples are the history: a change that
comes and goes between two samples is not seen. Nothing is reconstructed for what was not recorded.

## Events

`reporting/events.py` finds events when a report is written; adjust `THRESHOLDS` there. Each needs a change that is
large and lasting (by default 3 samples over 120 s), with minimum numbers of creatures.

| Event | Default |
|---|---|
| Peak | 20% and 20 creatures above the start |
| Collapse | Down 50% and 20 creatures from the preceding peak (1 min median) |
| Recovery / bottleneck | Doubled from the low and back to 75% of the peak; bottleneck if the low was a quarter or less |
| Near extinction, extinction | 10 creatures or 5% of the start; zero |
| Habitat, diet, meat dependence, own kills | Share moved 20, majority changed, 10, 25 points |
| Inherited trait | 10 points, 0.1 body multiplier, 2 °C or 2 neurons, and at least 1 starting SD |
| Food depletion | Below 20% of its early level |
| Species, settings changes | Recorded events |

Smoothing and medians only decide what counts. Population peaks, lows and their times are recorded values; share
and trait changes are marked as medians of several samples. Events are observations. Order in time is never
presented as cause.

## Code

`reporting/`: `data.py` (facts shared by all reports), `events.py`, `markdown.py`, `html.py`, `charts.py`,
`store.py` (folders and experiments). `graphics/reports_panel.py` is the screen. Checks:
`audit_scripts/reporting_tests.py [OUTPUT_DIR]`.

## Historical CSV files

The game no longer writes or reads CSV, except importing settings from an old report in Settings. Existing files in
`reports/` are left alone. `tools/Evolution-CSV-Analyser/` still analyses them by hand (drop a CSV on
`Analyse Evolution.bat`).

## Limits

- No per-creature history: families cannot be rebuilt.
- No spatial data beyond water or land.
- Long runs get coarser samples. `History` rows and lineage grow with the run, as before.
