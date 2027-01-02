"""Quick and detailed Markdown reports.

The quick summary is meant to be pasted or uploaded to an assistant: dense, tables
without padding, no raw series. The detailed report adds configuration, history,
distributions and diagnostics.
"""
from reporting.data import SOURCES, TRAIT_LABELS, clock
from reporting.events import share
from simulation import recent, report_metrics, selection
from simulation.diet import KINDS
from simulation.habitat_report import BANDS, MIN_SECONDS
from simulation.predation import STRATEGIES, MIN_FEEDS, HERBIVORE_BELOW, CARNIVORE_ABOVE

QUICK_EVENTS = 30
# Settings that describe the world's setup; anything else is in the detailed report.
KEY_SETTINGS = (('world', 'width', 'Width'), ('world', 'height', 'Height'),
                ('organisms', 'initial_population', 'Founders'), ('food', 'max_count', 'Food limit'),
                ('food', 'regeneration_per_second', 'Food per second'), ('terrain', 'water_pct', 'Water %'),
                ('evolution', 'mutation_probability_per_weight', 'Brain mutation'),
                ('genetics', 'jaw_damage', 'Jaw damage'), ('evolution', 'instinct_pct', 'Mating instinct %'))
COST_NAMES = dict(maintenance='Maintenance and turning', thermal='Temperature', neural='Brain',
                  movement='Movement', digestion='Digestion', scent='Pheromones',
                  body_upkeep='Tissue, healing and upkeep', striking='Strikes')


def table(heads, rows):
    lines = ['|'+'|'.join(heads)+'|', '|'+'|'.join('---' for _ in heads)+'|']
    lines += ['|'+'|'.join(str(c).replace('|', '/') for c in row)+'|' for row in rows]
    return lines


def num(value, digits=0):
    return '–' if value is None else f'{value:,.{digits}f}'


def pct(n, total):
    return share(n/total) if total else '–'


def trait_value(value, unit):
    return f'{value:.3g}{unit}'


def difference(value, unit):
    """A change between two values. Between per cents it is in percentage points."""
    return f'{value:+.3g}'+(' pp' if unit == '%' else unit)


def percent(value):
    """A value already in per cent, in a column of whole numbers."""
    return '<1' if value is not None and 0 < value < .5 else num(value)


def one_line(text):
    return ' '.join(text.split())


def header(f, title):
    exp = f.experiment
    lines = [f'# {title}: {f.name}', '']
    if exp:
        lines += [f'- Experiment ID: {exp["id"]}', f'- Created: {exp["created"].replace("T", " ")}',
                  f'- Starting point: {exp["starting_point"]}']
        if exp['description']:
            lines.append(f'- Description: {one_line(exp["description"])}')
        if exp['hypothesis']:
            lines.append(f'- Hypothesis (the author\'s, not a finding): {one_line(exp["hypothesis"])}')
    else:
        lines.append('- No experiment: covers everything this world has recorded.')
    lines += [f'- Simulated time covered: {clock(f.start_t)} to {clock(f.end_t)} ({clock(f.duration)})',
              f'- State when written: {f.state}. Written {f.generated} by Evolution {f.version}.', '']
    return lines


def population_section(f):
    total = f.total
    rows = [('Population at start / end', f'{f.start["alive"]:,} / {f.now["alive"]:,}'),
            ('Lowest (time)', f'{f.minimum[0]:,} ({clock(f.minimum[1])})'),
            ('Highest (time)', f'{f.maximum[0]:,} ({clock(f.maximum[1])})'),
            ('Births / deaths', f'{total("births"):,} / {total("deaths"):,}'),
            ('Mean age at death', f'{num(f.mean_age_at_death())} s'),
            ('Mean / highest generation, latest', f'{num((f.living or {}).get("generation_mean"), 1)} / '
                                                   f'{num((f.living or {}).get("generation_max"))}'),
            ('Species / candidate groups at start', f'{f.start["species"]} / {f.start["candidates"]}'),
            ('Species / candidate groups at end', f'{f.now["species"]} / {f.now["candidates"]}'),
            ('Species confirmed / disappeared',
             f'{sum(e[2] == "confirmed" for e in f.species_events)} / {sum(e[2] == "extinct" for e in f.species_events)}')]
    causes = f.causes()
    deaths = sum(n for _, n in causes)
    return ['## Population', *table(('Measure', 'Value'), rows), '',
            '## Causes of death', *table(('Cause', 'Deaths', 'Share'),
                                         [(label, f'{n:,}', pct(n, deaths)) for label, n in causes]), '']


def food_section(f):
    start, now = f.start, f.now
    lines = ['## Food and nutrition']
    sources = f.energy_sources()
    eaten = sum(e for _, e in sources)
    latest = f.world.survey.diag.recent(f.world)
    seconds, window = latest
    keys = ('algae_gain', 'fruit_gain', 'fungi_gain', 'meat_gain')
    recent_eaten = sum(window[k] for k in keys)
    rows = []
    for (label, energy), key in zip(sources, keys):
        kind = label.lower()
        ground = (f'{start["food_"+kind]:,} → {now["food_"+kind]:,}' if kind in KINDS else
                  f'{start.get("carcasses", 0):,} → {now.get("carcasses", 0):,} carcasses')
        rows.append((label, ground, num(energy), pct(energy, eaten), pct(window[key], recent_eaten)))
    lines += table(('Source', 'On the ground, start → end', 'Energy eaten', 'Share of period',
                    f'Share, last {seconds:.0f} s'), rows)
    if f.world.web:
        own, other = f.total('own_energy'), f.total('scavenged_energy')
        lines += ['', f'Meat energy by origin: own kills {pct(own, own+other)}, scavenged {pct(other, own+other)}.']
    return [*lines, '']


def diet_section(f):
    if 'diets' not in f.now:
        return ['## Diet and predation', 'Predation and diet tracking are switched off in this world.', '']
    start, living = f.start.get('diets'), (f.living or {}).get('diets')
    completed = {name: (lives, young) for name, lives, young in f.completed()}
    rows = []
    for i, name in enumerate(STRATEGIES):
        lives, young = completed.get(name, (0, 0))
        rows.append((name, num(start[i] if start else None), num(living[i] if living else None),
                     num(f.recent_classes()[i]), f'{lives:,}', f'{young/lives:.2f}' if lives else '–'))
    lines = ['## Diet classes',
             f'Class = meat share of feeding energy: herbivore under {HERBIVORE_BELOW:.0%}, carnivore over '
             f'{CARNIVORE_ABOVE:.0%}, omnivore between; unclassified under {MIN_FEEDS} meals.',
             *table(('Class', 'Living at start (lifetime)', 'Living latest (lifetime)',
                     f'Living now (last {recent.WINDOW} s only)', 'Lives ended in period', 'Offspring per ended life'), rows), '']
    strikes, kills = f.total('strikes'), f.total('kills')
    deaths = f.total('deaths')
    alive = f.living or {}
    n = alive.get('alive', 0)
    lines += ['## Predation, scavenging and aggression',
              f'- Strikes {strikes:,}; kills {kills:,}; killed creatures are {pct(f.total("killed"), deaths)} of deaths.']
    if n:
        lines.append(f'- Of the living (lifetime): {pct(alive["has_attacked"], n)} ever attacked, '
                     f'{pct(alive["has_scavenged"], n)} ever scavenged, {pct(alive["has_hunted"], n)} ever ate their own kill.')
    behaviour = f.recent_behaviour()
    if behaviour and behaviour[1]:
        covered, watched, data = behaviour
        lines.append(f'- Last {covered:.0f} s, of {watched:,} creatures watched at least {recent.OBSERVED} s: '
                     + ', '.join(f'{name.lower()} {pct(a, total)}' for name, a, total, _, _ in data) + '.')
    traits = {r[0]: r for r in f.trait_rows()}
    parts = [f'{label.lower()} {trait_value(a[0], unit)} → {trait_value(b[0], unit)}'
             for name in ('meat_digestion_mean_pct', 'attack_mean_pct', 'armour_mean_pct') if name in traits
             for _, label, unit, a, b, _ in [traits[name]]]
    if parts:
        lines.append('- Inherited means, start → latest: ' + ', '.join(parts) + '.')
    return [*lines, '']


def habitat_section(f):
    if not f.world.terrain:
        return ['## Habitat and respiration', 'This world has no terrain.', '']
    lines = ['## Habitat and respiration']
    start, living = f.start, f.living or {}

    def bands(sample, key):
        values = sample.get(key)
        if not values or not sum(values):
            return '–'
        return ' / '.join(pct(v, sum(values)) for v in values)
    rows = [(label, bands(start, key), bands(living, key)) for label, key in (
        (f'Where life was spent (watched {MIN_SECONDS} s+)', 'time_wet'), ('Swimming trait', 'swim_bands'),
        ('Water oxygen uptake trait', 'uptake_bands')) if key in f.now]
    lines += ['Shares are land / mixed / water (up to 20%, between, 80% or more).',
              *table(('Living creatures', 'Start', 'Latest'), rows)]
    if f.world.mobility:
        lines += ['', *table(('Swimming trait band', 'Lives ended', 'Offspring per ended life'),
                             [(b, f'{n:,}', f'{young/n:.2f}' if n else '–') for b, n, young in f.habitat_lives()])]
    if f.world.respiration:
        lines += ['', f'Oxygen deaths: {f.habitat_count("oxygen_land"):,} on land, '
                      f'{f.habitat_count("oxygen_water"):,} in water.']
    return [*lines, '']


def traits_section(f, limit=None):
    rows = f.changed_traits()
    title = '## Inherited trait changes'
    if not rows:
        return [title, 'No inherited traits to compare.', '']
    note = 'Population mean ± standard deviation of the living, first sample → last sample with anyone alive.'
    if limit and len(rows) > limit:
        title += f' (largest {limit} of {len(rows)})'
        rows = rows[:limit]
    return [title, note, *table(('Trait', 'Start', 'Latest', 'Change'),
                                [(label, f'{trait_value(a[0], unit)} ± {a[1]:.2g}', f'{trait_value(b[0], unit)} ± {b[1]:.2g}',
                                  difference(change, unit)) for _, label, unit, a, b, change in rows]), '']


def reproduction_section(f):
    young = f.offspring_of_living()
    births = f.total('births')
    lines = ['## Reproduction',
             f'- Births {births:,} (mixed-group parents: {f.total("mixed_births"):,}).']
    if young:
        bred = sum(n > 0 for n in young)
        lines.append(f'- Living now: {pct(bred, len(young))} have offspring; median {young[len(young)//2]}, '
                     f'most {young[-1]} per creature (lifetime).')
    return [*lines, '']


def configuration_section(f):
    lines = ['## Configuration']
    config = f.start_config
    lines.append('Starting values: seed ' + str(f.seed) + '; ' + ', '.join(
        f'{label.lower()} {config[s][k]:g}' for s, k, label in KEY_SETTINGS if k in config.get(s, {})) + '.')
    if f.changes:
        lines += ['', 'Settings changed during the period:',
                  *table(('Time', 'Setting', 'From', 'To'),
                         [(clock(c['seconds']), c['name'], c['previous'], c['new']) for c in f.changes])]
    else:
        lines.append('No settings were changed during the period.')
    return [*lines, '']


def timeline_section(f, limit=None):
    chosen = f.events
    omitted = 0
    if limit and len(chosen) > limit:
        keep = sorted(range(len(chosen)), key=lambda i: (-chosen[i].weight, i))[:limit]
        omitted = len(chosen)-limit
        chosen = [chosen[i] for i in sorted(keep)]
    lines = ['## Timeline of events']
    if not chosen:
        lines.append('No change met the detection thresholds.')
    else:
        lines += [f'- {clock(e.t)} {e.text}' for e in chosen]
    if omitted:
        lines.append(f'- ({omitted} less important events are only in the detailed report.)')
    if f.dropped_species_events:
        lines.append(f'- (The {f.dropped_species_events:,} oldest species events were not kept.)')
    return [*lines, '']


def notes_section(f):
    return ['## Reading notes',
            '- Population peaks, lows and their times are recorded values. Level changes marked "medians" compare '
            'medians of several samples, so they can differ from any single one.',
            '- Events are observations. Order in time does not show that one change caused another, '
            'including after a settings change.',
            f'- Population is recorded every 5 s; food types, diets, habitat and traits every {f.interval} s.',
            '- "Inherited" is what creatures are born with; diet classes and habitat use are what they did. '
            '"Lifetime" counts a creature\'s whole life; "last N s" only that window.',
            '- One run with one seed: differences may be chance. Relatives are not independent samples.', '']


def quick(f):
    return '\n'.join([
        *header(f, 'Evolution summary'), *population_section(f), *food_section(f), *diet_section(f),
        *habitat_section(f), *traits_section(f, 10), *reproduction_section(f), *configuration_section(f),
        *timeline_section(f, QUICK_EVENTS), *notes_section(f)])


# ----- Detailed report -----

def history_section(f, points=13):
    series = f.series
    if len(series) < 2:
        return ['## History', 'Too short for a history: fewer than two samples.', '']
    picks = sorted({round(i*(len(series)-1)/(points-1)) for i in range(points)})
    rows, cause_rows, previous = [], [], None
    for i in picks:
        s = series[i]
        counts = s.get('time_wet')
        diets = s.get('diets')
        rows.append((clock(s['t']), f'{s["alive"]:,}', f'{s["food"]:,}', s['species'],
                     num(s.get('generation_mean'), 1),
                     pct(diets[1]+diets[2], sum(diets[:3])) if diets else '–',
                     pct(counts[2], sum(counts)) if counts else '–'))
        if previous is not None:
            a = series[previous]
            seconds = s['t']-a['t']

            def grew(key):
                return max(0, s[key]-a[key])
            gains = [grew(k) for k in ('algae_gain', 'fruit_gain', 'fungi_gain', 'meat_gain')]
            cause_rows.append((f'{clock(a["t"])}–{clock(s["t"])}',
                               *(num(grew(k)*60/seconds, 1) for k in ('births', 'deaths', 'killed', 'energy_empty')),
                               num((grew('oxygen_empty')+grew('both_empty'))*60/seconds, 1),
                               pct(gains[3], sum(gains))))
        previous = i
    return ['## History',
            *table(('Time', 'Alive', 'Food', 'Species', 'Mean generation', 'Omni+carnivore share of classified',
                    'Living mainly in water'), rows), '',
            'Rates per minute between the times shown:',
            *table(('Interval', 'Births', 'Deaths', 'Killed', 'Starved', 'Suffocated', 'Meat share of energy'),
                   cause_rows), '']


def trait_history_section(f):
    names = [r[0] for r in f.changed_traits()[:6]]
    samples = [s for s in f.series if s['alive']]
    if not names or len(samples) < 2:
        return []
    picks = sorted({round(i*(len(samples)-1)/7) for i in range(8)})
    rows = []
    for i in picks:
        s = samples[i]
        cells = [clock(s['t']), f'{s["alive"]:,}']
        for name in names:
            value = f.trait(s, name)
            _, unit, scale = TRAIT_LABELS[name]
            cells.append(trait_value(value[0]*scale, unit) if value else '–')
        rows.append(cells)
    return ['### The most changed traits over time (population means)',
            *table(('Time', 'Alive', *(TRAIT_LABELS[n][0] for n in names)), rows), '']


def distribution_section(f):
    rows = [(label, *(trait_value(v, unit) for v in values[:6]), f'{values[6]:.2g}')
            for label, unit, values in f.distributions()]
    if not rows:
        return ['## Trait distributions now', 'Nobody is alive.', '']
    return [f'## Trait distributions now ({len(f.world.organisms):,} living)',
            *table(('Trait', 'Min', '10%', 'Median', '90%', 'Max', 'Mean', 'SD'), rows), '']


def genetics_section(f):
    world, survey = f.world, f.world.survey
    lines = ['## Genetic groups and brains']
    neurons = [len(o.brain.ids) for o in world.organisms]
    if neurons:
        lines.append(f'- Hidden neurons: {min(neurons)}–{max(neurons)}, mean {sum(neurons)/len(neurons):.2f} '
                     f'(allowed {world.structure.low}–{world.structure.high}). Inputs per brain: {world.inputs}.')
    gap = survey.divergence
    lines.append(f'- Mean genetic gap between groups now: {"–" if gap is None else f"{gap:.2f}%"}.')
    rows = [(('S' if r['stage'] == 'Species' else 'C')+str(r['group']), f'{r["alive"]:,}', f'{r["births"]:,}',
             f'{r["deaths"]:,}', r['generations'], r.get('diet', '–')) for r in survey.rows[:8]]
    if rows:
        lines += ['', f'Largest living groups ({len(survey.rows)} in all; S = species, C = candidate):',
                  *table(('Group', 'Alive', 'Births', 'Deaths', 'Depth', 'Commonest diet'), rows)]
    return [*lines, '']


def selection_section(f):
    rows = f.selection_rows()
    record = f.world.survey.selection
    lines = ['## Selection comparisons',
             f'Since tracking began (not only this period): {record.events["parent"]:,} parent links, '
             f'{record.events["killed"]:,} killed. Parents are compared with the adults alive then, killed creatures '
             f'with everyone alive then. Under {selection.MIN_EVENTS} events: too few.']
    if rows:
        lines += table(('Trait', 'Parents − adults', 'Result', 'Killed − living', 'Result'),
                       [(label, '–' if a is None else difference(a, unit), va, '–' if b is None else difference(b, unit), vb)
                        for label, unit, a, va, b, vb in rows])
    return [*lines, '']


def cohort_section(f):
    if not f.world.organisms:
        return []
    row, cohorts = f.cohorts()
    lines = ['## Specialisation among the living now',
             'Groups by observed behaviour. Lifetime totals of living members, so long-lived creatures weigh more.']
    rows = []
    for c in cohorts:
        if not c.get('alive'):
            continue
        rows.append((c['group'], c['alive'], num(c.get('mean_age_s')), num(c.get('mean_generation'), 1),
                     percent(c.get('mean_reserve_pct')), num(c.get('life_offspring', 0)/c['alive'], 2),
                     percent(c.get('swim_mean_pct')), percent(c.get('meat_digestion_mean_pct')), percent(c.get('attack_mean_pct'))))
    if rows:
        lines += table(('Cohort', 'n', 'Age s', 'Generation', 'Energy %', 'Offspring', 'Swim %', 'Meat digestion %',
                        'Attack %'), rows)
    links = [(name, row['corr_'+name], row['corr_'+name+'_n'], trait, behaviour)
             for name, trait, behaviour, _ in report_metrics.CORRELATIONS if 'corr_'+name in row]
    if links:
        lines += ['', f'Inherited trait against observed behaviour (Pearson r, {report_metrics.MIN_SAMPLE}+ survivors; '
                      'association only):',
                  *table(('Inherited', 'Behaviour', 'r', 'n'),
                         [(TRAIT_LABELS[trait][0], behaviour.replace('_', ' '), f'{r:+.2f}', n)
                          for _, r, n, trait, behaviour in links])]
    return [*lines, '']


def energy_section(f):
    costs = f.costs()
    spent = sum(v for _, v in costs)
    gains = sum(v for _, v in f.energy_sources())
    return ['## Energy budget (covered period)',
            *table(('Cost', 'Energy', 'Share'), [(COST_NAMES[k], num(v), pct(v, spent)) for k, v in costs]),
            '', f'Eaten {num(gains)}; costs {num(spent)}, of which unpaid at death {num(f.total("unpaid_cost"))}. '
                f'Lost in reserves at death {num(f.total("reserve_at_death"))}; passed to offspring '
                f'{num(f.total("offspring_transfer"))}.', '']


def behaviour_section(f):
    world = f.world
    total = world.survey.diag.total
    lines = ['## Behaviour']
    behaviour = f.recent_behaviour()
    if behaviour:
        covered, watched, rows = behaviour
        lines += [f'Share of creatures that did each thing. Recent: {watched:,} watched {recent.OBSERVED} s+ in the '
                  f'last {covered:.0f} s. Lifetime: all {len(world.organisms):,} living.',
                  *table(('Behaviour', 'Recent', 'Lifetime'),
                         [(name, pct(a, n), pct(b, m)) for name, a, n, b, m in rows])]
    minute = 60*world.ticks_per_second
    rows = []
    for label, key, per_awake in (('Share asleep', 'sleep_ticks', False), ('Food in sight while awake', 'food_seen_awake_ticks', True),
                                  ('Plant and fungus meals per awake minute', 'food_items', True),
                                  ('Killed per creature-minute', 'kills', False)):
        cells = [label]
        for phase in ('day', 'night'):
            ticks = total[phase+'_animal_ticks']
            awake = ticks-total[phase+'_sleep_ticks']
            base = awake if per_awake else ticks
            if not base:
                cells.append('–')
            elif key in ('sleep_ticks', 'food_seen_awake_ticks'):
                cells.append(share(total[phase+"_"+key]/base))
            else:
                cells.append(f'{total[phase+"_"+key]*minute/base:.2f}')
        rows.append(cells)
    if world.daylight:
        lines += ['', 'Day and night, since tracking began:', *table(('Measure', 'Day', 'Night'), rows)]
    if world.rest and sum(world.rest.reasons):
        ended = sum(world.rest.reasons)
        from simulation.rest import REASONS
        lines += ['', f'Sleep: {ended:,} bouts, mean {world.rest.bout_seconds/ended:.1f} s; ended by '
                      + ', '.join(f'{name} {share(n/ended)}' for name, n in zip(REASONS, world.rest.reasons) if n) + '.']
    hits, strikes = f.total('strike_hits'), f.total('strikes')
    if strikes:
        lines += ['', f'Strikes that landed: {pct(hits, strikes)}; strikes on sleepers: '
                      f'{f.total("strikes_on_sleepers"):,}.']
    return [*lines, '']


def full_configuration_section(f):
    lines = ['## Complete configuration', 'Values now. Earlier values are in the change table above.', '```toml']
    for section, values in f.config.items():
        lines.append(f'[{section}]')
        lines.append('  '.join(f'{k}={v:g}' if isinstance(v, float) else f'{k}={v}' for k, v in values.items()))
    return [*lines, '```', '']


def limits_section(f):
    return ['## Sample sizes, windows and limitations',
            f'- {len(f.series):,} samples in the covered period, every {f.interval} s '
            '(the step doubles on long runs, keeping memory bounded).',
            f'- Living creatures now: {len(f.world.organisms):,}. Deaths in the period: {f.total("deaths"):,}.',
            f'- "Last 60 s" and "last {recent.WINDOW} s" refer to the moment of writing'
            + (', when nobody was alive.' if not f.world.organisms else '.'),
            '- Selection, day/night and sleep figures are totals since tracking began, even in a later experiment.',
            '- Changes between two samples are not recorded for food types, diets, habitat or traits.',
            '- Diagnostic totals restart if the trait set changes mid-run; affected sums count from the restart.',
            '- No per-creature history is included; families cannot be reconstructed from this report.', '']


def detailed(f):
    return '\n'.join([
        *header(f, 'Evolution detailed report'), *population_section(f), *history_section(f), *food_section(f),
        *diet_section(f), *habitat_section(f), *traits_section(f), *trait_history_section(f),
        *distribution_section(f), *genetics_section(f), *selection_section(f), *cohort_section(f),
        *reproduction_section(f), *energy_section(f), *behaviour_section(f), *configuration_section(f),
        *full_configuration_section(f), *timeline_section(f), *limits_section(f), *notes_section(f)])
