"""The visual report: one self-contained HTML file, readable offline and printable.

It tells the history of the run. It does not repeat every statistics screen.
"""
from reporting import charts
from reporting.charts import esc, short, figure, empty
from reporting.data import TRAIT_LABELS, CAUSE_LABELS, clock, total
from reporting.events import share
from simulation.habitat_report import BANDS
from simulation.predation import STRATEGIES

# One colour per thing, everywhere in the report.
FOOD = dict(Algae='#008a17', Fruit='#f47230', Fungi='#6a4ce2', Meat='#ec4647')
HABITAT = dict(land='#f2a600', mixed='#00b894', water='#257de0')
DIET = dict(Herbivore='#008a17', Omnivore='#f2a600', Carnivore='#ec4647', Unclassified='#b9c0c9')
CAUSE = dict(killed='#ec4647', energy_empty='#f47230', oxygen_empty='#257de0', both_empty='#6a4ce2')
INK, BLUE, RED, GOLD, VIOLET, PINK = '#1f2a37', '#257de0', '#ec4647', '#f2a600', '#6a4ce2', '#ee7fac'
TIMELINE_LIMIT = 80
BINS = 48

STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#eef1f4;color:#1f2a37;font:14px/1.5 system-ui,"Segoe UI",Arial,sans-serif;
 -webkit-print-color-adjust:exact;print-color-adjust:exact}
main{max-width:860px;margin:0 auto;padding:0 16px 40px}
header{background:#0c141d;color:#ebf3fa;border-bottom:4px solid #4ee29c;padding:24px 0}
header div{max-width:860px;margin:0 auto;padding:0 16px}
header h1{margin:0;font-size:26px;overflow-wrap:anywhere}
header p{margin:6px 0 0;color:#b8cada}
section{background:#fff;border:1px solid #d9dfe6;border-radius:8px;padding:18px 20px;margin-top:18px}
h2{margin:0 0 12px;font-size:18px;border-bottom:1px solid #e3e8ee;padding-bottom:6px}
h3{font-size:14px;margin:16px 0 6px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.tile{border:1px solid #d9dfe6;border-radius:6px;padding:10px 12px}
.tile b{display:block;font-size:22px}
.tile span{color:#5b6875;font-size:12px}
figure{margin:14px 0 4px;break-inside:avoid}
figcaption{font-weight:600;margin-bottom:4px}
svg{width:100%;height:auto;display:block}
.grid{stroke:#e6eaef;stroke-width:1}
.axis{fill:#6b7785;font-size:11px}
.marker{stroke:#6b7785;stroke-width:1;stroke-dasharray:4 3}
.markertext{fill:#1f2a37;font-size:11px;font-weight:700}
.area{stroke:#fff;stroke-width:.6}
.legend{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:12px;color:#3d4a58;margin-bottom:4px}
.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px}
.small{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:4px 14px}
.small figcaption{font-size:13px}
.small .axis{font-size:12px}
table{border-collapse:collapse;width:100%;margin:8px 0;font-variant-numeric:tabular-nums}
th,td{text-align:right;padding:3px 8px;border-bottom:1px solid #e8ecf1}
th{color:#5b6875;font-weight:600;font-size:12px}
th:first-child,td:first-child{text-align:left}
th.text,td.text{text-align:left}
tr{break-inside:avoid}
.note,.nodata{color:#6b7785;font-size:12px;margin:4px 0}
ul{padding-left:18px;margin:6px 0}
.major{font-weight:600}
@media (max-width:600px){section{padding:12px}table{font-size:12px}}
@page{margin:12mm}
@media print{body{background:#fff;font-size:12px}section{border:none;padding:0;margin-top:14px}
 h2,h3{break-after:avoid}main{max-width:none}}
"""


def table(heads, rows, text_columns=()):
    head = ''.join(f'<th{" class=text" if i in text_columns else ""}>{esc(h)}</th>' for i, h in enumerate(heads))
    body = ''.join('<tr>'+''.join(f'<td{" class=text" if i in text_columns else ""}>{esc(c)}</td>'
                                  for i, c in enumerate(row))+'</tr>' for row in rows)
    return f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def pct(n, whole):
    return share(n/whole) if whole else '–'


def section(title, *parts):
    return f'<section><h2>{esc(title)}</h2>{"".join(parts)}</section>'


def points(f, get):
    return [(s['t'], get(s)) for s in f.series]


def binned(f):
    """(first sample, last sample, slice) for at most BINS stretches of the series."""
    series = f.series
    count = min(BINS, len(series)-1)
    for k in range(count):
        a, b = round(k*(len(series)-1)/count), round((k+1)*(len(series)-1)/count)
        yield series[a], series[b], series[a:b+1]


def rate(f, key):
    """Per simulated minute, over each stretch."""
    return [(b['t'], total(part, lambda s: s.get(key, 0))*60/(b['t']-a['t']))
            for a, b, part in binned(f) if b['t'] > a['t']]


def trait_series(f, name):
    _, _, scale = TRAIT_LABELS[name]
    return [(s['t'], s['traits'][name][0]*scale) for s in f.series if name in s.get('traits', {})]


def markers(f):
    ticks = sorted({c['tick'] for c in f.changes})
    return [(tick/f.world.history.hz, i+1) for i, tick in enumerate(ticks)]


def change_key(f):
    if not f.changes:
        return ''
    ticks = sorted({c['tick'] for c in f.changes})
    rows = [(ticks.index(c['tick'])+1, clock(c['seconds']), c['name'], c['previous'], c['new']) for c in f.changes]
    return ('<h3>Settings changes (numbered dashed lines on the graphs)</h3>'
            + table(('Line', 'Time', 'Setting', 'From', 'To'), rows, (2,))
            + '<p class=note>A change followed by a different outcome does not show that it caused it.</p>')


def overview(f):
    exp = f.experiment
    births, deaths = f.total('births'), f.total('deaths')
    generation = (f.living or {}).get('generation_max')
    tiles = [('Population, start → end', f'{f.start["alive"]:,} → {f.now["alive"]:,}'),
             (f'Peak, at {clock(f.maximum[1])}', f'{f.maximum[0]:,}'),
             ('Births / deaths', f'{births:,} / {deaths:,}'),
             ('Highest generation alive', short(generation)),
             ('Species at end', f'{f.now["species"]}'),
             ('Simulated time', clock(f.duration))]
    parts = ['<div class=tiles>'+''.join(f'<div class=tile><b>{esc(v)}</b><span>{esc(k)}</span></div>'
                                         for k, v in tiles)+'</div>']
    if exp:
        for caption, value in (('Description', exp['description']), ('Hypothesis (the author\'s, not a finding)',
                                                                    exp['hypothesis'])):
            if value:
                parts.append(f'<h3>{esc(caption)}</h3><p>{esc(value)}</p>')
        parts.append(f'<p class=note>Experiment {esc(exp["id"])}. {esc(exp["starting_point"])}.</p>')
    else:
        parts.append('<p class=note>No experiment: everything this world has recorded.</p>')
    notable = [e for e in f.events if e.weight >= 2 and e.kind not in ('settings', 'experiment')]
    notable = sorted(sorted(notable, key=lambda e: -e.weight)[:8], key=lambda e: e.t)
    parts.append('<h3>Main observations</h3>')
    parts.append('<ul>'+''.join(f'<li><b>{clock(e.t)}</b> {esc(e.text)}</li>' for e in notable)+'</ul>' if notable
                 else '<p>No large, lasting change was detected.</p>')
    if f.state == 'extinct':
        parts.append(f'<p><b>The population is extinct</b> (at {esc(clock(f.end_t))}).</p>')
    if f.duration < 60:
        parts.append('<p class=note>Very short period: there is little to compare.</p>')
    parts.append(change_key(f))
    return section('1. Experiment overview' if exp else '1. Overview', *parts)


def population(f, marks):
    alive = [(t, n) for t, n, _ in f.population]
    return section('2. Population dynamics',
                   charts.lines('Creatures alive', [('Alive', INK, alive)], marks, note='Recorded every 5 simulated seconds.'),
                   charts.lines('Species and candidate groups', [
                       ('Species', BLUE, points(f, lambda s: s['species'])),
                       ('Candidate groups', GOLD, points(f, lambda s: s['candidates']))], marks, height=170,
                       note='Groups of similar inherited traits; a species has lasted several generations.'))


def mortality(f, marks):
    causes = f.causes()
    deaths = sum(n for _, n in causes)
    stacked = [(a['t'], b['t'], [total(part, lambda s, k=k: s.get(k, 0))*60/(b['t']-a['t']) for k, _ in CAUSE_LABELS])
               for a, b, part in binned(f) if b['t'] > a['t']]
    age = f.mean_age_at_death()
    return section('3. Births, deaths and causes of death',
                   charts.lines('Births and deaths per minute', [('Births', BLUE, rate(f, 'births')),
                                                                ('Deaths', RED, rate(f, 'deaths'))], marks),
                   charts.bars('Deaths per minute by cause', [label for _, label in CAUSE_LABELS],
                               [CAUSE[k] for k, _ in CAUSE_LABELS], stacked, marks),
                   table(('Cause', 'Deaths', 'Share'), [(label, f'{n:,}', pct(n, deaths)) for label, n in causes]),
                   f'<p class=note>Mean age at death: {esc("–" if age is None else f"{age:.0f} s")}.</p>')


def food(f, marks):
    kinds = [k for k in ('Algae', 'Fruit', 'Fungi') if any(s['food_'+k.lower()] for s in f.series)]
    gains = ('algae_gain', 'fruit_gain', 'fungi_gain', 'meat_gain')
    shares = []
    for a, b, part in binned(f):
        shares.append((b['t'], [total(part, lambda s, k=k: s.get(k, 0)) for k in gains]))
    if shares:
        shares.insert(0, (f.series[0]['t'], shares[0][1]))
    sources = f.energy_sources()
    eaten = sum(v for _, v in sources)
    return section('4. Food availability and nutritional dependence',
                   charts.lines('Food on the ground', [(k, FOOD[k], points(f, lambda s, k=k: s['food_'+k.lower()]))
                                                       for k in kinds], marks),
                   charts.areas('Where eaten energy came from', list(FOOD), list(FOOD.values()), shares, marks, share=True),
                   table(('Source', 'Energy eaten', 'Share'), [(k, f'{v:,.0f}', pct(v, eaten)) for k, v in sources]))


def diet(f, marks):
    parts = []
    if 'diets' in f.now:
        rows = [(s['t'], s['diets']) for s in f.series if 'diets' in s]
        parts.append(charts.areas('Living creatures by diet class', list(DIET), list(DIET.values()), rows, marks,
                                  note='Class from each creature\'s lifetime meat share of energy: herbivore under 10%, '
                                       'carnivore over 90%, unclassified under 3 meals.'))
        parts.append(table(('Diet of lives that ended', 'Lives', 'Offspring per life'),
                           [(name, f'{n:,}', f'{young/n:.2f}' if n else '–') for name, n, young in f.completed()]))
    else:
        parts.append(empty('Diet classes need predation and diet tracking, which is switched off.'))
    digestion = [(label, FOOD[label], trait_series(f, name)) for label, name in (
        ('Algae', 'algae_digestion_pct'), ('Fruit', 'fruit_digestion_pct'), ('Fungi', 'fungi_digestion_pct'),
        ('Meat', 'meat_digestion_mean_pct'))]
    digestion = [d for d in digestion if d[2]]
    if digestion:
        parts.append(charts.lines('Inherited digestion efficiency, population mean', digestion, marks, unit='%',
                                  zero=False, floor_span=10))
    return section('5. Dietary specialisation', *parts)


def predation(f, marks):
    if 'strikes' not in f.now:
        return section('6. Predation and scavenging', empty('Predation is switched off in this world.'))
    deaths, killed = f.total('deaths'), f.total('killed')
    alive = f.living or {}
    n = alive.get('alive', 0)
    rows = [('Strikes', f'{f.total("strikes"):,}'), ('Kills', f'{f.total("kills"):,}'),
            ('Killed, as a share of deaths', pct(killed, deaths))]
    if n:
        rows += [(f'Living that ever {what} (lifetime)', pct(alive[key], n)) for what, key in (
            ('attacked', 'has_attacked'), ('scavenged', 'has_scavenged'), ('ate their own kill', 'has_hunted'))]
    traits = [(label, colour, trait_series(f, name)) for label, colour, name in (
        ('Attack', GOLD, 'attack_mean_pct'), ('Armour', BLUE, 'armour_mean_pct'),
        ('Meat digestion', FOOD['Meat'], 'meat_digestion_mean_pct'))]
    return section('6. Predation and scavenging',
                   charts.lines('Strikes and kills per minute', [('Strikes', GOLD, rate(f, 'strikes')),
                                                                ('Kills', RED, rate(f, 'kills'))], marks),
                   charts.lines('Meat energy eaten per minute, by origin', [
                       ('Own kills', RED, rate(f, 'own_energy')),
                       ('Scavenged', VIOLET, rate(f, 'scavenged_energy'))], marks),
                   charts.lines('Inherited attack, armour and meat digestion, population mean', traits, marks,
                                unit='%', zero=False, floor_span=10),
                   table(('Measure', 'Value'), rows))


def habitat(f, marks):
    if not f.world.terrain:
        return section('7. Terrestrial and aquatic adaptation', empty('This world has no terrain.'))
    rows = [(s['t'], s['time_wet']) for s in f.series if 'time_wet' in s]
    parts = [charts.areas('Where living creatures have spent their lives', ['Mainly land', 'Mixed', 'Mainly water'],
                          [HABITAT[b] for b in BANDS], rows, marks, share=True,
                          note='Creatures watched for 30 s or more. Land: up to 20% of life in water; water: 80% or more.')]
    traits = [('Swimming', HABITAT['mixed'], trait_series(f, 'swim_mean_pct')),
              ('Water oxygen uptake', HABITAT['water'], trait_series(f, 'water_uptake_mean_pct'))]
    traits = [t for t in traits if t[2]]
    if traits:
        parts.append(charts.lines('Inherited habitat traits, population mean', traits, marks, unit='%', zero=False,
                                  floor_span=10))
    if f.world.mobility:
        parts.append(table(('Swimming trait of lives that ended', 'Lives', 'Offspring per life'),
                           [(b.title(), f'{n:,}', f'{young/n:.2f}' if n else '–') for b, n, young in f.habitat_lives()]))
    if f.world.respiration:
        parts.append(f'<p class=note>Deaths from lack of oxygen: {f.habitat_count("oxygen_land"):,} on land, '
                     f'{f.habitat_count("oxygen_water"):,} in water.</p>')
    return section('7. Terrestrial and aquatic adaptation', *parts)


def evolution(f, marks):
    rows = f.changed_traits()
    if not rows:
        return section('8. Evolution of inherited traits', empty('No inherited traits to compare.'))
    small = []
    for name, label, unit, start, latest, change in rows[:9]:
        span = 10 if unit == '%' else 2 if unit == ' °C' or name == 'neurons' else .1
        small.append(charts.lines(f'{label}: {start[0]:.3g}{unit} → {latest[0]:.3g}{unit}',
                                  [(label, BLUE, trait_series(f, name))], marks, zero=False, floor_span=span,
                                  width=330, height=150))
    return section('8. Evolution of inherited traits',
                   '<p>Population means of the traits that changed most. Every trait is in the comparison at the end.</p>',
                   '<div class=small>'+''.join(small)+'</div>',
                   '<p class=note>Each graph has its own scale. A change in a mean can come from chance, '
                   'especially in small populations.</p>')


def timeline(f):
    events = f.events
    omitted = 0
    if len(events) > TIMELINE_LIMIT:
        keep = sorted(range(len(events)), key=lambda i: (-events[i].weight, i))[:TIMELINE_LIMIT]
        omitted = len(events)-TIMELINE_LIMIT
        events = [events[i] for i in sorted(keep)]
    if not events:
        return section('9. Timeline of events', empty('No change met the detection thresholds.'))
    body = ''.join(f'<tr{" class=major" if e.weight >= 3 else ""}><td>{clock(e.t)}</td><td class=text>{esc(e.text)}</td></tr>'
                   for e in events)
    note = f'<p class=note>{omitted} less important events are only in the detailed report.</p>' if omitted else ''
    return section('9. Timeline of events', f'<table><thead><tr><th>Time</th><th class=text>Observation</th></tr></thead>'
                   f'<tbody>{body}</tbody></table>', note)


def comparison(f):
    start, last = f.start, f.living or f.now
    rows = [('Population', f'{start["alive"]:,}', f'{f.now["alive"]:,}'),
            ('Food on the ground', f'{start["food"]:,}', f'{f.now["food"]:,}'),
            ('Species / candidate groups', f'{start["species"]} / {start["candidates"]}',
             f'{f.now["species"]} / {f.now["candidates"]}'),
            ('Highest generation alive', short(start.get('generation_max')), short(last.get('generation_max')))]
    if 'diets' in last:
        rows += [(f'{name} (living)', f'{start["diets"][i]:,}' if 'diets' in start else '–', f'{last["diets"][i]:,}')
                 for i, name in enumerate(STRATEGIES)]
    for i, band in enumerate(BANDS):
        values = [s.get('time_wet') for s in (start, last)]
        if values[1]:
            rows.append((f'Life spent mainly: {band}', *(pct(v[i], sum(v)) if v else '–' for v in values)))
    rows += [(label, f'{a[0]:.3g}{unit} ± {a[1]:.2g}', f'{b[0]:.3g}{unit} ± {b[1]:.2g}')
             for _, label, unit, a, b, _ in f.trait_rows()]
    note = ('Traits, diets and habitat "at end" are from the last sample with anyone alive.' if f.state == 'extinct'
            else 'Trait values are population means ± standard deviation.')
    return section('10. Start and end compared', table(('Measure', 'Start', 'End'), rows), f'<p class=note>{esc(note)}</p>')


def report(f):
    marks = markers(f)
    body = ''.join((overview(f), population(f, marks), mortality(f, marks), food(f, marks), diet(f, marks),
                    predation(f, marks), habitat(f, marks), evolution(f, marks), timeline(f), comparison(f)))
    return ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{esc(f.name)} – Evolution report</title><style>{STYLE}</style></head><body>'
            f'<header><div><h1>{esc(f.name)}</h1><p>Evolution report · {esc(clock(f.start_t))} to {esc(clock(f.end_t))} '
            f'simulated · {esc(f.state)} · written {esc(f.generated)} · seed {esc(f.seed)} · version {esc(f.version)}'
            f'</p></div></header><main>{body}'
            f'<p class=note>Population every 5 s; other measurements every {f.interval} s, and per-minute figures '
            'are averages over stretches of the run. Peaks and lows are recorded values; '
            'changes marked "medians" compare several samples. Observations only: nothing here shows cause.</p>'
            '</main></body></html>\n')
