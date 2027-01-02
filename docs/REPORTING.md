# CSV reports and the analyser

The CSV exporter is `simulation/species.py` with `diagnostics.py`, `habitat_report.py` and `report_metrics.py`. The
analyser is `tools/Evolution-CSV-Analyser/`. Reports are written to the git-ignored `reports/` folder.

Reporting and analysis only read the simulation. They draw no random numbers and change no decision.

## Automatic summaries

The game runs the analyser itself on each finished report:

| When | CSV |
|---|---|
| F3 or the Report button | written or extended now |
| Extinction | closed by the game |
| Stop CSV (Species tab) | the recording just stopped |
| Restart, load or a changed trait set while recording | the abandoned recording, if its world had run |
| Closing the window while recording | the recording, if its world had run; the window waits for the summary |

Periodic rows (`csv_interval`) do not start an analysis.

**Files**, all in `reports/`:

| File | Content |
|---|---|
| `NAME.csv` | the report |
| `NAME.md` | its summary, rewritten by each later report of the same recording |
| `NAME.toml` | settings preset, written when the recording starts |
| `NAME-tick-N.png` or `NAME.png` | F3 or extinction picture |

A `NAME.md` that the running game did not write is left alone; the summary is then `NAME-2.md`.

**Process.** `graphics/report_analysis.py` starts `analyse_evolution.py --auto CSV SUMMARY BYTES` in a separate,
below-normal-priority process, one at a time. `BYTES` is the file size when the report was requested, so a recording
that is still growing is never read half-way through a row. The summary is written to a temporary file and renamed.

**Messages.** The notice bar (and the extinction screen) says `CSV and summary saved` when both exist.

**Errors.** On failure (bad data, missing analyser, process cannot start, over 120 s) the notice says
`Summary failed, CSV kept` with the reason, and the full error goes to the console. The CSV is not touched, and an
earlier summary of the same CSV stays, now older than the CSV. To retry, press F3 again, or use the manual analyser.
A crash or a killed process leaves the CSV without a summary; analyse it manually.

**Manual use** is unchanged: drop a CSV on `Analyse Evolution.bat`, or double-click it to pick files. It saves
`NAME-summary.md` and never replaces an earlier one.

## Summary size

Tokens are estimated at 3 to 4 characters each. No tokenizer was available, so treat them as rough.

| Report | CSV | Summary | Est. tokens | Previous analyser |
|---|---|---|---|---|
| F3 snapshot, before 5B columns | 9 KB | 8,839 chars | 2,200-2,900 | none kept |
| 48 min run, before 5B columns | 5.9 MB | 9,767 chars | 2,400-3,300 | 9,396 chars |
| Another long run, before 5B columns | 2.7 MB | 8,223 chars | 2,100-2,700 | 8,319 chars |
| 5 min run, current columns | 217 KB | 17,088 chars | 4,300-5,700 | not comparable |

The "previous analyser" figures are summaries it had already written for the same CSVs. The current columns add the
parent and killed, correlation, population, diet and habitat tables, which is most of the difference in the last row.
Table cells are written without padding (`|a|b|`), which cut that summary from 19,090 characters with no loss of content.

## Rows

| `record` | One per | `group` holds |
|---|---|---|
| `world` | snapshot (`evolution.csv_interval`) | |
| `group` | species or candidate (similar inherited traits) per snapshot | number |
| `cohort` | observed diet and observed habitat band per snapshot | `diet:Herbivore`, `habitat:water` ... |
| `confirmed`, `extinct` | species event | number |
| `settings` | live settings change | |

Settings are in `settings_json`, on the first row and after every change.

**Inherited against observed.** Gene and trait columns are inherited. Diet labels, habitat bands, rates, meals, sleep
and time in water are observed behaviour. A `diet:` cohort is not a genetic type, and `habitat:` bands come from time
spent in water, not from the `swim` gene (the older `land_lives` / `land_offspring` columns use the gene).

## Added in Session 5B

Values have four decimals. Blank means the feature is off or there is no valid denominator.

### Trait values (world, group, cohort rows)

Every inherited trait now has a mean on all three row types. New to the reports: the three digestion efficiencies,
`thermal_optimum_C`, `thermal_tolerance_C` and `neurons`. World rows add `<trait>_sd`.

*Value:* diet and temperature adaptation could not be seen before. The SD shows whether a steady mean hides growing or
shrinking variety.

### State and behaviour (world, group, cohort rows)

| Columns | Meaning | Value |
|---|---|---|
| `mean_age_s`, `mean_generation`, `max_generation` | living creatures | Age structure; how many generations behind a trait change |
| `mean_health_pct`, `mean_oxygen_pct`, `mean_fatigue` | living creatures | Injury, suffocation and exhaustion pressure |
| `observed_min` | combined age of the living members | Exposure denominator for the `life_` totals |
| `life_offspring`, `life_strikes`, `life_kills`, `life_*_meals`, `life_*_energy` | lifetime totals of the living members | Behaviour of each population, diet and habitat |
| `completed_lives`, `completed_offspring` | `diet:` rows; deaths of creatures born after diet tracking began | Reproductive success without the survivor bias of living members |

`life_` totals fall when members die. Never difference them over time.

### World rows only

| Columns | Value |
|---|---|
| `algae_present`, `fruit_present`, `fungi_present` | Which food is scarce; total `food` hid this |
| `carcass_energy` | Meat available, not only the number of carcasses |
| `death_age_s_sum` | Cumulative; interval difference divided by deaths is mean lifespan |
| `meat_meals`, `*_meat_meals` | One per eater per carcass, not one per bite |
| `herbivore`, `omnivore`, `carnivore`, `unclassified` | `group` rows; living members by lifetime diet (meat under 10%, 10 to 90%, over 90%, fewer than 3 meals) |
| `newborn_unobserved`, `time_wet_*` | Habitat use needs 30 s of observation; younger creatures are counted as unobserved |
| `sleep_end_<reason>`, `sleep_bout_s_sum` | Cumulative; whether sleep ends by choice or is broken, and bout length |
| `strike_hits`, `strikes_on_sleepers` | Cumulative; separates evasion from lethality, and predation on sleepers |
| `parent_sum_<trait>`, `parent_samples` | Cumulative, two samples per birth. Interval parent mean minus population mean shows which traits reproduce |
| `killed_sum_<trait>`, `killed_samples` | The same for creatures killed: what predation removes |
| `corr_<name>`, `corr_<name>_n` | Pearson r between an inherited trait and the behaviour it should affect, across the living (n of 30 or more) |

The parent and killed sums are the only additions updated between snapshots (once per birth or kill).

## Reading the summary

- **Highlights** list measurements that crossed a threshold. Text after *Reading* is interpretation.
  Thresholds: a 30% population fall; a trait mean moving 1 founder SD; a spread that doubles; parents differing from
  the population by 0.1 SD the same way in every third of the run (30 or more samples each); one cause being 60% of
  deaths; no births in the last sixth; a food type absent in a quarter of snapshots.
- A parent difference includes survival to adulthood and anything inherited together with the trait.
- Correlations use survivors, and relatives are not independent.
- CSV files without the newer columns still analyse, with those sections left out. Compatibility with older reports is
  not a requirement.

## Limits

- No per-creature rows: trait-to-trait correlations and family histories cannot be rebuilt from a CSV.
- No spatial data beyond water or land.
- Cumulative counters are kept in saves and continue after a reload.
