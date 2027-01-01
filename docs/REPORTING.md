# CSV reports and the analyser

The CSV exporter is `simulation/species.py` with `diagnostics.py`, `habitat_report.py` and `report_metrics.py`. The
analyser is `tools/Evolution-CSV-Analyser/`. Reports are written to the git-ignored `reports/` folder. Drop a CSV on
`Analyse Evolution.bat`; the summary is saved beside it as `NAME-summary.md`.

Reporting only reads the simulation. It draws no random numbers and changes no decision.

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
- Older CSV files still work; sections that need new columns are left out.

## Limits

- No per-creature rows: trait-to-trait correlations and family histories cannot be rebuilt from a CSV.
- No spatial data beyond water or land.
- Cumulative counters are kept in saves and continue after a reload.
